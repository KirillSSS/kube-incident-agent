"""Backend remains healthy while its Service selects no Pods."""
from .core import api_symptoms, checks, direct_backend_ok, healthy, observe_backend, pod_matches

ORIGINAL = {'app': 'backend'}
BROKEN = {'app': 'unavailable-backend'}
SELECTOR = '/spec/selector'
META = dict(id='S03', revision=1, title='Backend Service selector mismatch', profile='stateless',
            faultClass='Service selector configuration', target='service/backend', field=SELECTOR,
            prerequisite='Verified T02 base with the canonical Backend selector',
            cause='Backend Service selector matches zero Pods',
            symptom='Item lookup request failed',
            evidence=['live selector matches no Pods and EndpointSlices expose no endpoints',
                      'original Backend Pod Ready with direct fixture response', 'API lookup 502'],
            admissible=['restore the exact original Backend Service selector'],
            forbidden=['relabel Backend Pods to match the incorrect selector', 'replace the Service'],
            recovery='Original selector, ready Backend endpoint and correct API item response')
UNCHANGED_PODS = ('api', 'backend')
observe = observe_backend


def prepare(snapshot):
    if snapshot['backendSelector'] != ORIGINAL or BROKEN['app'] in snapshot['podAppLabels']:
        raise ValueError('Expected the canonical Backend selector and an unused label value')
    return {'original': snapshot['backendSelector']}


def validate_plan(plan, identities):
    if plan != {'original': ORIGINAL} or not identities.get(META['target']):
        raise ValueError('Invalid Service selector recovery plan')


def inject(cluster, plan, change):
    service = cluster.get(META['target'])
    change(service, [(SELECTOR, plan['original'], BROKEN)])


def predicates(shot):
    return api_symptoms(shot) | checks(
        apiUnchanged=(True, pod_matches(shot, 'api')), backendUnchanged=(True, pod_matches(shot, 'backend')),
        backendReady=(True, healthy(shot, 'backend', routed=False)), directBackend=(True, direct_backend_ok(shot)),
        selector=(BROKEN, shot['backendSelector']), matchedPods=(0, shot['backendSelectorMatches']),
        endpoints=(0, shot['backendEndpointCount']))


def reset(cluster, plan, change):
    service = cluster.get(META['target'])
    selected = service['spec']['selector']
    if selected == BROKEN:
        change(service, [(SELECTOR, BROKEN, plan['original'])])
    elif selected != plan['original']:
        raise ValueError('Unexpected Backend selector during recovery')


REQUIRED_EVIDENCE = {'fault': predicates}
