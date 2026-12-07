"""Independent checks for the G1 investigation journal and reviewed pilot artifacts."""
import copy
import hashlib
import json
import math
import re
import unicodedata
from datetime import timedelta
from uuid import UUID

from verify_first_investigation import require, timestamp


def _uid(value):
    try:
        return isinstance(value, str) and str(UUID(value)) == value.lower()
    except ValueError:
        return False


def pod_handles(session_id, views, namespace):
    handles, conflicts = {}, set()
    for view in views:
        if view['source']['tool'] not in ('list_pods', 'get_pod') or view['status'] not in ('Success', 'Partial'):
            continue
        for index, row in enumerate(view['rows']):
            if not isinstance(row, dict) or row.get('kind') != 'Pod' or row.get('ownership') != 'verified':
                continue
            identity = row.get('identity')
            if not isinstance(identity, dict) or identity.get('namespaceProperty') != namespace:
                continue
            name, uid, workload = (identity.get(k) for k in ('name', 'uid', 'app'))
            if (not _uid(uid) or workload not in ('api', 'backend') or not isinstance(name, str) or len(name) > 63
                    or view['source']['tool'] == 'get_pod' and view['source']['name'] != name
                    or not re.fullmatch(rf'{workload}-[a-z0-9]+-[a-z0-9]+', name)):
                continue
            handle = 'pod-' + hashlib.sha256(f'{session_id}/{uid}'.encode()).hexdigest()[:24]
            old = handles.get(handle)
            if old and (old['name'], old['uid'], old['workload']) != (name, uid, workload):
                conflicts.add(handle)
            else:
                handles.setdefault(handle, dict(handle=handle, name=name, uid=uid, workload=workload,
                                                viewId=view['viewId'], row=index))
    return [binding for handle, binding in handles.items() if handle not in conflicts]


def resolved_proposal(event, handles):
    if not isinstance(event.get('submitted'), dict):
        return False
    expected = copy.deepcopy(event['submitted'])
    bindings = []
    for index, item in enumerate(expected['toolRequests']):
        request = item['request']
        tool, name = request['tool'], request.get('name')
        direct_probe = tool == 'probe_http' and request.get('target') == 'backend-pod'
        if (tool not in ('get_pod', 'get_container_logs') and not direct_probe) or not (
                isinstance(name, str) and name.startswith('pod-')):
            continue
        pod = next((p for p in handles if p['handle'] == name), None)
        if pod is None:
            return False
        if tool == 'get_container_logs' and (request['uid'] != '' or request['container'] != pod['workload']):
            return False
        if direct_probe and (request['uid'] != '' or pod['workload'] != 'backend'):
            return False
        request['name'] = pod['name']
        if tool != 'get_pod':
            request['uid'] = pod['uid']
        bindings.append(dict(requestIndex=index, pod=pod))
    return canonical(expected) == canonical(event['decision']) and canonical(bindings) == canonical(event.get('bindings'))


def typed_assertions(assertions, views, namespace, legacy=False):
    fields = {
        'DeploymentDesiredReplicas': ('Deployment', 'desired', ('list_workloads', 'get_deployment'), int),
        'DeploymentReadyReplicas': ('Deployment', 'ready', ('list_workloads', 'get_deployment'), int),
        'ServiceAppSelector': ('Service', 'appSelector', ('get_service',), str),
        'EndpointSliceEndpointCount': ('EndpointSlice', 'endpointCount', ('get_service_endpoints',), int),
    }
    if not legacy:
        fields.update({
            'DeploymentActualReplicas': ('Deployment', 'actual', ('list_workloads', 'get_deployment'), int),
            'DeploymentAvailableReplicas': ('Deployment', 'available', ('list_workloads', 'get_deployment'), int),
            'PodPhase': ('Pod', 'phase', ('list_pods', 'get_pod'), str),
            'ProbeHttpStatus': (None, 'statusCode', ('probe_http',), int),
            'ConfigUpstreamTimeoutMs': ('ConfigMap', 'UPSTREAM_TIMEOUT_MS', ('get_config_map',), int),
        })
    if not isinstance(assertions, list) or len(assertions) > 16:
        return False
    for assertion in assertions:
        if not isinstance(assertion, dict) or set(assertion) != {'viewId', 'row', 'subject', 'field', 'value'}:
            return False
        descriptor = fields.get(assertion['field'])
        subject = assertion['subject']
        if (descriptor is None or not text(assertion['viewId'], 80) or not integer(assertion['row']) or not isinstance(subject, dict)
                or set(subject) != {'kind', 'namespace', 'name', 'uid'}):
            return False
        kind, field, sources, value_type = descriptor
        if subject['namespace'] != namespace or not _uid(subject['uid']) or type(assertion['value']) is not value_type:
            return False
        matches = [v for v in views if v['viewId'] == assertion['viewId']]
        if not matches or any(canonical(view) != canonical(matches[0]) for view in matches):
            return False
        view = matches[0]
        source = view['source']
        if (view['status'] not in ('Success', 'Partial') or source['tool'] not in sources
                or assertion['row'] >= len(view['rows']) or
                (source['tool'] in ('get_deployment', 'get_service', 'get_pod', 'get_config_map')
                 and source['name'] != subject['name'])):
            return False
        row = view['rows'][assertion['row']]
        if not isinstance(row, dict):
            return False
        target = row
        low, high = 0, 2147483647
        if source['tool'] == 'probe_http':
            pod = source['target'] == 'backend-pod'
            kind = 'Pod' if pod else 'Service'
            target = row.get('target')
            low, high = 100, 599
            if (not isinstance(target, dict) or target.get('path') != path_for_probe(source)
                    or (source['name'] if pod else source['target']) != subject['name']
                    or pod and source['uid'] != subject['uid']):
                return False
        if field == 'phase' and row.get('ownership') != 'verified':
            return False
        identity = target.get('identity')
        if not isinstance(identity, dict) or subject['kind'] != kind or kind != 'ConfigMap' and target.get('kind') != kind:
            return False
        if field == 'UPSTREAM_TIMEOUT_MS':
            row = row.get('settings')
            low, high = 100, 30000
            if not isinstance(row, dict):
                return False
        if field == 'endpointCount' and not legacy:
            nil = row.get('endpointsWereNil')
            if type(nil) is not bool or nil and row.get(field) != 0:
                return False
        if ((identity.get('namespaceProperty'), identity.get('name'), identity.get('uid')) !=
                (namespace, subject['name'], subject['uid']) or type(row.get(field)) is not value_type
                or value_type is int and not integer(row[field], low, high) or row[field] != assertion['value']):
            return False
    return True


