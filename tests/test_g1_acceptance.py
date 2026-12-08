import base64
import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import run_g1_acceptance as acceptance
from verify_first_investigation import parse_json, require
from verify_g1_replay import verify
from test_foundation_trace import repack
from verify_first_investigation import trace


class LiveRunReservationTests(unittest.TestCase):
    def test_interrupted_slot_cannot_be_relaunched(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            revision = 'a' * 40
            suite = home / '.local/state/kube-incident-agent/g1-frozen-aaaaaaa-v2'
            suite.mkdir(mode=0o700, parents=True)
            fixtures = {name: b'fixture' for name in ('diagnosis.json', 'abstain.json', 'rubric.md')}
            reader_hash = 'b' * 64
            manifest = {
                'version': 2, 'candidateRevision': revision, 'inputLimit': 12000, 'maxCompletion': 3000,
                'dispatchLimits': {'diagnosis': 7, 'abstain': 2},
                'testImage': 'sha256:' + 'c' * 64, 'releaseImage': 'sha256:' + 'd' * 64,
                'readerSha256': reader_hash, 'rubricSha256': acceptance.digest(fixtures['rubric.md']),
                'inputs': {case: acceptance.digest(fixtures[f'{case}.json']) for case in acceptance.CASES},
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
                    launches.append(command[-4:])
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

            self.assertEqual(launches, [[acceptance.PRIMARY, 'authorized-provider', '12000', '7']])
            trial = suite / 'authorized-provider/gpt-oss-120b-diagnosis'
            self.assertEqual(json.loads((trial / 'slot.json').read_text())['limit'], 7)
            self.assertTrue((trial / 'receipt.json').is_file())
            self.assertFalse((trial / 'exit.txt').exists())


def check_dispatch_fixtures(directory, reader_hash):
    raw_input = (acceptance.ROOT / 'tests/fixtures/g1-replay/diagnosis.json').read_bytes()
    model = acceptance.PRIMARY
    for input_limit, dispatch_limit, sent, blocked, reason in (
            (4500, 2, 2, 1, 'ProviderTransportOrEnvelope'),
            (12000, 2, 2, 1, 'ProviderTransportOrEnvelope'),
            (4500, 6, 3, 0, 'ContextBudgetExceeded'),
            (12000, 6, 6, 1, 'ProviderTransportOrEnvelope')):
        receipt = parse_json((directory / f'{input_limit}-{dispatch_limit}.json').read_bytes())
        require(receipt['mode'] in ('offline-exhaust', 'offline-g1-exhaust'), 'unexpected replay mode')
        args = receipt, raw_input, model, receipt['mode'], 'diagnosis', reader_hash
        checked = verify(*args, dispatch_limit=dispatch_limit, input_limit=input_limit)
        require((checked['forwarded'], checked['blocked'], checked['journalAttempts'], checked['reason'])
                == (sent, blocked, sent + blocked, reason), 'context and dispatch axes disagree')
        with unittest.TestCase().assertRaisesRegex(ValueError, 'dispatch ledger'):
            verify(*args, dispatch_limit=dispatch_limit + 1, input_limit=input_limit)
        with unittest.TestCase().assertRaisesRegex(ValueError, 'prospective replay configuration'):
            verify(*args, dispatch_limit=dispatch_limit, input_limit=12000 if input_limit == 4500 else 4500)
        if reason == 'ContextBudgetExceeded':
            for changed_limit, changed_reason in ((4500, 'TokenBudgetExhausted'), (12000, reason),
                                                  (4500, 'Deadline')):
                journal = list(map(parse_json, base64.b64decode(receipt['journal']).splitlines()))
                journal[0]['inputLimit'] = changed_limit
                journal[-1]['result']['terminationReason'] = changed_reason
                raw, mutated = repack(journal)
                with unittest.TestCase().assertRaises(ValueError):
                    trace(raw, receipt['incident'], mutated, foundation=True)
            # Keeping the larger context cap, move measured usage to the aggregate
            # input boundary. Only the aggregate reason is now justified.
            journal[0]['inputLimit'] = 12000
            response = next(r for r in reversed(journal) if r.get('type') == 'response')
            extra = 60000 - response['accountedInput']
            response['usage']['input'] += extra
            response['usage']['total'] += extra
            response['accountedInput'] += extra
            journal[-1]['result']['terminationReason'] = 'TokenBudgetExhausted'
            raw, mutated = repack(journal)
            trace(raw, receipt['incident'], mutated, foundation=True)
            journal[-1]['result']['terminationReason'] = reason
            raw, mutated = repack(journal)
            with unittest.TestCase().assertRaises(ValueError):
                trace(raw, receipt['incident'], mutated, foundation=True)
        if input_limit == 12000:
            relabelled = dict(receipt, mode='authorized-provider')
            with unittest.TestCase().assertRaisesRegex(ValueError, 'requires replay v3'):
                verify(relabelled, raw_input, model, 'authorized-provider', 'diagnosis', reader_hash,
                       dispatch_limit=dispatch_limit, input_limit=input_limit)
        if blocked:
            records = list(map(parse_json, base64.b64decode(receipt['journal'], validate=True).splitlines()))
            require(records[-2]['type'] == 'attemptFailure' and records[-2]['reservedOutput'] == 3000,
                    'physical cutoff must preserve the runtime reservation')
    print('Verified four independent input and dispatch limit combinations.')


def check_current_mode_fixture(path, reader_hash):
    receipt = parse_json(path.read_bytes())
    raw_input = (acceptance.ROOT / 'tests/fixtures/g1-replay/diagnosis.json').read_bytes()
    model = receipt['model']
    assert verify(receipt, raw_input, model, 'offline', 'diagnosis', reader_hash,
                  dispatch_limit=3, input_limit=12000)['casePassed']
    relabelled = dict(receipt, mode='authorized-provider')
    with unittest.TestCase().assertRaisesRegex(ValueError, 'requires replay v3'):
        verify(relabelled, raw_input, model, 'authorized-provider', 'diagnosis', reader_hash,
               dispatch_limit=3, input_limit=12000)
    print(f'Checked bound replay mode for {model}.')


if __name__ == '__main__':
    if len(sys.argv) == 4 and sys.argv[1] == '--dispatch-fixtures':
        check_dispatch_fixtures(Path(sys.argv[2]), sys.argv[3])
    elif len(sys.argv) == 4 and sys.argv[1] == '--mode-fixture':
        check_current_mode_fixture(Path(sys.argv[2]), sys.argv[3])
    else:
        unittest.main()
