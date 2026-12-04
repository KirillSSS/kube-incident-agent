import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import run_g1_acceptance as acceptance


class LiveRunReservationTests(unittest.TestCase):
    def test_interrupted_slot_cannot_be_relaunched(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            revision = 'a' * 40
            suite = home / '.local/state/kube-incident-agent/g1-frozen-aaaaaaa-v1'
            suite.mkdir(mode=0o700, parents=True)
            fixtures = {name: b'fixture' for name in ('diagnosis.json', 'abstain.json', 'rubric.md')}
            reader_hash = 'b' * 64
            manifest = {
                'version': 1, 'candidateRevision': revision, 'limits': acceptance.LIMITS,
                'testImage': 'sha256:' + 'c' * 64, 'releaseImage': 'sha256:' + 'd' * 64,
                'readerSha256': reader_hash, 'rubricSha256': acceptance.digest(fixtures['rubric.md']),
                'inputs': {case: acceptance.digest(fixtures[f'{case}.json']) for case in acceptance.LIMITS},
            }
            encoded = json.dumps(manifest).encode()
            for name, value in dict(fixtures, **{'suite.json': encoded}).items():
                path = suite / name
                path.touch(mode=0o600)
                path.write_bytes(value)
            key = home / 'fake-key'
            key.touch()
            launches = []

            def dispatch(command, **_):
                if '--provider-replay' in command:
                    launches.append(command[-2:])
                    raise KeyboardInterrupt

            with patch.object(acceptance.Path, 'home', return_value=home), \
                    patch.dict(os.environ, G1_GROQ_KEY_FILE=str(key)), \
                    patch.object(acceptance, 'output', side_effect=[revision, reader_hash, reader_hash, '',
                                                                    revision, reader_hash, reader_hash]), \
                    patch.object(acceptance.subprocess, 'run', side_effect=dispatch), \
                    contextlib.redirect_stdout(io.StringIO()):
                for failure in (KeyboardInterrupt, FileExistsError):
                    with self.assertRaises(failure):
                        acceptance.run(suite, acceptance.digest(encoded), 'authorized-provider')

            self.assertEqual(launches, [[acceptance.PRIMARY, 'authorized-provider']])
            trial = suite / 'authorized-provider/gpt-oss-120b-diagnosis'
            self.assertEqual(json.loads((trial / 'slot.json').read_text())['limit'], 5)
            self.assertTrue((trial / 'receipt.json').is_file())
            self.assertFalse((trial / 'exit.txt').exists())
