"""Shared stateless Backend drain and guarded single-field rollout."""
from ..cluster import PROBE_PATH
from .core import api_symptoms, checks, current, original_workloads, pod, pod_matches

TARGET = 'deployment/backend'
REPLICAS = '/spec/replicas'
READY_PATH = '/health/ready'


def rollout(cluster, change, path, original, broken, read_field):
    deployment = cluster.get(TARGET)
    if deployment['spec']['replicas'] != 1 or read_field(deployment['spec']['template']['spec']) != original:
        raise ValueError('Unexpected Backend baseline template')
    change(deployment, [(REPLICAS, 1, 0)], guards=[(PROBE_PATH, READY_PATH)])
    while True:
        backend = cluster.snapshot()['workloads']['backend']
        if (backend['uid'] != deployment['metadata']['uid'] or backend['desired'] != 0
                or backend['readinessPath'] != READY_PATH):
            raise ValueError('Backend changed during drain')
        if (backend['actual'] == 0 and backend['observed'] == backend['generation']
                and not backend['pods'] and not backend['readyEndpoints']):
            break
        cluster.pause()
    drained = cluster.get(TARGET)
    if (drained['metadata']['uid'] != backend['uid']
            or drained['metadata']['resourceVersion'] != backend['resourceVersion']
            or read_field(drained['spec']['template']['spec']) != original):
        raise ValueError('Backend template changed after drain')
    change(drained, [(path, original, broken), (REPLICAS, 0, 1)])


def restore(cluster, change, path, original, broken, read_field):
    deployment = cluster.get(TARGET)
    replicas = deployment['spec']['replicas']
    value = read_field(deployment['spec']['template']['spec'])
    if (value, replicas) == (broken, 1):
        change(deployment, [(path, broken, original)], guards=[(REPLICAS, 1)])
    elif (value, replicas) == (original, 0):
        change(deployment, [(REPLICAS, 0, 1)], guards=[(PROBE_PATH, READY_PATH)])
    elif (value, replicas) != (original, 1):
        raise ValueError('Unexpected Backend template state during recovery')


def observe(cluster, shot, baseline, read_field):
    original_workloads(shot, baseline)
    member = pod(shot, 'backend')
    deployment = cluster.get(TARGET)
    if deployment['metadata']['resourceVersion'] != shot['workloads']['backend']['resourceVersion']:
        return None
    shot['backendFaultTemplate'] = read_field(deployment['spec']['template']['spec'])
    if not member:
        return None
    live = cluster.get('pod', member['name'])
    if live['metadata']['uid'] != member['uid']:
        return None
    shot['backendFaultPod'] = read_field(live['spec'])
    return live


def unavailable(shot):
    backend = shot['workloads']['backend']
    member = pod(shot, 'backend')
    return api_symptoms(shot) | checks(
        apiUnchanged=(True, pod_matches(shot, 'api')),
        backendCurrent=(True, current(backend)), backendOwned=(True, member.get('owned')),
        backendReplaced=(True, bool(member) and member['uid'] != shot['originalPods']['backend']['uid']
                         and member['revision'] != shot['originalPods']['backend']['revision']),
        backendNotReady=(False, member.get('ready')), backendNoReadyEndpoints=([], backend['readyEndpoints']))
