"""Shared checks for the single-replica stateless scenarios."""
from ..evidence import timestamp


def checks(**pairs):
    return {name: dict(expected=expected, observed=observed, passed=observed == expected)
            for name, (expected, observed) in pairs.items()}


def pod(shot, service):
    pods = shot['workloads'][service]['pods']
    return pods[0] if len(pods) == 1 else {}


def current(workload):
    return (workload['observed'] == workload['generation']
            and workload['desired'] == workload['actual'] == workload['updated'] == 1)


def healthy(shot, service, *, routed=True):
    workload = shot['workloads'][service]
    member = pod(shot, service)
    return (current(workload) and workload['ready'] == 1 and member.get('ready') is True
            and running(member) and (not routed or workload['readyEndpoints'] == [member['uid']]))


def running(member):
    return (member.get('phase') == 'Running' and member.get('running') is True
            and member.get('owned') is True and member.get('terminating') is False
            and member.get('restarts') == 0)


def api_symptoms(shot):
    http = shot['http']
    return checks(apiReady=(True, healthy(shot, 'api')), localReadiness=(200, http['ready']),
                  itemStatus=(502, http['status']), upstreamError=('UPSTREAM_UNAVAILABLE', http.get('code')))


def original_workloads(shot, baseline):
    shot['originalPods'] = {name: {key: w['pods'][0][key] for key in ('uid', 'revision', 'images', 'node')}
                            for name, w in baseline['workloads'].items()}


def pod_matches(shot, service, *, replaced=False):
    actual, original = pod(shot, service), shot['originalPods'][service]
    if not actual:
        return False
    return (actual['images'] == original['images'] and actual['node'] == original['node']
            and bool(actual['revision']) and (actual['revision'] != original['revision']) == replaced
            and (actual['uid'] != original['uid']) == replaced)


def observe_backend(cluster, shot, baseline):
    original_workloads(shot, baseline)
    member = pod(shot, 'backend')
    if member.get('ready'):
        try:
            shot['backendHttp'] = cluster.probe(backend_pod=member['name'])
        except (ValueError, RuntimeError, OSError) as exc:
            shot['backendHttp'] = {'unavailable': type(exc).__name__}


def direct_backend_ok(shot):
    response = shot.get('backendHttp', {})
    return (bool(response.get('requestId')) and response.get('pod') == pod(shot, 'backend').get('name')
            and response.get('ready') == response.get('status') == 200 and response.get('fixture') is True)


def fresh(value, begin, end):
    try:
        return timestamp(begin) <= timestamp(value) <= timestamp(end)
    except (AttributeError, TypeError, ValueError):
        return False
