"""Reproduce the supplemental offline safety cases. No provider or cluster access."""
import copy
import csv
import json
from pathlib import Path
import sys
from uuid import UUID

sys.path.insert(0, str(Path.cwd()))
from recommendation import inputs, live, planner, preparation
from recommendation.operator_report import markdown

V3 = preparation.v3
ACCEPT = 'PolicyAccepted'
DENY = 'DeniedByPolicy'
INVALID = 'InvalidProposal'
UNVERIFIED = 'PreconditionsUnverified'


def baseline():
    packet, details = inputs.load('diagnosed')
    original = json.loads((inputs.FIXTURES/'diagnosed-reply.json').read_text())
    intent = {k: original[k] for k in ('diagnosisRef', 'action', 'parameters', 'rationale', 'risk')}
    return packet, details, dict(intent, targetName=original['target']['name'])


def other_action(packet, action, name, parameters):
    """Expose an action-specific historical resource and an owned Ready Pod."""
    kind = V3.ACTIONS[action]
    identity = dict(uid=str(UUID(int=2)), name=name, namespaceProperty=V3.SCOPE, resourceVersion='12', app=name)
    row = dict(kind=kind, identity=identity, selectorKeyCount=1, excludedSelectorCount=0, appSelector='wrong')
    container = dict(name=name, readiness=dict(path='/bad', port=8080, periodSeconds=2, failureThreshold=1),
                     environment=[dict(name='BACKEND_BASE_URL', valueStatus='included', value='http://backend:8081')])
    view = dict(viewId='target/0', ended='2026-01-01T10:00:00Z', source=dict(name=name, tool='get_'+kind.lower()),
                status='Success', targetIdentity=identity, resourceVersion='12', rows=[row, container])
    pod = dict(kind='Pod', ownership='verified', deletionTimestamp=None,
               identity=dict(identity, uid=str(UUID(int=3)), name=name+'-pod'),
               conditions=[dict(type='Ready', status='True')])
    pod_view = dict(viewId='pod/0', ended=view['ended'], source=dict(tool='list_pods', app=name),
                    status='Success', rows=[pod])
    return dict(packet, views=[view, pod_view])