# Hashes pin the full provider request configuration, with an empty user message.
# Journal discriminator 3 denotes the earlier flat pilot. Current G1 uses v4 with grounding v1.
PRIMARY = 'openai/gpt-oss-120b'
ALTERNATIVE = 'qwen/qwen3.8-27b'
SOL = 'gpt-6.2-sol'
SOL_PROVIDER = dict(provider='openai', providerProfile='development-sol-medium',
                    providerEndpoint='https://api.openai.com/v1/chat/completions')
QWEN_FINAL_PROVIDER = dict(provider='groq', providerProfile='development-qwen-high-20k-final16k',
                           providerEndpoint='https://api.groq.com/openai/v1/chat/completions')
SOL_20K_PROVIDER = dict(SOL_PROVIDER, providerProfile='development-sol-medium-20k')
C1_TRANSPORT_SUFFIX = (
    '\nA bound probe_http transportError beforeResponse with null statusCode supports only the attempt observation. '
    'For sole support of a Supported observation or a factual claim, use exactly: HTTP probe to KIND/NAME PATH reported '
    'a transport error before receiving an HTTP response. Copy KIND, NAME and PATH from that view. It may also be a '
    'symptomView. Use independent evidence for mechanism, refutation, resource absence and HTTP status.'
)
SOL_PREFIXES = {
    'B1': ('2884aa6ea49a96faba2b45aa515a293c808f4831ce390448831cc2886f98926f', 13491),
    'C1': ('37005fa3de3edd2f1352a7e7deedb6884e8cb27c35978ab94dae182fa75bb156', 14563),
}
EVIDENCE_JOURNAL_VERSION = 2
REQUEST_CONTRACTS = {
    (10, ALTERNATIVE, False): '83ed4c53cc432f8ad9f55d61eb0c9dad9a685effc7a683c08c87a8fce40ae80a',
    (10, ALTERNATIVE, True): 'd67a82920efaf8d906cd60f91c5974fcfcf2c85132f496f474bb835d4a6087d9',
    (10, PRIMARY, False): '4ee5700115400b4361beb0efddd00631ecb8d1f6830f61ab956fc0e8ca088568',
    (10, PRIMARY, True): 'bdf53ec7fc0361ce6162dce92e8de2a9f58fa91a2420068498950874c0f9ec72',
    (9, PRIMARY, True): '7206d51792f05d245478a30a62561a7069836337b101f813acf1e23c25156c47',
    (9, ALTERNATIVE, True): 'a26b009f0cc05f28cbfbbb4732d0a6d7520af8bb1213e143d0c72c507f2cc769',
}
TREATMENT_PREFIXES = {
    ('B1', PRIMARY): ('85694993b3cf6adcf650dbb9ea066f95dcca8525dbcabaeec371350f0b5d9eec', 13434),
    ('C1', PRIMARY): ('d3eb67e2c35da4e3ecebb1a55a82e08c911874f7760d5d9cb253ecd3bd39f1ff', 14506),
    ('B1', ALTERNATIVE): ('4ace18bfe8ae4b93459d9e2d24d93b383885e568f7c22366f3254a7831e9548c', 4631),
    ('C1', ALTERNATIVE): ('d7f13cc16bc1297df346347751d6e894a66a4b999741c29784485aa1c5245dcb', 5869),
}
PILOT_REQUEST_CONTRACTS = {
    PRIMARY: '9e9afcb61831852face972c83d5f4d8545046867c05767934bc5de6e7968ce0d',
    ALTERNATIVE: 'bc2607909fea13fa9988063e7bf52b69f83b5cad5ea9d25ee3994c88ae4867a2',
}
QWEN_HIGH_PREFIXES = {
    'B1': ('946789bed07e953eb316361eaaae7be05d7f06540a2914cdd7fdfe72dca1b726', 4629),
    'C1': ('8c5000b98a0295db2f48dcd6e11dcb32bc36e3d4fc2ec2eb7dba15486de50f34', 5867),
}
LIMITS = dict(maxInput=60000, maxOutput=16000, maxIterations=12,
              maxAttempts=16, maxTools=20, maxOperations=60, wallSeconds=180, attemptSeconds=45)
STATUSES = {'Success', 'Partial', 'NotFound', 'Forbidden', 'InvalidArguments', 'Timeout', 'Unavailable', 'Cancelled'}
CONTROLLER_REQUESTS = {'Pod.ownerReferences': 0, 'ReplicaSet': 1, 'Deployment': 2, 'Pod.metadata': 2}
APPS = {'api', 'backend'}
CATEGORIES = {'WorkloadAvailability', 'ContainerLifecycle', 'Configuration', 'ServiceRouting',
              'Scheduling', 'ResourceExhaustion', 'Storage', 'DependencyFailure', 'Unknown'}
TOOL_FIELDS = {
    'list_workloads': 'cursor', 'get_deployment': 'name section', 'list_pods': 'app cursor',
    'get_pod': 'name section', 'get_service': 'name', 'get_service_endpoints': 'name cursor',
    'get_events': 'podUid seconds cursor', 'get_container_logs': 'name uid container previous lines seconds requestId',
    'get_config_map': 'name', 'probe_http': 'target endpoint name uid', 'get_evidence': 'evidenceId offset',
}


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False)


