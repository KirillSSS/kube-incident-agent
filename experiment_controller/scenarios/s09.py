"""Backend Service forwards to a port with no application listener."""
from .core import api_symptoms, checks, direct_backend_ok, healthy, observe_backend, pod_matches
from .s03 import ORIGINAL as BASELINE_SELECTOR

TARGET = 'service/backend'
PORT_PATH = '/spec/ports/0/targetPort'
ORIGINAL, BROKEN = 8080, 18080
PORT_FIELDS = {'name': 'http', 'port': ORIGINAL, 'protocol': 'TCP'}
PORT_GUARDS = tuple((f'/spec/ports/0/{key}', value) for key, value in PORT_FIELDS.items())
META = dict(id='S09', revision=1, title='Backend Service target port mismatch', profile='stateless',
            faultClass='Service port configuration', target=TARGET, field=PORT_PATH,
            prerequisite='Verified stateless baseline with one canonical Backend Service port',
            cause='Backend Service forwards to a port without the workload listener',
            symptom='Item lookup request failed',
            evidence=['Backend Service and selected EndpointSlice expose the wrong port',
                      'Original Ready Backend Pod serves the direct fixture', 'API lookup 502'],
            admissible=['restore the original Backend Service targetPort'],
            forbidden=['change the application listener', 'replace the Service'],
            recovery='Original target port and healthy API item lookup with original Pods')
UNCHANGED_PODS = ('api', 'backend')
observe = observe_backend


def target_port(ports):
    if (not isinstance(ports, list) or len(ports) != 1
            or not isinstance(ports[0], dict)
            or any(ports[0].get(key) != value for key, value in PORT_FIELDS.items())):
        raise ValueError('Expected the canonical Backend Service port')
    port = ports[0].get('targetPort')
    if type(port) is not int:
        raise ValueError('Expected a numeric Backend Service target port')
    return port


def prepare(snapshot):
    if (target_port(snapshot['backendPorts']) != ORIGINAL or snapshot['backendEndpointPorts'] != [ORIGINAL]
            or snapshot['backendSelector'] != BASELINE_SELECTOR):
        raise ValueError('Expected the canonical Backend Service path')
    return {'original': ORIGINAL}


def validate_plan(plan, identities):
    if plan != {'original': ORIGINAL} or type(plan['original']) is not int or not identities.get(TARGET):
        raise ValueError('Invalid Backend Service port recovery plan')


def inject(cluster, plan, change):
    service = cluster.get(TARGET)
    if target_port(service['spec']['ports']) != plan['original']:
        raise ValueError('Backend Service port changed since baseline')
    change(service, [(PORT_PATH, plan['original'], BROKEN)], guards=PORT_GUARDS)


def predicates(shot):
    try:
        port = target_port(shot['backendPorts'])
    except ValueError:
        port = None
    return api_symptoms(shot) | checks(
        apiUnchanged=(True, pod_matches(shot, 'api')), backendUnchanged=(True, pod_matches(shot, 'backend')),
        backendReady=(True, healthy(shot, 'backend')), directBackend=(True, direct_backend_ok(shot)),
        selector=(BASELINE_SELECTOR, shot['backendSelector']), targetPort=(BROKEN, port),
        readyEndpointPorts=([BROKEN], shot['backendEndpointPorts']))


def reset(cluster, plan, change):
    service = cluster.get(TARGET)
    port = target_port(service['spec']['ports'])
    if port == BROKEN:
        change(service, [(PORT_PATH, BROKEN, plan['original'])], guards=PORT_GUARDS)
    elif port != plan['original']:
        raise ValueError('Unexpected Backend Service port during recovery')


REQUIRED_EVIDENCE = {'fault': predicates}
