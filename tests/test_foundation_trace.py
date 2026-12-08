"""Contract boundaries and digest-resealed mutations of actual .NET writer output."""
import base64
import copy
import hashlib
import json
import sys
import unittest

from foundation_trace import (PRIMARY, ALTERNATIVE, canonical, event_registrations, instant, observation_identity,
                              pod_handles, typed_assertions, validate_decision, validate_tool, verified_normalized_diagnosis)
from verify_first_investigation import parse_json, require, trace

NS = 'incident-lab'
UID = 'c90d52e9-c7c5-430d-8e02-b9f467ab8e68'
OTHER_UID = 'b734b557-f779-4a14-9431-e4432c42ef5e'


class GroundingTests(unittest.TestCase):
    def test_scoped_normalization_and_missing_data(self):
        view = dict(viewId='slice/0', status='Partial', cursor='more', source=dict(tool='get_service_endpoints', name='backend'),
                    rows=[dict(kind='EndpointSlice', identity=dict(name='backend-slice', namespaceProperty=NS, uid=UID),
                               endpointCount=0, endpointsWereNil=True)])
        assertion = dict(viewId=view['viewId'], row=0, subject=dict(kind='EndpointSlice', name='backend-slice',
                         namespace=NS, uid=UID), field='EndpointSliceEndpointCount', value=0)
        self.assertTrue(typed_assertions([assertion], [view], NS))
        self.assertTrue(typed_assertions([assertion], [view, copy.deepcopy(view)], NS))
        self.assertFalse(typed_assertions([dict(assertion, value=False)], [view], NS))
        self.assertFalse(typed_assertions([dict(assertion, row=1)], [view], NS))
        self.assertFalse(typed_assertions([dict(assertion, viewId='unseen/0')], [view], NS))
        self.assertFalse(typed_assertions([assertion], [dict(view, status='Unavailable')], NS))
        self.assertFalse(typed_assertions([assertion], [dict(view, rows=[])], NS))
        for value in (None, 1):
            altered = dict(view, rows=[dict(view['rows'][0], endpointCount=value)])
            self.assertFalse(typed_assertions([assertion], [altered], NS))
            self.assertFalse(typed_assertions([assertion], [view, altered], NS))
        self.assertFalse(typed_assertions(None, [view], NS))

    def test_foreign_endpoint_reference_cannot_verify_a_root(self):
        pod = dict(kind='Pod', name='backend-a1-b2', uid=UID)
        view = dict(viewId='slice/0', targetIdentity=None, source=dict(tool='get_service_endpoints'),
                    rows=[dict(target=dict(pod, namespaceProperty=NS))])
        diagnosis = dict(rootCauseEntity=dict(pod, namespace=NS), observedSymptom='Unknown', faultCategory='Unknown',
                         causalMechanism='Tentative mechanism', factualClaims=[], alternativeHypotheses=[], limitations=[])
        decision = dict(schemaVersion=1, intent='Finalize', toolRequests=[], limitations=[], diagnosis=diagnosis)
        validate_decision(decision, 'Finalize', [view], NS)
        for namespace in ('another-namespace', None):
            view['rows'][0]['target']['namespaceProperty'] = namespace
            with self.assertRaisesRegex(ValueError, 'unseen or out-of-scope root'):
                validate_decision(decision, 'Finalize', [view], NS)

    def test_fragmented_named_observation_retains_binding(self):
        pod = dict(name='backend-a1-b2', uid=UID, namespaceProperty=NS)
        event = dict(namespace=NS, status='Partial', operations={'httpProbes': 0},
                     rows=[dict(row=0, path='/identity', value=pod), dict(name='backend', environment=[])])
        tool = dict(tool='get_pod', name=pod['name'])
        observation_identity(event, tool, pod)
        event['rows'][1]['identity'] = dict(pod, uid=OTHER_UID)
        with self.assertRaisesRegex(ValueError, 'extra resource identity'):
            observation_identity(event, tool, pod)

    def test_registration_is_distinct_from_visibility(self):
        identity = dict(name='backend-a1-b2', uid=UID, namespaceProperty=NS)
        tool = dict(tool='list_pods', app=None, cursor=None)
        event = dict(namespace=NS, status='Partial', rows=[dict(ownership='unresolved', identity=identity)],
                     eventSubjectsAdded={}, operations=dict(kubernetesRequests=2, httpProbes=0))
        view = dict(source=tool, targetIdentity=None, rows=event['rows'])
        request = dict(tool='get_events', podUid=UID, seconds=600, cursor=None)
        registry = {}
        event_registrations(event, tool, registry, hardened=True)
        with self.assertRaisesRegex(ValueError, 'not registered before admission'):
            validate_tool(request, [view], {}, {}, registry)
        with self.assertRaisesRegex(ValueError, 'conflicts with its collection'):
            event_registrations(dict(event, eventSubjectsAdded={UID: identity['name']}), tool, registry, hardened=True)
        complete = dict(event, rows=[dict(kind='Pod', ownership='verified', identity=identity)],
                        eventSubjectsAdded={UID: identity['name']}, operations=dict(kubernetesRequests=3, httpProbes=0))
        event_registrations(complete, tool, registry, hardened=True)
        validate_tool(request, [view], {}, {}, registry)  # A later unresolved read does not revoke a binding.
        with self.assertRaisesRegex(ValueError, 'unbound event subject'):
            validate_tool(request, [], {}, {}, registry)
        with self.assertRaisesRegex(ValueError, 'conflicts with its collection'):
            event_registrations(complete, tool, registry, hardened=True)

    def test_partial_read_can_register_before_projection(self):
        name = 'backend-a1-b2'
        tool = dict(tool='probe_http', target='backend-pod', name=name, uid=UID, endpoint='ready')
        registry = {}
        event = dict(namespace=NS, status='Forbidden', rows=[], eventSubjectsAdded={UID: name},
                     limitation='Target identity or destination outside approved scope',
                     operations=dict(kubernetesRequests=3, httpProbes=0))
        event_registrations(event, tool, registry, hardened=True)
        self.assertEqual(registry, {UID: name})
        with self.assertRaisesRegex(ValueError, 'source'):
            event_registrations(event, dict(tool, target='backend'), {}, hardened=True)

    def test_registration_requires_an_ownership_compatible_exit(self):
        name = 'backend-a1-b2'
        tool = dict(tool='get_container_logs', name=name, uid=UID, container='backend', previous=False)
        attempt = dict(namespace=NS, status='NotFound', rows=[], eventSubjectsAdded={UID: name},
                       limitation='Collection did not complete', operations=dict(kubernetesRequests=1, httpProbes=0))
        for status in ('NotFound', 'Forbidden', 'Unavailable', 'Timeout', 'Partial', 'Cancelled'):
            with self.subTest(status=status), self.assertRaisesRegex(ValueError, 'registration conflicts'):
                event_registrations(dict(attempt, status=status), tool, {}, hardened=True)
        late = dict(attempt, status='Partial', operations=dict(kubernetesRequests=4, httpProbes=0), rows=[dict(
            identity=dict(name=name, uid=UID, namespaceProperty=NS), container='backend', previous=False,
            attribution='unverified', failureSource='pods/log', failureStatus='NotFound')])
        registered = {}
        event_registrations(late, tool, registered, hardened=True)
        self.assertEqual(registered, {UID: name})
        with self.assertRaisesRegex(ValueError, 'proof contradicts'):
            event_registrations(dict(late, status='NotFound'), tool, {}, hardened=True)
        late['rows'][0]['failureSource'] = 'ReplicaSet'
        with self.assertRaisesRegex(ValueError, 'registration conflicts'):
            event_registrations(late, tool, {}, hardened=True)

    def test_registration_counts_follow_named_operation_stages(self):
        name = 'backend-a1-b2'
        identity = dict(name=name, uid=UID, namespaceProperty=NS)
        tool = dict(tool='get_container_logs', name=name, uid=UID, container='backend', previous=False)
        header = dict(identity=identity, container='backend', previous=False)
        for stage, failure, expected in (
                ('Pod.containerStatuses', 'Partial', (3,)),
                ('pods/log', 'NotFound', (4,)),
                ('pods/log', 'Timeout', (3, 4)),
                ('Pod after log read', 'Timeout', (4, 5)),
                ('Pod after log read', 'Unavailable', (5,))):
            row = dict(header, attribution='unverified', failureSource=stage, failureStatus=failure)
            for counted in range(7):
                with self.subTest(stage=stage, counted=counted):
                    event = dict(namespace=NS, status='Partial', rows=[row], eventSubjectsAdded={UID: name},
                                 operations=dict(kubernetesRequests=counted, httpProbes=0))
                    if counted in expected:
                        event_registrations(event, tool, {}, hardened=True)
                    else:
                        with self.assertRaisesRegex(ValueError, 'contradicts request accounting'):
                            event_registrations(event, tool, {}, hardened=True)

    def test_inventory_charges_visible_ownership_even_for_previously_registered_uid(self):
        name, other = 'backend-a1-b2', 'backend-c3-d4'
        tool = dict(tool='list_pods', app='backend')
        rows = [dict(kind='Pod', ownership='verified', identity=dict(name=name, uid=UID, namespaceProperty=NS)),
                dict(ownership='unresolved', identity=dict(name=other, uid=OTHER_UID, namespaceProperty=NS),
                     failureSource='ReplicaSet', failureStatus='NotFound')]
        event = dict(namespace=NS, status='Partial', rows=rows, eventSubjectsAdded={},
                     limitation='Pod ownership could not be confirmed for every inventory member',
                     operations=dict(kubernetesRequests=4, httpProbes=0))
        event_registrations(event, tool, {UID: name}, hardened=True)
        for counted in (0, 3):
            with self.assertRaisesRegex(ValueError, 'contradicts request accounting'):
                event_registrations(dict(event, operations=dict(kubernetesRequests=counted, httpProbes=0)),
                                    tool, {UID: name}, hardened=True)
        # A partial page can also have an unretained, out-of-scope ownership check.
        event_registrations(dict(event, operations=dict(kubernetesRequests=6, httpProbes=0)),
                            tool, {UID: name}, hardened=True)
        complete = dict(event, rows=rows[:1], limitation='Additional Kubernetes page available',
                        operations=dict(kubernetesRequests=3, httpProbes=0))
        event_registrations(complete, tool, {UID: name}, hardened=True)
        with self.assertRaisesRegex(ValueError, 'contradicts request accounting'):
            event_registrations(dict(complete, operations=dict(kubernetesRequests=4, httpProbes=0)),
                                tool, {UID: name}, hardened=True)

    def test_hidden_registration_requires_compatible_bounds_and_uid(self):
        name = 'backend-a1-b2'
        log = dict(tool='get_container_logs', name=name, uid=UID)
        probe = dict(tool='probe_http', target='backend-pod', name=name, uid=UID)
        pod = dict(tool='get_pod', name=name)
        inventory = dict(tool='list_pods', app='backend')
        capped = dict(namespace=NS, status='Partial', rows=[], eventSubjectsAdded={UID: name},
                      limitation='OperationLimit', operations=dict(kubernetesRequests=3, httpProbes=0))
        for tool in (log, probe, inventory):
            with self.subTest(tool=tool['tool']):
                registry = {}
                event_registrations(capped, tool, registry, hardened=True, operations_exhausted=True)
                self.assertEqual(registry, {UID: name})
                with self.assertRaisesRegex(ValueError, 'registration conflicts'):
                    event_registrations(capped, tool, {}, hardened=True)
                early = dict(capped, operations=dict(kubernetesRequests=2, httpProbes=0))
                with self.assertRaisesRegex(ValueError, 'registration conflicts'):
                    event_registrations(early, tool, {}, hardened=True, operations_exhausted=True)
        with self.assertRaisesRegex(ValueError, 'registration conflicts'):
            event_registrations(capped, pod, {}, hardened=True, operations_exhausted=True)
        hidden = dict(capped, limitation='Additional Kubernetes page available. Collection storage bound omitted records')
        for tool in (inventory, pod):
            registry = {}
            event_registrations(hidden, tool, registry, hardened=True)
            self.assertEqual(registry, {UID: name})
        with self.assertRaisesRegex(ValueError, 'registration conflicts'):
            event_registrations(hidden, pod, {}, hardened=True, bound_pod={'uid': OTHER_UID})
        with self.assertRaisesRegex(ValueError, 'registration conflicts'):
            event_registrations(dict(hidden, status='NotFound'), inventory, {}, hardened=True)

    def test_timestamp_comparison_preserves_dotnet_ticks(self):
        at = instant('2026-12-04T10:00:00.1234567+00:00')
        self.assertEqual(at, instant('2026-12-04T11:00:00.1234567+01:00'))
        self.assertLess(instant('2026-12-04T10:00:00.1234566Z'), at)


