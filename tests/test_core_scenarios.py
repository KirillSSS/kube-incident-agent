"""Exercise the real lifecycle and scenario handlers against a small API model."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from experiment_controller.cluster import API_ENV, PROBE_PATH
from experiment_controller.evidence import timestamp
from experiment_controller.lifecycle import Lifecycle
from experiment_controller.scenarios import s02, s03, s04, s09
from experiment_controller.store import DEFAULTS, Failure, now, read, save


class Lab:
    def __init__(self):
        self.config = DEFAULTS.copy()
        self.versions = {s: 1 for s in ('deployment/backend', 'deployment/api', 'service/backend')}
        self.end = float('inf')
        self.replicas = 1
        self.service_uid = 'service/backend-uid'
        self.path = s02.ORIGINAL
        self.selector = s03.ORIGINAL
        self.target_port = s09.ORIGINAL
        self.upstream = {'name': 'BACKEND_BASE_URL', 'valueFrom': {'configMapKeyRef':
                         {'name': 'api-config', 'key': 'BACKEND_BASE_URL'}}}
        self.original_upstream = self.upstream
        self.pod_ids = {'api': 1, 'backend': 1}
        self.pod_time = {service: now() for service in self.pod_ids}
        self.last_request = None
        self.calls = 0
        self.polls = 0
        self.patches = []
        self.interrupt_at = None
        self.pending = None
        self.omit_evidence = False
        self.contaminate = None
        self.drain_polls = 0
        self.initial_log_time = now()

    def guard(self, expected=None):
        current = {resource: resource + '-uid' for resource in self.versions}
        current['service/backend'] = self.service_uid
        if expected is not None and current != expected:
            raise ValueError('Cluster instance or managed resource identity changed')
        return current

    def phase(self, name):
        self.polls = 0

    def pause(self):
        self.polls += 1
        if self.polls == 8:
            raise TimeoutError('model deadline')

    def baseline(self):
        if (self.replicas, self.path, self.selector, self.upstream, self.target_port) != (
                1, s02.ORIGINAL, s03.ORIGINAL, self.original_upstream, s09.ORIGINAL):
            raise ValueError('Baseline fields have not been restored')
        return {'renderedSha256': 'fixture'}

    def get(self, resource):
        if resource == 'events':
            events = []
            if self.path == s02.BROKEN and self.omit_evidence != 'event':
                events.append(dict(involvedObject={'uid': self.pod('backend')['uid']},
                    reason='Unhealthy', source={'component': 'kubelet'},
                    lastTimestamp=self.initial_log_time if self.contaminate == 'stale-event' else now(),
                    message='Readiness probe failed: HTTP probe failed with statuscode: 404'))
            return {'items': events}
        meta = dict(uid=self.guard()[resource], resourceVersion=str(self.versions[resource]))
        container = dict(readinessProbe={'httpGet': {'path': self.path}}, env=[self.upstream])
        spec = dict(replicas=self.replicas, selector=self.selector,
                    template={'spec': {'containers': [container]}})
        if resource == s09.TARGET:
            spec['ports'] = [dict(s09.PORT_FIELDS, targetPort=self.target_port)]
        return {'metadata': meta, 'spec': spec}

    def run(self, args):
        if 'logs' in args and self.upstream == s04.BROKEN and self.omit_evidence != 'log':
            if self.pod('api')['name'] in args:
                stamp = self.initial_log_time if self.contaminate == 'stale' else now()
                seconds = stamp.removesuffix('+00:00')
                stamp = seconds + ('7' if '.' in seconds else '.0000007') + '+00:00'
                return json.dumps(dict(requestId=self.last_request, service='api', operation='backend_lookup',
                    upstreamHost=s04.HOST if self.contaminate != 'host' else 'backend',
                    errorCategory='dns', timestamp=stamp))
        return '{}' if 'version' in args else ''

    def pod(self, name):
        path = self.path
        return dict(name=f'{name}-{self.pod_ids[name]}', uid=f'{name}-{self.pod_ids[name]}',
                    owned=True, revision=str(path if name == 'backend' else self.upstream),
                    phase='Running', running=True, readinessPath=path, upstream=self.upstream,
                    terminating=False, restarts=0, images=['sha256:model'], node=name, createdAt=self.pod_time[name],
                    ready=name == 'api' or path == s02.ORIGINAL)

    def snapshot(self):
        records = {}
        for service in ('api', 'backend'):
            target = 'deployment/' + service
            count = self.replicas if service == 'backend' else 1
            pods = [self.pod(service)] if count else []
            if service == 'backend' and not count and self.drain_polls:
                self.drain_polls -= 1
                pods = [self.pod(service)]
            if service == 'backend' and self.contaminate == 'old-pod' and self.path == s02.BROKEN:
                pods.append(dict(self.pod(service), uid='backend-1', ready=True))
            ready = [p['uid'] for p in pods if p['ready']]
            endpoints = [] if service == 'backend' and self.selector == s03.BROKEN else ready
            records[service] = dict(uid=self.guard()[target], resourceVersion=str(self.versions[target]),
                                    desired=count, actual=len(pods), updated=len(pods), ready=len(ready),
                                    observed=1, generation=1, pods=pods, readyEndpoints=endpoints,
                                    readinessPath=self.path, upstream=self.upstream)
        return deepcopy(dict(time=now(), workloads=records, backendServiceUid=self.service_uid,
                             backendSelector=self.selector,
                             backendPorts=[dict(s09.PORT_FIELDS, targetPort=self.target_port)],
                             backendEndpointPorts=[s09.ORIGINAL if self.contaminate == 'stale-port' else self.target_port],
                             backendSelectorMatches=int(self.selector != s03.BROKEN),
                             backendEndpointCount=int(self.selector != s03.BROKEN and self.replicas != 0),
                             podAppLabels=['api', 'backend'], serviceNames=['api', 'backend']))

    def probe(self, backend_pod=None):
        self.calls += 1
        if backend_pod:
            return dict(pod=backend_pod, status=200, ready=200, requestId=str(self.calls),
                        fixture=self.contaminate != 'backend')
        self.last_request = str(self.calls)
        healthy = (self.replicas == 1 and self.path == s02.ORIGINAL and self.selector == s03.ORIGINAL
                   and self.upstream == self.original_upstream and self.target_port == s09.ORIGINAL)
        return dict(status=200 if healthy else 502, ready=200, fixture=healthy,
                    code=None if healthy else 'UPSTREAM_UNAVAILABLE', requestId=self.last_request)

    def change_fields(self, resource, uid, version, changes, guards):
        assert uid == self.guard()[resource] and version == str(self.versions[resource])
        names = {PROBE_PATH: 'path', '/spec/replicas': 'replicas', s03.SELECTOR: 'selector',
                 API_ENV: 'upstream', s09.PORT_PATH: 'target_port'}
        if resource == s09.TARGET and any(path == s09.PORT_PATH for path, _, _ in changes):
            assert guards == s09.PORT_GUARDS
            guards = ()
        for path, expected in [*guards, *((path, old) for path, old, _ in changes)]:
            assert getattr(self, names[path]) == expected
        if (PROBE_PATH, s02.ORIGINAL, s02.BROKEN) in changes:
            assert self.replicas == self.drain_polls == 0
        self.patches.append((resource, changes))
        if self.interrupt_at == (len(self.patches), 'before'):
            self.pending = (resource, uid, version, changes, guards)
            raise TimeoutError('server request pending')
        self.versions[resource] += 1
        for path, _, value in changes:
            setattr(self, names[path], value)
        if resource.startswith('deployment/'):
            service = resource.split('/')[1]
            if service == 'api' or self.replicas:
                self.pod_ids[service] += 1
                self.pod_time[service] = now()
        if self.interrupt_at == (len(self.patches), 'crash'):
            raise SystemExit('process gone after commit')
        if self.interrupt_at == (len(self.patches), 'signal'):
            raise KeyboardInterrupt()


class CoreScenarios(unittest.TestCase):
    def fixture(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        return Path(directory.name), Lab()

    def test_each_cycle_proves_fault_and_recovers_original_configuration(self):
        from verify_s01 import verify_record
        for scenario in ('S02', 'S03', 'S04', 'S09'):
            with self.subTest(scenario=scenario):
                root, cluster = self.fixture()
                if scenario == 'S02':
                    cluster.drain_polls = 2
                manager = Lifecycle(root, cluster)
                result = manager.start(scenario, 'validation')
                self.assertTrue(result['valid'], result)
                self.assertTrue(result['evidenceComplete'])
                self.assertFalse(manager.slot.exists())
                meta = read(manager.run / 'metadata.json')
                self.assertEqual(result['finalIdentities'], meta['identities'])
                self.assertEqual(result['finalRuntimeImages'], meta['runtimeImages'])
                verify_record({'runId': manager.run.name, 'data': {'artifacts': str(manager.run)}},
                              meta['gitCommit'], scenario)
                if scenario == 'S02':
                    self.assertEqual([len(changes) for _, changes in cluster.patches], [1, 2, 1])

    def test_missing_and_contaminated_evidence_never_activates(self):
        for scenario, field, value in (
                ('S02', 'omit_evidence', 'event'), ('S02', 'contaminate', 'old-pod'),
                ('S02', 'contaminate', 'stale-event'),
                ('S03', 'contaminate', 'backend'),
                ('S09', 'contaminate', 'backend'), ('S09', 'contaminate', 'stale-port'),
                ('S04', 'omit_evidence', 'log'), ('S04', 'contaminate', 'stale'),
                ('S04', 'contaminate', 'host')):
            with self.subTest(scenario=scenario, value=value):
                root, cluster = self.fixture()
                setattr(cluster, field, value)
                manager = Lifecycle(root, cluster)
                with self.assertRaises(Failure) as error:
                    manager.start(scenario, 'manual')
                self.assertEqual(error.exception.code, 5)
                self.assertFalse(read(manager.run / 'result.json')['valid'])
                events = [json.loads(line)['event'] for line in
                          (manager.run / 'lifecycle.jsonl').read_text().splitlines()]
                self.assertNotIn('ACTIVE', events)
                self.assertFalse(manager.slot.exists())

    def test_after_commit_interrupt_and_restart_recover_each_partial_mutation(self):
        for scenario, step in (('S02', 1), ('S02', 2), ('S03', 1), ('S04', 1), ('S09', 1)):
            for mode in ('crash', 'signal'):
                with self.subTest(scenario=scenario, step=step, mode=mode):
                    root, cluster = self.fixture()
                    manager = Lifecycle(root, cluster)
                    cluster.interrupt_at = (step, mode)
                    if mode == 'crash':
                        with self.assertRaises(SystemExit):
                            manager.start(scenario, 'validation')
                        saved = read(manager.slot)
                        self.assertEqual(saved['phase'], 'INJECTING')
                        restarted = Lifecycle(root, cluster)
                        result = restarted.reset()
                    else:
                        with self.assertRaises(Failure) as error:
                            manager.start(scenario, 'validation')
                        self.assertEqual(error.exception.code, 130)
                        result = read(manager.run / 'result.json')
                    self.assertTrue(result['interrupted'])
                    self.assertFalse(result['valid'])
                    self.assertEqual(result['reset'], 'verified')
                    self.assertFalse(manager.slot.exists())

    def test_delayed_second_patch_keeps_slot_until_request_settles(self):
        root, cluster = self.fixture()
        manager = Lifecycle(root, cluster)
        cluster.interrupt_at = (2, 'before')
        with self.assertRaises(Failure) as error:
            manager.start('S02', 'validation')
        self.assertEqual(error.exception.code, 6)
        self.assertTrue(manager.slot.exists())
        self.assertEqual(cluster.replicas, 0)
        cluster.change_fields(*cluster.pending)
        result = Lifecycle(root, cluster).reset()
        self.assertEqual(result['reset'], 'verified')
        self.assertFalse(result['valid'])
        self.assertEqual(cluster.path, s02.ORIGINAL)

    def test_independent_acceptance_rejects_missing_raw_proof(self):
        from verify_s01 import verify_record
        for scenario, field, replacement in (
                ('S02', 'events', []), ('S03', 'backendHttp', {'fixture': False}),
                ('S04', 'logs', {})):
            with self.subTest(scenario=scenario):
                root, cluster = self.fixture()
                manager = Lifecycle(root, cluster)
                manager.start(scenario, 'validation')
                file = manager.run / 'evidence/fault.json'
                save(file, read(file) | {field: replacement})
                with self.assertRaises((RuntimeError, KeyError)):
                    verify_record({'runId': manager.run.name, 'data': {'artifacts': str(manager.run)}},
                                  manager.meta['gitCommit'], scenario)

    def test_patch_scope_and_multi_field_atomic_preconditions(self):
        from experiment_controller.cluster import Cluster
        cluster = Cluster(DEFAULTS)
        changes = [(PROBE_PATH, s02.ORIGINAL, s02.BROKEN), ('/spec/replicas', 0, 1)]
        with patch.object(cluster, 'run') as run:
            cluster.change_fields('deployment/backend', 'uid', 'opaque', changes, ())
            command = run.call_args.args[0]
            self.assertIn('deployment/backend', command)
            ops = json.loads(command[-1])
            self.assertEqual([op['op'] for op in ops], ['test'] * 4 + ['replace'] * 2)
            self.assertEqual([op['value'] for op in ops],
                             ['uid', 'opaque', s02.ORIGINAL, 0, s02.BROKEN, 1])
            with self.assertRaisesRegex(ValueError, 'Unexpected mutation target'):
                cluster.change_fields('deployment/api', 'uid', 'opaque', changes, ())
            run.assert_called_once()

    def test_dotnet_timestamp_keeps_submicrosecond_order_and_offset(self):
        anchor = '2026-11-18T00:33:21.123456'
        self.assertLess(timestamp(anchor + '1+00:00'), timestamp(anchor + '2Z'))
        self.assertEqual(timestamp(anchor + '7+00:00'), timestamp('2026-11-18T02:33:21.1234567+02:00'))
        self.assertLess(timestamp(anchor + '7+00:00'), timestamp(anchor + '701Z'))
        self.assertLess(timestamp(anchor + 'Z'), timestamp(anchor + '1Z'))
        self.assertEqual(timestamp('2026-11-18T00:33:21.4Z'), timestamp('2026-11-18T00:33:21.4000000+00:00'))
        for value in (anchor, anchor + '.7Z', anchor + 'aZ', anchor + '7+00:99',
                      anchor + '7890Z', '2026-02-30T00:33:21.1234567+00:00'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                timestamp(value)

    def test_acceptance_rejects_substitute_or_incomplete_samples_for_each_scenario(self):
        from verify_s01 import verify_record
        for scenario in ('S02', 'S03', 'S04'):
            root, cluster = self.fixture()
            manager = Lifecycle(root, cluster)
            manager.start(scenario, 'validation')
            file = manager.run / 'evidence/fault.json'
            intact = read(file)
            for change in ('substitute', 'omit', 'contradict', 'second_contradict', 'replace'):
                with self.subTest(scenario=scenario, change=change):
                    fault = deepcopy(intact)
                    first, second = fault['samples']
                    if change == 'substitute':
                        first['predicates'] = {'unrelated': dict(expected=200, observed=200, passed=True)}
                    elif change == 'omit':
                        del first['observation']
                    elif change == 'contradict':
                        first['observation']['http']['status'] = 200
                    elif change == 'second_contradict':
                        second['observation']['http']['status'] = 200
                    else:
                        first['observation'] = second['observation']
                    save(file, fault)
                    with self.assertRaises(RuntimeError):
                        verify_record({'runId': manager.run.name, 'data': {'artifacts': str(manager.run)}},
                                      manager.meta['gitCommit'], scenario)

    def test_replaced_backend_service_never_activates_or_gets_reset(self):
        for timing in ('after_patch', 'before_active'):
            with self.subTest(timing=timing):
                root, cluster = self.fixture()
                manager = Lifecycle(root, cluster)
                change = cluster.change_fields
                evidence = manager.evidence

                def replace_after_patch(*args):
                    change(*args)
                    cluster.service_uid = 'replacement'

                def replace_after_evidence(phase, shot, checks=None):
                    evidence(phase, shot, checks)
                    if phase == 'fault':
                        cluster.service_uid = 'replacement'

                with patch.object(cluster, 'change_fields',
                                  replace_after_patch if timing == 'after_patch' else change), \
                        patch.object(manager, 'evidence',
                                     replace_after_evidence if timing == 'before_active' else evidence), \
                        self.assertRaises(Failure) as error:
                    manager.start('S03', 'manual')
                self.assertEqual(error.exception.code, 6)
                self.assertEqual(read(manager.slot)['phase'], 'RECOVERY_REQUIRED')
                events = [json.loads(line)['event'] for line in
                          (manager.run / 'lifecycle.jsonl').read_text().splitlines()]
                self.assertNotIn('ACTIVE', events)
                self.assertEqual(len(cluster.patches), 1)
                self.assertEqual(cluster.selector, s03.BROKEN)

    def test_healthy_replacement_of_unaffected_pod_invalidates_restored_trial(self):
        from verify_s01 import verify_record
        for scenario, service in (('S02', 'api'), ('S03', 'api'), ('S03', 'backend'), ('S04', 'backend')):
            for boundary in ('before_recovery_snapshot', 'before_final_check'):
                with self.subTest(scenario=scenario, service=service, boundary=boundary):
                    root, cluster = self.fixture()
                    manager = Lifecycle(root, cluster)
                    evidence = manager.evidence
                    healthy = manager.healthy

                    def replace_during_health():
                        if manager.active and manager.active['phase'] == 'RESETTING':
                            cluster.pod_ids[service] += 1
                        return healthy()

                    def replace_after_evidence(phase, shot, checks=None):
                        evidence(phase, shot, checks)
                        if phase == 'recovery':
                            cluster.pod_ids[service] += 1

                    with patch.object(manager, 'healthy',
                                      replace_during_health if boundary == 'before_recovery_snapshot' else healthy), \
                            patch.object(manager, 'evidence',
                                         replace_after_evidence if boundary == 'before_final_check' else evidence), \
                            self.assertRaises(Failure) as error:
                        manager.start(scenario, 'validation')
                    self.assertEqual(error.exception.code, 5)
                    result_path = manager.run / 'result.json'
                    result = read(result_path)
                    self.assertEqual(result['reset'], 'verified')
                    self.assertFalse(result['valid'])
                    self.assertFalse(result['comparable'])
                    self.assertFalse(manager.slot.exists())
                    save(result_path, dict(result, valid=True, comparable=True))
                    with self.assertRaisesRegex(RuntimeError, 'Unaffected Pod identity'):
                        verify_record({'runId': manager.run.name, 'data': {'artifacts': str(manager.run)}},
                                      manager.meta['gitCommit'], scenario)
