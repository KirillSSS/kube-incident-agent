"""Test the isolated external launcher at the Docker CLI boundary."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class ExternalReaderTest(unittest.TestCase):
    def test_ipv4_profile_streams_and_propagates_reader_exit(self):
        launcher = Path(__file__).resolve().parents[1] / 'scripts/external-reader.sh'
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = root / 'reader file'
            config.touch(mode=0o600)
            # Model the documented non-root host even on a root-owned CI runner.
            for name, script in {
                'id': '#!/bin/sh\necho 1000\n',
                'docker': '#!/usr/bin/env python3\nimport json,sys\nprint(json.dumps(sys.argv[1:]))\n'
                          'print(sys.stdin.read(), end="")\nsys.exit(23)\n'
            }.items():
                path = root / name
                path.write_text(script)
                path.chmod(0o700)
            run = subprocess.run(['bash', launcher, config], env=dict(os.environ, PATH=tmp + ':' + os.environ['PATH']),
                                 input='batch\n', capture_output=True, text=True)
            self.assertEqual(run.returncode, 23)
            arguments, batch = run.stdout.splitlines()
            self.assertEqual(batch, 'batch')
            self.assertEqual(json.loads(arguments), [
                'run', '--rm', '-i', '--network', 'host', '--read-only', '--cap-drop', 'ALL', '--security-opt',
                'no-new-privileges', '--env', 'DOTNET_SYSTEM_NET_DISABLEIPV6=1', '--user', '1000:1000',
                '--tmpfs', '/evidence:rw,nosuid,noexec,size=9m,uid=1000', '--mount',
                f'type=bind,src={config},dst=/reader.json,readonly', 'kube-incident-reader:t04',
                'collect', '--reader-config', '/reader.json'])