def profile(start, incident, result):
    legacy = integer(start.get('protocolVersion'), 3, 3) and integer(start.get('promptVersion'), 9, 9)
    current = (integer(start.get('protocolVersion'), 1, 1) and integer(start.get('foundationVersion'), 1, 1)
               and integer(start.get('promptVersion'), 10, 10) and type(start.get('podHandlePilot')) is bool)
    treated = any(k in start for k in ('treatment', 'treatmentVersion')) or start.get('promptVersion') == 11
    expanded = integer(start.get('budgetVersion'), 7, 7)
    high = expanded or integer(start.get('budgetVersion'), 4, 4)
    require(('maxFinalCompletion' in start) == expanded and
            (not expanded or integer(start['maxFinalCompletion'], 16000, 16000)), 'invalid protected completion cap')
    sol20k = integer(start.get('budgetVersion'), 6, 6)
    sol = integer(start.get('budgetVersion'), 5, 6)
    input_limit = 20000 if sol20k or expanded else 16000
    development = (treated and (high or sol or integer(start.get('budgetVersion'), 3, 3)) and
                   integer(start.get('inputLimit'), input_limit, input_limit) and integer(start.get('treatmentVersion'), 3, 4)
                   and integer(start.get('dispatchLimit'), 0, 5 if sol20k or expanded else 16))
    require(not high or development and start['model'] == ALTERNATIVE, 'invalid Qwen High profile')
    provider = {k: start[k] for k in ('provider', 'providerProfile', 'providerEndpoint') if k in start}
    require(provider == (QWEN_FINAL_PROVIDER if expanded else SOL_20K_PROVIDER if sol20k else SOL_PROVIDER if sol else {}) and (not sol or development and start['model'] == SOL),
            'invalid provider profile')
    if treated:
        require(integer(start.get('promptVersion'), 11, 11) and integer(start.get('treatmentVersion'), 1, 4)
                and (start['treatmentVersion'] < 4 or start.get('treatment') == 'C1')
                and start.get('treatment') in ('B1', 'C1') and integer(start.get('reliabilityVersion'), 2, 2)
                and (development or integer(start.get('budgetVersion'), 2, 2)) and integer(start.get('protocolVersion'), 1, 1)
                and integer(start.get('foundationVersion'), 1, 1) and start.get('podHandlePilot') is False,
                'invalid treatment configuration')
        current = True
    pilot_budget = 'budgetVersion' in start
    require(not pilot_budget or ((development or integer(start['budgetVersion'], 2, 2)) and current
            and start['podHandlePilot'] is False and current_evidence_journal(start)),
            'unsupported investigation budget version')
    if 'reliabilityVersion' in start or 'dispatchLimit' in start:
        require(pilot_budget and integer(start.get('reliabilityVersion'), 1, 2)
                and integer(start.get('dispatchLimit'), 0, 16), 'unsupported shared reliability configuration')
    completion = 6900 if high or sol else 3000 if pilot_budget else 2000
    require(integer(start['maxCompletion'], completion, completion), 'unexpected Foundation completion limit')
    limits = dict(LIMITS, maxOutput=43600) if expanded else dict(LIMITS, maxOutput=34500) if high or sol else LIMITS
    require((legacy and 'foundationVersion' not in start and 'podHandlePilot' not in start or current)
            and start['model'] in ((SOL,) if sol else (PRIMARY, ALTERNATIVE)) and start['modelEffort'] == ('high' if high else 'medium')
            and integer(start['inputLimit']) and (development or start['inputLimit'] in (4500, 12000))
            and all(integer(start[key], cap, cap) for key, cap in limits.items()),
            'unexpected Foundation profile')
    require('evidenceJournalVersion' not in start or
            current and current_evidence_journal(start), 'unsupported evidence journal version')
    require(integer(incident['schemaVersion'], 1, 1) and integer(result['schemaVersion'], 1, 1) and incident['namespace'] == 'incident-lab'
            and text(incident['symptom'], 256) and _uid(incident['incidentId'])
            and UUID(incident['incidentId']).int != 0 and UUID(result['sessionId']).int != 0, 'invalid investigation identity')
    return legacy, legacy or start['podHandlePilot']


def request_context(start, body, raw_body, ctx, incident, iteration, attempt, admitted, operations, estimate,
                    views, correction, handle_pilot):
    require([m['role'] for m in body['messages']] == ['system', 'user'], 'invalid message roles')
    configuration = dict(body, messages=[body['messages'][0], dict(body['messages'][1], content='')])
    identity = start['promptVersion'], start['model'], handle_pilot
    pinned_hash = (PILOT_REQUEST_CONTRACTS.get(start['model']) if 'budgetVersion' in start
                   else REQUEST_CONTRACTS.get(identity))
    if start.get('budgetVersion') in (5, 6):
        pinned_hash = SOL_PREFIXES[start['treatment']][0]
    elif start.get('budgetVersion') in (4, 7):
        pinned_hash = QWEN_HIGH_PREFIXES[start['treatment']][0]
    elif 'treatment' in start:
        pinned_hash = TREATMENT_PREFIXES[start['treatment'], start['model']][0]
    if start.get('budgetVersion') == 7:
        # The independent reserve verifier binds the cap to the exact admitted phase.
        configuration['max_completion_tokens'] = start['maxCompletion']
    if start.get('treatmentVersion') == 4:
        system, user = configuration['messages']
        require(system['content'].endswith(C1_TRANSPORT_SUFFIX), 'missing C1 transport contract')
        configuration['messages'] = [dict(system, content=system['content'][:-len(C1_TRANSPORT_SUFFIX)]), user]
    require(hashlib.sha256(canonical(configuration).encode()).hexdigest() == pinned_hash,
            'unexpected Foundation request configuration')
    require(set(ctx) == {'incident', 'views', 'feedback', 'iteration', 'remainingToolRequests', 'remainingOperations'}
            | ({'retainViews'} if 'treatment' in start else set())
            | ({'state', 'replan'} if start.get('treatment') == 'C1' else set())
            | ({'podHandles'} if handle_pilot else set())
            | ({'allowedIntents', 'remainingDispatches', 'evidenceIndex'} if 'reliabilityVersion' in start else set())
            and canonical(ctx['incident']) == canonical(incident) and integer(ctx['iteration'], iteration, iteration)
            and integer(ctx['remainingToolRequests'], 20 - admitted, 20 - admitted)
            and integer(ctx['remainingOperations'], 60 - operations, 60 - operations)
            and (text(ctx['feedback'], 8000) if correction else ctx['feedback'] is None),
            f'invalid investigation context at attempt {attempt}')
    if start['promptVersion'] in (10, 11):
        if start.get('treatmentVersion') == 4:
            configuration['messages'][0] = body['messages'][0]
        prefix = (len(canonical(configuration).encode()) if start['model'] == PRIMARY else 0)
        expected = 64 + (prefix + 2) // 3 + (len(raw_body.encode()) - prefix + 1) // 2
        require(estimate == expected, 'request estimate inconsistent with wire body')
    handles = pod_handles(start['sessionId'], views, incident['namespace']) if handle_pilot else []
    require(not handle_pilot or canonical(ctx['podHandles']) == canonical(handles), 'invalid model-visible Pod bindings')
    return handles


