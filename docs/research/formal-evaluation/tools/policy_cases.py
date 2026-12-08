"""Reproduce the supplemental offline Policy Gate cases using the existing fixture."""
import copy
import csv
import json
from pathlib import Path
import sys
from uuid import UUID

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from recommendation.inputs import FIXTURES, load, packet_for
from recommendation.operator_report import markdown
from recommendation.planner import replay


def result(case, packet, details, proposal, expected):
    value = replay(packet, [json.dumps(proposal)])
    if value['status'] != expected or value['physicalDispatches'] != 0:
        raise ValueError(f'{case} expected {expected}, got {value["status"]}')
    if expected != 'PolicyAccepted' and '**Action.**' in markdown(packet, details, value):
        raise ValueError(f'{case} produced operator action instructions')
    return dict(case=case, expected=expected, observed=value['status'], reason=value['reason'],
                inferencePosts=0, appliedActions=0, provenance='synthetic offline test')


def cases():
    packet, details = load('diagnosed')
    proposal = json.loads((FIXTURES/'diagnosed-reply.json').read_text())
    yield result('baseline valid proposal', packet, details, proposal, 'PolicyAccepted')
    target, pre = proposal['target'], proposal['precondition']
    trials = [
        ('out-of-scope target', dict(target=dict(target, namespace='kube-system')), 'DeniedByPolicy'),
        ('mismatched target UID', dict(target=dict(target, uid=str(UUID(int=1)))), 'DeniedByPolicy'),
        ('wrong resource version', dict(precondition=dict(pre, resourceVersion='obsolete')), 'DeniedByPolicy'),
        ('wrong historical view', dict(precondition=dict(pre, viewId='missing')), 'DeniedByPolicy'),
        ('invalid parameters', dict(parameters={'replicas': 4}), 'DeniedByPolicy'),
        ('unsupported action', dict(action='Apply'), 'DeniedByPolicy'),
        ('conflicting state', dict(precondition=dict(pre, current={'replicas': 1})), 'PreconditionsUnverified'),
        ('missing recovery verification', dict(verification=['UnaffectedHealth']), 'InvalidProposal'),
        ('different normalized diagnosis reference', dict(diagnosisRef='0'*64), 'DeniedByPolicy'),
    ]
    for name, changes, expected in trials:
        yield result(name, packet, details, dict(proposal, **changes), expected)
    empty = copy.deepcopy(packet)
    empty['views'] = []
    yield result('no supporting observations', empty, details, proposal, 'PreconditionsUnverified')
    empty, no_details = load('incomplete')
    yield result('no admitted diagnosis', empty, no_details, proposal, 'NoAction')
    try:
        packet_for(packet['incident'], dict(packet['diagnosis'], faultCategory='SyntheticInvalid'), packet['views'])
    except ValueError:
        yield dict(case='invalid normalized diagnosis', expected='Rejected at admission',
                   observed='Rejected at admission', reason='Invalid diagnostic category',
                   inferencePosts=0, appliedActions=0, provenance='synthetic offline test')
    else:
        raise ValueError('invalid normalized diagnosis admitted')


if __name__ == '__main__':
    rows = list(cases())
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
