"""Reconstruct shared request selection from the journal's preceding decisions and evidence."""
from decimal import Decimal

from foundation_trace import context_wire_bytes, next_estimate
from verify_first_investigation import JsonNumber


def uids(value):
    if isinstance(value, dict):
        for k, v in value.items():
            if k.lower() == 'uid' and isinstance(v, str):
                yield v
            yield from uids(v)
    elif isinstance(value, list):
        for item in value:
            yield from uids(item)


def property_of(value, key):
    return value.get(key) if isinstance(value, dict) else None


def subjects_of(view):
    tool = view['source']
    source_kind = {
        'list_workloads': 'Deployment', 'get_deployment': 'Deployment', 'list_pods': 'Pod', 'get_pod': 'Pod',
        'get_container_logs': 'Pod', 'get_config_map': 'ConfigMap', 'get_service': 'Service',
        'get_service_endpoints': 'EndpointSlice',
        'probe_http': 'Pod' if tool.get('target') == 'backend-pod' else 'Service',
    }.get(tool['tool'])
    known = view['targetIdentity']
    yield from uids(known)
    if source_kind and property_of(known, 'namespaceProperty') == 'incident-lab':
        name = property_of(known, 'name')
        if isinstance(name, str):
            yield f'{source_kind}/{name}'
    for row in view['rows']:
        yield from uids(row)
        target = property_of(row, 'target')
        identity = property_of(row, 'identity')
        if property_of(row, 'path') == '/identity':
            identity = row['value']
        if identity is None:
            identity = property_of(target, 'identity')
        if identity is None:
            identity = target
        kind = property_of(row, 'kind') or property_of(target, 'kind') or source_kind
        for subject, subject_kind in ((identity, kind), (target, property_of(target, 'kind'))):
            if subject_kind and property_of(subject, 'namespaceProperty') == 'incident-lab':
                name = property_of(subject, 'name')
                if isinstance(name, str):
                    yield f'{subject_kind}/{name}'


def could_overlap(tool, view, subjects):
    if tool == view['source']:
        return True
    kind = {'get_deployment': 'Deployment', 'get_config_map': 'ConfigMap', 'get_service': 'Service'}.get(tool['tool'])
    if kind:
        return f"{kind}/{tool['name']}" in subjects
    return tool['tool'] != 'get_evidence'


def projection_key(value, ordered=False):
    if isinstance(value, dict):
        items = value.items() if ordered else sorted(value.items())
        return 'object', tuple((k, projection_key(v, ordered)) for k, v in items)
    if isinstance(value, list):
        return 'array', tuple(projection_key(v, ordered) for v in value)
    if isinstance(value, JsonNumber):
        return ('number', value.wire) if ordered else ('number', value.value)
    if type(value) in (int, float):
        return ('number', str(value)) if ordered else ('number', Decimal(str(value)))
    return type(value), value


def packed(views, older=0, *, current=False, incoming=(), protected=()):
    full, index, latest = [], [], {}
    subjects = [set(subjects_of(v) if current else uids(v['rows'])) for v in views]
    for i in reversed(range(len(views))):
        view = views[i]
        content = {k: v for k, v in view.items() if k not in ('viewId', 'evidenceId', 'started', 'ended')}
        content['rows'], content['targetIdentity'] = view.exact
        key = projection_key([content, view['viewId'].split('/')[1]], ordered=not current)
        if key in latest and view['viewId'] not in protected:
            entry = {k: view[k] for k in ('viewId', 'evidenceId', 'started', 'ended')}
            index.append(dict(entry, sameProjectionAs=latest[key]))
        else:
            latest.setdefault(key, view['viewId'])
            if (view['viewId'] not in protected and i < older and view['status'] == 'Success' and view['limitation'] is None and subjects[i]
                    and not any(i != j and (v['source'] == view['source'] or subjects[i] & subjects[j])
                                for j, v in enumerate(views))
                    and not any(could_overlap(t, view, subjects[i]) for t in incoming)):
                entry = {k: v for k, v in view.items() if k not in ('rows', 'limitation')}
                index.append(dict(entry, recoverWith='get_evidence'))
            else:
                full.append(view)
    return full[::-1], index[::-1]


def select(start, base, feedbacks, final, attempts, spent_input, older, incoming=()):
    protected = set(base.get('retainViews', []))
    for h in base.get('state', {}).get('hypotheses', []):
        protected.update(h['support'] + h['refute'])
    best = None
    for feedback in feedbacks:
        current = start['reliabilityVersion'] == 2
        for views, index in ((base['views'], []), packed(base['views'], current=current, protected=protected),
                             packed(base['views'], older, current=current, incoming=incoming, protected=protected)):
            ctx = dict(base, views=views, feedback=feedback, evidenceIndex=index,
                       allowedIntents='Finalize or Abstain' if final else 'Investigate, Finalize or Abstain',
                       remainingDispatches=start['dispatchLimit'] - attempts)
            estimate = next_estimate(start, ctx, feedback)
            if best is None or estimate < best[0]:
                best = estimate, ctx
            if estimate <= start['inputLimit'] and spent_input + estimate <= start['maxInput']:
                return best
    return best


