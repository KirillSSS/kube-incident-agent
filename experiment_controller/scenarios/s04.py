"""API uses a valid origin with an absent Service hostname."""
from ..cluster import API_ENV, UPSTREAM
from .core import api_symptoms, checks, direct_backend_ok, fresh, healthy, observe_backend, pod, pod_matches

SERVICE = 'catalog-upstream-unavailable'
HOST = SERVICE + '.incident-lab.svc.cluster.local'
BROKEN = {'name': UPSTREAM, 'value': f'http://{HOST}.:8080'}
META = dict(id='S04', revision=1, title='Incorrect API upstream hostname', profile='stateless',
            faultClass='upstream hostname configuration', target='deployment/api', field=API_ENV,
            prerequisite='Verified T02 base, ConfigMap-backed upstream env and absent test hostname',
            cause='Replacement API consumes a valid origin with a nonexistent Service hostname',
            symptom='Item lookup request failed',
            evidence=['new Ready API Pod with changed upstream value and healthy Backend',
                      'API lookup 502 with fresh request-correlated DNS or connection failure'],
            admissible=['restore the API upstream ConfigMap reference and verify rollout'],
            forbidden=['change cluster DNS', 'replace the Backend Service'],
            recovery='API Pod consumes the original ConfigMap reference and returns the item fixture')
UNCHANGED_PODS = ('backend',)
AWAIT_EVIDENCE = True
observe = observe_backend


def valid_reference(env):
    if not isinstance(env, dict):
        return False
    ref = env.get('valueFrom', {}).get('configMapKeyRef', {})
    return (set(env) == {'name', 'valueFrom'} and env['name'] == UPSTREAM
            and ref == {'name': 'api-config', 'key': UPSTREAM}
            and env['valueFrom'] == {'configMapKeyRef': ref})


def prepare(snapshot):
    api = snapshot['workloads']['api']
    if SERVICE in snapshot['serviceNames'] or not valid_reference(api['upstream']):
        raise ValueError('Expected a ConfigMap-backed upstream and an unused fault hostname')
    return {'original': api['upstream']}


def validate_plan(plan, identities):
    if set(plan) != {'original'} or not valid_reference(plan['original']) or not identities.get(META['target']):
        raise ValueError('Invalid API upstream recovery plan')


def inject(cluster, plan, change):
    deployment = cluster.get(META['target'])
    # Changing the Pod template forces a rollout and leaves the source ConfigMap intact.
    change(deployment, [(API_ENV, plan['original'], BROKEN)])


def predicates(shot):
    return api_symptoms(shot) | checks(
        apiReplaced=(True, pod_matches(shot, 'api', replaced=True)),
        templateUpstream=(BROKEN, shot['workloads']['api']['upstream']),
        podUpstream=(BROKEN, pod(shot, 'api').get('upstream')),
        missingService=(True, SERVICE not in shot['serviceNames']),
        backendReady=(True, healthy(shot, 'backend')), backendUnchanged=(True, pod_matches(shot, 'backend')),
        directBackend=(True, direct_backend_ok(shot)))


def upstream_log(shot):
    api = pod(shot, 'api')
    rows = shot['logs'].get(api.get('name'), {}).get('lines', [])
    matched = any(row.get('requestId') == shot['http']['requestId']
                  and row.get('service') == 'api' and row.get('operation') == 'backend_lookup'
                  and row.get('errorCategory') in ('dns', 'connection')
                  and str(row.get('upstreamHost', '')).rstrip('.') == HOST
                  and fresh(row.get('timestamp'), shot['time'], shot['collectedAt']) for row in rows)
    return checks(correlatedUpstreamFailure=(True, matched))


def reset(cluster, plan, change):
    deployment = cluster.get(META['target'])
    env = deployment['spec']['template']['spec']['containers'][0]['env'][0]
    if env == BROKEN:
        change(deployment, [(API_ENV, BROKEN, plan['original'])])
    elif env != plan['original']:
        raise ValueError('Unexpected API upstream configuration during recovery')


REQUIRED_EVIDENCE = {'fault': predicates, 'upstream_log': upstream_log}
