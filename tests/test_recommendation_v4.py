import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import UUID

from recommendation import inputs, live, planner, preparation
from recommendation.operator_report import markdown


class PreparedRecommendationTests(unittest.TestCase):
    def setUp(self):
        self.packet, self.details = inputs.load('diagnosed')
        self.legacy = json.loads((inputs.FIXTURES / 'diagnosed-reply.json').read_bytes())
        self.intent = dict(diagnosisRef=self.packet['diagnosisRef'], action='ScaleDeployment', targetName='api',
                           parameters={'replicas': 1}, rationale='The desired count is zero in the visible inventory.',
                           risk='Capacity may remain unavailable until the new Pod is Ready.')

    def prepare(self, **edit):
        return preparation.prepare(self.packet, {'intent': dict(self.intent, **edit)})

    def paginated_deployment(self):
        resource = copy.deepcopy(self.packet['views'][0]['rows'][0])
        resource['desired'] = 0
        name, version = resource['identity']['name'], resource['identity']['resourceVersion']
        evidence = str(UUID(int=5))
        time = '2026-01-01T10:00:00Z'
        head = dict(viewId=evidence+'/0', evidenceId=evidence,
                    source=dict(tool='get_deployment', name=name, section='overview'),
                    started=time, ended=time, limitation=None, cursor=None, status='Success',
                    resourceVersion=version, totalStoredRows=2, targetIdentity=resource['identity'],
                    rows=[resource], nextOffset=1)
        detail = dict(head, viewId=evidence+'/1', rows=[{'name':name}], nextOffset=None)
        return head, detail

    def test_release_binding_uses_one_complete_acquisition(self):
        head, detail = self.paginated_deployment()
        for pages in ([head, detail], [detail, head]):
            packet = dict(self.packet, views=pages)
            self.assertEqual(preparation.prepare(packet, {'intent':self.intent})[0], 'PreconditionsUnverified')
            status, _, proposal = preparation.prepare(packet, {'intent':self.intent}, acquisition_aware=True)
            self.assertEqual(status, 'PolicyAccepted')
            self.assertEqual(proposal['precondition']['viewId'], head['viewId'])
            self.assertEqual(proposal['precondition']['current'], {'replicas':0})

    def test_release_binding_rejects_missing_conflicting_or_untrusted_pages(self):
        def verify(change):
            head, detail = self.paginated_deployment()
            result = preparation.prepare(dict(self.packet, views=change(head, detail)),
                                         {'intent':self.intent}, acquisition_aware=True)
            self.assertEqual((result[0], result[2]), ('PreconditionsUnverified', None))

        def replace_identity(detail, field, value):
            return dict(detail, targetIdentity=dict(detail['targetIdentity'], **{field:value}))

        cases = {
            'unknown desired': lambda a,b: [dict(a, rows=[dict(a['rows'][0], desired=None)]), b],
            'conflicting desired': lambda a,b: [a, dict(b, rows=[dict(a['rows'][0], desired=2)])],
            'different acquisition': lambda a,b: [a, dict(b, evidenceId=str(UUID(int=6)))],
            'different version': lambda a,b: [a, replace_identity(b, 'resourceVersion', '9999')],
            'different UID': lambda a,b: [a, replace_identity(b, 'uid', str(UUID(int=7)))],
            'independent newer unavailable read': lambda a,b: [a, b, dict(
                a, ended='2026-01-01T10:00:01Z', status='Unavailable', rows=[], targetIdentity=None)],
            'same-version newer contradiction': lambda a,b: [a, b, dict(
                a, ended='2026-01-01T10:00:01Z', rows=[dict(a['rows'][0], desired=2)])],
            'invalid offset': lambda a,b: [a, dict(b, viewId=b['evidenceId']+'/2')],
            'incomplete pagination': lambda a,b: [dict(a, totalStoredRows=3), dict(b, totalStoredRows=3, nextOffset=2)],
        }
        for label, change in cases.items():
            with self.subTest(label=label):
                verify(change)

    def test_release_wire_compaction_is_lossless_for_both_providers(self):
        head, detail = self.paginated_deployment()
        detail['extra'] = None
        packet = dict(self.packet, views=[head,detail])
        messages = []
        for provider in planner.MODELS:
            body = planner.request(packet, policy_version=4, provider=provider, model=planner.MODELS[provider],
                                   stabilized=True)
            messages.append(body['messages'])
            packed = json.loads(body['messages'][1]['content'])
            views = packed['views']
            expanded = [dict(zip(views['columns'], row), **views['extraFieldsByIndex'].get(str(i), {}))
                        for i, row in enumerate(views['records'])]
            self.assertEqual(dict(packed, views=expanded), packet)
            self.assertLessEqual(len(planner.wire(body)), 24000)
        self.assertEqual(*messages)

    def test_final_wire_identity_columns_preserve_explicit_nulls_and_partial_objects(self):
        head, detail = self.paginated_deployment()
        original = dict.fromkeys(planner.IDENTITY_COLUMNS) | head['targetIdentity']
        detail['targetIdentity'] = original
        detail['rows'] = [{'kind':'Deployment', 'identity':original}, {'identity':{'name':'api'}}]
        packet = dict(self.packet, views=[head,detail])
        packed = planner.compact_evidence(packet, identity_columns=True)['views']
        views = [dict(zip(packed['columns'], row)) for row in packed['records']]
        self.assertEqual(views[0], head)
        self.assertEqual(dict(zip(packed['identityColumns'], views[1]['targetIdentity'])), original)
        self.assertEqual(dict(zip(packed['identityColumns'], views[1]['rows'][0]['identity'])), original)
        self.assertEqual(views[1]['rows'][1]['identity'], {'name':'api'})

    def test_prepared_action_and_gate(self):
        status, _, proposal = self.prepare()
        self.assertEqual(status, 'PolicyAccepted')
        for field in ('target', 'precondition'):
            self.assertEqual(proposal[field], self.legacy[field])
        self.assertEqual(proposal['verification'], ['ReadyReplicas', 'ReadyEndpoints', 'ItemLookup', 'UnaffectedHealth'])
        for key, replacement in (
                ('target', dict(proposal['target'], uid=str(UUID(int=1)))),
                ('precondition', dict(proposal['precondition'], resourceVersion='different')),
                ('precondition', dict(proposal['precondition'], viewId='different')),
                ('verification', ['ReadyReplicas', 'EndpointPresence', 'ItemLookup', 'UnaffectedHealth']),
                ('verification', ['ReadyReplicas', 'ReadyEndpoints', 'LocalReadiness', 'UnaffectedHealth'])):
            with self.subTest(key=key):
                self.assertNotEqual(preparation.evaluate(self.packet, dict(proposal, **{key: replacement}))[0], 'PolicyAccepted')
        result = planner.replay(self.packet, [json.dumps({'intent': self.intent})], policy_version=4)
        report = markdown(self.packet, self.details, result)
        self.assertIn('Ready, non-terminating endpoints', report)
        self.assertIn('expected item', report)
        self.assertIn('requires separate operator authorization', report)
        self.assertNotIn('- [x]', report)
        self.assertNotIn('**Action.**', markdown(self.packet, self.details, dict(result, status='DeniedByPolicy')))

    def test_missing_and_conflicting_resource_observations(self):
        original = copy.deepcopy(self.packet)
        view = next(v for v in self.packet['views'] if v['viewId'] == self.legacy['precondition']['viewId'])
        row = next(r for r in view['rows'] if r.get('identity', {}).get('uid') == self.legacy['target']['uid'])
        other_uid = str(UUID(int=2))
        view['rows'].append(dict(row, identity=dict(row['identity'], uid=other_uid)))
        self.assertIn('ambiguous', self.prepare()[1])
        view['rows'].pop()
        newer = dict(view, source={'tool': 'get_deployment', 'name': 'api', 'section': 'overview'},
                     viewId='later/0', status='Unavailable', ended='2099-12-01T10:00:00Z', rows=[], targetIdentity=None)
        self.packet['views'].append(newer)
        self.assertEqual(self.prepare()[0], 'PreconditionsUnverified')
        self.packet = copy.deepcopy(original)
        stale = copy.deepcopy(view)
        stale.update(ended=newer['ended'], viewId='continued/0')
        stale['source']['cursor'] = 'historical-page'
        self.packet['views'].append(stale)
        self.assertIn('continued inventory', self.prepare()[1])
        self.packet = copy.deepcopy(original)
        conflict = copy.deepcopy(view)
        conflict.update(ended=newer['ended'], viewId='conflicting/0')
        next(r for r in conflict['rows'] if r.get('identity') == row['identity'])['desired'] = 1
        self.packet['views'].append(conflict)
        self.assertIn('same target version', self.prepare()[1])
        self.packet = original
        self.packet['views'] = [dict(view, source={'tool': 'get_pod', 'name': 'api-d1-b2', 'section': 'containers'},
                                     rows=[dict(row, kind='Pod')])]
        self.assertEqual(self.prepare()[0], 'PreconditionsUnverified')
        self.packet = original
        self.assertEqual(self.prepare(action='UpdateReadinessProbe', parameters={
            'container': 'api', 'path': '/health/ready', 'port': 8080, 'periodSeconds': 2, 'failureThreshold': 3
        })[0], 'PreconditionsUnverified')

    def test_intent_shape_and_prose(self):
        self.assertEqual(self.prepare(parameters={})[0], 'InvalidProposal')
        self.assertEqual(self.prepare(parameters={'replicas': True})[0], 'InvalidProposal')
        self.assertEqual(self.prepare(target={'uid': self.legacy['target']['uid']})[0], 'InvalidProposal')
        self.assertEqual(self.prepare(action=['ScaleDeployment'])[0], 'DeniedByPolicy')
        self.assertEqual(self.prepare(targetName=['api'])[0], 'DeniedByPolicy')
        with patch.object(preparation, 'evaluate', return_value=('DeniedByPolicy', 'Verified guard failed.')):
            self.assertEqual(self.prepare(), ('DeniedByPolicy', 'Verified guard failed.', None))
        self.assertEqual(self.prepare(rationale='a' * 500)[0], 'PolicyAccepted')
        self.assertEqual(self.prepare(rationale='a' + ' ' * 500)[0], 'InvalidProposal')
        self.assertEqual(self.prepare(rationale='a' * 507)[0], 'InvalidProposal')
        self.assertEqual(self.prepare(diagnosisRef='0' * 64)[0], 'DeniedByPolicy')
        response = dict(intent=dict(action='NoAction', diagnosisRef=self.packet['diagnosisRef'], reason='Evidence is incomplete.'))
        self.assertEqual(preparation.prepare(self.packet, response)[0], 'NoAction')
        packet, _ = inputs.load('ground-truth')
        response = dict(intent=dict(self.intent, diagnosisRef=packet['diagnosisRef']))
        # Both inputs use the same deterministic gate. This fixture has independent Path B provenance.
        self.assertEqual(preparation.prepare(packet, response)[0], 'PolicyAccepted')

    def test_provider_contract_and_single_send(self):
        calls = {}
        for provider, model in planner.MODELS.items():
            with self.subTest(provider=provider), tempfile.TemporaryDirectory() as work:
                root = Path(work)
                key = root / 'key'
                key.write_text(('sk-' if provider == 'openai' else 'gsk_') + 'mock-test-key')
                key.chmod(0o600)
                with patch.object(live.http.client, 'HTTPSConnection') as connect:
                    connection = connect.return_value
                    reply = connection.getresponse.return_value
                    reply.status = 200
                    reply.getheader.return_value = None
                    reply.read.return_value = self.envelope(model, json.dumps({'intent': self.intent}))
                    result = live.run(self.packet, dict(exportSha256='0'*64), root / 'export.json', key, 1,
                                      policy_version=4, provider=provider, model=model)
                    self.assertEqual(result['status'], 'PolicyAccepted')
                    self.assertEqual(result['providerOutcome'], 'Received')
                    self.assertEqual(result['usageStatus'], 'Reported')
                    self.assertEqual(result['physicalDispatches'], 1)
                    self.assertEqual(connection.request.call_count, 1)
                    host, endpoint = live.ENDPOINTS[provider]
                    self.assertEqual(connect.call_args.args, (host,))
                    method, path, body, headers = connection.request.call_args.args
                    self.assertEqual((method, path), ('POST', endpoint))
                    self.assertEqual(headers['Authorization'], f'Bearer {key.read_text()}')
                    calls[provider] = json.loads(body)
                    self.assertEqual(calls[provider]['reasoning_effort'], 'medium')
                    self.assertEqual(calls[provider]['max_completion_tokens'], 3000)
                    for path in (root / 'planner').glob('*.json'):
                        self.assertNotIn(key.read_text(), path.read_text())
        self.assertEqual(calls['groq']['messages'], calls['openai']['messages'])
        self.assertEqual(calls['groq']['response_format']['json_schema']['schema'],
                         calls['openai']['response_format']['json_schema']['schema'])
        self.assertEqual(calls['groq']['reasoning_format'], 'hidden')
        self.assertTrue(calls['openai']['response_format']['json_schema']['strict'])
        self.assertIs(calls['openai']['store'], False)
        self.assertNotIn('reasoning_format', calls['openai'])

    @staticmethod
    def envelope(model, content, finish='stop', refusal=None, usage=True):
        body = dict(model=model, object='chat.completion', id='chatcmpl-mock', choices=[
            dict(index=0, finish_reason=finish, message=dict(role='assistant', content=content, refusal=refusal))])
        if usage:
            body['usage'] = dict(prompt_tokens=30, completion_tokens=20, total_tokens=50)
        return json.dumps(body).encode()

    def test_failures_usage_and_credentials(self):
        model = planner.MODELS['openai']
        body = planner.request(self.packet, policy_version=4, provider='openai', model=model)
        key = 'sk-mock-test-key'
        good = json.dumps({'intent': self.intent})
        cases = [
            (429, self.envelope(model, good), 'ProviderHttpError'),
            (200, self.envelope(model, None, refusal='no'), 'ProviderRefusal'),
            (200, self.envelope(model, '{}', finish='length'), 'Truncated'),
            (200, b'<bad>', 'InvalidProviderEnvelope'),
            (200, self.envelope(model, '{broken'), 'InvalidModelJson'),
            (200, self.envelope(model, good, usage=False), 'Received'),
            (200, self.envelope(model, '{"value":"\\u0073k-mock-test-key"}'), 'InvalidProviderContent'),
        ]
        for code, raw, expected in cases:
            receipt = live.decode(raw, code, body, key, 500, provider='openai', prepared=True)
            self.assertEqual(receipt['outcome'], expected)
            self.assertNotIn(key, json.dumps(receipt))
            if expected == 'Received':
                self.assertEqual(receipt['usageStatus'], 'Missing')
                self.assertEqual((receipt['accountedInput'], receipt['accountedOutput']), (500, 3000))
        invalid = planner.replay(self.packet, ['malformed', good], policy_version=4)
        self.assertEqual(invalid['status'], 'InvalidProposal')
        self.assertEqual(len(invalid['attempts']), 1)
        with tempfile.TemporaryDirectory() as work, patch.object(live.http.client, 'HTTPSConnection') as connect:
            root = Path(work)
            path = root / 'credential'
            path.write_text('gsk_fake-for-wrong-provider')
            path.chmod(0o600)
            result = live.run(self.packet, dict(exportSha256='0'*64), root / 'export.json', path, 1,
                              policy_version=4, provider='openai', model=model)
            self.assertEqual(result['providerOutcome'], 'CredentialUnavailable')
            self.assertEqual(result['physicalDispatches'], 0)
            connect.assert_not_called()
        with self.assertRaises(ValueError):
            planner.request(self.packet, policy_version=4, provider='openai', model=planner.MODEL)
