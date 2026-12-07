"""Rendering and custody regressions for the read-only dashboard."""
from pathlib import Path
import runpy
import tempfile
import unittest

from recommendation import inputs, planner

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
            self.assertNotIn(b'Offline replay', html)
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
        html = dashboard['historical']()
        self.assertIn('D1-S01-B1', html)
        self.assertIn('D2-S04-C1', html)
        self.assertEqual(html.count('<tr>'), 17)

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
