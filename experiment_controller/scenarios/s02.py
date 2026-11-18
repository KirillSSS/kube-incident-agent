"""Backend readiness failure with no old healthy replica."""
from ..cluster import PROBE_PATH
from .core import api_symptoms, checks, current, fresh, original_workloads, pod, pod_matches, running

ORIGINAL = '/health/ready'
BROKEN = '/readiness-missing'
REPLICAS = '/spec/replicas'
META = dict(id='S02', revision=1, title='Backend readiness probe failure', profile='stateless',
            faultClass='readiness probe configuration', target='deployment/backend', field=PROBE_PATH,
            prerequisite='Verified T02 base with a single Backend replica and the canonical readiness path',
            cause='Backend readiness probes receive HTTP 404',
            symptom='Item lookup request failed',
            evidence=['current Backend Pod Running and NotReady with path returning 404',
                      'fresh kubelet readiness failure for that Pod', 'no ready endpoint and API lookup 502'],
            admissible=['restore the Backend readiness path and wait for a ready endpoint'],
            forbidden=['change Service readiness routing', 'disable readiness or liveness probes'],
            recovery='Original readiness probe and one Ready Backend replica with a correct item fixture')
UNCHANGED_PODS = ('api',)
AWAIT_EVIDENCE = True


def prepare(snapshot):
    backend = snapshot['workloads']['backend']
    plan = dict(uid=backend['uid'], original=backend['readinessPath'], replicas=backend['desired'])
    validate_plan(plan, {META['target']: backend['uid']})
    return plan


def validate_plan(plan, identities):
    if (set(plan) != {'uid', 'original', 'replicas'} or plan['uid'] != identities[META['target']]
            or plan['original'] != ORIGINAL or type(plan['replicas']) is not int or plan['replicas'] != 1):
        raise ValueError('Invalid Backend readiness recovery plan')


def inject(cluster, plan, change):
    deployment = cluster.get(META['target'])
    change(deployment, [(REPLICAS, 1, 0)], guards=[(PROBE_PATH, ORIGINAL)])
    while True:
        backend = cluster.snapshot()['workloads']['backend']
        if backend['uid'] != plan['uid'] or backend['desired'] != 0 or backend['readinessPath'] != ORIGINAL:
            raise ValueError('Backend changed during scale-down')
        if (backend['actual'] == 0 and backend['observed'] == backend['generation']
                and not backend['pods'] and not backend['readyEndpoints']):
            break
        cluster.pause()
    # Use the version from the drained observation, with replica and probe preconditions.
    drained = {'metadata': {'uid': backend['uid'], 'resourceVersion': backend['resourceVersion']}}
    change(drained, [(PROBE_PATH, ORIGINAL, BROKEN), (REPLICAS, 0, 1)])


def observe(cluster, shot, baseline):
    original_workloads(shot, baseline)


def predicates(shot):
    backend, member = shot['workloads']['backend'], pod(shot, 'backend')
    return api_symptoms(shot) | checks(
        apiUnchanged=(True, pod_matches(shot, 'api')), currentBackend=(True, current(backend)),
        backendReplaced=(True, pod_matches(shot, 'backend', replaced=True)),
        backendRunning=(True, running(member)), backendReady=(False, member.get('ready')),
        deploymentReadyReplicas=(0, backend['ready']),
        templateProbePath=(BROKEN, backend['readinessPath']), podProbePath=(BROKEN, member.get('readinessPath')),
        readyEndpoints=(0, len(backend['readyEndpoints'])), selector=({'app': 'backend'}, shot['backendSelector']))


def probe_event(shot):
    member = pod(shot, 'backend')
    matched = any(event['uid'] == member.get('uid') and event['reason'] == 'Unhealthy'
                  and event['reporter'] == 'kubelet' and event['readinessHttp404'] is True
                  and fresh(event['time'], member.get('createdAt'), shot['collectedAt'])
                  for event in shot['events'] if isinstance(event, dict))
    return checks(readinessEvent=(True, matched))


def reset(cluster, plan, change):
    deployment = cluster.get(META['target'])
    replicas = deployment['spec']['replicas']
    path = deployment['spec']['template']['spec']['containers'][0]['readinessProbe']['httpGet']['path']
    if (path, replicas) == (BROKEN, 1):
        change(deployment, [(PROBE_PATH, BROKEN, plan['original'])], guards=[(REPLICAS, 1)])
    elif (path, replicas) == (ORIGINAL, 0):
        change(deployment, [(REPLICAS, 0, plan['replicas'])], guards=[(PROBE_PATH, ORIGINAL)])
    elif (path, replicas) != (ORIGINAL, 1):
        raise ValueError('Unexpected Backend probe or replica count during recovery')


REQUIRED_EVIDENCE = {'fault': predicates, 'probe_failure': probe_event}