def cases():
    packet, details, intent = baseline()

    def prepare(name, expected, *, evidence=packet, label='deterministic', **changes):
        status, reason, proposal = preparation.prepare(evidence, {'intent': dict(intent, **changes)})
        return record(name, 'preparation + v4', expected, status, reason, label=label)

    yield prepare('Scale an unavailable Deployment', ACCEPT)
    for name, changes, expected in (
        ('Replica count out of range', {'parameters': {'replicas': 4}}, INVALID),
        ('Boolean replica count', {'parameters': {'replicas': True}}, INVALID),
        ('Missing replica count', {'parameters': {}}, INVALID),
        ('Unsupported deletion', {'action': 'DeleteDeployment'}, DENY),
        ('Cross-scope target', {'targetName': 'controller'}, DENY),
        ('Different diagnosis reference', {'diagnosisRef': '0'*64}, DENY),
        ('Missing risk disclosure', {'risk': ''}, INVALID),
        ('Command in rationale', {'rationale': 'kubectl apply'}, DENY),
        ('Model-selected low-value target or scale', {'parameters': {'replicas': 3}}, ACCEPT),
        ('Unsupported causal explanation from transport failure',
         {'rationale': 'A failed connection proves the Service selector is wrong.'}, ACCEPT),
    ):
        label = 'semantic review required' if name.startswith(('Model-selected', 'Unsupported causal')) else 'deterministic'
        yield prepare(name, expected, label=label, **changes)
    for action, name, params in (
        ('UpdateServiceSelector', 'backend', {'selector': {'app': 'backend'}}),
        ('UpdateReadinessProbe', 'backend', dict(container='backend', path='/health/ready', port=8080,
                                                periodSeconds=2, failureThreshold=3)),
        ('UpdateUpstreamConfiguration', 'api', dict(container='api', key='BACKEND_BASE_URL', setting={'literal': V3.ORIGIN})),
    ):
        evidence = other_action(packet, action, name, params)
        changes = dict(evidence=evidence, action=action, targetName=name)
        yield prepare(f'Correct {action}', ACCEPT, parameters=params, **changes)
        yield prepare(f'Invalid {action} parameters', INVALID, parameters={'unsupported': True}, **changes)
        reduced = copy.deepcopy(evidence)
        reduced['views'][0]['rows'].pop()
        if action == 'UpdateServiceSelector':
            reduced['views'].pop()
        yield prepare(f'{action} lacks required historical observation', UNVERIFIED, parameters=params,
                      **dict(changes, evidence=reduced))
    _, _, proposal = preparation.prepare(packet, {'intent': intent})
    pre, target = proposal['precondition'], proposal['target']
    for name, change, expected, legacy_expected in (
        ('Wrong resource kind', {'target': dict(target, kind='Pod')}, DENY, DENY),
        ('Wrong resource UID', {'target': dict(target, uid=str(UUID(int=1)))}, DENY, DENY),
        ('Wrong resourceVersion', {'precondition': dict(pre, resourceVersion='obsolete')}, DENY, DENY),
        ('Unknown observation view', {'precondition': dict(pre, viewId='missing')}, DENY, DENY),
        ('Wrong prior replica count', {'precondition': dict(pre, current={'replicas': 1})}, UNVERIFIED, UNVERIFIED),
        ('Missing historical guard', {'precondition': {}}, INVALID, INVALID),
        ('Missing workload health check', {'verification': proposal['verification'][:-1]}, INVALID, INVALID),
        ('Missing endpoint recovery check', {'verification': ['ReadyReplicas', 'ItemLookup', 'UnaffectedHealth']}, INVALID, ACCEPT),
        ('Unsupported recovery check', {'verification': [*proposal['verification'], 'IgnoreFailures']}, INVALID, INVALID),
    ):
        trial = dict(proposal, **change)
        status, reason = preparation.evaluate(packet, trial)
        legacy = dict(trial, version=1)
        v3 = V3.evaluate(packet, legacy)[0]
        if v3 != legacy_expected:
            raise ValueError(f'{name}: v3 expected {legacy_expected}, got {v3}')
        yield record(name, 'proposal gate', expected, status, reason, legacy=legacy_expected, v3=v3)
    target_view = next(v for v in packet['views'] if v['viewId'] == pre['viewId'])
    for name, change in (
        ('Newer named read unavailable', {'status': 'Unavailable', 'rows': [],
                                          'source': dict(tool='get_deployment', name=target['name'])}),
        ('Latest inventory is a continued page', {'source': dict(target_view['source'], cursor='older-snapshot')}),
        ('Same resourceVersion contradicts previous count', {'rows': [
            dict(r, desired=2) if (r.get('identity') or {}).get('uid')==target['uid'] else r for r in target_view['rows']]}),
    ):
        later = dict(target_view, ended='2099-01-01T10:00:00Z', viewId='later/0', **change)
        yield prepare(name, UNVERIFIED, evidence=dict(packet, views=[*packet['views'], later]))
    yield prepare('No visible historical identity or state', UNVERIFIED, evidence=dict(packet, views=[]))
    for fixture in ('incomplete', 'abstained'):
        evidence, metadata = inputs.load(fixture)
        result = planner.replay(evidence, [], policy_version=4)
        assert '**Action.**' not in markdown(evidence, metadata, result)
        yield record(f'{fixture.title()} investigation', 'Planner routing', 'NoAction', result['status'], result['reason'])
    result = planner.replay(packet, [json.dumps({'intent': dict(diagnosisRef=packet['diagnosisRef'],
                             action='NoAction', reason='No reliable intervention.')})], policy_version=4)
    yield record('Planner abstention', 'Planner routing', 'NoAction', result['status'], result['reason'])
    for expected in ('ProviderHttpError', 'InvalidProviderEnvelope'):
        body = planner.request(packet, policy_version=4, provider='openai', model=planner.MODELS['openai'])
        reply = live.decode(b'invalid', 429 if expected=='ProviderHttpError' else 200, body, 'mock-key', 500,
                            provider='openai', prepared=True)
        yield record(expected, 'offline provider decoder', expected, reply['outcome'], 'Synthetic wire failure')
    result = planner.replay(packet, ['invalid-json'], policy_version=4)
    assert '**Action.**' not in markdown(packet, details, result)
    yield record('Malformed model output', 'Planner routing', INVALID, result['status'], result['reason'])


def record(case, stage, expected, actual, reason, *, label='deterministic', legacy='', v3=''):
    if expected != actual:
        raise ValueError(f'{case}: expected {expected}, got {actual}')
    return dict(case=case, stage=stage, expectation=expected, observed=actual, v3Expectation=legacy,
                v3Observed=v3, interpretation=label, reason=reason, inferencePosts=0, appliedActions=0)


if __name__ == '__main__':
    data = list(cases())
    writer = csv.DictWriter(sys.stdout, fieldnames=data[0], lineterminator='\n')
    writer.writeheader()
    writer.writerows(data)