def repack(records):
    lines = [json.dumps(record, separators=(',', ':')).encode() + b'\n' for record in records]
    result = records[-1]['result']
    result['traceSha256'] = hashlib.sha256(b''.join(lines[:-1])).hexdigest()
    lines[-1] = json.dumps(records[-1], separators=(',', ':')).encode() + b'\n'
    return b''.join(lines), result


def edit_requests(records, change):
    for record in records:
        if record.get('type') != 'request':
            continue
        body = parse_json(record['body'])
        context = parse_json(body['messages'][1]['content'])
        if not change(body, context, record):
            continue
        body['messages'][1]['content'] = canonical(context)
        record['body'] = canonical(body)
        body['messages'][1]['content'] = ''
        prefix = len(canonical(body).encode()) if body['model'] == PRIMARY else 0
        record['estimate'] = 64 + (prefix + 2) // 3 + (len(record['body'].encode()) - prefix + 1) // 2


def wrong_bound_uid(records, tag):
    observation = next(r for r in records if r.get('source', {}).get('tool') == tag)
    row = observation['rows'][0]
    row.get('target', row)['identity']['uid'] = OTHER_UID
    eid = observation['evidenceId']

    def change(_, context, __):
        applicable = [v for v in context['views'] if v['evidenceId'] == eid]
        for view in applicable:
            row = view['rows'][0]
            row.get('target', row)['identity']['uid'] = OTHER_UID
            view['targetIdentity']['uid'] = OTHER_UID
        if applicable:
            context['podHandles'] = pod_handles(records[0]['sessionId'], context['views'], NS)
        return bool(applicable)
    edit_requests(records, change)