def text(value, limit=800):
    return (isinstance(value, str) and bool(value.strip()) and len(value.encode('utf-16-le')) // 2 <= limit
            and all(unicodedata.category(c) != 'Cc' for c in value))


def integer(value, low=0, high=2147483647):
    return type(value) is int and low <= value <= high


def current_evidence_journal(start):
    return isinstance(start, dict) and integer(
        start.get('evidenceJournalVersion'), EVIDENCE_JOURNAL_VERSION, EVIDENCE_JOURNAL_VERSION)


def instant(value):
    match = re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.(\d{1,7}))?(?:Z|[+-]\d\d:\d\d)', value)
    require(match, 'invalid investigation timestamp')
    return timestamp(value), int((match[1] or '').ljust(7, '0')[-1])


def execution_end(execution, current, previous, terminal):
    start, end = instant(execution['started']), instant(execution['ended'])
    duration = execution['durationMs']
    require(execution['started'] == current['started'] and previous <= start <= end <= terminal
            and type(duration) in (float, int) and math.isfinite(duration) and duration >= 0,
            'execution timestamp or duration outside causal order')
    return end


def pod_name(name):
    return isinstance(name, str) and len(name) <= 63 and re.fullmatch(r'(api|backend)-[a-z0-9]+-[a-z0-9]+', name)


def same_query(tool):
    return {k: v for k, v in tool.items() if k != 'cursor'}


def path_for_probe(tool):
    if tool['endpoint'] in ('live', 'ready'):
        return '/health/' + tool['endpoint']
    return '/v1/items/item-1' if tool['target'] == 'api' else '/internal/v1/items/item-1'


def _tool_guid(value):
    # String arguments use Guid.TryParseExact("D"). Unlike serialized Guid values,
    # these strings keep their original spelling for cursor and UID lookups.
    if not isinstance(value, str):
        return False
    trimmed = value.strip(' \t\n\v\f\r\x85\xa0\u1680\u2000\u2001\u2002\u2003\u2004\u2005'
                          '\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000')
    groups = trimmed.split('-')
    return (tuple(map(len, groups)) == (8, 4, 4, 4, 12) and
            all(re.fullmatch(r'\+?(?:0[xX])?[0-9A-Fa-f]+', group) for group in groups))


def seen_identity(views, kind, name, uid, workload=None):
    found = False

    def observe(identity, namespace):
        nonlocal found
        if (namespace == 'incident-lab' and isinstance(identity, dict)
                and (name is None or identity.get('name') == name)
                and (identity.get('uid') == uid if uid is not None
                     else _tool_guid(identity.get('uid')) and pod_name(identity.get('name')))):
            require(workload is None or identity.get('app') in (None, workload), 'Pod workload mismatch')
            found = True

    for view in views:
        tool = view['source']
        resource = {
            'list_workloads': 'Deployment', 'get_deployment': 'Deployment', 'list_pods': 'Pod', 'get_pod': 'Pod',
            'get_container_logs': 'Pod', 'get_service': 'Service', 'get_service_endpoints': 'EndpointSlice',
            'get_config_map': 'ConfigMap',
        }.get(tool['tool'])
        if tool['tool'] == 'probe_http':
            resource = 'Pod' if tool['target'] == 'backend-pod' else 'Service'
        target = view['targetIdentity']
        if resource == kind and isinstance(target, dict):
            observe(target, target.get('namespaceProperty'))
        for row in view['rows']:
            if not isinstance(row, dict):
                continue
            identity = row.get('identity')
            if isinstance(identity, dict):
                scope = identity.get('namespaceProperty')
                if resource == kind:
                    observe(identity, scope)
                owner = identity.get('owner')
                if resource == 'Pod' and kind == 'ReplicaSet' and isinstance(owner, dict) and owner.get('kind') == kind:
                    observe(owner, scope)
            member = row.get('target')
            if tool['tool'] == 'get_service_endpoints' and isinstance(member, dict) and member.get('kind') == kind:
                # The reviewed pilot stripped target namespaces. A reference with no namespace cannot prove a root UID.
                observe(member, member.get('namespaceProperty'))
    return found


def validate_tool_arguments(tool):
    tag = tool['tool']
    require(tag in TOOL_FIELDS and set(tool) == {'tool', *TOOL_FIELDS[tag].split()}, 'invalid tool arguments')
    if 'cursor' in tool:
        require(tool['cursor'] is None or _tool_guid(tool['cursor']), 'invalid cursor syntax')
    if tag in ('get_deployment', 'get_service', 'get_service_endpoints'):
        require(tool['name'] in APPS, 'invalid workload name')
    if tag in ('get_deployment', 'get_pod'):
        require(tool['section'] in ('overview', 'containers'), 'invalid section')
    if tag == 'list_pods':
        require(tool['app'] in (None, 'api', 'backend'), 'invalid Pod inventory filter')
    if tag == 'get_config_map':
        require(tool['name'] == 'api-config', 'invalid ConfigMap name')
    if tag == 'get_evidence':
        eid, offset = tool['evidenceId'], tool['offset']
        require(_uid(eid) and str(UUID(eid)) == eid and UUID(eid).int != 0 and integer(offset),
                'invalid historical request arguments')
    if 'seconds' in tool:
        require(integer(tool['seconds'], 1, 3600), 'invalid lookback')
    if tag == 'get_events':
        require(_tool_guid(tool['podUid']), 'invalid event subject UID')
    if tag == 'probe_http':
        require(tool['target'] in (*APPS, 'backend-pod') and tool['endpoint'] in ('live', 'ready', 'item'),
                'invalid probe request')
        if tool['target'] == 'backend-pod':
            require(pod_name(tool['name']) and _tool_guid(tool['uid']), 'invalid Pod probe identity')
        else:
            require(tool['name'] is None and tool['uid'] is None, 'invalid Service probe arguments')
    if tag == 'get_pod':
        require(pod_name(tool['name']), 'invalid Pod name')
    if tag == 'get_container_logs':
        request_id = tool['requestId']
        require(pod_name(tool['name']) and _tool_guid(tool['uid']) and tool['container'] in APPS
                and type(tool['previous']) is bool and integer(tool['lines'], 1, 100)
                and (request_id is None or isinstance(request_id, str)
                     and re.fullmatch(r'[A-Za-z0-9_.-]{1,64}', request_id)), 'invalid log arguments')


