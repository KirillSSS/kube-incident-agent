"""Offline screening contract, including ambiguous delivery and one-use slots."""
import hashlib
import json
import os
from pathlib import Path
from contextlib import redirect_stdout
from io import StringIO
import tempfile
import unittest
from unittest.mock import patch

import reference_screen as s


class ReferenceScreenTests(unittest.TestCase):
    def setUp(self):
        self.body, self.evidence = next(pair for pair in s.plan() if pair[0]['model'] == s.SOL)
        self.decision = dict(schemaVersion=1, intent='Abstain', toolRequests=[], diagnosis=None,
                             limitations=['Missing a request-path observation.'])
        self.message = dict(role='assistant', content=json.dumps({'decision': self.decision}))
        self.choice = dict(finish_reason='stop', message=self.message)
        self.data = dict(model=s.SOL, choices=[self.choice], usage=dict(prompt_tokens=20, completion_tokens=8,
                         total_tokens=28, completion_tokens_details={'reasoning_tokens': 5}))

    def assess(self, status=200):
        return s.assess(s.receipt_envelope(self.data, status), status, self.body, self.evidence)

    def test_freeze_and_equivalence(self):
        pins = json.loads((s.FIXTURES/'pins.json').read_bytes())
        for conditional, label, count in [(False, 'primary', 20), (True, 'astra', 4)]:
            plan = s.plan(conditional)
            self.assertEqual(len(plan), count)
            self.assertEqual(hashlib.sha256(s.wire(s.descriptor(plan))).hexdigest(), pins[label])
        by_case = {}
        for body, evidence in s.plan():
            by_case.setdefault(s.wire(evidence), set()).add(s.wire(body['messages']))
        self.assertEqual([len(messages) for messages in by_case.values()], [1]*4)

    def test_receipt_classification(self):
        valid = self.assess()
        self.assertEqual(valid['intent'], 'Abstain')
        self.assertTrue(valid['usageComplete'] and valid['usageConsistent'])
        self.data['usage']['total_tokens'] = 27
        self.assertFalse(self.assess()['usageConsistent'])
        self.data.pop('usage')
        self.assertFalse(self.assess()['usageComplete'])
        self.assertIsNone(self.assess()['usage']['input'])
        self.data['model'] = 'another-model'
        self.assertEqual(self.assess()['outcome'], 'ModelMismatch')
        self.data['model'] = s.SOL
        self.message['refusal'] = 'refused'
        self.assertEqual(self.assess()['outcome'], 'Refusal')
        self.message.pop('refusal')
        self.choice['finish_reason'] = 'length'
        self.assertEqual(self.assess()['outcome'], 'IncompleteOrUnexpectedChoice')
        self.data['error'] = dict(code='invalid_json_schema', type='invalid_request_error')
        self.assertEqual(self.assess(400)['code'], 'invalid_json_schema')

    def test_diagnosis_refs(self):
        claim = dict(statement='The observed Deployment has desired zero.', evidenceViews=['v1'])
        self.decision.update(intent='Finalize', limitations=[], diagnosis=dict(
            rootCauseEntity=dict(kind='Deployment', namespace='incident-lab', name='backend', uid=None),
            observedSymptom='Item lookup failed', faultCategory='WorkloadAvailability',
            causalMechanism='Zero desired replicas prevent serving.', factualClaims=[claim],
            alternativeHypotheses=[], limitations=['No HTTP probe']))
        for ref, outcome in [('v1', 'ValidDecision'), ('unseen', 'InvalidDecision')]:
            claim['evidenceViews'] = [ref]
            self.message['content'] = json.dumps({'decision': self.decision})
            self.assertEqual(self.assess()['outcome'], outcome)

    def test_uncertain_send_is_reserved_once(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(s, 'STATE', Path(tmp)), \
                patch.object(s.http.client, 'HTTPSConnection') as transport:
            with os.fdopen(os.open(Path(tmp)/'openai-api-key', os.O_CREAT | os.O_WRONLY, 0o600), 'w') as f:
                f.write('synthetic-only')
            transport.return_value.request.side_effect = TimeoutError()
            s.run_one(self.body, self.evidence, 5, False)
            with self.assertRaises(FileExistsError):
                s.run_one(self.body, self.evidence, 5, False)
            transport.return_value.request.assert_called_once()
            raw = (Path(tmp)/'day16-reference-screen/05.jsonl').read_text()
            self.assertNotIn('synthetic-only', raw)
            self.assertEqual(json.loads(raw.splitlines()[1])['outcome'], 'TransportOrEnvelopeFailure')

    def test_receipt_reverification(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(s, 'STATE', Path(tmp)), \
                patch.object(s.http.client, 'HTTPSConnection') as transport:
            with os.fdopen(os.open(Path(tmp)/'openai-api-key', os.O_CREAT | os.O_WRONLY, 0o600), 'w') as f:
                f.write('synthetic-only')
            self.message['reasoning'] = 'unexported reasoning'
            reply = transport.return_value.getresponse.return_value
            reply.status, reply.read.return_value = 200, s.wire(self.data)
            reply.getheader.return_value = 'offline'
            s.run_one(self.body, self.evidence, 1, False)
            directory = Path(tmp)/'day16-reference-screen'
            slots = [(self.body, self.evidence)]
            with redirect_stdout(StringIO()):
                s.verify_receipts(slots, directory)
            path = directory/'01.jsonl'
            raw = path.read_text()
            self.assertNotIn('unexported reasoning', raw)
            path.write_text(raw.replace('"outcome":"ValidDecision"', '"outcome":"InvalidDecision"'))
            with self.assertRaisesRegex(ValueError, 'assessment mismatch'):
                s.verify_receipts(slots, directory)

    def test_failure_receipts_keep_usage_and_safe_diagnostics(self):
        secret = 'synthetic-only'
        usage = self.data['usage']
        scenarios = [
            (400, dict(usage=usage, error=dict(message='Invalid request ' + secret)),
             'ProviderHttpError', 'InvalidRequest', None, 20),
            (400, dict(error=dict(code='json_validate_failed', message='JSON generation failed',
                                  failed_generation=json.dumps({'decision': self.decision, 'private': secret}))),
             'ProviderHttpError', 'GenerationFormat', 'Abstain', None),
            (200, dict(model=s.SOL, usage=usage, choices=[dict(message=None, finish_reason='stop')]),
             'InvalidProviderEnvelope', 'ExpectedMessageObject', None, 20),
        ]
        with tempfile.TemporaryDirectory() as tmp, patch.object(s, 'STATE', Path(tmp)), \
                patch.object(s.http.client, 'HTTPSConnection') as transport:
            with os.fdopen(os.open(Path(tmp)/'openai-api-key', os.O_CREAT | os.O_WRONLY, 0o600), 'w') as f:
                f.write(secret)
            reply = transport.return_value.getresponse.return_value
            reply.getheader.return_value = secret
            directory = Path(tmp)/'day16-reference-screen'
            slots = [(self.body, self.evidence)] * len(scenarios)
            for slot, (status, data, outcome, diagnostic, intent, tokens) in enumerate(scenarios, 1):
                reply.status, reply.read.return_value = status, s.wire(data)
                s.run_one(self.body, self.evidence, slot, False)
                raw = (directory/f'{slot:02}.jsonl').read_text()
                self.assertNotIn(secret, raw)
                receipt = json.loads(raw.splitlines()[1])
                self.assertEqual(receipt['outcome'], outcome)
                self.assertEqual(receipt['diagnostic'], diagnostic)
                self.assertEqual(receipt['usage']['input'], tokens)
                if intent:
                    self.assertEqual(receipt['failedGeneration']['intent'], intent)
                    self.assertEqual(receipt['failedGeneration']['shape'], 'JsonObject')
            with redirect_stdout(StringIO()):
                self.assertEqual(len(s.verify_receipts(slots, directory)), len(scenarios))
            self.assertEqual(transport.return_value.request.call_count, len(scenarios))
            with self.assertRaises(FileExistsError):
                s.run_one(self.body, self.evidence, 2, False)
            self.assertEqual(transport.return_value.request.call_count, len(scenarios))

    def test_usage_survives_unrelated_malformed_fields(self):
        self.data['usage']['prompt_tokens_details'] = 'malformed'
        self.data['choices'] = {}
        assessed = self.assess()
        self.assertEqual(assessed['outcome'], 'InvalidProviderEnvelope')
        self.assertEqual(assessed['usage']['reasoning'], 5)
        self.assertTrue(assessed['usageComplete'])
        self.assertFalse(assessed['usageConsistent'])
        raw = b'{"choices":[{"message":null,"message":{}}],"usage":{"prompt_tokens":12}}'
        envelope = s.decode_reply(raw, 200, None)
        self.assertEqual(envelope['usage']['input'], 12)
        self.assertEqual(envelope['envelopeIssue'], 'DuplicateProviderFields')

    def test_duplicates_keep_only_unambiguous_counts(self):
        examples = [
            (b'{"model":"a","model":"b","usage":{"prompt_tokens":12,"completion_tokens":8}}',
             dict(input=12, output=8), False),
            (b'{"usage":{"prompt_tokens":12,"prompt_tokens":12,"completion_tokens":8,"total_tokens":20}}',
             dict(input=None, output=8, total=20), True),
            (b'{"usage":{"prompt_tokens":12,"prompt_tokens_details":{"cached_tokens":1,"cached_tokens":2,"cache_write_tokens":4},'
             b'"completion_tokens_details":{"reasoning_tokens":5},"completion_tokens":8}}',
             dict(input=12, cached=None, cacheWrite=4, reasoning=5, output=8), True),
            (b'{"usage":{"prompt_tokens":12},"usage":{"prompt_tokens":99}}', dict(input=None), True),
        ]
        for raw, expected, malformed in examples:
            with self.subTest(raw=raw):
                projected = s.decode_reply(raw, 200, None)
                assessment = s.assess(projected, 200, self.body, self.evidence)
                self.assertEqual(assessment['outcome'], 'InvalidProviderEnvelope')
                self.assertEqual(projected['usageMalformed'], malformed)
                for field, value in expected.items():
                    self.assertEqual(assessment['usage'][field], value)

    def test_complete_v2_mocked_matrix_and_extension_isolation(self):
        pins = json.loads((s.FIXTURES/'v2/pins.json').read_bytes())
        slots, astra = s.plan(False, 2), s.plan(True, 2)
        self.assertEqual((len(slots), len(astra)), (40, 8))
        for matrix, label in ((slots, 'primary'), (astra, 'astra')):
            self.assertEqual(hashlib.sha256(s.wire(s.descriptor(matrix))).hexdigest(), pins[label])
        self.assertEqual(sum(body['max_completion_tokens'] for body, _ in slots), 276000)
        for n in range(8):
            block = slots[n*5:n*5+5]
            self.assertEqual({(b['model'], b['reasoning_effort']) for b, _ in block}, set(s.PROFILES))
            self.assertEqual(len({s.wire(b['messages']) for b, _ in block}), 1)
            self.assertEqual(block[0][0]['messages'], astra[n][0]['messages'])
            if n < 4:
                self.assertEqual(block[0][0]['messages'], s.plan()[n*5][0]['messages'])
            for body, _ in block:
                self.assertEqual(body['response_format']['type'], 'json_object' if body['model'] == s.ALTERNATIVE else 'json_schema')
                self.assertEqual(len(s.wire(body)) < 10000, True)
                self.assertNotIn('scoring anchor', body['messages'][0]['content'])
        with tempfile.TemporaryDirectory() as tmp, patch.object(s, 'STATE', Path(tmp)), \
                patch.object(Path, 'home', return_value=Path(tmp)), \
                patch.object(s.http.client, 'HTTPSConnection') as transport:
            root = Path(tmp)
            groq = root/'.config/kube-incident-agent'
            groq.mkdir(parents=True)
            for key in (root/'openai-api-key', groq/'groq-api-key'):
                with os.fdopen(os.open(key, os.O_CREAT | os.O_WRONLY, 0o600), 'w') as stream:
                    stream.write('synthetic-only')
            directory = root/'evaluation'
            options = dict(requests=[s.wire(b).decode() for b, _ in slots], rubric_digest=pins['rubric'])
            manifest = s.reference_evaluation.freeze(directory, pins['primary'], 40, **options)
            loaded, mapping = s.reference_evaluation.load(directory, pins['primary'], 40, **options)
            self.assertEqual(loaded, manifest)
            with self.assertRaisesRegex(ValueError, 'freeze mismatch'):
                s.reference_evaluation.load(directory, pins['astra'], 8,
                                            **dict(options, requests=[s.wire(b).decode() for b, _ in astra]))
            reply = transport.return_value.getresponse.return_value
            reply.getheader.return_value = None
            usage = dict(prompt_tokens=20, completion_tokens=8, total_tokens=28)
            for number, (body, evidence) in enumerate(slots, 1):
                message = dict(self.message)
                message['content'] = json.dumps({'decision': dict(self.decision, limitations=['As Qwen 3.8 27B, evidence is incomplete.'])})
                payload = s.wire(dict(model=body['model'], usage=usage, choices=[dict(self.choice, message=message)]))
                reply.status = 200
                if number == 1:
                    payload = b'{"model":"a","model":"b","usage":{"prompt_tokens":20,"completion_tokens":8,"completion_tokens":9,"total_tokens":28}}'
                elif number == 2:
                    reply.status = 400
                    payload = s.wire(dict(error=dict(code='json_validate_failed', message='JSON error', failed_generation='{}')))
                elif number == 3:
                    payload = s.wire(dict(usage=usage, choices=[dict(message=None)]))
                reply.read.return_value = payload
                s.run_one(body, evidence, number, False, manifest, version=2)
            receipt_dir = root/s.experiment_name(False, 2)
            outcomes = s.verify_receipts(slots, receipt_dir, manifest, diagnostics=False)
            self.assertEqual([x['outcome'] for x in outcomes[:3]],
                             ['InvalidProviderEnvelope', 'ProviderHttpError', 'InvalidProviderEnvelope'])
            self.assertEqual(outcomes[0]['usage']['input'], 20)
            self.assertIsNone(outcomes[0]['usage']['output'])
            self.assertTrue(outcomes[2]['usageComplete'])
            self.assertEqual(sum(x['outcome'] == 'ValidDecision' for x in outcomes), 37)
            self.assertEqual(transport.return_value.request.call_count, 40)
            self.assertEqual(sum(call.args[1] == '/v1/chat/completions' for call in transport.return_value.request.call_args_list), 8)
            self.assertEqual([call.kwargs['body'] for call in transport.return_value.request.call_args_list],
                             [s.wire(body) for body, _ in slots])
            self.assertTrue(all(call.kwargs['timeout'] == 180 for call in transport.call_args_list))
            with self.assertRaises(FileExistsError):
                s.run_one(*slots[0], 1, False, manifest, version=2)
            self.assertEqual(transport.return_value.request.call_count, 40)
            self.assertFalse((root/s.experiment_name(True, 2)).exists())
            self.assertFalse((root/s.experiment_name(False, 1)).exists())
            rows = s.reference_evaluation.paired(mapping, slots, outcomes)
            self.assertEqual((rows[0]['slot'], rows[-1]['case']), (1, 8))
            self.assertIsNone(rows[0]['completionUtilization'])
            self.assertEqual(rows[2]['completionUtilization'], 8/6900)
            s.reference_evaluation.export(directory, mapping, slots, outcomes)
            blinded = (directory/'blind-packets.json').read_text()
            self.assertNotIn('Qwen', blinded)
            self.assertIn('[model identity masked]', blinded)
            self.assertIn('Qwen', (receipt_dir/'04.jsonl').read_text())

    def test_private_freeze_and_blind_packets(self):
        slots = s.plan()
        matrix = hashlib.sha256(s.wire(s.descriptor(slots))).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)/'evaluation'
            identity = s.reference_evaluation.freeze(directory, matrix, 20)
            loaded, mapping = s.reference_evaluation.load(directory, matrix, 20)
            self.assertEqual(identity, loaded)
            outcomes = [dict(outcome='Unstarted')] * len(slots)
            outcomes[4] = dict(outcome='ValidDecision', content='sample response', model=s.SOL,
                               usage={'input': 80}, requestId='do-not-export')
            outcomes[5] = dict(outcome='InvalidDecision', content='ungradable generation')
            s.reference_evaluation.export(directory, mapping, slots, outcomes)
            packets = json.loads((directory/'blind-packets.json').read_bytes())
            self.assertEqual(len(packets), 20)
            response, = [packet for packet in packets if packet['response']]
            self.assertEqual(response['response'], 'sample response')
            self.assertEqual(set(response), {'case', 'blindId', 'evidence', 'outcome', 'response'})
            self.assertNotIn(s.SOL, json.dumps(packets))
            self.assertNotIn('ungradable generation', json.dumps(packets))
            self.assertEqual(sum(packet['outcome']=='Unstarted' for packet in packets), 18)
            with self.assertRaises(FileExistsError):
                s.reference_evaluation.export(directory, mapping, slots, outcomes)
            (directory/'rubric.md').write_text('criteria changed')
            with self.assertRaisesRegex(ValueError, 'evaluation freeze mismatch'):
                s.reference_evaluation.load(directory, matrix, 20)