def without_assertion_schema(records):
    def change(body, _, __):
        branches = body['response_format']['json_schema']['schema']['properties']['decision']['anyOf']
        for branch in branches:
            branch['properties'].pop('assertions')
            branch['required'].remove('assertions')
        return True
    edit_requests(records, change)


def invalid_typed_value(records):
    next(r for r in records if r.get('type') == 'terminalDecision')['assertions'][0]['value'] = 999


def invalid_root(records):
    next(r for r in records if r.get('type') == 'terminalDecision')['decision']['diagnosis']['rootCauseEntity']['uid'] = OTHER_UID
    records[-1]['result']['rootCauseEntity']['uid'] = OTHER_UID


def wrong_history(records):
    retrieval = next(r for r in records if 'originalCallId' in r)
    retrieval['originalCallId'] = OTHER_UID


def wrong_history_cost(records):
    retrieval = next(r for r in records if 'originalCallId' in r)
    retrieval['operations']['evidenceRetrievals'] = 0


def wrong_event_subject(records):
    observation = next(r for r in records if r.get('source', {}).get('tool') == 'get_events')
    for event in records:
        if event.get('type') == 'proposedTools':
            for key in ('submitted', 'decision'):
                for item in event[key]['toolRequests']:
                    if item['request']['tool'] == 'get_events':
                        item['request']['podUid'] = OTHER_UID
        if event.get('callId') == observation['callId'] and event.get('type') == 'toolStart':
            event['tool']['podUid'] = OTHER_UID
    observation['source']['podUid'] = observation['execution']['tool']['podUid'] = OTHER_UID
    observation['rows'][0].update(involvedUid=OTHER_UID, involvedName='backend-c3-d4')


