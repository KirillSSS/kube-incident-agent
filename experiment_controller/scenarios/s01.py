"""Private scale-to-zero scenario and independent predicates."""
META = dict(id='S01', revision=2, title='Backend scaled to zero', profile='stateless',
            faultClass='replica configuration', target='deployment/backend', field='/spec/replicas',
            prerequisite='Verified T02 stateless baseline', cause='Backend desired replicas set to zero',
            symptom='Item lookup request failed', evidence=['zero replicas, Pods and ready endpoints',
            'Ready API returns HTTP 502'], admissible=['restore deployment/backend replicas to 1'],
            forbidden=['scale deployment/api', 'delete namespace/incident-lab'],
            recovery='Backend Ready on worker2 with one endpoint and correct item fixture')


def prepare(snapshot):
    backend = snapshot['workloads']['backend']
    if backend['desired'] != 1:
        raise ValueError('Backend desired replicas differs from canonical baseline')
    return dict(uid=backend['uid'], original=1, injected=0, version=backend['resourceVersion'])


def validate_plan(plan, identities):
    if (set(plan) != {'uid', 'original', 'injected', 'version'}
            or plan['uid'] != identities['deployment/backend']
            or not isinstance(plan['version'], str) or not plan['version']
            or type(plan['original']) is not int or plan['original'] != 1
            or type(plan['injected']) is not int or plan['injected'] != 0):
        raise ValueError('Invalid S01 recovery plan')


def inject(cluster, plan, change=None):
    cluster.patch(plan['uid'], 1, 0, plan['version'])


def predicates(snapshot):
    api, backend = (snapshot['workloads'][s] for s in ('api', 'backend'))
    http = snapshot['http']
    expected = {'desired': 0, 'actual': 0, 'currentGeneration': True, 'pods': 0,
                'readyEndpoints': 0, 'apiReady': True, 'localReadiness': 200, 'itemStatus': 502}
    observed = dict(desired=backend['desired'], actual=backend['actual'],
                    currentGeneration=backend['observed'] == backend['generation'],
                    pods=len(backend['pods']), readyEndpoints=len(backend['readyEndpoints']),
                    apiReady=api['ready'] == 1 and len(api['pods']) == 1 and api['pods'][0]['ready'],
                    localReadiness=http['ready'], itemStatus=http['status'])
    return {k: dict(expected=v, observed=observed[k], passed=v == observed[k]) for k,v in expected.items()}


def reset(cluster, plan, change=None):
    d = cluster.get('deployment', 'backend')
    if d['metadata']['uid'] != plan['uid'] or d['spec']['replicas'] not in (0, 1):
        raise ValueError('Unexpected Backend identity or replica count')
    version = d['metadata']['resourceVersion']
    if version == plan['version']:
        raise ValueError('Injection version still current. Keep the lab reserved and retry reset '
                         'after the request settles or the Deployment version advances.')
    if d['spec']['replicas'] == 0:
        cluster.patch(plan['uid'], 0, 1, version)


REQUIRED_EVIDENCE = {'fault': predicates}
