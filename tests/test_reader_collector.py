"""Exercise the named resource and history requests used by live acceptance."""
import io
import json
import unittest
from unittest.mock import patch

from check_reader_smoke import validate
from verify_reader_scenario import collector


class ReaderCollectorTest(unittest.TestCase):
    @patch('verify_reader_scenario.select.select', return_value=([1], [], []))
    @patch('verify_reader_scenario.subprocess.Popen')
    def test_named_resource_and_historical_detail(self, popen, _select):
        proc = popen.return_value
        proc.stdin = io.StringIO()
        view = dict(status='Success', evidenceId='observation', cursor=None, nextOffset=1, rows=['summary'])
        proc.stdout = io.StringIO(json.dumps([view]) + '\n' + json.dumps([dict(view, nextOffset=None, rows=['detail'])]) + '\n')
        with collector() as read:
            self.assertEqual(read('get_pod', name='api-abc-123'), ['summary', 'detail'])
            requests = [json.loads(line) for line in proc.stdin.getvalue().splitlines()]
            self.assertEqual(requests, [[{'tool': 'get_pod', 'name': 'api-abc-123'}],
                                        [{'tool': 'get_evidence', 'evidenceId': 'observation', 'offset': 1}]])

    @patch('verify_reader_scenario.select.select', return_value=([1], [], []))
    @patch('verify_reader_scenario.subprocess.Popen')
    def test_named_read_must_match_inventory_uid(self, popen, _select):
        proc = popen.return_value
        proc.stdin = io.StringIO()
        proc.stdout = io.StringIO(json.dumps([dict(status='Success', cursor=None, targetIdentity=dict(uid='other'))]) + '\n')
        with collector() as read, self.assertRaisesRegex(RuntimeError, 'different Pod'):
            read('get_pod', name='backend-ab-cd', expected_uid='observed')

    @patch('builtins.print')
    def test_external_transport_limit_does_not_pass_in_cluster(self, _print):
        inventory = dict(status='Success', rows=[{'identity': {'name': name}} for name in ('api', 'backend')])
        service = dict(status='Success', source={'target': 'backend'},
                       rows=[{'statusCode': 200, 'body': {'status': 'ready'}}])
        pod = dict(status='Timeout', source={'target': 'backend-pod'}, rows=[{'target': {'freshConnection': True}, 'statusCode': None,
                             'failurePhase': 'beforeResponse', 'failureKind': 'interrupted'}])
        batch = [inventory, service, pod]
        validate(batch, external=True)
        with self.assertRaises(ValueError):
            validate(batch)
        pod['status'] = 'Forbidden'
        with self.assertRaises(ValueError):
            validate(batch, external=True)