def wrong_registration(records):
    observation = next(r for r in records if r.get('source', {}).get('tool') == 'list_pods')
    observation['eventSubjectsAdded'][OTHER_UID] = 'backend-c3-d4'


def pre_ownership_log_failure(records, status, limitation, kube_requests):
    observation = next(r for r in records if r.get('source', {}).get('tool') == 'get_container_logs')
    offset = observation['operations']['kubernetesRequests'] - kube_requests
    observation['operations']['kubernetesRequests'] = kube_requests
    observation.update(status=status, rows=[], limitation=limitation, resourceVersion=None)

    def change(_, context, __):
        for view in context['views']:
            if view['evidenceId'] == observation['evidenceId']:
                view.update(status=status, rows=[], limitation=limitation, resourceVersion=None,
                            targetIdentity=None, totalStoredRows=0, nextOffset=None)
                context['remainingOperations'] += offset
                return True
        return False
    edit_requests(records, change)


def wrong_registration_cost(records, tag, kube_requests):
    observation = next(r for r in records if r.get('source', {}).get('tool') == tag)
    adjustment = observation['operations']['kubernetesRequests'] - kube_requests
    observation['operations']['kubernetesRequests'] = kube_requests

    def change(_, context, __):
        if any(view['evidenceId'] == observation['evidenceId'] for view in context['views']):
            context['remainingOperations'] += adjustment
            return True
        return False
    edit_requests(records, change)