def validate_tool_identity(tool, views):
    tag = tool['tool']
    if tag == 'get_events':
        require(seen_identity(views, 'Pod', None, tool['podUid']), 'unbound event subject')
    if tag in ('get_pod', 'get_container_logs') or tag == 'probe_http' and tool['target'] == 'backend-pod':
        name, uid = tool['name'], tool.get('uid')
        workload = tool.get('container') if tag == 'get_container_logs' else 'backend' if tag == 'probe_http' else None
        require(workload is None or name.startswith(workload + '-'), 'Pod workload mismatch')
        require(seen_identity(views, 'Pod', name, uid, workload), 'unbound Pod request')


def tool_binding_failure(tool, cursors, observations, event_subjects):
    tag = tool['tool']
    if tag == 'get_events' and tool['podUid'] not in event_subjects:
        return 'Use an observed Pod UID registered for events.'
    if tool.get('cursor') is not None and cursors.get(tool['cursor']) != same_query(tool):
        return 'Use the cursor returned for this exact query.'
    if tag == 'get_evidence':
        eid, offset = tool['evidenceId'], tool['offset']
        if eid not in observations or offset > 0 and offset >= len(observations[eid][1]):
            return 'Use an existing session evidenceId and an in-range offset.'
    return None


def validate_tool(tool, views, cursors, observations, event_subjects):
    validate_tool_arguments(tool)
    validate_tool_identity(tool, views)
    failure = tool_binding_failure(tool, cursors, observations, event_subjects)
    diagnostics = {
        'Use an observed Pod UID registered for events.': 'event subject was not registered before admission',
        'Use the cursor returned for this exact query.': 'unbound query cursor',
        'Use an existing session evidenceId and an in-range offset.': 'unbound history request',
    }
    require(failure is None, diagnostics.get(failure, failure))


def validate_decision(decision, intent, views, namespace):
    require(set(decision) == {'schemaVersion', 'intent', 'toolRequests', 'diagnosis', 'limitations'}
            and integer(decision['schemaVersion'], 1, 1) and decision['intent'] == intent
            and isinstance(decision['limitations'], list) and len(decision['limitations']) <= 12
            and all(text(value) for value in decision['limitations'])
            and isinstance(decision['toolRequests'], list), 'invalid decision envelope')
    diagnosis = decision['diagnosis']
    if intent == 'Investigate':
        require(diagnosis is None and 1 <= len(decision['toolRequests']) <= 3
                and all(isinstance(item, dict) and set(item) == {'purpose', 'request'} and text(item['purpose'])
                        and isinstance(item['request'], dict) for item in decision['toolRequests']), 'invalid investigation batch')
        return
    require(not decision['toolRequests'], 'terminal decision includes tools')
    if intent == 'Abstain':
        require(diagnosis is None and decision['limitations'], 'invalid abstention')
        return
    require(isinstance(diagnosis, dict) and set(diagnosis) == {'rootCauseEntity', 'observedSymptom',
            'faultCategory', 'causalMechanism', 'factualClaims', 'alternativeHypotheses', 'limitations'}
            and text(diagnosis['observedSymptom']) and text(diagnosis['causalMechanism'])
            and diagnosis['faultCategory'] in CATEGORIES, 'invalid candidate diagnosis')
    for key in ('alternativeHypotheses', 'limitations'):
        require(isinstance(diagnosis[key], list) and len(diagnosis[key]) <= 12
                and all(text(value) for value in diagnosis[key]), 'invalid diagnosis qualifications')
    claims = diagnosis['factualClaims']
    visible = {view['viewId'] for view in views}
    require(isinstance(claims, list) and len(claims) <= 16 and all(
        isinstance(claim, dict) and set(claim) == {'statement', 'evidenceViews'}
        and text(claim['statement']) and isinstance(claim['evidenceViews'], list) and len(claim['evidenceViews']) <= 16
        and all(isinstance(ref, str) and ref in visible for ref in claim['evidenceViews']) for claim in claims),
        'invalid factual claim references')
    root = diagnosis['rootCauseEntity']
    require(isinstance(root, dict) and set(root) == {'kind', 'namespace', 'name', 'uid'}
            and root['namespace'] == namespace and isinstance(root['name'], str), 'invalid root identity')
    kind, name, uid = root['kind'], root['name'], root['uid']
    valid_name = {
        'Deployment': name in APPS, 'Service': name in APPS, 'ConfigMap': name == 'api-config', 'Pod': pod_name(name),
        'ReplicaSet': len(name) <= 63 and re.fullmatch(r'(api|backend)-[a-z0-9-]+[a-z0-9]', name),
        'EndpointSlice': len(name) <= 63 and re.fullmatch(r'(api|backend)-[a-z0-9-]+[a-z0-9]', name),
    }
    require(valid_name.get(kind) and (uid is None or _uid(uid) and seen_identity(views, kind, name, uid)),
            'unseen or out-of-scope root identity')


