"""Challenge the live acceptance verifier with contradictory reader observations."""
from contextlib import nullcontext
from copy import deepcopy
import unittest
from unittest.mock import patch

from verify_reader_scenario import timestamp, verify


class ReaderScenarioTest(unittest.TestCase):
    host = 'catalog-upstream-unavailable.incident-lab.svc.cluster.local'
    since = '2026-01-01T00:00:00Z'
    begin = '2026-01-01T00:01:00Z'
    end = '2026-01-01T00:02:00Z'

    def evidence(self, scenario):
        api = dict(name='api-ab-cd', uid='new' if scenario == 'S04' else 'api', app='api')
        backend = dict(name='backend-ab-cd', uid='new' if scenario == 'S02' else 'backend', app='backend',
                       creationTimestamp=self.begin)
        def pod(ident, ready):
            return dict(identity=ident, ownership='verified', phase='Running', conditions=[dict(type='Ready', status=ready)])
        pods = [pod(api, 'True')]
        if scenario != 'S01':
            pods.append(pod(backend, 'False' if scenario == 'S02' else 'True'))
        return {
            'list_pods': pods, 'get_service_endpoints': [],
            'api/item': [dict(statusCode=502, body=dict(code='UPSTREAM_UNAVAILABLE', requestId='r'), target=dict(requestId='r'))],
            'api/ready': [dict(statusCode=200)],
            'get_deployment': [dict(desired=0, actual=None, observedGeneration=3, identity=dict(generation=3))],
            'get_pod': [dict(readiness=dict(path='/readiness-missing'),
                             environment=[dict(name='BACKEND_BASE_URL', source='literal', value=f'http://{self.host}.:8080')])],
            'get_events': [dict(reason='Unhealthy', message='Readiness probe failed: HTTP probe failed with statuscode: 404',
                                involvedUid=backend['uid'], involvedName=backend['name'], involvedNamespace='incident-lab',
                                involvedKind='Pod', reporter='kubelet', lastTimestamp=self.begin, observedAt=self.begin)],
            'backend-pod/item': [dict(statusCode=200, body=dict(id='item-1', name='Item One', priceCents=1250, available=True))],
            'get_service': [dict(appSelector='unavailable-backend', selectorKeyCount=1, identity=dict(uid='svc'))],
            'backend/item': [dict(target=dict(freshConnection=True, identity=dict(uid='svc', name='backend')), statusCode=None,
                                  failurePhase='beforeResponse', failureKind='transportError')],
            'get_container_logs': [dict(attribution='verified', previous=False, container='api', containerId='api-container'),
                                   dict(fields=dict(timestamp=self.begin, service='api', requestId='r', operation='backend_lookup',
                                                    errorCategory='dns', upstreamHost=self.host + '.'))]
        }

    def assess(self, scenario, evidence, **window):
        def read(tool, *, with_view=False, **args):
            key = '/'.join((args['target'], args['endpoint'])) if tool == 'probe_http' else tool
            rows = evidence[key]
            view = dict(started=self.begin, ended=self.end)
            view.update(window)
            return (rows, view) if with_view else rows

        with patch('verify_reader_scenario.collector', return_value=nullcontext(read)), patch('verify_reader_scenario.time.sleep'):
            verify(scenario, timestamp(self.since), {'backend': 'backend', 'api': 'api'})

    def test_four_accepted_observations(self):
        for scenario in ('S01', 'S02', 'S03', 'S04'):
            with self.subTest(scenario=scenario):
                self.assess(scenario, self.evidence(scenario))

    def test_endpoint_ready_default(self):
        fixture = self.evidence('S01')
        for condition in ({}, {'conditions': {}}, {'conditions': None}, {'conditions': {'ready': None}},
                          {'conditions': {'ready': True}}):
            fixture['get_service_endpoints'] = [dict(endpointCount=1), dict(target=None, **condition)]
            with self.subTest(condition=condition), self.assertRaisesRegex(RuntimeError, 'ready endpoint'):
                self.assess('S01', fixture)
        fixture['get_service_endpoints'][1]['conditions'] = {'ready': False}
        self.assess('S01', fixture)

    def test_s02_needs_explicit_false(self):
        for conditions in (None, [], [dict(type='Ready', status='Unknown')], [dict(type='ContainersReady', status='False')]):
            fixture = self.evidence('S02')
            fixture['list_pods'][1]['conditions'] = conditions
            with self.subTest(conditions=conditions), self.assertRaisesRegex(RuntimeError, 'readiness configuration'):
                self.assess('S02', fixture)

    def test_s02_requires_attributed_fresh_kubelet_readiness_event(self):
        fixture = self.evidence('S02')
        for change in (dict(message='Liveness probe failed: HTTP probe failed with statuscode: 404'),
                       dict(message='Readiness probe failed: HTTP probe failed with statuscode: 503'),
                       dict(reporter='default-scheduler'), dict(involvedUid='backend'), dict(involvedKind='Deployment'),
                       dict(involvedName='backend-other'), dict(involvedNamespace='other'), dict(lastTimestamp=self.since),
                       dict(series=dict(lastObservedTime='2026-01-01T00:02:00.000000001Z')),
                       dict(lastTimestamp='invalid'), dict(lastTimestamp=None), dict(observedAt=self.since)):
            bad = deepcopy(fixture)
            bad['get_events'][0].update(change)
            with self.subTest(change=change), self.assertRaisesRegex(RuntimeError, 'Fresh Pod readiness Event'):
                self.assess('S02', bad)

    def test_reversed_and_future_observations(self):
        for window in (dict(started=self.end, ended=self.begin), dict(ended='2999-01-01T00:00:00Z')):
            with self.subTest(window=window), self.assertRaisesRegex(RuntimeError, 'observation window'):
                self.assess('S02', self.evidence('S02'), **window)

    def test_s03_post_headers_and_ambiguous_timeout(self):
        for change in (dict(statusCode=200, failurePhase='responseBody'), dict(statusCode=503),
                       dict(failurePhase=None), dict(failureKind=None), dict(target=dict(freshConnection=False)),
                       dict(target=dict(freshConnection=True, identity=dict(uid='other', name='backend')))):
            fixture = self.evidence('S03')
            fixture['backend/item'][0].update(change)
            with self.subTest(change=change), self.assertRaisesRegex(RuntimeError, 'connection failure'):
                self.assess('S03', fixture)

    def test_s04_hostname_correlation_attribution_and_time(self):
        for change in (dict(upstreamHost='other.incident-lab.svc.cluster.local'), dict(requestId='unrelated'),
                       dict(timestamp=self.since), dict(timestamp='2999-01-01T00:00:00Z'), dict(service='backend')):
            fixture = self.evidence('S04')
            fixture['get_container_logs'][1]['fields'].update(change)
            with self.subTest(change=change), self.assertRaisesRegex(RuntimeError, 'correlated upstream failure'):
                self.assess('S04', fixture)
        fixture = self.evidence('S04')
        fixture['get_container_logs'][0]['attribution'] = 'unverified'
        with self.assertRaisesRegex(RuntimeError, 'correlated upstream failure'):
            self.assess('S04', fixture)
        fixture['get_pod'][0]['environment'][0]['value'] = f'http://other-{self.host}:8080'
        with self.assertRaisesRegex(RuntimeError, 'Effective API origin'):
            self.assess('S04', fixture)