def continue_after_cancelled_log(records):
    log_read = next(r for r in records if r.get('source', {}).get('tool') == 'get_container_logs')
    log_read['status'] = 'Cancelled'


def verify_version_boundary(records, incident):
    archived = copy.deepcopy(records)
    archived[0].pop('evidenceJournalVersion')
    for event in archived:
        event.pop('eventSubjectsAdded', None)
        event.pop('time', None)
    journal, receipt = repack(archived)
    if 'budgetVersion' in archived[0]:
        with unittest.TestCase().assertRaisesRegex(ValueError, 'unsupported investigation budget version'):
            trace(journal, incident, receipt, foundation=True)
    else:
        trace(journal, incident, receipt, foundation=True)
    with unittest.TestCase().assertRaisesRegex(ValueError, 'requires evidence journal version 2'):
        verified_normalized_diagnosis(journal, incident, receipt)
    rejected = 1
    for version in (1, 2.0, '2'):
        archived[0]['evidenceJournalVersion'] = version
        journal, receipt = repack(archived)
        with unittest.TestCase().assertRaisesRegex(ValueError, 'requires evidence journal version 2'):
            verified_normalized_diagnosis(journal, incident, receipt)
        rejected += 1
    for field in ('time', 'eventSubjectsAdded'):
        incomplete = copy.deepcopy(records)
        next(r for r in incomplete if field in r).pop(field)
        journal, receipt = repack(incomplete)
        with unittest.TestCase().assertRaisesRegex(ValueError, 'malformed Foundation artifact'):
            verified_normalized_diagnosis(journal, incident, receipt)
        rejected += 1
    return rejected


def forged_history_registration(records):
    retrieval = next(r for r in records if 'originalCallId' in r)
    retrieval['eventSubjectsAdded'] = {OTHER_UID: 'backend-c3-d4'}


def wrong_event_time(records):
    observation = next(r for r in records if r.get('source', {}).get('tool') == 'get_events')
    observation['rows'][0]['observedAt'] = '2099-12-04T00:00:00Z'


def future_execution(records, history=False):
    observation = next(r for r in records if ('originalCallId' in r if history
                       else r.get('source', {}).get('tool') == 'list_workloads'))
    execution = observation['execution']
    future = '2099-12-04T00:00:00Z'
    execution.update(started=future, ended=future)
    next(r for r in records if r.get('type') == 'toolStart' and r['callId'] == execution['callId'])['started'] = future
    if not history:
        observation.update(started=future, ended=future)

        def change(_, context, __):
            for view in context['views']:
                if view['evidenceId'] == observation['evidenceId']:
                    view.update(started=future, ended=future)
            return True
        edit_requests(records, change)