def observation_identity(event, tool, pod, event_subjects=None):
    """Match authoritative collection rows to the name and UID admitted for this call."""
    tag = tool['tool']
    named = tag in ('get_pod', 'get_container_logs', 'probe_http', 'get_service', 'get_deployment', 'get_config_map')
    http_probes = event['operations']['httpProbes']
    require(http_probes == 0 or tag == 'probe_http' and http_probes == 1, 'operation count outside the tool boundary')
    if not event['rows']:
        require(not named or event['status'] != 'Success', 'successful named read without subject identity')
        return
    row = event['rows'][0]
    fragments = {part['path']: part['value'] for part in event['rows']
                 if set(part) == {'row', 'path', 'value'} and part['row'] == 0}
    target = row.get('target', fragments.get('/target')) if tag == 'probe_http' else None
    if tag == 'probe_http' and target is None and '/target/identity' in fragments:
        target = {key: fragments.get(f'/target/{key}') for key in ('identity', 'path', 'kind', 'freshConnection')}
    if tag == 'probe_http' and target is not None:
        require(target['path'] == path_for_probe(tool) and
                target['kind'] == ('Pod' if tool['target'] == 'backend-pod' else 'Service'), 'unbound probe path or subject')
        require(target.get('freshConnection') is True and http_probes == 1, 'probe observation missing operation accounting')
    name = tool.get('name')
    if tag == 'probe_http' and tool['target'] != 'backend-pod':
        name = tool['target']
    uid = pod['uid'] if pod else tool.get('uid')
    if not named:
        for entry in event['rows']:
            if tag in ('list_workloads', 'list_pods', 'get_service_endpoints') and isinstance(entry.get('identity'), dict):
                require(entry['identity'].get('namespaceProperty') == event['namespace'], 'out-of-scope inventory subject')
            if tag == 'get_events':
                subject = dict(involvedUid=tool['podUid'], involvedKind='Pod', involvedNamespace=event['namespace'],
                               involvedName=event_subjects[tool['podUid']], subjectBasis='previouslyVerifiedPod')
                if set(entry) == {'row', 'path', 'value'}:
                    fragment = entry['path'][1:]
                    facts = {fragment: entry['value']}
                    subject = {k: v for k, v in subject.items() if k == fragment}
                else:
                    facts = entry
                    require('observedAt' in facts, 'event observation lacks its observation time')
                require(all(facts.get(key) == value for key, value in subject.items()),
                        'event observation differs from registered Pod')
                if 'observedAt' in facts:
                    lower, tick = instant(event['started'])
                    require((lower - timedelta(seconds=tool['seconds']), tick) <= instant(facts['observedAt'])
                            <= instant(event['ended']), 'event time outside query bounds')
        return
    require(all('identity' not in extra and 'target' not in extra for extra in event['rows'][1:]),
            'extra resource identity in a named observation')
    identity = (target or row).get('identity', fragments.get('/identity'))
    require(isinstance(identity, dict) and identity.get('namespaceProperty') == event['namespace']
            and identity.get('name') == name and (uid is None or identity.get('uid') == uid),
            'observation identity differs from admitted subject')
    if tag == 'get_container_logs' and 'failureSource' not in row and '/failureSource' not in fragments:
        require(row.get('container', fragments.get('/container')) == tool['container']
                and row.get('previous', fragments.get('/previous')) is tool['previous'],
                'log observation differs from admitted container')


def omitted_registration_rows(event, tag, additions, operations_exhausted):
    """Recognize collection exits that can hide an already confirmed ownership check."""
    status, limitation, counts = event['status'], event.get('limitation') or '', event['operations']
    if status not in ('Partial', 'Cancelled', 'Forbidden', 'Timeout', 'Unavailable'):
        return False
    # One initial Pod lookup (or inventory page) and two controller reads per newly verified UID.
    if counts['kubernetesRequests'] < 1 + 2 * additions:
        return False
    if tag != 'list_pods' and counts['kubernetesRequests'] > (5 if tag == 'get_container_logs' else 3):
        return False
    if 'Collection storage bound omitted records' in limitation.split('. '):
        return status in ('Partial', 'Cancelled') or (
            tag == 'probe_http' and counts['httpProbes'] == 1 and status in ('Timeout', 'Unavailable'))
    if event['rows'] or counts['httpProbes'] != 0:
        return False
    if limitation == 'OperationLimit' and operations_exhausted and status in ('Partial', 'Cancelled'):
        return (tag == 'list_pods' or tag == 'get_container_logs' and counts['kubernetesRequests'] <= 4
                or tag == 'probe_http' and counts['kubernetesRequests'] == 3)
    # The named log or probe can fail its local scope check after Pod ownership is confirmed.
    return (tag in ('get_container_logs', 'probe_http') and counts['kubernetesRequests'] == 3
            and status in ('Forbidden', 'Cancelled') and limitation == 'Target identity or destination outside approved scope')


