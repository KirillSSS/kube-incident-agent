"""Offline RQ3 joins and adversarial policy cases. No provider or Kubernetes clients."""
import gzip
import json
from pathlib import Path
import tempfile
import subprocess
import sys
import unittest
from unittest.mock import patch

from recommendation import inputs
from recommendation import live
from recommendation.operator_report import markdown
from recommendation.planner import plan, replay, report, request
from recommendation.policy import ORIGIN, evaluate


class RecommendationTests(unittest.TestCase):
    def setUp(self):
        self.packet, self.details = inputs.load('diagnosed')
        self.p = json.loads((inputs.FIXTURES/'diagnosed-reply.json').read_text())
        self.view = self.packet['views'][-1]
        self.identity = self.view['rows'][0]['identity']

    def status(self):
        return evaluate(self.packet, self.p)[0]

    def test_schema_and_prose_boundaries(self):
        body = request(self.packet)
        shape = body['response_format']['json_schema']['schema']
        self.assertEqual(shape['properties']['action']['type'], 'string')
        self.assertIn('NoAction', shape['properties']['action']['enum'])
        self.assertIn('at most 500 characters', body['messages'][0]['content'])
        for action, expected in (({'name': self.p['action']}, 'DeniedByPolicy'),
                                 ('ReplaceWorkload', 'DeniedByPolicy')):
            self.assertEqual(evaluate(self.packet, dict(self.p, action=action))[0], expected)
        for length, expected in ((500, 'PolicyAccepted'), (501, 'InvalidProposal')):
            self.assertEqual(evaluate(self.packet, dict(self.p, rationale='a'*length))[0], expected)

    def test_markdown_and_cli_stdout(self):
        for source, expected in (('diagnosed', 'PlanningFailed'), ('ground-truth', 'PlanningFailed'),
                                 ('abstained', 'NoAction'), ('incomplete', 'NoAction')):
            packet, details = inputs.load(source, with_metrics=True)
            result = replay(packet, [])
            self.assertEqual(result['status'], expected)
            rendered = markdown(packet, details, result)
            self.assertIn(expected, rendered)
            self.assertNotIn('**Action.**', rendered)
            self.assertLess(rendered.index('## Recommended remediation'), rendered.index('## Appendix'))
        denied = replay(self.packet, [json.dumps(dict(self.p, action='DeleteService'))])
        self.assertNotIn('DeleteService', markdown(self.packet, self.details, denied))
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            export = folder/'export.json'
            content = gzip.decompress((inputs.FIXTURES/'diagnosed.json.gz').read_bytes())
            export.write_bytes(content)
            path = folder/'operator-report.md'
            run = subprocess.run([sys.executable, '-B', '-m', 'recommendation', 'export',
                                 '--export', str(export), '--export-sha256', inputs.digest(content),
                                 '--reply', str(inputs.FIXTURES/'diagnosed-reply.json'),
                                 '--format', 'json', '--report-file', str(path), '--progress'],
                                 check=True, capture_output=True, text=True)
            machine = json.loads(run.stdout)
            self.assertNotIn('investigationMetrics', machine['admission'])
            self.assertEqual(machine['planning']['status'], 'PolicyAccepted')
            self.assertIn('[POLICY] v3 | PolicyAccepted', run.stderr)
            report_text = path.read_text()
            for content in ('## Incident overview', '## Key evidence', '**Action.**',
                            '### Proposed recovery verification', '## Investigation metrics',
                            self.view['viewId'], '## Appendix'):
                self.assertIn(content, report_text)

    def test_paired_paths(self):
        b, details = inputs.load('ground-truth')
        self.assertEqual(self.packet['views'], b['views'])
        self.assertEqual(request(self.packet)['messages'][0], request(b)['messages'][0])
        self.assertNotIn('Path B', json.dumps(request(b)))
        self.assertNotIn('ScaleDeployment', json.dumps(b))
        for source in ('diagnosed', 'ground-truth'):
            pkt, meta = inputs.load(source)
            reply = (inputs.FIXTURES/f'{source}-reply.json').read_text()
            result = replay(pkt, [reply])
            self.assertEqual(result['status'], 'PolicyAccepted')
            self.assertEqual(result['physicalDispatches'], 0)
            rendered = report(pkt, meta, result)
            for s in ('Historical observations', 'Diagnosis and causal inference', 'Uncertainty',
                      'Proposed parameters', 'Recovery has not been verified', pkt['views'][-1]['viewId']):
                self.assertIn(s, rendered)

    def test_custody_and_missing_diagnosis(self):
        with patch.dict(inputs.PINS, diagnosed='0'*64):
            with self.assertRaisesRegex(ValueError, 'custody'):
                inputs.load('diagnosed')
        for source, expected in [('incomplete','InvalidFinalDecision'), ('abstained','ModelAbstained')]:
            pkt, meta = inputs.load(source)
            result = plan(pkt, lambda *_: self.fail('unexpected planning attempt'))
            self.assertEqual(result['status'], 'NoAction')
            self.assertEqual(result['attempts'], [])
            self.assertIn(expected, report(pkt, meta, result))
            self.assertNotIn('Proposed parameters', report(pkt, meta, result))

    def test_supervised_export_admission(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / 'export.json'
            for source, status in (('diagnosed', 'Admitted'), ('abstained', 'Abstained'),
                                   ('incomplete', 'IncompleteInvestigation')):
                data = gzip.decompress((inputs.FIXTURES / f'{source}.json.gz').read_bytes())
                path.write_bytes(data)
                packet, details = inputs.load_export(path, inputs.digest(data))
                self.assertEqual(details['status'], status)
                self.assertEqual(packet, inputs.load(source)[0])
                if source == 'diagnosed':
                    self.assertEqual(details['normalized']['diagnosis'], packet['diagnosis'])
                    good = replay(packet, [json.dumps(self.p)])
                    self.assertIn('Proposed parameters', report(packet, details, good))
                else:
                    with patch.object(live, 'credential', side_effect=AssertionError):
                        result = live.run(packet, details, path, path, 1)
                    self.assertEqual(result['status'], 'NoAction')
                    self.assertIn(status, report(packet, details, result))
            with self.assertRaisesRegex(ValueError, 'custody'):
                inputs.load_export(path, '0' * 64)
            edited = json.loads(gzip.decompress((inputs.FIXTURES / 'diagnosed.json.gz').read_bytes()))
            edited['result']['causalMechanism'] = 'Replacement diagnosis.'
            data = json.dumps(edited).encode()
            path.write_bytes(data)
            with self.assertRaises(ValueError):
                inputs.load_export(path, inputs.digest(data))

    def test_supervised_planner_ledgers(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            export = root / 'export.json'
            data = gzip.decompress((inputs.FIXTURES / 'diagnosed.json.gz').read_bytes())
            export.write_bytes(data)
            packet, details = inputs.load_export(export, inputs.digest(data))
            key = root / 'fake-key'
            key.write_text('synthetic-planner-credential\n')
            with patch.object(live.http.client, 'HTTPSConnection') as connect:
                connection = connect.return_value
                response = connection.getresponse.return_value
                response.status = 200
                response.getheader.return_value = None
                def envelope(content):
                    return json.dumps(dict(model='qwen/qwen3.8-27b',
                                           choices=[dict(finish_reason='stop', message=dict(role='assistant', content=content))])).encode()
                response.read.side_effect = [envelope('{}'), envelope(json.dumps(self.p))]
                result = live.run(packet, details, export, key, 2)
                self.assertEqual(connection.request.call_count, 2)
                self.assertEqual(result['physicalDispatches'], 2)
                self.assertEqual(result['status'], 'PolicyAccepted')
                self.assertEqual(result['diagnosisRef'], packet['diagnosisRef'])
                self.assertTrue(all(usage['input'] is None for usage in result['reportedUsage']))
                for position, invocation in enumerate(connection.request.call_args_list, 1):
                    reservation = json.loads((root / 'planner' / f'{position:02}-reserved.json').read_bytes())
                    self.assertEqual(invocation.args[:2], ('POST', '/openai/v1/chat/completions'))
                    self.assertEqual(inputs.digest(invocation.args[2]), reservation['requestSha256'])
                    self.assertEqual(reservation['reservedOutput'], 3000)
                    self.assertNotIn('synthetic-planner-credential', json.dumps(reservation))
                with self.assertRaises(FileExistsError):
                    live.run(packet, details, export, key, 2)
                self.assertEqual(connection.request.call_count, 2)

            other = root / 'second'
            other.mkdir()
            with patch.object(live.http.client, 'HTTPSConnection') as connect:
                connect.return_value.request.side_effect = TimeoutError
                failed = live.run(packet, details, other / 'export.json', key, 1)
                self.assertEqual(failed['status'], 'PlanningFailed')
                self.assertIsNone(failed['physicalDispatches'])
                self.assertEqual(failed['dispatchReservations'], 1)
                self.assertNotIn('Proposed parameters', report(packet, details, failed))

    def test_correction_and_failure(self):
        good = json.dumps(self.p)
        fixed = replay(self.packet, ['{}', good])
        self.assertEqual([x['status'] for x in fixed['attempts']], ['InvalidProposal','PolicyAccepted'])
        self.assertNotEqual(*[x['requestSha256'] for x in fixed['attempts']])
        invalid = replay(self.packet, ['{}', 'null', good])
        self.assertEqual(invalid['status'], 'InvalidProposal')
        self.assertEqual(len(invalid['attempts']), 2)
        empty = replay(self.packet, [])
        self.assertEqual(empty['status'], 'PlanningFailed')
        def timeout(body, remaining):
            self.assertLessEqual(remaining, 45)
            raise TimeoutError
        self.assertEqual(plan(self.packet, timeout)['status'], 'PlanningFailed')
        self.assertIn('No recovery procedure cleared', report(self.packet, self.details, empty))

    def test_denials_and_hidden_procedure(self):
        for delta in [dict(action='Apply'), dict(target=dict(self.p['target'], namespace='kube-system')),
                      dict(target=dict(self.p['target'], kind='Secret')), dict(parameters={'replicas': True}),
                      dict(parameters={'replicas': 4}), dict(parameters={'patch': 'arbitrary'}),
                      dict(rationale='Run kubectl to change this deployment.'),
                      dict(diagnosisRef='0'*64), dict(precondition=dict(self.p['precondition'], viewId='missing'))]:
            p = dict(self.p, **delta)
            result = replay(self.packet, [json.dumps(p), json.dumps(self.p)])
            self.assertEqual(result['status'], 'DeniedByPolicy')
            self.assertEqual(len(result['attempts']), 1)
            self.assertNotIn('Proposed parameters', report(self.packet, self.details, result))
        self.p['verification'] = ['arbitrary shell command']
        self.assertEqual(self.status(), 'InvalidProposal')

    def test_identity_state_and_noaction(self):
        self.packet['views'].reverse()
        self.assertEqual(self.status(), 'PolicyAccepted')
        self.p['target']['uid'] = self.packet['views'][-1]['rows'][0]['identity']['uid']
        self.assertEqual(self.status(), 'DeniedByPolicy')
        self.p['target']['uid'] = self.identity['uid']
        self.p['precondition']['resourceVersion'] = 'obsolete'
        self.assertEqual(self.status(), 'DeniedByPolicy')
        self.p['precondition']['resourceVersion'] = self.identity['resourceVersion']
        self.p['precondition']['current'] = {'replicas':False}
        self.assertEqual(self.status(), 'PreconditionsUnverified')
        self.p['precondition']['current'] = {'replicas':0}
        self.packet['views'].append(dict(self.view, source={'tool':'get_deployment', 'name':'api'},
                                         rows=[], status='NotFound'))
        self.assertEqual(self.status(), 'PreconditionsUnverified')
        none = dict(version=1, diagnosisRef=self.packet['diagnosisRef'], action='NoAction', reason='No supported change.')
        self.assertEqual(evaluate(self.packet, none), ('NoAction', 'No supported change.'))

    def selector_proposal(self):
        self.p.update(action='UpdateServiceSelector', parameters={'selector':{'app':'api'}})
        self.p['verification'] = ['ReadyEndpoints', 'ItemLookup', 'UnaffectedHealth']
        self.p['target']['kind'] = 'Service'
        self.p['precondition']['current'] = {'selector':{'app':'other'}}
        self.view.update(source={'tool':'get_service','name':'api'}, rows=[dict(kind='Service', identity=self.identity,
                         selectorKeyCount=1, excludedSelectorCount=0, appSelector='other')])

    def pod_view(self, index, source, status='True', **fields):
        identity = dict(self.identity, name=source.get('name', 'api-pod-a'), app='api')
        pod = dict(kind='Pod', ownership='verified', identity=identity, deletionTimestamp=None,
                   conditions=[{'type':'Ready','status':status}])
        pod.update(fields)
        return dict(viewId=f'pod-{index}/0', ended=f'2026-12-05T21:00:00.000000{index}+00:00',
                    source=source, status='Success', rows=[pod])

    def test_service_selector_requires_a_ready_matching_pod(self):
        self.selector_proposal()
        self.assertEqual(self.status(), 'PreconditionsUnverified')
        self.packet['views'].append(self.pod_view(1, dict(tool='list_pods', app='api')))
        self.assertEqual(self.status(), 'PolicyAccepted')
        self.view['rows'][0]['excludedSelectorCount'] = 1
        self.assertEqual(self.status(), 'PreconditionsUnverified')

    def test_latest_verified_pod_readiness_by_collection_time(self):
        self.selector_proposal()
        inventory = self.pod_view(1, dict(tool='list_pods', app='api'))
        named = self.pod_view(2, dict(tool='get_pod', name='api-pod-a'), 'False')
        views = self.packet['views']
        views.extend([named, inventory])
        self.assertEqual(self.status(), 'PreconditionsUnverified')
        details = self.details
        denied = replay(self.packet, [json.dumps(self.p)])
        self.assertNotIn('Proposed verification', report(self.packet, details, denied))
        latest = self.pod_view(3, named['source'])
        views.append(latest)
        self.assertEqual(self.status(), 'PolicyAccepted')
        for fields in (dict(deletionTimestamp=latest['ended']), dict(ownership='unresolved'),
                       dict(conditions=[{'type':'Ready','status':'Unknown'}])):
            views[-1] = self.pod_view(3, named['source'], **fields)
            self.assertEqual(self.status(), 'PreconditionsUnverified')
        missing_timestamp = self.pod_view(3, named['source'])
        del missing_timestamp['rows'][0]['deletionTimestamp']
        views[-1] = missing_timestamp
        self.assertEqual(self.status(), 'PreconditionsUnverified')
        foreign = dict(self.identity, name='api-pod-a', namespaceProperty='foreign', app='api')
        views[-1] = self.pod_view(3, named['source'], identity=foreign)
        self.assertEqual(self.status(), 'PreconditionsUnverified')
        replacement = dict(self.identity, name='api-pod-a', uid='01010101-0101-4101-8101-010101010101', app='api')
        views[-1] = self.pod_view(3, named['source'], 'False', identity=replacement)
        self.assertEqual(self.status(), 'PreconditionsUnverified')
        views[-1] = self.pod_view(3, named['source'], identity=replacement)
        self.assertEqual(self.status(), 'PolicyAccepted')
        views.append(dict(named, ended=latest['ended']))
        self.assertEqual(self.status(), 'PreconditionsUnverified')

    def test_newer_pod_absence_and_partial_inventory(self):
        self.selector_proposal()
        inventory = self.pod_view(1, dict(tool='list_pods', app='api'))
        views = self.packet['views']
        views.append(inventory)
        latest = self.pod_view(2, inventory['source'])
        latest.update(rows=[], status='Partial')
        views.append(latest)
        self.assertEqual(self.status(), 'PolicyAccepted')
        latest['status'] = 'Success'
        latest['source'] = dict(tool='list_pods', app='api', cursor='next-page')
        self.assertEqual(self.status(), 'PolicyAccepted')
        latest['source'] = inventory['source']
        self.assertEqual(self.status(), 'PreconditionsUnverified')
        latest.update(source=dict(tool='get_pod', name='api-pod-a'), status='NotFound')
        self.assertEqual(self.status(), 'PreconditionsUnverified')

    def test_pod_page_lineage_uses_initial_snapshot(self):
        self.selector_proposal()
        root = self.pod_view(1, dict(tool='list_pods', app='api', cursor=None))
        root.update(rows=[], cursor='next', resourceVersion='snapshot-z', status='Partial')
        named = self.pod_view(2, dict(tool='get_pod', name='api-pod-a'), 'False')
        page = self.pod_view(3, dict(tool='list_pods', app='api', cursor='next'))
        page.update(cursor='last', resourceVersion='snapshot-z', status='Partial')
        last = self.pod_view(4, dict(tool='list_pods', app='api', cursor='last'))
        last.update(rows=[], resourceVersion='snapshot-z')
        views = self.packet['views']
        baseline = len(views)
        for pages in ([page], [page, last], [root, last]):
            views[baseline:] = pages
            self.assertEqual(self.status(), 'PreconditionsUnverified')
        views[baseline:] = [last, page, root]
        self.assertEqual(self.status(), 'PolicyAccepted')
        views.append(named)
        self.assertEqual(self.status(), 'PreconditionsUnverified')
        fresh = self.pod_view(5, named['source'])
        views.append(fresh)
        self.assertEqual(self.status(), 'PolicyAccepted')
        # A mismatched opaque identity cannot make the page usable on its own.
        views[baseline:] = [root, dict(page, resourceVersion='snapshot-a')]
        self.assertEqual(self.status(), 'PreconditionsUnverified')
        views[baseline:] = [root, dict(page, source=dict(page['source'], app=None))]
        self.assertEqual(self.status(), 'PreconditionsUnverified')

    def test_verification_minimum_on_both_paths_and_legacy_report(self):
        for source in ('diagnosed', 'ground-truth'):
            packet, details = inputs.load(source)
            proposal = json.loads((inputs.FIXTURES/f'{source}-reply.json').read_text())
            good = replay(packet, [json.dumps(proposal)])
            for missing in ('ReadyReplicas', 'ItemLookup', 'UnaffectedHealth'):
                bad = dict(proposal, verification=[check for check in proposal['verification'] if check != missing])
                result = replay(packet, [json.dumps(bad)])
                self.assertEqual(result['status'], 'InvalidProposal')
                self.assertIn(missing, result['reason'])
                self.assertNotIn('Proposed parameters', report(packet, details, result))
            incomplete = dict(proposal, verification=['UnaffectedHealth'])
            self.assertEqual(replay(packet, [json.dumps(incomplete)])['status'], 'InvalidProposal')
            old_result = dict(good, policyVersion=1, proposal=incomplete)
            text = report(packet, details, old_result)
            self.assertIn('InvalidProposal', text)
            self.assertNotIn('PolicyAccepted', text)
            self.assertNotIn('Proposed verification', text)
            corrected = replay(packet, [json.dumps(incomplete), json.dumps(proposal)])
            self.assertEqual([x['status'] for x in corrected['attempts']], ['InvalidProposal', 'PolicyAccepted'])
            text = report(packet, details, corrected)
            for field in ('confirm the proposed parameters', 'sample API item lookup', 'other workload',
                          'Recovery has not been verified'):
                self.assertIn(field, text)

    def test_readiness_and_configmap_reference(self):
        probe = dict(path='/other',port='8080',periodSeconds=3,failureThreshold=3)
        container = dict(name='api', readiness=probe, environment=[
            dict(name='BACKEND_BASE_URL',valueStatus='included',value='http://old.incident-lab.svc.cluster.local:8080')])
        self.view.update(source={'tool':'get_deployment','name':'api'}, rows=[self.view['rows'][0],container])
        self.p.update(action='UpdateReadinessProbe', parameters=dict(probe,container='api',path='/health/ready',port=8080))
        self.p['verification'] = ['LocalReadiness', 'ItemLookup', 'UnaffectedHealth']
        self.p['precondition']['current'] = dict(probe,container='api')
        self.assertEqual(self.status(), 'PolicyAccepted')
        self.p['parameters']['path'] = '/external-command'
        self.assertEqual(self.status(), 'DeniedByPolicy')
        key = 'BACKEND_BASE_URL'
        self.p.update(action='UpdateUpstreamConfiguration', parameters=dict(container='api',key=key,
                      setting=dict(configMap='api-config',key=key)))
        self.p['precondition']['current'] = dict(container='api',key=key,setting={'literal':container['environment'][0]['value']})
        self.assertEqual(self.status(), 'PreconditionsUnverified')
        self.packet['views'].append(dict(self.view, source={'tool':'get_config_map','name':'api-config'},
                                        rows=[dict(identity=dict(self.identity,name='api-config'), settings={key:ORIGIN})]))
        self.assertEqual(self.status(), 'PolicyAccepted')
        for setting, status in [({'literal':ORIGIN},'PolicyAccepted'), ({'literal':'https://external'},'DeniedByPolicy'),
                                ({'secret':'any'},'DeniedByPolicy')]:
            self.p['parameters']['setting'] = setting
            self.assertEqual(self.status(), status)
