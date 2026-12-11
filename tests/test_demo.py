"""Offline regression tests for the defense operator controls."""
from contextlib import redirect_stderr, redirect_stdout
import gzip
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, 'path', [str(ROOT / 'scripts'), *sys.path]):
    import demo

dashboard = runpy.run_path(str(ROOT / 'scripts/defense-dashboard.py'))


class DemoTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name)
        self.state = self.home / '.local/state/kube-incident-agent'
        self.work = self.state / 'defense-demo-fixture'
        self.work.mkdir(mode=0o700, parents=True)
        self.session = self.work / 'session'
        self.log = io.BytesIO()
        state = patch.object(demo, 'STATE', self.state)
        state.start()
        self.addCleanup(state.stop)

    def json_file(self, path, value):
        path.write_text(json.dumps(value))

    def test_default_launch_prepares_unique_private_sessions_and_starts_dashboard(self):
        self.addCleanup(os.umask, os.umask(0o077))
        with (patch.object(Path, 'home', return_value=self.home), patch.object(sys, 'argv', ['demo.py']),
              patch.object(demo, 'perform') as perform, patch.object(os, 'execv') as serve,
              redirect_stdout(io.StringIO())):
            demo.main()
            demo.main()
        sessions = [call.args[1] for call in perform.call_args_list]
        self.assertEqual(2, len(set(sessions)))
        for folder, call in zip(sessions, serve.call_args_list):
            self.assertEqual(0o700, folder.stat().st_mode & 0o777)
            self.assertEqual(['--demo-work', str(folder)], call.args[1][-2:])

    def test_prep_uses_current_source_and_refuses_wrong_reader_assembly(self):
        demo.source_manifest(self.work, None)
        manifest = self.work / 'host-source.sha256'
        self.assertIn('scripts/demo.py', manifest.read_text())
        demo.run(['sha256sum', '--strict', '--status', '-c', str(manifest)], None)
        captured = [demo.CONTEXT.encode(), b'{"items":[{"metadata":{"name":"reader"}}]}', b'wrong Reader.dll']
        with (patch.object(demo.shutil, 'which', return_value=True), patch.object(demo, 'idle_status'),
              patch.object(demo, 'verify_baseline'),
              patch.object(demo, 'capture', side_effect=captured) as capture, patch.object(demo, 'run') as run):
            with self.assertRaisesRegex(demo.DemoError, 'differs from the accepted'):
                demo.preflight(self.work, self.log, {})
        self.assertEqual(3, capture.call_count)
        self.assertIn(demo.IMAGE_ID, run.call_args.args[0])

    def test_investigation_uses_supervisor_and_removes_token_on_failure(self):
        self.json_file(self.work / 'readiness.json', dict.fromkeys(demo.READINESS, True))
        config = self.work / 'reader.kubeconfig'

        def invoke(argv, *_args, **_kwargs):
            if 'scripts/reader-config.py' in argv:
                config.touch(mode=0o600)
            if 'diagnose' in argv:
                self.assertTrue(config.is_file())
                self.assertIn(demo.READER_SHA, argv)
                self.assertIn('S02', argv)
                self.session.mkdir()
                raise subprocess.CalledProcessError(1, argv)

        with patch.object(demo, 'idle_status'), patch.object(demo, 'run', side_effect=invoke) as run:
            with self.assertRaisesRegex(demo.DemoError, 'Investigate failed'):
                demo.perform('investigate', self.work, 'S02')
            self.assertFalse(config.exists())
            self.assertFalse((self.work / 'investigation-complete.json').exists())
            with self.assertRaisesRegex(demo.DemoError, 'already has an investigation'):
                demo.perform('investigate', self.work)
        self.assertEqual(3, run.call_count)

    def test_process_lock_refuses_duplicate_and_reset_requires_supervisor_receipt(self):
        with demo.locked(self.work / 'operator.lock', 'busy'):
            with self.assertRaisesRegex(demo.DemoError, 'Another action'):
                demo.perform('reset', self.work)
        self.session.mkdir()
        with patch.object(demo, 'run') as run:
            with self.assertRaisesRegex(demo.DemoError, 'No eligible controller reset'):
                demo.perform('reset', self.work)
            run.assert_not_called()
            self.json_file(self.session / 'injection.json', {'runId': 'a' * 32})
            demo.perform('reset', self.work)
            self.assertEqual(demo.SUPERVISOR + ['reset', str(self.session), '--confirm'], run.call_args.args[0])
            self.json_file(self.session / 'reset-reservation.json', {'runId': 'a' * 32})
            with self.assertRaisesRegex(demo.DemoError, 'No eligible controller reset'):
                demo.perform('reset', self.work)
            self.assertEqual(1, run.call_count)

    def test_planner_requires_corroboration_bound_recovery_and_admission(self):
        run_id = 'a' * 32
        self.session.mkdir()
        fault = self.state / 'experiments' / 'runs' / run_id / 'evidence' / 'fault.json'
        fault.parent.mkdir(parents=True)
        self.json_file(fault, {})
        self.json_file(self.work / 'investigation-complete.json', {'scenario': 'S01'})
        self.json_file(self.session / 'injection.json', {'runId': run_id})
        (self.session / 'accessible-evidence.txt').touch()
        self.json_file(self.session / 'recovery-verified.json', {'runId': 'b' * 32, 'verified': True})
        self.json_file(self.session / 'final-status.json', {'ok': True, 'state': 'IDLE',
                       'data': {'target': 'reachable', 'recoveryRequired': False}})
        admission = {'status': 'Admitted'}
        self.json_file(self.session / 'admission.json', admission)
        (self.session / 'export.sha256').write_text('c' * 64)
        with (patch.object(demo, 'load_export', return_value=(None, admission)),
              patch.object(demo, 'credential'), patch.object(demo, 'idle_status'),
              patch.object(demo, 'verify_baseline'), patch.object(demo, 'verify_source'),
              patch.object(demo, 'capture') as capture):
            with self.assertRaisesRegex(demo.DemoError, 'Independently corroborate'):
                demo.perform('recommend', self.work)
            with self.assertRaisesRegex(demo.DemoError, 'verified controller recovery'):
                demo.perform('recommend', self.work, corroborated=True)
            self.json_file(self.session / 'recovery-verified.json', {'runId': run_id, 'verified': True})
            self.json_file(self.session / 'admission.json', {'status': 'Incomplete'})
            with self.assertRaisesRegex(demo.DemoError, 'technical admission'):
                demo.perform('recommend', self.work, corroborated=True)
            capture.assert_not_called()

            self.json_file(self.session / 'admission.json', admission)
            capture.return_value = b'{"max_completion_tokens":4000}'
            with self.assertRaisesRegex(demo.DemoError, 'request limits'):
                demo.perform('recommend', self.work, corroborated=True)
            capture.side_effect = [b'{"max_completion_tokens":3000}', b'{"planning":{"status":"NoAction"}}']
            demo.perform('recommend', self.work, corroborated=True)
            argv = capture.call_args.args[0]
            self.assertEqual('1', argv[argv.index('--planner-dispatch-limit') + 1])
            self.assertTrue((self.session / 'recommendation.json').is_file())
            with self.assertRaisesRegex(demo.DemoError, 'already reserved'):
                demo.perform('recommend', self.work, corroborated=True)
        self.assertEqual(3, capture.call_count)

    def test_http_controls_reject_cross_origin_invalid_forms_and_duplicate_starts(self):
        self.json_file(self.work / 'readiness.json', dict.fromkeys((*demo.READINESS, 'Planner credential'), True))
        operator = dashboard['Operator'](self.work)
        main = dashboard['main']
        server = Mock(server_port=8765)
        server.__enter__ = Mock(return_value=server)
        server.__exit__ = Mock(return_value=False)

        class Connection:
            def __init__(self, request):
                self.input = io.BytesIO(request)
                self.response = b''

            def makefile(self, *_):
                return self.input

            def sendall(self, data):
                self.response += data

            def settimeout(self, _):
                pass

        def exchanges():
            host = '127.0.0.1:8765'

            def request(path, data=None, origin=f'http://{host}', host_header=host):
                method, body = ('GET', '') if data is None else ('POST', urlencode(data))
                headers = f'{method} {path} HTTP/1.1\r\nHost: {host_header}\r\nOrigin: {origin}\r\n'
                if method == 'POST':
                    headers += f'Content-Type: application/x-www-form-urlencoded\r\nContent-Length: {len(body)}\r\n'
                connection = Connection((headers + '\r\n' + body).encode())
                constructor.call_args.args[1](connection, ('127.0.0.1', 12345), server)
                return connection.response

            path = '/actions/investigate'
            valid = {'csrf': operator.token, 'confirm': 'yes', 'scenario': 'S01'}
            self.assertIn(b'Start Investigation', request('/'))
            self.assertIn(b'403', request(path, valid, origin='https://unrelated.example').splitlines()[0])
            self.assertIn(b'403', request(path, valid, host_header='fake.example:8765').splitlines()[0])
            self.assertIn(b'403', request(path, {**valid, 'csrf': 'wrong'}).splitlines()[0])
            self.assertIn(b'400', request(path, {**valid, 'scenario': 'S09'}).splitlines()[0])
            self.assertIn(b'400', request(path, {**valid, 'command': 'extra'}).splitlines()[0])
            self.assertIn(b'400', request(path, {**valid, 'scenario': 'a' * 513}).splitlines()[0])
            self.assertIn(b'404', request(path).splitlines()[0])
            self.assertIn(b'404', request('/actions/exec', valid).splitlines()[0])
            self.assertIn(b'400', request('/actions/recommend', {'csrf': operator.token, 'confirm': 'yes'}).splitlines()[0])
            self.assertIn(b'409', request('/actions/reset', {'csrf': operator.token, 'confirm': 'yes'}).splitlines()[0])
            with demo.locked(self.work / 'operator.lock', 'busy'):
                self.assertIn(b'CLI action running', request('/'))
                self.assertIn(b'409', request(path, valid).splitlines()[0])
            launch.assert_not_called()
            self.assertIn(b'303', request(path, valid).splitlines()[0])
            self.assertIn(b'409', request(path, valid).splitlines()[0])
            self.assertIn(b'Investigation running', request('/'))
            child.poll.return_value = 1
            child.communicate.return_value = ('Demo: investigation failed', '')
            self.assertIn(b'investigation failed', request('/'))
            self.assertIn(b'Offline replay', request('/replay/defense'))
            self.assertEqual(1, launch.call_count)

        child = Mock()
        child.poll.return_value = None
        server.serve_forever.side_effect = exchanges
        with (patch.dict(main.__globals__, {'Operator': Mock(return_value=operator),
                                           'HTTPServer': Mock(return_value=server), 'STATE': self.state}) as globals_,
              patch.object(sys, 'argv', ['defense-dashboard.py', '--demo-work', str(self.work)]),
              redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()),
              patch.object(subprocess, 'Popen', return_value=child) as launch):
            constructor = globals_['HTTPServer']
            main()
        self.assertEqual(('127.0.0.1', 8765), constructor.call_args.args[0])

    def test_live_controls_persist_across_verified_export_recovery_and_planning(self):
        readiness = dict.fromkeys((*demo.READINESS, 'Planner credential'), True)
        self.json_file(self.work / 'readiness.json', readiness)
        operator = dashboard['Operator'](self.work)

        def render(view='overview'):
            return dashboard['render'](self.state, self.session, view, operator=operator)

        def submit(action, **fields):
            return operator.submit('/actions/' + action, urlencode(
                dict(csrf=operator.token, confirm='yes', **fields)).encode())

        child = Mock(returncode=0)
        child.communicate.return_value = ('Action complete', None)
        run_id = 'a' * 32
        invocation = 'test-invocation'
        export = gzip.decompress((ROOT / 'tests/fixtures/recommendation/diagnosed.json.gz').read_bytes())
        pin = sha256(export).hexdigest()

        with patch.object(subprocess, 'Popen', return_value=child) as launch:
            child.poll.return_value = None
            self.assertEqual(303, submit('investigate', scenario='S01'))
            self.assertIn(b'Preparing scoped Reader access', render())
            self.session.mkdir()
            self.json_file(self.session / 'injection.json', {'runId': run_id})
            self.assertIn(b'Verifying scenario evidence', render())
            self.json_file(self.session / 'diagnostic-reservation.json',
                           {'runId': run_id, 'invocation': invocation,
                            'incidentId': json.loads(export)['incident']['incidentId']})
            (self.session / 'reader.stderr').write_text('[TOOL] probe_http(api) started\n')
            self.assertIn(b'probe_http(api) started', render('investigation'))
            self.assertNotIn(b'>Reset Laboratory<', render())

            (self.session / 'export.json').write_bytes(export)
            (self.session / 'export.sha256').write_text(pin)
            packet, admission = demo.load_export(self.session / 'export.json', pin)
            self.json_file(self.session / 'admission.json', admission)
            self.json_file(self.work / 'investigation-complete.json', {'scenario': 'S01'})
            child.poll.return_value = 0
            self.assertNotIn(b'>Reset Laboratory<', render())  # No durable archive or quiescence yet.
            self.json_file(self.session / 'quiescent.json', {'invocation': invocation})
            self.json_file(self.session / 'archive.json', {'runId': run_id, 'invocation': invocation})
            for name in ('evidence.tar', 'accessible-evidence.txt'):
                (self.session / name).touch()
            fault = self.state / 'experiments' / 'runs' / run_id / 'evidence' / 'fault.json'
            fault.parent.mkdir(parents=True)
            self.json_file(fault, {'runId': run_id})
            for view in ('overview', 'investigation', 'recommendation'):
                html = render(view)
                self.assertIn(b'>Reset Laboratory<', html)
                self.assertIn(b'Completed', html)
                self.assertNotIn(b'>Run Recommendation<', html)
            self.assertLess(render().index(b'>Reset Laboratory<'), render().index(b'<h2>Model inference'))

            child.poll.return_value = None
            self.assertEqual(303, submit('reset'))
            self.assertIn(b'Controller recovery running', render('investigation'))
            self.assertIn(b'http-equiv="refresh"', render())
            self.assertNotIn(b'>Run Recommendation<', render())
            self.json_file(self.session / 'reset-reservation.json', {'runId': run_id})
            self.json_file(self.session / 'final-status.json', {'ok': True, 'state': 'IDLE',
                           'data': {'target': 'reachable', 'recoveryRequired': False}})
            self.json_file(self.session / 'recovery-verified.json', {'runId': 'b' * 32, 'verified': True})
            child.poll.return_value = 0
            self.assertNotIn(b'>Run Recommendation<', render())
            self.json_file(self.session / 'recovery-verified.json', {'runId': run_id, 'verified': True})
            self.assertIn(b'>Run Recommendation<', render('investigation'))
            self.assertNotIn(b'http-equiv="refresh"', render())
            self.assertEqual(400, submit('recommend'))

            child.poll.return_value = None
            self.assertEqual(303, submit('recommend', corroborated='yes'))
            self.assertIn(b'Planner running', render('recommendation'))
            self.json_file(self.session / 'recommendation.json', dict(input=packet, admission=admission, planning={
                'policyVersion': 4, 'diagnosisRef': packet['diagnosisRef'], 'status': 'DeniedByPolicy',
                'reason': 'Regression fixture refusal', 'proposal': None, 'model': 'gpt-6.2-sol',
                'mode': 'Offline planning replay',
            }))
            child.poll.return_value = 0
            html = render('recommendation')
            self.assertIn(b'Demo controls', html)
            self.assertIn(b'Regression fixture refusal', html)
            self.assertNotIn(b'>Run Recommendation<', html)
            self.assertEqual(3, launch.call_count)
