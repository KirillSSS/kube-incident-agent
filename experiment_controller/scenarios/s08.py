"""Replacement Backend Pod requires a hostname absent from the cluster."""
from ..cluster import BACKEND_HOSTNAME
from . import backend_template as backend
from .core import checks, pod

LABEL = 'kubernetes.io/hostname'
ORIGINAL = 'kube-incident-agent-worker2'
BROKEN = 'day127-no-such-worker'
META = dict(id='S08', revision=1, title='Unschedulable Backend Pod', profile='stateless',
            faultClass='unsatisfiable node selector', target=backend.TARGET, field=BACKEND_HOSTNAME,
            prerequisite='Verified stateless base on the original Backend worker',
            cause='Backend requires a node hostname that does not exist',
            symptom='Item lookup request failed',
            evidence=['matching Deployment and Pod selector with no matching worker',
                      'scheduler declares the replacement Pod unschedulable', 'API lookup 502'],
            admissible=['restore the original Backend worker selector and verify rescheduling'],
            forbidden=['change node labels or cluster infrastructure'],
            recovery='Restore the original selector and verify healthy Backend and item lookup')
UNCHANGED_PODS = ('api',)


def selector(spec):
    return spec.get('nodeSelector', {}).get(LABEL)


def hostnames(cluster):
    return sorted(item['metadata']['labels'][LABEL] for item in cluster.get('nodes')['items'])


def prepare(snapshot):
    return {'uid': snapshot['workloads']['backend']['uid']}


def validate_plan(plan, identities):
    if set(plan) != {'uid'} or plan['uid'] != identities[backend.TARGET]:
        raise ValueError('Invalid Backend placement recovery plan')


def inject(cluster, plan, change):
    names = hostnames(cluster)
    if ORIGINAL not in names or BROKEN in names:
        raise ValueError('Unexpected worker hostname set')
    backend.rollout(cluster, change, BACKEND_HOSTNAME, ORIGINAL, BROKEN, selector)


def observe(cluster, shot, baseline):
    live = backend.observe(cluster, shot, baseline, selector)
    shot['backendWorkerHostnames'] = hostnames(cluster)
    shot['backendUnschedulable'] = bool(live and any(
        c['type'] == 'PodScheduled' and c['status'] == 'False' and c.get('reason') == 'Unschedulable'
        for c in live.get('status', {}).get('conditions', [])))


def predicates(shot):
    member = pod(shot, 'backend')
    return backend.unavailable(shot) | checks(
        templateHostname=(BROKEN, shot.get('backendFaultTemplate')),
        podHostname=(BROKEN, shot.get('backendFaultPod')),
        noMatchingNode=(True, BROKEN not in shot['backendWorkerHostnames']),
        podPending=('Pending', member.get('phase')), nodeUnassigned=(None, member.get('node')),
        unschedulable=(True, shot['backendUnschedulable']))


def reset(cluster, plan, change):
    backend.restore(cluster, change, BACKEND_HOSTNAME, ORIGINAL, BROKEN, selector)


REQUIRED_EVIDENCE = {'fault': predicates}
