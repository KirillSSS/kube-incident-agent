"""Rehearse the supervised process and reset guards without Kubernetes or provider access."""
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

from recommendation.inputs import digest

supervisor = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'scripts/supervise-qwen-high-s03.py'))


class SupervisedS03Tests(unittest.TestCase):
    def test_progress_preserves_reader_stdout_and_stderr(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            fake = root / 'dotnet'
            fake.write_text(
                '#!/bin/sh\n'
                'test "$*" = "Reader.dll investigate gpt-6.2-sol --progress" || exit 2\n'
                'cat\n'
                'printf "[STATUS] finished\\n" >&2\n'
            )
            fake.chmod(0o700)
            remote = supervisor['REMOTE'].replace('/evidence', work)
            env = dict(os.environ, PATH=f'{work}:{os.environ["PATH"]}', INVESTIGATION_PROVIDER='openai',
                       OPENAI_PROFILE=supervisor['SOL_20K_PROFILE'])
            args = ['sh', '-ec', remote, 'sh', str(uuid4()), '0', '3s', supervisor['SOL_20K_PROFILE'], '--progress']
            with patch.dict(os.environ, env):
                result = supervisor['captured'](root, 'reader', args, 5, b'{}\n', live_stderr=True)
            self.assertEqual(result.returncode, 0)
            self.assertEqual((root / 'reader.stdout').read_bytes(), b'{}\n')
            self.assertEqual((root / 'reader.stderr').read_text(), '[STATUS] finished\n')

    def test_watchdog_process_identity_and_duplicate_fence(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            fake = root / 'dotnet'
            fake.write_text('#!/bin/sh\nread input\n')
            fake.chmod(0o700)
            env = dict(os.environ, PATH=f'{work}:{os.environ["PATH"]}')
            invocation = str(uuid4())
            remote = supervisor['REMOTE'].replace('/evidence', work)
            stopped = supervisor['STOPPED'].replace('/evidence', work)
            args = ['sh', '-ec', remote, 'sh', invocation, '0', '1s']
            with subprocess.Popen(args, stdin=subprocess.PIPE, env=env) as process:
                try:
                    self.assertEqual(process.wait(timeout=5), 124)
                finally:
                    if process.poll() is None:
                        process.kill()
                        process.wait()
            receipt = subprocess.check_output(['sh', '-ec', stopped, 'sh', invocation], timeout=5)
            wrapper, reader, status = map(int, receipt.splitlines())
            self.assertNotEqual(wrapper, reader)
            self.assertEqual(status, 124)
            duplicate = subprocess.run(args, input=b'', capture_output=True, timeout=5, env=env)
            self.assertNotEqual(duplicate.returncode, 0)
            self.assertIn(b'File exists', duplicate.stderr)

    def test_reset_requires_durable_export_and_same_quiescent_process(self):
        reset = supervisor['reset']
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            launch = dict(runId='run', invocation='invocation', instance={})
            stopped = dict(invocation='invocation', wrapperPid=500, readerPid=501, remoteExit=0)
            active = dict(runId='run', state='ACTIVE', data=dict(target='reachable'))
            for name, value in (('injection.json', active), ('diagnostic-reservation.json', launch),
                                ('quiescent.json', stopped)):
                (root / name).write_text(json.dumps(value))
            change = Mock(side_effect=AssertionError('unexpected controller mutation'))
            with patch.dict(reset.__globals__, exp=lambda *_: active, controller_change=change):
                with self.assertRaises(FileNotFoundError):
                    reset(root)
            payload = b'archive bytes'
            (root / 'evidence.tar').write_bytes(payload)
            (root / 'archive.json').write_text(json.dumps(dict(runId='run', invocation='invocation',
                                                              sha256=digest(payload))))
            with patch.dict(reset.__globals__, exp=lambda *_: active, controller_change=change,
                            stopped=lambda *_: dict(stopped, readerPid=502)):
                with self.assertRaisesRegex(ValueError, 'quiescence changed'):
                    reset(root)
            change.assert_not_called()
