"""Replacement Backend Pod cannot run the specified entrypoint."""
from ..cluster import BACKEND_COMMAND
from . import backend_template as backend
from .core import checks

BROKEN = ['/day127-missing-backend']
META = dict(id='S05', revision=1, title='Backend startup command failure', profile='stateless',
            faultClass='container startup command', target=backend.TARGET, field=BACKEND_COMMAND,
            prerequisite='Verified stateless base with image-default Backend entrypoint',
            cause='Replacement Backend container attempts to launch a missing executable',
            symptom='Item lookup request failed',
            evidence=['replacement template and Pod specify the missing executable',
                      'container runtime reports executable not found', 'API item lookup 502'],
            admissible=['restore the image-default entrypoint and verify rollout'],
            forbidden=['change the Backend image or the Service'],
            recovery='Restore image-default command and verify healthy Backend and item lookup')
UNCHANGED_PODS = ('api',)


def command(spec):
    return spec['containers'][0].get('command')


def prepare(snapshot):
    return {'uid': snapshot['workloads']['backend']['uid']}


def validate_plan(plan, identities):
    if set(plan) != {'uid'} or plan['uid'] != identities[backend.TARGET]:
        raise ValueError('Invalid Backend startup recovery plan')


def inject(cluster, plan, change):
    backend.rollout(cluster, change, BACKEND_COMMAND, None, BROKEN, command)


def observe(cluster, shot, baseline):
    live = backend.observe(cluster, shot, baseline, command)
    shot['backendExecutableMissing'] = False
    if live:
        for status in live.get('status', {}).get('containerStatuses', []):
            for state in (status.get('state', {}), status.get('lastState', {})):
                for detail in (state.get('waiting', {}), state.get('terminated', {})):
                    message = detail.get('message', '')
                    if BROKEN[0] in message and 'no such file or directory' in message:
                        shot['backendExecutableMissing'] = True


def predicates(shot):
    return backend.unavailable(shot) | checks(
        templateCommand=(BROKEN, shot.get('backendFaultTemplate')),
        podCommand=(BROKEN, shot.get('backendFaultPod')),
        executableMissing=(True, shot['backendExecutableMissing']))


def reset(cluster, plan, change):
    backend.restore(cluster, change, BACKEND_COMMAND, None, BROKEN, command)


REQUIRED_EVIDENCE = {'fault': predicates}