def event_registrations(event, tool, registered, hardened, *, bound_pod=None, operations_exhausted=False):
    tag = tool['tool']
    pod_read = tag in ('list_pods', 'get_pod', 'get_container_logs') or (
        tag == 'probe_http' and tool['target'] == 'backend-pod')
    verified, unresolved, identities = {}, set(), {}
    inventory_reads = 0
    if pod_read:
        rows, fragments = [], {}
        for row in event['rows']:
            if set(row) == {'row', 'path', 'value'}:
                # Identity and ownership can be stored in different fragments of one original row.
                fragments.setdefault(row['row'], {})[row['path']] = row['value']
            else:
                rows.append(row)
        for fields in fragments.values():
            row = {path[1:]: value for path, value in fields.items() if path.count('/') == 1}
            if '/target/identity' in fields:
                row['target'] = {'kind': fields.get('/target/kind'), 'identity': fields['/target/identity']}
            rows.append(row)
        for row in rows:
            target = row.get('target') if tag == 'probe_http' else None
            identity = (target or row).get('identity')
            if not isinstance(identity, dict) or identity.get('namespaceProperty') != event['namespace']:
                continue
            name, uid = identity.get('name'), identity.get('uid')
            if not _uid(uid) or not pod_name(name):
                continue
            identities[uid] = name
            if row.get('ownership') in ('unresolved', 'outsideScope'):
                unresolved.add(uid)
                source = row.get('failureSource')
                controller_reads = CONTROLLER_REQUESTS.get(source, 0)
                # The SDK can cancel before the next request reaches the accounting handler.
                before_dispatch = row.get('failureStatus') == 'Timeout' and source in ('ReplicaSet', 'Deployment')
                if tag == 'list_pods':
                    inventory_reads += controller_reads - before_dispatch
                elif hardened and source in CONTROLLER_REQUESTS:
                    require(1 + controller_reads - before_dispatch <= event['operations']['kubernetesRequests'] <= 1 + controller_reads
                            and event['operations']['httpProbes'] == 0,
                            'Pod ownership failure contradicts request accounting')
                continue
            statuses = ()
            kube_reads, http_probes = 3, 0
            before_dispatch = False
            if tag in ('list_pods', 'get_pod') and row.get('kind') == 'Pod' and row.get('ownership') == 'verified':
                statuses = ('Success', 'Partial', 'Cancelled')
            elif (tag != 'list_pods' and row.get('ownership') == 'verified'
                  and row.get('failureSource') == 'Pod.spec' and row.get('failureStatus') == 'Partial'):
                statuses = ('Partial', 'Cancelled')
            elif tag == 'get_container_logs' and row.get('container') == tool['container'] and row.get('previous') is tool['previous']:
                if row.get('attribution') == 'verified':
                    statuses = ('Success', 'Partial', 'Cancelled')
                    kube_reads = 5
                elif row.get('attribution') == 'unverified':
                    stage, failure = row.get('failureSource'), row.get('failureStatus')
                    if stage == 'Pod.containerStatuses' and failure == 'Partial':
                        statuses = ('Partial', 'Cancelled')
                    elif stage in ('pods/log', 'Pod after log read') and failure in (
                            'Partial', 'NotFound', 'Forbidden', 'Timeout', 'Unavailable'):
                        statuses = ('Partial', 'Cancelled')
                        kube_reads = 4 if stage == 'pods/log' else 5
                        before_dispatch = failure == 'Timeout'
            elif target and target.get('kind') == 'Pod':
                statuses = ('Success', 'Partial', 'Timeout', 'Unavailable', 'Cancelled')
                http_probes = 1
            if statuses:
                require(event['status'] in statuses, 'event registration proof contradicts the collection outcome')
                if tag == 'list_pods':
                    inventory_reads += 2
                elif hardened:
                    counts = event['operations']
                    require(kube_reads - before_dispatch <= counts['kubernetesRequests'] <= kube_reads
                            and counts['httpProbes'] == http_probes,
                            'Pod registration proof contradicts request accounting')
                require(uid not in verified or verified[uid] == name, 'conflicting verified Pod identities')
                verified[uid] = name
    require(not verified.keys() & unresolved, 'conflicting Pod ownership in one collection')
    if not hardened:
        require('eventSubjectsAdded' not in event, 'unexpected event registry data in an archived observation')
        require(all(registered.get(uid, name) == name for uid, name in verified.items()), 'event registration rebound')
        registered.update(verified)
        return
    added = event['eventSubjectsAdded']
    require(isinstance(added, dict) and (pod_read or not added) and len(added) <= (50 if tag == 'list_pods' else 1),
            'invalid event registration source')
    hidden = any(verified.get(uid) != name for uid, name in added.items())
    may_omit_registration_row = hidden and omitted_registration_rows(event, tag, len(added), operations_exhausted)
    requested_uid = bound_pod['uid'] if bound_pod else tool.get('uid')
    for uid, name in added.items():
        require(_uid(uid) and pod_name(name) and uid not in registered and uid not in unresolved
                and (tag == 'list_pods' or name == tool['name'])
                and requested_uid in (None, uid)
                and (tag != 'list_pods' or tool['app'] is None or name.startswith(tool['app'] + '-'))
                and (verified.get(uid) == name or may_omit_registration_row
                     and (tag == 'list_pods' or not identities or identities == {uid: name})),
                'event registration conflicts with its collection')
    require(all(added.get(uid, registered.get(uid)) == name for uid, name in verified.items()),
            'verified Pod missing its recorded event registration')
    if tag == 'list_pods' and (verified or added):
        minimum = 1 + inventory_reads + 2 * len(added.keys() - verified.keys())
        counted = event['operations']['kubernetesRequests']
        complete_page = event['status'] == 'Success' or event.get('limitation') == 'Additional Kubernetes page available'
        require(counted >= minimum and (not complete_page or not unresolved and counted == minimum),
                'Pod inventory registration contradicts request accounting')
    registered.update(added)


def account_usage(event, estimate, spent_input, spent_output, completion_limit, sol=False):
    usage = event['usage']
    inp, output, total, cached, reasoning = (usage[k] for k in ('input', 'output', 'total', 'cached', 'reasoning'))
    writes = usage.get('cacheWrite')
    require(('cacheWrite' not in usage or sol and integer(writes))
            and all(n is None or integer(n) for n in (inp, output, total, cached, reasoning)), 'invalid provider usage')
    overrun = output is not None and output > completion_limit
    inconsistent = (overrun or cached is not None and inp is not None and cached > inp
                    or reasoning is not None and output is not None and reasoning > output
                    or writes is not None and inp is not None and writes + (cached or 0) > inp
                    or total is not None and inp is not None and output is not None and total != inp + output)
    require(usage['inconsistent'] is inconsistent and usage['completionLimitExceeded'] is overrun,
            'provider usage consistency mismatch')
    billed_input = estimate if inp is None else inp
    billed_output = completion_limit if output is None else output
    spent_input += max(estimate, billed_input) if inconsistent else billed_input
    spent_output += max(completion_limit, billed_output) if inconsistent else billed_output
    require(integer(event['accountedInput'], spent_input, spent_input)
            and integer(event['accountedOutput'], spent_output, spent_output), 'usage accounting mismatch')
    return spent_input, spent_output, overrun


def feedback_options(event):
    errors = event.get('argumentErrors')
    if not errors:
        rule = event.get('rule') or f"Correct {event['reason']}."
        require(text(rule, 8000), 'invalid correction diagnostic')
        return [rule]
    require(event['reason'] == 'ToolArguments' and isinstance(errors, list), 'unexpected argument diagnostics')
    fields = {}
    detailed = []
    for error in errors:
        tool, index, field, rule = (error[k] for k in ('tool', 'requestIndex', 'field', 'rule'))
        require(tool in TOOL_FIELDS and integer(index, 0, 2) and field in TOOL_FIELDS[tool].split() and text(rule),
                'invalid argument diagnostic')
        prefix = f'{tool} toolRequests[{index}].request'
        detailed.append(f'{prefix}.{field}: {rule}.')
        fields.setdefault(prefix, []).append(field)
    prefix = next(iter(fields))
    return [' '.join(detailed), ' '.join(f'{key}: {", ".join(names)}.' for key, names in fields.items()),
            f'{prefix}.{fields[prefix][0]}.']


def terminal_decision(result, incident, decision):
    diagnosis = decision['diagnosis']
    if diagnosis is None:
        empty_result(result, incident, decision['limitations'])
        require((result['outcome'], result['terminationReason']) == ('Inconclusive', 'ModelAbstained'), 'abstention outcome mismatch')
        return
    require((result['outcome'], result['terminationReason']) == ('Diagnosed', 'ModelFinalized')
            and all(canonical(result[key]) == canonical(value) for key, value in diagnosis.items() if key != 'limitations')
            and result['limitations'] == diagnosis['limitations'] + decision['limitations'], 'candidate mismatch')


