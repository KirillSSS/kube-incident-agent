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
from experiment_controller.store import DEFAULTS, Failure, clean, lock, read, save, settings


class Fixture:
    def __init__(self, root):
        self.root = root
        self.config = DEFAULTS.copy()
        self.end = float('inf')
        self.replicas = 1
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
            workloads[name] = dict(uid=name+'-id', desired=count, actual=count, ready=count,
                observed=1, generation=1, pods=[dict(uid=name,ready=True,name=name)] * count,
                readyEndpoints=[name] * count)
        return dict(time='now',workloads=workloads)

    def probe(self):
        return dict(status=200 if self.replicas or self.bad_http else 502,
                    ready=200,fixture=self.replicas == 1)

    def patch(self, uid, old, new):
        if new and self.reject_reset:
            raise ValueError('reset refused')
        assert self.replicas == old and uid == self.ids['deployment/backend']
        self.replicas = new
        if self.ambiguous and not new:
            raise TimeoutError('lost response')

    def get(self, kind, *args):
        if kind == 'events':
            return {'items': []}
        return dict(metadata=dict(uid=self.ids['deployment/backend']),spec=dict(replicas=self.replicas))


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
        self.assertEqual(self.invoke('inject','S04')['exitCode'],2)
        with self.assertRaises(ValueError):
            register([s01,s01])
        for value in ({'force':True},{'verify_timeout_seconds':True},{'reset_timeout_seconds':12}):
            with self.assertRaises(ValueError):
                settings(value)
        (self.root/'config.json').write_text('{"log_tail_lines":40,"log_tail_lines":60}')
        self.assertEqual(self.invoke('check')['exitCode'],2)

    def test_sigint_after_write(self):
        original = self.cluster.patch
        def interrupt(uid, old, new):
            original(uid,old,new)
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
            self.assertTrue(self.invoke('reset')['ok'])
            verifier.assert_called_once()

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
        deployment = {'metadata': {'name': 'backend', 'uid': 'one', 'generation': 2},
                      'spec': {'replicas': 0}, 'status': {'observedGeneration': 2}}
        empty_slice = {'metadata': {'labels': {'kubernetes.io/service-name': 'backend'}},
                       'endpoints': None}
        resources = {'deployments': [deployment], 'pods': [], 'endpointslices': [empty_slice],
                     'replicasets': []}
        with patch.object(cluster,'get',side_effect=lambda kind: {'items': resources[kind]}):
            backend = cluster.snapshot()['workloads']['backend']
        self.assertEqual(backend['readyEndpoints'],[])
        self.assertEqual(backend['actual'],0)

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