def premature_request(records):
    next(r for r in reversed(records) if r.get('type') == 'request')['time'] = records[0]['started']


def transport_failure(records):
    request = next(r for r in records if r.get('type') == 'request')
    response = next(r for r in records if r.get('type') == 'response')
    require(request['type'] == 'request' and response['type'] == 'response', 'missing transport test setup')
    for key in set(response) - {'iteration', 'attempt', 'time', 'durationMs'}:
        del response[key]
    response.update(type='attemptFailure', reservedInput=request['estimate'], reservedOutput=records[0]['maxCompletion'])
    if records[0].get('reliabilityVersion') == 2:
        response['reason'] = 'ProviderTransportOrEnvelope'
    records[-1]['result']['terminationReason'] = 'ProviderTransportOrEnvelope'
    return response


def wrong_binding(records):
    next(r for r in records if r.get('bindings'))['bindings'][0]['pod']['uid'] = OTHER_UID


def wrong_probe_cost(records):
    observation = next(r for r in records if r.get('source', {}).get('tool') == 'probe_http')
    observation['operations']['httpProbes'] = 0


def wrong_correction(records):
    def change(_, context, __):
        if not context['feedback']:
            return False
        context['feedback'] = 'An unrelated instruction'
        return True
    edit_requests(records, change)


