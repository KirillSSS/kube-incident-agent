"""Offline lifecycle and CLI regressions. No Kubernetes processes are launched."""
import contextlib
import io
import json
import multiprocessing
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from experiment_controller import cli
from experiment_controller.cluster import Cluster
from experiment_controller.lifecycle import Lifecycle
from experiment_controller.scenarios import register, s01
from experiment_controller.store import DEFAULTS, Failure, clean, lock, now, read, save, settings


class Fixture:
    def __init__(self, root):
        self.root = root
        self.config = DEFAULTS.copy()
        self.end = float('inf')
        self.replicas = 1
        self.probes = 0
        self.version = 1
        self.image = "sha256:fixture"
        self.ambiguous = self.bad_http = self.reject_reset = False
        self.ids = {'deployment/backend': 'backend-id', 'deployment/api': 'api-id', 'kube-system': 'lab-id'}

    def guard(self, expected=None):
        if expected and self.ids != expected:
            raise ValueError('identity changed')
        return self.ids.copy()

    def phase(self, name):
        pass

    def pause(self):
        if self.bad_http and not self.replicas:
            raise TimeoutError('deadline')

    def run(self, args):
        return '{}' if 'version' in args else ''

    def baseline(self):
        if self.replicas != 1:
            raise ValueError('replicas')
        return dict(renderedSha256='render')

    def snapshot(self):
        workloads = {}
        for name, count in [('api', 1), ('backend', self.replicas)]:
            workloads[name] = dict(uid=name+'-id', resourceVersion=str(self.version), desired=count, actual=count, ready=count,
                observed=1, generation=1, pods=[dict(uid=name,ready=True,name=name,images=[self.image])] * count,
                readyEndpoints=[name] * count)
        return dict(time=now(), workloads=workloads, backendServiceUid=self.ids.get('service/backend'))

    def probe(self):
        self.probes += 1
        return dict(requestId=str(self.probes), status=200 if self.replicas or self.bad_http else 502,
                    ready=200,fixture=self.replicas == 1)

    def patch(self, uid, old, new, version):
        if new and self.reject_reset:
            raise ValueError('reset refused')
        assert self.replicas == old and uid == self.ids['deployment/backend']
        assert version == str(self.version)
        self.version += 1
        self.replicas = new
        if self.ambiguous and not new:
            raise TimeoutError('lost response')

    def get(self, kind, *args):
        if kind == 'events':
            return {'items': []}
        return dict(metadata=dict(uid=self.ids['deployment/backend'],resourceVersion=str(self.version)),spec=dict(replicas=self.replicas))


class ControllerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.cluster = Fixture(self.root)
        self.life = Lifecycle(self.root, self.cluster)

    def invoke(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), patch.object(cli, 'Cluster', return_value=self.cluster):
            code = cli.main([*args,'--json'],self.root)
        result = json.loads(out.getvalue())
        self.assertEqual(result['exitCode'],code)
        return result

    def test_manual_restart_and_config_recovery(self):
        a = self.invoke('inject','S01','--command-timeout','45')
        self.assertEqual(a['state'],'ACTIVE',a)
        self.assertEqual(self.invoke('inject','S01')['exitCode'],4)
        (self.root/'config.json').write_text('{')
        self.assertTrue(self.invoke('status')['data']['currentConfigDiffers'])
        self.assertTrue(self.invoke('inspect')['data']['faultPresent'])
        self.assertTrue(self.invoke('reset')['data']['valid'])
        self.assertEqual(self.cluster.config['command_timeout_seconds'],45)
        self.assertEqual(self.invoke('check')['exitCode'],2)

    def test_new_process_reads_slot(self):
        self.life.start('S01','manual')
        def recover():
            life = Lifecycle(self.root, self.cluster)
            assert life.reset()['valid']
        child = multiprocessing.get_context('fork').Process(target=recover)
        child.start()
        child.join(5)
        self.assertEqual(child.exitcode,0)
        self.assertFalse(self.life.slot.exists())

    def test_ambiguous_patch(self):
        self.cluster.ambiguous = True
        a = self.invoke('validate','S01')
        self.assertEqual(a['exitCode'],5)
        self.assertEqual(self.cluster.replicas,1)
        self.assertFalse(read(Path(a['data']['artifacts'])/'result.json')['valid'])

    def test_failed_oracle(self):
        self.cluster.bad_http = True
        self.assertEqual(self.invoke('validate','S01')['exitCode'],5)
        self.assertEqual(self.cluster.replicas,1)

    def test_instance_mismatch(self):
        self.life.start('S01','manual')
        self.cluster.ids['kube-system']='replacement'
        self.assertEqual(self.invoke('reset')['exitCode'],6)
        self.assertEqual(self.cluster.replicas,0)

    def test_retry_failed_reset(self):
        self.cluster.reject_reset = True
        self.assertEqual(self.invoke('validate','S01')['exitCode'],6)
        self.cluster.reject_reset = False
        self.assertFalse(self.invoke('reset')['data']['valid'])
        self.assertTrue(self.invoke('reset')['ok'])

    def test_corrupt_slot(self):
        self.life.slot.write_text('{}')
        self.assertEqual(self.invoke('inject','S01')['exitCode'],6)

    def test_busy(self):
        with lock(self.root):
            self.assertEqual(self.invoke('status')['state'],'BUSY')
            self.assertEqual(self.invoke('inject','S01')['exitCode'],4)

    def test_clean(self):
        a = self.invoke('validate','S01')
        self.assertTrue(self.invoke('clean','--run',a['runId'],'--yes')['ok'])
        with self.assertRaises(ValueError):
            clean(self.root,'../bad',None)

    def test_invalid_arguments_and_settings(self):
        self.assertEqual(self.invoke('inject','S05')['exitCode'],2)
        with self.assertRaises(ValueError):
            register([s01,s01])
        for value in ({'force':True},{'verify_timeout_seconds':True},{'reset_timeout_seconds':12}):
            with self.assertRaises(ValueError):
                settings(value)
        (self.root/'config.json').write_text('{"log_tail_lines":40,"log_tail_lines":60}')
        self.assertEqual(self.invoke('check')['exitCode'],2)

    def test_sigint_after_write(self):
        original = self.cluster.patch
        def interrupt(uid, old, new, version):
            original(uid,old,new,version)
            if new == 0:
                raise KeyboardInterrupt()
        self.cluster.patch = interrupt
        self.assertEqual(self.invoke('validate','S01')['exitCode'],130)
        self.assertEqual(self.cluster.replicas,1)

    def test_guard_rejects_ca_before_api(self):
        c = Cluster(DEFAULTS)
        def config(ca):
            return json.dumps({'clusters':[{'cluster':{'server':'https://localhost',
                              'certificate-authority-data':ca}}],'contexts':[]})
        with patch.object(c,'run',side_effect=['kind config','kind-kube-incident-agent',config('other'),config('kind')]):
            with self.assertRaisesRegex(ValueError,'mismatch'):
                c.guard()

    def test_preflight_failure_is_retained_without_mutation(self):
        with patch.object(self.cluster,'baseline',side_effect=ValueError('stale image')):
            result = self.invoke('validate','S01')
        self.assertEqual(result['exitCode'],3)
        final = read(Path(result['data']['artifacts'])/'result.json')
        self.assertFalse(final['valid'])
        self.assertFalse(final['resetAttempted'])

    def test_reverify_after_interrupted_release(self):
        self.life.start('S01','manual')
        original = Path.unlink
        def interrupted(path, *args, **kwargs):
            if path == self.life.slot:
                raise KeyboardInterrupt()
            return original(path,*args,**kwargs)
        with patch.object(Path,'unlink',interrupted):
            self.assertEqual(self.invoke('reset')['exitCode'],6)
        self.assertTrue(self.life.slot.exists())
        with patch.object(self.cluster,'baseline', wraps=self.cluster.baseline) as verifier:
            final = self.invoke('reset')['data']
            self.assertFalse(final['valid'])
            self.assertTrue(final['interrupted'])
            verifier.assert_called_once()
        events = [json.loads(line)['event'] for line in (self.life.run/'lifecycle.jsonl').read_text().splitlines()]
        self.assertEqual(events.count('COMPLETED'), 1)
        self.assertEqual(events[-1], 'COMPLETED')

    def test_manual_and_symlink_cleanup_rejected(self):
        a = self.invoke('inject','S01')
        self.assertEqual(self.invoke('clean','--run',a['runId'],'--yes')['exitCode'],4)
        self.invoke('reset')
        self.assertEqual(self.invoke('clean','--run',a['runId'],'--yes')['exitCode'],4)
        link = self.root/'runs'/('e'*32)
        link.symlink_to(self.root)
        with self.assertRaises(ValueError):
            clean(self.root,link.name,None)

    def test_command_timeout_kills_process_group(self):
        import time
        import sys
        cluster = Cluster(DEFAULTS)
        cluster.end = time.monotonic() + 0.5
        marker = self.root/'child-pid'
        script = ('import subprocess,time,sys,pathlib; '
                  'p=subprocess.Popen(["sleep","30"]); '
                  'pathlib.Path(sys.argv[1]).write_text(str(p.pid)); time.sleep(30)')
        with self.assertRaises(TimeoutError):
            cluster.run([sys.executable,'-c',script,str(marker)])
        stat = Path('/proc')/marker.read_text()/'stat'
        if stat.exists():
            self.assertEqual(stat.read_text().split()[2],'Z')

    def test_empty_backend_endpoint_slice(self):
        cluster = Cluster(DEFAULTS)
        deployment = {'metadata': {'name': 'backend', 'uid': 'one', 'generation': 2, 'resourceVersion': '42'},
                      'spec': {'replicas': 0}, 'status': {'observedGeneration': 2}}
        empty_slice = {'metadata': {'labels': {'kubernetes.io/service-name': 'backend'}},
                       'endpoints': None}
        resources = {'deployments': [deployment], 'pods': [], 'endpointslices': [empty_slice],
                     'replicasets': [], 'services': []}
        with patch.object(cluster,'get',side_effect=lambda kind: {'items': resources[kind]}):
            backend = cluster.snapshot()['workloads']['backend']
        self.assertEqual(backend['readyEndpoints'],[])
        self.assertEqual(backend['actual'],0)
        resources['endpointslices'] += [dict(empty_slice, endpoints=[
            {'targetRef': {'uid': 'absent'}},
            {'targetRef': {'uid': 'nil'}, 'conditions': {'ready': None}},
            {'targetRef': {'uid': 'no'}, 'conditions': {'ready': False}}])]
        with patch.object(cluster, 'get', side_effect=lambda kind: {'items': resources[kind]}):
            self.assertEqual(cluster.snapshot()['workloads']['backend']['readyEndpoints'], ['absent', 'nil'])

    def test_evidence_filters_raw_log_fields_and_bounds_the_tail(self):
        self.cluster.config['log_tail_lines'] = 20
        original = self.cluster.run
        def logs(args):
            if 'logs' in args:
                return (json.dumps({'operation': 'backend_lookup', 'credential': 'private-test-value'})
                        + '\n') * 20
            return original(args)
        self.cluster.run = logs
        save(self.root/'config.json', self.cluster.config)
        a = self.invoke('inject','S01')
        path = Path(a['data']['artifacts'])/'evidence'/'fault.json'
        self.assertNotIn('private-test-value',path.read_text())
        record = read(path)['logs']['api']
        self.assertTrue(record['possiblyTruncated'])
        self.assertEqual(record['lines'],[{'operation':'backend_lookup'}] * 20)

    def test_clean_keeps_incomplete_record(self):
        a = self.invoke('validate','S01')
        run = Path(a['data']['artifacts'])
        (run/'evidence'/'fault.json').unlink()
        self.assertEqual(self.invoke('clean','--run',a['runId'],'--yes')['exitCode'],4)
        self.assertTrue(run.exists())

    def test_signal_between_active_and_reset(self):
        import signal
        reset = Lifecycle.reset
        def at_boundary(manager, **kwargs):
            if manager.active['phase'] == 'ACTIVE':
                signal.raise_signal(signal.SIGINT)
            return reset(manager, **kwargs)
        with patch.object(Lifecycle, 'reset', at_boundary):
            result = self.invoke('validate', 'S01')
        self.assertEqual(result['exitCode'], 130)
        self.assertEqual(result['state'], 'IDLE')
        self.assertEqual(self.cluster.replicas, 1)
        final = read(Path(result['data']['artifacts']) / 'result.json')
        self.assertTrue(final['interrupted'])
        self.assertFalse(final['valid'])

    def test_abandoned_validation_cannot_become_success(self):
        with patch.object(self.life, 'reset', side_effect=SystemExit), self.assertRaises(SystemExit):
            self.life.start('S01', 'validation')
        recovered = Lifecycle(self.root, self.cluster).reset()
        self.assertTrue(recovered['interrupted'])
        self.assertFalse(recovered['valid'])

    def test_missing_original_fault_after_external_restoration(self):
        self.life.start('S01', 'manual')
        original = self.life.run / 'evidence/fault.json'
        original.unlink()
        self.cluster.replicas = 1
        final = self.life.reset()
        self.assertFalse(original.exists())
        self.assertTrue((self.life.run / 'evidence/pre-reset.json').exists())
        for field in ('valid', 'faultEstablished', 'evidenceComplete'):
            self.assertFalse(final[field])
        self.assertEqual(final['reset'], 'verified')

    def test_contradictory_snapshot_or_verification_is_invalid(self):
        for filename in ('evidence/fault.json', 'verification.json'):
            self.life.start('S01', 'manual')
            path = self.life.run / filename
            obj = read(path)
            if filename.startswith('evidence'):
                obj['http']['status'] = 200
            else:
                obj['phases']['fault']['predicates']['actual']['passed'] = False
            save(path, obj)
            final = self.life.reset()
            self.assertFalse(final['evidenceComplete'])
            self.assertFalse(final['valid'])

    def test_slow_optional_collection_preserves_recovery_budget(self):
        self.life.start('S01', 'manual')
        self.cluster.bad_http = True  # Different observation requires a pre-reset snapshot.
        clock = [100.]
        self.cluster.end = 130.
        original_run = self.cluster.run
        def slow_logs(args):
            if 'logs' in args and self.cluster.replicas == 0:
                clock[0] = self.cluster.end
                raise TimeoutError('log deadline')
            return original_run(args)
        original_patch = self.cluster.patch
        def restore(*args):
            self.assertGreaterEqual(self.cluster.end - clock[0], 24.)
            original_patch(*args)
        with patch('experiment_controller.lifecycle.time.monotonic', side_effect=lambda: clock[0]), \
                patch.object(self.cluster, 'run', slow_logs), patch.object(self.cluster, 'patch', restore):
            self.assertEqual(self.life.reset()['reset'], 'verified')

    def test_delayed_injection_cannot_run_after_release(self):
        delayed = []
        original = self.cluster.patch
        def hold(*args):
            delayed.append(args)
            raise TimeoutError('response timeout before server commit')
        for apply_first in (True, False):
            with patch.object(self.cluster, 'patch', hold):
                a = self.invoke('validate', 'S01')
            self.assertEqual(a['exitCode'], 6)
            self.assertTrue(self.life.slot.exists())
            self.assertEqual(self.cluster.replicas, 1)
            if apply_first:
                original(*delayed[-1])
            else:
                self.cluster.version += 1  # Independent later write on the same UID.
            final = self.invoke('reset')['data']
            self.assertFalse(final['valid'])
            with self.assertRaises(AssertionError):
                original(*delayed[-1])
            self.assertFalse(self.life.slot.exists())
            self.assertEqual(self.cluster.replicas, 1)

    def test_patch_checks_saved_version_in_server_request(self):
        c = Cluster(DEFAULTS)
        with patch.object(c, 'run') as run:
            c.patch('owned-uid', 1, 0, 'opaque-rv')
        ops = json.loads(run.call_args.args[0][-1])
        self.assertIn(dict(op='test', path='/metadata/resourceVersion', value='opaque-rv'), ops[:-1])
        self.assertEqual(ops[-1], dict(op='replace', path='/spec/replicas', value=0))

    def test_final_guard_sees_late_service_replacement(self):
        self.cluster.ids['service/backend'] = 'initial'
        self.life.start('S01', 'manual')
        baseline = self.cluster.baseline
        def changed():
            self.cluster.ids['service/backend'] = 'replacement'
            return baseline()
        with patch.object(self.cluster, 'baseline', changed), self.assertRaises(Failure) as error:
            self.life.reset()
        self.assertEqual(error.exception.code, 6)
        self.assertTrue(self.life.slot.exists())
        self.assertEqual(self.cluster.replicas, 1)

    def test_healthy_different_runtime_image_invalidates_comparison(self):
        self.life.start('S01', 'manual')
        self.cluster.image = 'sha256:other'
        final = self.life.reset()
        self.assertEqual(final['reset'], 'verified')
        self.assertFalse(final['valid'])
        self.assertFalse(final['comparable'])

    def test_scenario_specific_persisted_contract(self):
        from types import SimpleNamespace
        from experiment_controller.scenarios import REGISTRY
        def validate(plan, ids):
            if plan != {'targetUid': ids['deployment/backend']}:
                raise ValueError('unexpected private plan')
        def required_log(shot):
            request_id = shot['http']['requestId']
            matched = any(row['requestId'] == request_id for row in shot['logs']['api']['lines'])
            return {'correlatedLog': dict(expected=True, observed=matched, passed=matched)}

        module = SimpleNamespace(META=s01.META | {'id': 'TEST'}, validate_plan=validate,
            prepare=lambda shot: {'targetUid': shot['workloads']['backend']['uid']},
            inject=lambda c, p, change: c.patch(p['targetUid'], 1, 0, str(c.version)),
            predicates=s01.predicates, reset=lambda c, p, change: c.patch(p['targetUid'], 0, 1, str(c.version)),
            REQUIRED_EVIDENCE={'fault': lambda shot: s01.predicates(shot) | required_log(shot),
                               'correlation': required_log})
        with patch.dict(REGISTRY, register([module])):
            rejected = self.invoke('inject', 'TEST')
            self.assertEqual(rejected['exitCode'], 5)
            self.assertEqual(rejected['state'], 'IDLE')
            self.assertEqual(self.cluster.replicas, 1)
            log = (Path(rejected['data']['artifacts']) / 'lifecycle.jsonl').read_text()
            self.assertNotIn('ACTIVE', [json.loads(line)['event'] for line in log.splitlines()])

            original = self.cluster.run
            def with_log(args):
                if 'logs' in args:
                    return json.dumps({'requestId': str(self.cluster.probes)})
                return original(args)
            with patch.object(self.cluster, 'run', with_log):
                self.life.start('TEST', 'manual')
                self.assertEqual(read(self.life.slot)['phase'], 'ACTIVE')
                recorded = read(self.life.run / 'verification.json')['phases']
                self.assertTrue(recorded['fault']['predicates']['correlatedLog']['passed'])
                self.assertTrue(recorded['correlation']['predicates']['correlatedLog']['passed'])
                recovered = Lifecycle(self.root, self.cluster).reset()
            self.assertTrue(recovered['faultEstablished'])
            self.assertTrue(recovered['evidenceComplete'])
            self.assertTrue(recovered['valid'])

    def test_git_metadata_failure_is_recorded(self):
        with patch.object(self.cluster, 'run', side_effect=RuntimeError('git unavailable')):
            a = self.invoke('validate', 'S01')
        self.assertEqual(a['exitCode'], 3)
        folder = Path(a['data']['artifacts'])
        self.assertIn('git unavailable', read(folder / 'result.json')['reason'])
        self.assertEqual(read(folder / 'metadata.json')['runId'], folder.name)
        self.assertFalse(self.life.slot.exists())
        self.assertEqual(self.cluster.replicas, 1)

    def test_controller_rejects_service_publishing_unready_endpoints(self):
        cluster = Cluster(DEFAULTS)
        service = dict(kind='Service', metadata={'name': 'backend'}, spec={'type': 'ClusterIP'})
        with patch.object(cluster, 'run', side_effect=['render', json.dumps(service)]), \
                patch.object(cluster, 'get', return_value={'spec': {'publishNotReadyAddresses': True}}), \
                patch.object(Path, 'read_text', return_value='build'), \
                self.assertRaisesRegex(ValueError, 'publishes unready'):
            cluster.canonical()

    def test_acceptance_reader_checks_persisted_trial(self):
        from verify_s01 import verify_record
        trial = self.invoke('validate', 'S01')
        folder = Path(trial['data']['artifacts'])
        commit = read(folder / 'metadata.json')['gitCommit']
        verify_record(trial, commit)
        fault = read(folder / 'evidence/fault.json')
        fault['http']['status'] = 200
        save(folder / 'evidence/fault.json', fault)
        with self.assertRaisesRegex(RuntimeError, 'Fault observations'):
            verify_record(trial, commit)

    def test_manifest_drift_blocks_release_until_original_is_restored(self):
        self.life.start('S01', 'manual')
        with patch.object(self.cluster, 'baseline', return_value={'renderedSha256': 'changed'}):
            reply = self.invoke('reset')
        self.assertEqual((reply['exitCode'], reply['state']), (6, 'RECOVERY_REQUIRED'))
        self.assertTrue(self.life.slot.is_file())
        self.assertEqual(self.cluster.replicas, 1)
        self.assertFalse((self.life.run / 'result.json').exists())
        reply = self.invoke('reset')
        self.assertEqual((reply['exitCode'], reply['state']), (0, 'IDLE'))
        self.assertEqual(reply['data']['reset'], 'verified')
        self.assertFalse(reply['data']['valid'])
        self.assertFalse(self.life.slot.exists())

    def test_foreign_or_stale_fault_rejected_by_both_verifiers(self):
        from verify_s01 import verify_record
        prior = Path(self.invoke('validate', 'S01')['data']['artifacts'])
        for damage in ('copy', 'missing', 'stale', 'reversed', 'after_active', 'sample_owner',
                       'index_owner', 'missing_entry_time', 'missing_fault_time'):
            with self.subTest(damage=damage):
                self.life.start('S01', 'manual')
                run = self.life.run
                def damage_fault(folder):
                    fault_path = folder / 'evidence/fault.json'
                    index_path = folder / 'verification.json'
                    fault, index = read(fault_path), read(index_path)
                    entry = index['phases']['fault']
                    samples = fault['samples']
                    if damage == 'copy':
                        fault = read(prior / 'evidence/fault.json')
                        index['phases']['fault'] = read(prior / 'verification.json')['phases']['fault']
                    elif damage == 'missing':
                        del samples[0]['time']
                    elif damage == 'missing_entry_time':
                        del entry['time']
                    elif damage == 'missing_fault_time':
                        del fault['time']
                    elif damage == 'stale':
                        samples[0]['time'] = read(prior / 'metadata.json')['start']
                    elif damage == 'reversed':
                        samples[0]['time'] = samples[1]['time']
                    elif damage == 'after_active':
                        samples[1]['time'] = fault['time'] = entry['time'] = now()
                    elif damage == 'sample_owner':
                        samples[0]['runId'] = prior.name
                    else:
                        entry['runId'] = prior.name
                    save(fault_path, fault)
                    save(index_path, index)
                damage_fault(run)
                final = self.life.reset()
                self.assertFalse(final['valid'])
                self.assertFalse(final['evidenceComplete'])
                self.assertFalse(final['faultEstablished'])

                trial = self.invoke('validate', 'S01')
                folder = Path(trial['data']['artifacts'])
                damage_fault(folder)
                with self.assertRaises(RuntimeError):
                    verify_record(trial, read(folder / 'metadata.json')['gitCommit'])

    def test_sigterm_after_committed_release(self):
        import signal
        previous = signal.signal(signal.SIGTERM, cli.interrupt)
        self.addCleanup(signal.signal, signal.SIGTERM, previous)
        for boundary in ('unlink', 'memory'):
            with self.subTest(boundary=boundary):
                self.life.start('S01', 'manual')
                unlink = Path.unlink
                assign = Lifecycle.__setattr__
                def after_unlink(path, *args, **kwargs):
                    result = unlink(path, *args, **kwargs)
                    if path == self.life.slot and boundary == 'unlink':
                        os.kill(os.getpid(), signal.SIGTERM)
                    return result
                def after_clear(manager, name, value):
                    releasing = name == 'active' and value is None and getattr(manager, name, None)
                    assign(manager, name, value)
                    if releasing and boundary == 'memory':
                        os.kill(os.getpid(), signal.SIGTERM)
                with patch.object(Path, 'unlink', after_unlink), patch.object(Lifecycle, '__setattr__', after_clear):
                    reply = self.invoke('reset')
                self.assertEqual((reply['exitCode'], reply['state']), (0, 'IDLE'))
                self.assertFalse(self.life.slot.exists())
                self.assertTrue(read(self.life.run / 'result.json')['valid'])
                events = [json.loads(line)['event'] for line in
                          (self.life.run / 'lifecycle.jsonl').read_text().splitlines()]
                self.assertEqual(events.count('COMPLETED'), 1)
                self.assertEqual(events[-1], 'COMPLETED')
                self.life = Lifecycle(self.root, self.cluster)

    def test_signal_on_return_from_completed_validation_reset(self):
        import signal
        reset = Lifecycle.reset
        def after_reset(manager, **kwargs):
            reset(manager, **kwargs)
            signal.raise_signal(signal.SIGINT)
        with patch.object(Lifecycle, 'reset', after_reset):
            reply = self.invoke('validate', 'S01')
        self.assertEqual((reply['exitCode'], reply['state']), (0, 'IDLE'))
        run = Path(reply['data']['artifacts'])
        self.assertTrue(read(run / 'result.json')['valid'])
        events = [json.loads(line)['event'] for line in (run / 'lifecycle.jsonl').read_text().splitlines()]
        self.assertEqual(events.count('COMPLETED'), 1)
        self.assertEqual(events[-1], 'COMPLETED')
