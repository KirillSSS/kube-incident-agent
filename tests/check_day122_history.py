"""Recheck the sealed S02 journal prefix and candidate finalization forecasts."""
import base64
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from recommendation import inputs
import shared_capacity
from replay_post_evaluation import manifest


def main():
    root = Path.home() / '.local/state/kube-incident-agent/day119'
    cases = ('D1-S02-B1', 'D2-S02-B1', 'D1-S02-C1', 'D2-S02-C1')
    original = shared_capacity.withhold
    expectations = unittest.TestCase()
    for slot in cases:
        manifest(root / slot)
        session = root / slot / 'session'
        export = session / 'export.json'
        results = []

        def forecast(start, base, tools, *limits):
            withheld = original(start, base, tools, *limits)
            if withheld:
                revised = original(dict(start, viewBudgetVersion=1), base, tools, *limits)
                templates = [tool for tool in tools if tool['tool'] == 'get_deployment'
                             and tool.get('section') == 'containers']
                if slot.endswith('B1'):
                    expectations.assertEqual(len(templates), 1)
                    expectations.assertEqual(limits[0], start['dispatchLimit'] - 1)
                    expectations.assertFalse(original(start, base, templates, *limits))
                results.append(revised)
            return withheld

        with patch.object(shared_capacity, 'withhold', forecast):
            inputs.load_export(export, (session / 'export.sha256').read_text().strip())
        expectations.assertEqual(results, [False])
        receipt = inputs.parse_json(export.read_bytes())
        records = [inputs.parse_json(line) for line in base64.b64decode(receipt['journal']).splitlines()]
        for record in records:
            if record.get('type') != 'request':
                continue
            messages = inputs.parse_json(record['body'])['messages']
            context = inputs.parse_json(messages[1]['content'])
            expectations.assertEqual(set(context['incident']), {'schemaVersion', 'incidentId', 'namespace', 'symptom'})
            expectations.assertEqual(context['incident']['symptom'], 'Item lookup request failed')
            for hidden in ('S02', 'expectedAction', 'groundTruth'):
                expectations.assertNotIn(hidden, record['body'])
        print(f'{slot}: sealed journal verified. Candidate summary bounds admit the full historical batch at its recorded prefix.')


if __name__ == '__main__':
    main()