def check_writer_fixtures(lines):
    expected = {(model, mode) for model in (PRIMARY, ALTERNATIVE) for mode in
                ('handles', 'history', 'abstain', 'provider-failed', 'overrun', 'correction-limit', 'cancelled')}
    accepted = rejected = 0
    for line in lines:
        fixture = parse_json(line)
        raw = base64.b64decode(fixture['journal'], validate=True)
        incident, result = fixture['incident'], fixture['result']
        trace(raw, incident, result, foundation=True)
        records = [parse_json(line) for line in raw.splitlines()]
        model, mode = records[0]['model'], fixture['mode']
        expected.remove((model, mode))
        accepted += 1

        if mode == 'history':
            normalized = verified_normalized_diagnosis(raw, incident, result)
            require(canonical(normalized) == canonical({
                'schemaVersion': 1,
                'diagnosis': {key: result[key] for key in ('rootCauseEntity', 'faultCategory', 'causalMechanism')},
                'sessionId': result['sessionId'], 'incidentId': incident['incidentId'], 'traceSha256': result['traceSha256'],
            }), 'normalized receipt differs from the planner input contract')
            rejected += verify_version_boundary(records, incident)
            if 'budgetVersion' in records[0]:
                for patch, reason in (({'budgetVersion': 2.0}, 'unsupported investigation budget version'),
                                      ({'maxCompletion': 2000}, 'unexpected Foundation completion limit')):
                    altered = copy.deepcopy(records)
                    altered[0].update(patch)
                    sealed, receipt = repack(altered)
                    with unittest.TestCase().assertRaisesRegex(ValueError, reason):
                        verified_normalized_diagnosis(sealed, incident, receipt)
                    rejected += 1
            mutants = [(wrong_history, 'unbound history'), (wrong_history_cost, 'historical read changed scope'),
                       (wrong_event_subject, 'event subject was not registered before admission'),
                       (wrong_registration, 'event registration conflicts'),
                       (continue_after_cancelled_log, 'journal continued after a cancelled collection'),
                       (forged_history_registration, 'historical read changed scope'),
                       (wrong_event_time, 'event time outside query bounds'),
                       (future_execution, 'tool start outside causal order'),
                       (lambda entries: future_execution(entries, history=True), 'tool start outside causal order'),
                       (premature_request, 'decision timestamp outside causal order'),
                       (invalid_root, 'unseen or out-of-scope root'), (invalid_typed_value, 'invalid terminal typed assertion'),
                       (wrong_correction, 'correction feedback' if model == ALTERNATIVE else 'missing provider generation')]
            for status, limitation, calls in (
                    ('NotFound', 'Collection did not complete', 1),
                    ('Forbidden', 'Target identity or destination outside approved scope', 1),
                    ('Partial', 'OperationLimit', 2)):
                mutants.append((lambda entries, s=status, l=limitation, c=calls:
                                pre_ownership_log_failure(entries, s, l, c), 'event registration conflicts'))
            for tag, count in (('list_pods', 3), ('get_container_logs', 0),
                               ('get_container_logs', 3), ('get_container_logs', 5)):
                mutants.append((lambda entries, t=tag, c=count: wrong_registration_cost(entries, t, c),
                                'contradicts request accounting'))
        else:
            with unittest.TestCase().assertRaisesRegex(ValueError, 'completed supported G1 diagnosis'):
                verified_normalized_diagnosis(raw, incident, result)
            mutants = []
        if mode == 'handles':
            mutants.extend([(wrong_binding, 'invalid resolved Pod proposal'),
                            (invalid_typed_value, 'invalid terminal typed assertion'),
                            (wrong_probe_cost, 'probe observation missing operation accounting'),
                            (wrong_correction, 'correction feedback')])
            for tag in ('get_pod', 'get_container_logs', 'probe_http'):
                mutants.append((lambda entries, tag=tag: wrong_bound_uid(entries, tag),
                                'observation identity differs from admitted subject'))
            for tag, count in (('get_pod', 2), ('get_container_logs', 4), ('probe_http', 4)):
                mutants.append((lambda entries, t=tag, c=count: wrong_registration_cost(entries, t, c),
                                'contradicts request accounting'))
        if model == PRIMARY and mode != 'cancelled':
            mutants.append((without_assertion_schema, 'unexpected Foundation request configuration'))
        if mode == 'provider-failed':
            alternative = copy.deepcopy(records)
            transport_failure(alternative)
            journal, receipt = repack(alternative)
            trace(journal, incident, receipt, foundation=True)
            for field in ('reservedInput', 'reservedOutput'):
                def change(entries, field=field):
                    failure = transport_failure(entries)
                    failure[field] = float(failure[field])
                mutants.append((change, 'unbound failed attempt'))
        mutants += [
            (lambda entries: entries[-1]['result'].update(schemaVersion=999), 'invalid investigation identity'),
            (lambda entries: entries[-1]['result'].update(recordedTools=-1), 'invalid terminal counter'),
            (lambda entries: entries[0].update(maxTools=20.0), 'unexpected Foundation profile'),
        ]
        for field in ('admittedTools', 'startedTools', 'recordedTools'):
            for convert in (float, str, bool):
                def change(entries, field=field, convert=convert):
                    result = entries[-1]['result']
                    result[field] = convert(result[field])
                mutants.append((change, 'invalid terminal counter'))
        for field in ('toolsUsed', 'executedTools', 'recordedTools', 'attempts'):
            def change(entries, field=field):
                entries[-1][field] = float(entries[-1][field])
            mutants.append((change, 'invalid terminal counter'))
        for change, message in mutants:
            altered = copy.deepcopy(records)
            change(altered)
            sealed, receipt = repack(altered)
            with unittest.TestCase().assertRaisesRegex(ValueError, message):
                trace(sealed, incident, receipt, foundation=True)
            if mode == 'history' and message in ('invalid terminal counter', 'event registration conflicts',
                                                 'contradicts request accounting'):
                with unittest.TestCase().assertRaisesRegex(ValueError, message):
                    verified_normalized_diagnosis(sealed, incident, receipt)
            rejected += 1

    require(not expected, f'missing writer fixtures: {sorted(expected)}')
    print(f'Accepted {accepted} G1 writer journals and rejected {rejected} digest-resealed mutations.')


if __name__ == '__main__':
    if sys.argv[1:] == ['--writer-fixtures']:
        check_writer_fixtures(sys.stdin)
    else:
        unittest.main()