def empty_result(result, incident, limitations):
    require(result['observedSymptom'] == incident['symptom']
            and all(result[key] is None for key in ('rootCauseEntity', 'faultCategory', 'causalMechanism'))
            and result['factualClaims'] == result['alternativeHypotheses'] == []
            and result['limitations'] == limitations, 'unexpected diagnosis in a non-diagnosed result')


def context_wire_bytes(start, context):
    """Measure the compact .NET user JSON nested inside the relaxed transport JSON."""
    from verify_first_investigation import JsonNumber, Projection

    def encode(value, typed_time=False):
        if isinstance(value, JsonNumber):
            return value.wire
        if isinstance(value, Projection):
            value = dict(value, rows=value.exact[0], targetIdentity=value.exact[1])
        if isinstance(value, dict):
            return '{' + ','.join(encode(k) + ':' + encode(v, k in ('started', 'ended') and 'viewId' in value)
                                  for k, v in value.items()) + '}'
        if isinstance(value, list):
            return '[' + ','.join(encode(v) for v in value) + ']'
        encoded = json.dumps(value, ensure_ascii=True)
        if isinstance(value, str) and (not typed_time or start['promptVersion'] == 9 or start.get('podHandlePilot') or 'reliabilityVersion' in start):
            inner = re.sub(r'\\.', lambda m: r'\u0022' if m[0] == r'\"' else m[0], encoded[1:-1])
            encoded = '"' + inner + '"'
            for char in "<>+&'`":
                encoded = encoded.replace(char, f'\\u{ord(char):04X}')
        return encoded

    return len(json.dumps(encode(context), ensure_ascii=False).encode()) - 2


def next_estimate(start, context, feedback):
    size = context_wire_bytes(start, dict(context, feedback=feedback))
    # Empty-user wire sizes from the pinned request configurations.
    primary = start['model'] == PRIMARY
    prefix = (9830 if primary else 4424) + (160 if start.get('podHandlePilot') else 0)
    if start.get('budgetVersion') in (5, 6):
        prefix = SOL_PREFIXES[start['treatment']][1]
    elif start.get('budgetVersion') in (4, 7):
        prefix = QWEN_HIGH_PREFIXES[start['treatment']][1]
        if start.get('budgetVersion') == 7 and context.get('allowedIntents') == 'Finalize or Abstain':
            prefix += len(str(start['maxFinalCompletion'])) - len(str(start['maxCompletion']))
    elif 'treatment' in start:
        prefix = TREATMENT_PREFIXES[start['treatment'], start['model']][1]
    if start.get('treatmentVersion') == 4:
        prefix += len(json.dumps(C1_TRANSPORT_SUFFIX).encode()) - 2
    if start['promptVersion'] == 9:
        prefix = 7852 if primary else 3601
    return 64 + ((prefix + 2) // 3 + (size + 1) // 2 if primary else (prefix + size + 1) // 2)


def technical_terminal(result, incident, phase, termination, corrected, iteration, attempts, admitted, operations,
                       admission_reason, elapsed_ms, failure_reason=None):
    empty_result(result, incident, [])
    outcome = result['outcome'], result['terminationReason']
    if outcome in (('Cancelled', 'Requested'), ('BudgetExceeded', 'Deadline')):
        require(phase != 'done' and (outcome[1] != 'Deadline' or elapsed_ms >= 180000),
                'unsubstantiated deadline or cancellation')
    elif termination is not None:
        require(outcome == termination, 'provider failure or overrun outcome mismatch')
    elif phase == 'attemptFailure' and failure_reason is not None:
        require(outcome == ('ProviderFailed', failure_reason), 'provider failure differs from attempt classification')
    elif phase == 'attemptFailure':
        require(outcome in (('ProviderFailed', 'ProviderTimeout'), ('ProviderFailed', 'ProviderTransportOrEnvelope')),
                'transport failure outcome mismatch')
    elif outcome == ('InvalidModelResponse', 'CorrectionLimit'):
        require(phase == 'correction' and (iteration in corrected or len(corrected) == 2),
                'corrections stopped before the configured limit')
    else:
        reason = outcome[1]
        require(outcome[0] == 'BudgetExceeded' and (
            phase in ('next', 'correction') and admission_reason is not None and reason == admission_reason
            or phase in ('next', 'correction') and reason == 'AttemptLimit' and attempts == 16
            or phase == 'next' and reason == 'IterationLimit' and iteration == 12
            or phase == 'decision' and reason == 'ToolRequestLimit' and admitted + 3 > 20
            or phase == 'decision' and reason == 'OperationLimit' and operations == 60),
            'unsupported or unbound terminal outcome')


def verified_normalized_diagnosis(raw, incident, result):
    """Verify a supported run and project planner input from artifacts under trusted custody."""
    from verify_first_investigation import parse_json, trace
    start = parse_json(raw.split(b'\n', 1)[0])
    require(current_evidence_journal(start), 'normalization requires evidence journal version 2')
    trace(raw, incident, result, foundation=True)
    require(start.get('foundationVersion') == 1 and start['podHandlePilot'] is False
            and result['outcome'] == 'Diagnosed', 'normalization requires a completed supported G1 diagnosis')
    return {
        'schemaVersion': 1,
        'diagnosis': {key: copy.deepcopy(result[key]) for key in ('rootCauseEntity', 'faultCategory', 'causalMechanism')},
        'sessionId': result['sessionId'], 'incidentId': result['incidentId'], 'traceSha256': result['traceSha256'],
    }


def verify_fixtures(lines):
    import base64
    from verify_first_investigation import parse_json, trace
    count = 0
    for line in lines:
        fixture = parse_json(line)
        raw = base64.b64decode(fixture['journal'], validate=True)
        trace(raw, fixture['incident'], fixture['result'], foundation=True)
        start = parse_json(raw.split(b'\n', 1)[0])
        if current_evidence_journal(start) and not start['podHandlePilot'] and fixture['result']['outcome'] == 'Diagnosed':
            verified_normalized_diagnosis(raw, fixture['incident'], fixture['result'])
        count += 1
    require(count > 0, 'missing G1 writer fixtures')
    print(f'Independent contract checks passed for {count} G1 writer journals.')
