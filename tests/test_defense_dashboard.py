"""Rendering and custody regressions for the read-only dashboard."""
from pathlib import Path
import json
import runpy
import tempfile
import unittest

from recommendation import inputs, operator_report, planner

dashboard = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'scripts/defense-dashboard.py'))


class DefenseDashboardTests(unittest.TestCase):
    def test_denial_hides_operational_proposal(self):
        packet, meta = inputs.load('diagnosed')
        meta['exportSha256'] = 'fixture'
        receipt = dict(input=packet, admission=meta, planning=dict(
            status='DeniedByPolicy', reason='<denied>', policyVersion=4,
            diagnosisRef=packet['diagnosisRef'], model='gpt-6.2-sol', mode='Offline planning replay',
            proposal={'action': 'ScaleDeployment', 'parameters': {'replicas': 2}}))
        html = dashboard['advisory'](packet, meta, receipt)
        self.assertIn('DeniedByPolicy', html)
        self.assertIn('&lt;denied&gt;', html)
        self.assertNotIn('ScaleDeployment', html)
        self.assertNotIn('replicas', html)
        receipt['admission'] = {'exportSha256': 'other'}
        with self.assertRaises(ValueError):
            dashboard['advisory'](packet, meta, receipt)

    def test_trusted_session_awaits_export_and_rejects_symlink(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            html = dashboard['render'](None, folder)
            self.assertIn(b'Terminal export pending', html)
            self.assertIn(b'External session monitor', html)
            (folder / 'reader.stderr').write_text('[TOOL] probe_http(api) started\n'
                                                   '[RESULT] Unverified example\n'
                                                   '[TOOL] sk-exampleSecretToken\n')
            html = dashboard['render'](None, folder)
            self.assertIn(b'probe_http(api) started', html)
            self.assertIn(b'[redacted]', html)
            self.assertNotIn(b'sk-exampleSecretToken', html)
            self.assertNotIn(b'Unverified example', html)
            target = folder / 'other.json'
            target.write_bytes(b'{}')
            (folder / 'export.json').symlink_to(target)
            with self.assertRaises(ValueError):
                dashboard['render'](None, folder)

    def test_history_contains_frozen_diagnostic_runs(self):
        html = dashboard['historical'](dashboard['STATE'])
        self.assertIn('D1-S01-B1', html)
        self.assertIn('D2-S04-C1', html)
        self.assertEqual(html.count('<tr>'), 17)

    def test_no_action_exposes_reason_and_no_operational_checklist(self):
        packet, meta = inputs.load('diagnosed')
        meta['exportSha256'] = 'fixture'
        prepared = planner.replay(packet, ['{"intent":{"diagnosisRef":"' + packet['diagnosisRef']
            + '","action":"NoAction","reason":"Missing observed precondition"}}'], policy_version=4)
        receipt = dict(input=packet, admission=meta, planning=prepared)
        html = dashboard['advisory'](packet, meta, receipt)
        self.assertIn('NoAction', html)
        self.assertIn('Missing observed precondition', html)
        self.assertNotIn('Proposed verification', html)
        self.assertNotIn(operator_report.UNVERIFIED_LABEL, html)

    def test_rejected_intent_has_display_only_summary_in_both_surfaces(self):
        packet, meta = inputs.load('diagnosed')
        meta['exportSha256'] = 'fixture'
        intent = dict(diagnosisRef=packet['diagnosisRef'], action='ScaleDeployment', targetName='backend',
                      parameters={'replicas': 'unsafePatchValue'}, rationale='<script>sk-private-test-token</script>',
                      risk='kubectl patch deployment backend')
        envelope = {'intent': intent}

        def render(reply):
            result = planner.replay(packet, [reply], policy_version=4)
            receipt = dict(input=packet, admission=meta, planning=result)
            self.assertIsNone(result['proposal'])
            return (result, operator_report.markdown(packet, meta, result), dashboard['advisory'](packet, meta, receipt))

        result, *reports = render(json.dumps(envelope))
        self.assertEqual('InvalidProposal', result['status'])
        self.assertEqual(intent, result['intent'])
        for report in reports:
            for expected in (operator_report.UNVERIFIED_LABEL, operator_report.UNVERIFIED_WARNING,
                             'ScaleDeployment', 'Deployment/backend', result['reason']):
                self.assertIn(expected, report)
            for excluded in ('unsafePatchValue', 'sk-private-test-token', 'kubectl patch',
                             'Proposed recovery verification'):
                self.assertNotIn(excluded, report)

        for malformed in (json.dumps(dict(envelope, extra=True)), 'not JSON', '{"intent":{"action":"ScaleDeployment"}}'):
            _, *reports = render(malformed)
            for report in reports:
                self.assertNotIn(operator_report.UNVERIFIED_LABEL, report)

    def test_observed_http_error_is_distinct_from_tool_success(self):
        view = dict(viewId='evidence/0', evidenceId='evidence', source={'tool':'probe_http', 'target':'api'},
                    rows=[{'statusCode':502}], started='start', ended='end')
        event = dict(view, callId='call', status='Success', durationMs=15.0)
        html = dashboard['timeline']([{'type':'request', 'attempt':1, 'iteration':1}, event], [view])
        for expected in ('Iteration 1', 'Success', 'Observed HTTP 502', 'href="#E01"', 'id="E01"', 'Call ID'):
            self.assertIn(expected, html)

    def test_incomplete_and_missing_states(self):
        packet, meta = inputs.load('incomplete')
        self.assertIn('Admitted diagnosis unavailable', dashboard['diagnosis_view'](packet, meta, ''))
        self.assertTrue(all(value == 'Unavailable' for _, value in dashboard['accounting']({}, [])))
        with tempfile.TemporaryDirectory() as work:
            missing = Path(work)
            self.assertNotIn('Open staged replay', dashboard['historical'](missing))
            with self.assertRaises(FileNotFoundError):
                dashboard['render'](missing, None)
            (missing / 'reader-process.json').write_text('{"status":"HostTimeout"}')
            self.assertIn(b'Reader host timeout', dashboard['render'](dashboard['STATE'], missing))

    def test_only_fixed_views_and_allowlisted_slots_route(self):
        self.assertEqual(dashboard['route']('/replay/D1-S01-B1/investigation'), ('investigation', 'D1-S01-B1'))
        self.assertEqual(dashboard['route']('/replay/defense'), ('overview', 'defense'))
        for path in ('/?path=kubeconfig', '/replay/S09', '/replay/../recommendation',
                     '/replay/D1-S01-B1/../history', '/launch', '/recover'):
            self.assertIsNone(dashboard['route'](path))

    def test_candidate_prompt_preserves_packet_and_schema(self):
        packet, _ = inputs.load('diagnosed')
        options = dict(policy_version=4, provider='openai', model='gpt-6.2-sol')
        historical = planner.request(packet, **options)
        revised = planner.request(packet, engineering=True, **options)
        self.assertEqual(historical['messages'][1], revised['messages'][1])
        self.assertEqual(historical['response_format'], revised['response_format'])
        self.assertTrue(revised['messages'][0]['content'].startswith(historical['messages'][0]['content']))
        for phrase in ('connection interruption', 'unready or terminating', 'container startup'):
            self.assertIn(phrase, revised['messages'][0]['content'])