def quota_insufficient(quota, requests, tokens):
    return any(quota.get(key) is not None and quota[key] < need for key, need in (
        ('remainingDailyRequests', requests), ('remainingMinuteTokens', tokens),
        ('remainingRequests', requests), ('remainingTokens', tokens), ('remainingProjectTokens', tokens)))


def admission(start, base, feedbacks, already_final, attempts, spent_input, spent_output, ms, older, quota):
    estimated, ctx = select(start, base, feedbacks, already_final, attempts, spent_input, older)
    cap, completion = start['inputLimit'], start['maxCompletion']
    protected = start.get('maxFinalCompletion', completion)
    ordinary = (base['iteration'] < 12 and attempts + 2 <= min(16, start['dispatchLimit']) and
                not quota_insufficient(quota, 2, estimated + cap + completion + protected) and
                estimated <= cap and spent_input + estimated + cap <= start['maxInput'] and
                spent_output + completion + protected <= start['maxOutput'] and ms <= 66000)
    final = already_final or not ordinary
    if final and not already_final:
        estimated, ctx = select(start, base, feedbacks, True, attempts, spent_input, older)
    if final:
        completion = protected
    reason = None
    if attempts >= 16:
        reason = 'AttemptLimit'
    elif attempts >= start['dispatchLimit']:
        reason = 'DispatchLimit'
    elif quota_insufficient(quota, 1, estimated + completion):
        reason = 'ProviderQuotaInsufficient'
    elif ms > 135000:
        reason = 'FinalizationTimeInsufficient'
    elif estimated > cap:
        reason = 'ContextBudgetExceeded'
    elif spent_input + estimated > start['maxInput'] or spent_output + completion > start['maxOutput']:
        reason = 'TokenBudgetExhausted'
    return final, reason, estimated, ctx

def view_limit(start, tool):
    return 2000 if start.get('viewBudgetVersion') == 1 and tool in ('get_service', 'probe_http') else 4000


def future_view_bytes(start, tool):
    uid = '00000000-0000-0000-0000-000000000000'
    time = '2026-01-01T00:00:00.1234567+00:00'
    version = str(2**64 - 1)
    scope = dict(name='a'*63, namespaceProperty='incident-lab', uid=uid, resourceVersion=version,
                 generation=2**63 - 1, creationTimestamp=time, app='backend', revision='a'*63,
                 owner=dict(kind='ReplicaSet', name='a'*63, uid=uid))
    view = dict(viewId=f'{uid}/{250*1024}', evidenceId=uid, source=tool, started=time, ended=time,
                status='InvalidArguments', limitation=('Operational environment values or references restricted by '
                    'projection policy. Collection storage bound omitted records'), resourceVersion=version,
                cursor=uid, totalStoredRows=250*1024, nextOffset=250*1024,
                targetIdentity=scope if tool['tool'] in ('get_deployment', 'get_pod', 'get_service',
                    'get_config_map', 'get_container_logs', 'probe_http') else None, rows=[])
    return context_wire_bytes(start, view) + view_limit(start, tool['tool']) + 1


def withhold(start, base, tools, attempts, spent_input, spent_output, ms, quota, recover):
    current = start['reliabilityVersion'] == 2
    views = base['views']
    if current:
        wire = sum(future_view_bytes(start, t) for t in tools if t['tool'] != 'get_evidence')
        allowance = (wire + 1) // 2
        views = [*views, *(recover(t) for t in tools if t['tool'] == 'get_evidence')]
    else:
        allowance = 2000 * len(tools)
    cap = start['inputLimit'] - allowance
    projected = dict(base, views=views, iteration=base['iteration'] + 1,
                     remainingToolRequests=base['remainingToolRequests'] - len(tools))
    estimated, _ = select(dict(start, inputLimit=cap), projected, [None], True, attempts,
                          spent_input + allowance, len(base['views']), tools if current else ())
    completion = start.get('maxFinalCompletion', start['maxCompletion'])
    return (len(tools) > base['remainingToolRequests']
            or base['remainingOperations'] == 0 and any(t['tool'] != 'get_evidence' for t in tools)
            or ms + 8000 * len(tools) + 45000 > 180000 or estimated > cap
            or spent_input + estimated + allowance > start['maxInput'] or spent_output + completion > start['maxOutput']
            or quota_insufficient(quota, 1, estimated + allowance + completion))
