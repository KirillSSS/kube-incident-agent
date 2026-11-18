"""One durable active slot, with recovery before release."""
import json
import time
import uuid

from .cluster import K
from .evidence import healthy_predicates, recorded_evidence, runtime_images, timestamp
from .scenarios import REGISTRY
from .store import Failure, journal, now, read, run_dir, save, settings, sync_dir


def describe(exc):
    if isinstance(exc, KeyboardInterrupt):
        return 'Interrupted'
    return str(exc)[:300] or type(exc).__name__


class Lifecycle:
    def __init__(self, root, cluster):
        self.root = root
        self.cluster = cluster
        self.slot = root / 'active-run.json'
        self.active = None
        self.run = None
        if self.slot.exists():
            try:
                a = read(self.slot)
                self.run = run_dir(root, a['runId'])
                m = read(self.run / 'metadata.json')
                if (a['schemaVersion'] != 1 or m['schemaVersion'] != 1 or m['runId'] != a['runId']
                    or a['phase'] not in ('PREFLIGHT','INJECTING','VERIFYING','ACTIVE','RESETTING','RECOVERY_REQUIRED')
                    or m['scenario'] not in REGISTRY or m['revision'] != REGISTRY[m['scenario']].META['revision']
                    or type(a['interrupted']) is not bool
                    or set(m['config']) != set(settings({})) or settings(m['config']) != m['config']
                    or type(a['mutationIntended']) != bool or type(a['verified']) != bool or type(a['failure']) not in (str, type(None))):
                    raise ValueError()
                REGISTRY[m['scenario']].validate_plan(a['plan'], m['identities'])
                if 'pendingPatch' in a:
                    pending = a['pendingPatch']
                    target = REGISTRY[m['scenario']].META['target']
                    if (set(pending) != {'resource', 'version'} or pending['resource'] != target
                            or not isinstance(pending['version'], str) or not pending['version']):
                        raise ValueError('Invalid pending patch')
                self.meta, self.active = m, a
            except Exception:
                raise Failure(6, 'Active recovery record is corrupt', 'Follow documented manual recovery') from None

    @property
    def scenario(self):
        return REGISTRY[self.meta['scenario']]

    def transition(self, phase, **updates):
        self.active.update(phase=phase, **updates)
        save(self.slot, self.active)
        # A durable COMPLETED marker points to the result. Keep it terminal while a
        # pending release is retried; the slot still records each recovery transition.
        if not self.completion_recorded():
            journal(self.run, phase, **updates)

    def change_fields(self, obj, changes, *, guards=()):
        resource = self.scenario.META['target']
        uid = obj['metadata']['uid']
        version = obj['metadata']['resourceVersion']
        if uid != self.meta['identities'][resource] or not version:
            raise ValueError('Mutation target identity changed')
        pending = dict(resource=resource, version=version)
        self.active['pendingPatch'] = pending
        save(self.slot, self.active)
        if not self.completion_recorded():
            journal(self.run, 'PATCH_INTENDED', fields=[path for path, _, _ in changes], **pending)
        self.cluster.change_fields(resource, uid, version, changes, guards)
        if not self.completion_recorded():
            journal(self.run, 'PATCH_APPLIED', **pending)

    def confirm_patch_settled(self):
        pending = self.active.get('pendingPatch')
        if pending:
            live = self.cluster.get(pending['resource'])['metadata']
            if (live['uid'] != self.meta['identities'][pending['resource']]
                    or live['resourceVersion'] == pending['version']):
                raise ValueError('Prior patch may still commit. Keep the lab reserved and retry reset '
                                 'after the request settles or the target version advances.')

    def evidence(self, phase, shot, checks=None):
        path = 'evidence/' + phase + '.json'
        # Store only structured workload log fields, scoped by run time. No arbitrary messages.
        logs = {}
        for service, workload in shot['workloads'].items():
            for pod in workload['pods'][:2]:
                for previous in ([False, True] if pod.get('restarts') else [False]):
                    key = pod['name'] + ('/previous' if previous else '')
                    try:
                        args = ['logs', pod['name'], '--since-time=' + self.meta['start'],
                                '--limit-bytes=65536', '--tail=' + str(self.cluster.config['log_tail_lines'])]
                        raw = self.cluster.run(K + args + (['--previous'] if previous else []))
                        rows = []
                        for line in raw.splitlines():
                            try:
                                record = json.loads(line)
                                rows.append({k: record[k] for k in ('timestamp', 'service', 'operation',
                                    'requestId', 'durationMs', 'upstreamStatus', 'errorCategory', 'upstreamHost')
                                    if k in record and isinstance(record[k], (str, int, float, type(None)))
                                    and len(str(record[k])) <= 128})
                            except (ValueError, TypeError):
                                continue
                        logs[key] = dict(lines=rows, possiblyTruncated=len(raw.encode()) >= 65536 or
                                         len(raw.splitlines()) >= self.cluster.config['log_tail_lines'],
                                         omittedLines=len(raw.splitlines()) - len(rows))
                    except Exception as exc:
                        logs[key] = dict(unavailable=describe(exc))
        shot['logs'] = logs
        events = []
        try:
            uids = {s['uid'] for s in shot['workloads'].values()}
            uids.update(p['uid'] for s in shot['workloads'].values() for p in s['pods'])
            for event in self.cluster.get('events')['items']:
                if event['involvedObject'].get('uid') not in uids:
                    continue
                stamp = (event.get('series', {}).get('lastObservedTime') or event.get('lastTimestamp')
                         or event.get('eventTime') or event.get('metadata', {}).get('creationTimestamp'))
                if not stamp or timestamp(stamp) < timestamp(self.meta['start']):
                    continue
                message = event.get('message', '')
                reporter = event.get('reportingComponent') or event.get('source', {}).get('component')
                events.append(dict(uid=event['involvedObject']['uid'], reason=event.get('reason'),
                                   time=stamp, count=event.get('count'), reporter=reporter,
                                   readinessHttp404='Readiness probe failed: HTTP probe failed with statuscode: 404'
                                   in message))
            shot['events'] = events[-50:]
        except Exception as exc:
            shot['events'] = dict(unavailable=describe(exc))
        shot['runId'] = self.run.name
        shot['collectedAt'] = now()
        if len(json.dumps(shot)) > 1024*1024:
            raise ValueError('snapshot size limit exceeded')
        save(self.run / path, shot)
        verification = self.run / 'verification.json'
        index = read(verification) if verification.exists() else {'schemaVersion': 1, 'runId': self.run.name, 'phases': {}}
        if phase == 'fault':
            measured = {name: evaluate(shot) for name, evaluate in self.scenario.REQUIRED_EVIDENCE.items()}
        else:
            measured = {phase: checks}
        for name, predicates in measured.items():
            index['phases'][name] = dict(runId=self.run.name, time=shot['time'],
                                         evidence=path, predicates=predicates)
        save(verification, index)

    def observe(self, allow_missing_http=False):
        shot = self.cluster.snapshot()
        if self.active:
            for name in ('api', 'backend'):
                if shot['workloads'][name]['uid'] != self.meta['identities']['deployment/' + name]:
                    raise ValueError(f'{name} identity changed during observation')
            backend_service = self.meta['identities'].get('service/backend')
            if backend_service and shot.get('backendServiceUid') != backend_service:
                raise ValueError('Backend Service identity changed during observation')
        try:
            shot['http'] = self.cluster.probe()
        except (OSError, TimeoutError, RuntimeError, ValueError) as exc:
            if not allow_missing_http:
                raise
            shot['http'] = dict(ready=None, status=None, unavailable=describe(exc))
        if self.active and allow_missing_http and hasattr(self.scenario, 'observe'):
            self.scenario.observe(self.cluster, shot, read(self.run / 'evidence/baseline.json'))
        return shot

    def healthy(self):
        baseline = self.cluster.baseline()
        for attempt in range(2):
            shot = self.observe()
            if not healthy_predicates(shot)['healthy']['passed']:
                raise ValueError('Workload readiness, endpoint or HTTP fixture mismatch')
            if attempt == 0:
                self.cluster.pause()
        shot['baseline'] = baseline
        return shot

    def start(self, scenario, mode):
        if self.active:
            raise Failure(4, 'Another run occupies the lab', 'Inspect or reset the active run')
        module = REGISTRY[scenario]
        self.run = run_dir(self.root, uuid.uuid4().hex)
        (self.run / 'evidence').mkdir(parents=True)
        self.meta = dict(schemaVersion=1, runId=self.run.name, scenario=scenario,
                         revision=module.META['revision'], profile=module.META['profile'],
                         start=now(), mode=mode, config=self.cluster.config)
        try:
            sync_dir(self.run.parent)
            sync_dir(self.root)
            save(self.run / 'metadata.json', self.meta)
            save(self.run / 'ground-truth.json', module.META)
            ids = self.cluster.guard()
            before = self.healthy()
            plan = module.prepare(before)
            module.validate_plan(plan, ids)
            self.meta.update(identities=ids, runtimeImages=runtime_images(before),
                renderedSha256=before['baseline']['renderedSha256'],
                gitCommit=self.cluster.run(['git', 'rev-parse', 'HEAD']).strip(),
                dirty=bool(self.cluster.run(['git', 'status', '--porcelain'])),
                kubernetes=json.loads(self.cluster.run(K + ['version', '-o', 'json'])),
                kind=self.cluster.run(['kind', 'version']).strip())
            save(self.run / 'metadata.json', self.meta)
        except (Exception, KeyboardInterrupt) as exc:
            journal(self.run, 'PREFLIGHT_FAILED', reason=describe(exc))
            save(self.run / 'verification.json', dict(schemaVersion=1, phases={'baseline':
                 dict(time=now(), passed=False, reason=describe(exc))}))
            save(self.run / 'result.json', dict(schemaVersion=1, runId=self.run.name, end=now(),
                 valid=False, faultEstablished=False, evidenceComplete=False, resetAttempted=False,
                 interrupted=isinstance(exc, KeyboardInterrupt), reset='unnecessary', reason=describe(exc)))
            raise Failure(130 if isinstance(exc, KeyboardInterrupt) else 3,
                          'Preflight: ' + describe(exc), 'Check T01/T02 and local prerequisites')
        self.active = dict(schemaVersion=1, runId=self.run.name, plan=plan, mutationIntended=False,
                           verified=False, failure=None, interrupted=False)
        try:
            self.transition('PREFLIGHT')
            self.evidence('baseline', before, healthy_predicates(before))
            self.cluster.phase('verify')
            self.cluster.guard(ids)
            self.transition('INJECTING', mutationIntended=True)
            self.scenario.inject(self.cluster, plan, self.change_fields)
            self.transition('VERIFYING')
            samples = []
            streak = 0
            last = None
            while streak < 2:
                last = self.observe(allow_missing_http=True)
                checks = self.scenario.predicates(last)
                streak = streak + 1 if all(v['passed'] for v in checks.values()) else 0
                sample = dict(time=last['time'], runId=self.run.name, predicates=checks,
                              requestId=last['http'].get('requestId'))
                if scenario != 'S01':
                    sample['observation'] = last.copy()
                samples = (samples + [sample])[-2:]
                if streak < 2:
                    self.cluster.pause()
            last['samples'] = samples
            self.evidence('fault', last)
            # Probe Events and application log publication can lag the observation.
            # Retry the bounded evidence read against the same correlated request and Pod.
            mandatory = recorded_evidence(self.run, self.scenario, before_active=True)
            while getattr(self.scenario, 'AWAIT_EVIDENCE', False) and not all(mandatory.values()):
                self.cluster.pause()
                current = self.observe(allow_missing_http=True)
                if self.scenario.predicates(current) != checks or any(
                        current['workloads'][name]['pods'] != workload['pods']
                        for name, workload in last['workloads'].items()):
                    raise ValueError('Fault changed while watching for diagnostic evidence')
                self.evidence('fault', last)
                mandatory = recorded_evidence(self.run, self.scenario, before_active=True)
            if not all(mandatory.values()):
                missing = ', '.join(name for name, passed in mandatory.items() if not passed)
                raise ValueError('Required incident evidence failed: ' + missing)
            self.cluster.guard(ids)
            self.transition('ACTIVE', verified=True)
            if mode == 'manual':
                return dict(verified=True, nextAction='scripts/experiment reset')
            result = self.reset(in_process=True)
        except (Exception, KeyboardInterrupt) as exc:
            if self.active is None and isinstance(exc, KeyboardInterrupt):
                # A signal can also arrive on return from the committed reset.
                result = read(self.run / 'result.json')
            else:
                if self.active is None or (isinstance(exc, Failure) and exc.code == 6
                                           and self.active['phase'] == 'RECOVERY_REQUIRED'):
                    raise
                try:
                    self.fail(exc)
                finally:
                    self.reset(in_process=True)
                raise Failure(130 if isinstance(exc, KeyboardInterrupt) else 5,
                              'Experiment: ' + describe(exc), 'Inspect the finalized run')
        if not result['valid']:
            raise Failure(5, 'Validation invalid: ' + str(result['reason']), 'Review the finalized run')
        return result

    def fail(self, exc):
        self.active['failure'] = self.active['failure'] or describe(exc)
        self.active['interrupted'] |= isinstance(exc, KeyboardInterrupt)
        self.transition('RECOVERY_REQUIRED')
        final = self.run / 'result.json'
        if final.exists():
            result = read(final)
            result.update(valid=False, reset='pending confirmation', reason=self.active['failure'],
                          interrupted=self.active['interrupted'])
            save(final, result)

    def pre_reset(self):
        c = self.cluster
        end = c.end
        # Observation, HTTP, logs and Events share a single optional slice of the deadline.
        c.end = min(end, time.monotonic() + min(5, max(0, end - time.monotonic()) / 5))
        try:
            shot = self.observe(allow_missing_http=True)
            checks = self.scenario.predicates(shot)
            if not (self.run / 'evidence/fault.json').is_file() or not all(p['passed'] for p in checks.values()):
                self.evidence('pre-reset', shot, checks)
        except Exception as exc:
            if not self.completion_recorded():
                journal(self.run, 'PRE_RESET_EVIDENCE_UNAVAILABLE', reason=describe(exc))
        finally:
            c.end = end

    def reset(self, in_process=False):
        c = self.cluster
        c.config = self.meta['config']
        c.phase('reset')
        releasing = False
        try:
            phase = self.active['phase']
            abandoned_validation = phase == 'ACTIVE' and self.meta['mode'] == 'validation'
            if not in_process and (abandoned_validation or phase in
                                   ('PREFLIGHT', 'INJECTING', 'VERIFYING', 'RESETTING')):
                self.active['interrupted'] = True
                self.active['failure'] = self.active['failure'] or 'Interrupted experiment'
            c.guard(self.meta['identities'])
            try:
                self.transition('RESETTING')
                self.pre_reset()
            except OSError as exc:
                # Recovery intent was durable before injection. A diagnostic write may fail.
                self.active['failure'] = self.active['failure'] or describe(exc)
            if self.active['mutationIntended']:
                self.confirm_patch_settled()
                self.scenario.reset(c, self.active['plan'], self.change_fields)
            after = self.healthy()
            if after['baseline']['renderedSha256'] != self.meta['renderedSha256']:
                raise ValueError('Restore the original rendered baseline manifests before retrying reset')
            self.evidence('recovery', after, healthy_predicates(after))
            final_shot = self.observe()
            if not healthy_predicates(final_shot)['healthy']['passed']:
                raise ValueError('Baseline changed during recovery evidence collection')
            images = runtime_images(final_shot)
            same_images = images == runtime_images(after) == self.meta['runtimeImages']
            unchanged = getattr(self.scenario, 'UNCHANGED_PODS', ())
            final_pods = {name: w['pods'][0]['uid'] for name, w in final_shot['workloads'].items()}
            same_pods = True
            if unchanged:
                try:
                    before = read(self.run / 'evidence/baseline.json')
                    same_pods = all(before['workloads'][name]['pods'][0]['uid']
                                    == after['workloads'][name]['pods'][0]['uid'] == final_pods[name]
                                    for name in unchanged)
                except (OSError, ValueError, TypeError, KeyError, IndexError):
                    same_pods = False
            comparable = same_images and same_pods
            ids = c.guard(self.meta['identities'])
            checks = recorded_evidence(self.run, self.scenario)
            complete = all(checks.values())
            reason = self.active['failure']
            if not same_images:
                reason = reason or 'Healthy baseline differs from original runtime images'
            if not same_pods:
                reason = reason or 'Unaffected Pod identity changed or original identity evidence is unavailable'
            if not complete or not self.active['verified']:
                reason = reason or 'Missing, inconsistent or failed original verification'
            result = dict(schemaVersion=1, runId=self.run.name, end=now(), reset='verified',
                          faultEstablished=self.active['verified'] and checks['fault'],
                          evidenceComplete=complete, interrupted=self.active['interrupted'],
                          valid=reason is None and not self.active['interrupted'], reason=reason,
                          comparable=comparable, finalIdentities=ids, finalRuntimeImages=images, finalPodUids=final_pods,
                          resetAttempted=True, timeout=any(word in (reason or '').lower()
                              for word in ('timeout', 'deadline', 'budget', 'timed out')))
            result['verification'] = 'passed' if result['faultEstablished'] else 'failed'
            # The result is provisional until slot release. Recompute it after every recovery.
            save(self.run / 'result.json', result)
            if not self.completion_recorded():
                journal(self.run, 'COMPLETED', result='result.json')
            releasing = True
            self.slot.unlink()
            sync_dir(self.root)
            self.active = None
            return result
        except (Exception, KeyboardInterrupt) as exc:
            if isinstance(exc, KeyboardInterrupt) and releasing and not self.slot.exists():
                # unlink committed. Finish directory durability and report the saved result.
                sync_dir(self.root)
                self.active = None
                return result
            self.fail(exc)
            if in_process and isinstance(exc, KeyboardInterrupt):
                raise
            raise Failure(6, 'Reset: ' + describe(exc), 'Keep the lab reserved. Follow the recovery guide and retry reset')

    def completion_recorded(self):
        if not (self.run / 'result.json').exists():
            return False
        # The marker points to the final record. Recovery can revise a provisional result.
        with (self.run / 'lifecycle.jsonl').open() as stream:
            for line in stream:
                try:
                    if json.loads(line).get('event') == 'COMPLETED':
                        return True
                except ValueError:
                    continue
        return False
