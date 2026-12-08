"""Post-evaluation intent contract and historical preparation for Policy Gate v4."""
from . import policy as v3

POLICY_VERSION = 4
POLICY_REVISION = 'acquisition-v1'
RECOVERY_CHECKS = {
    'ReadyReplicas': 'Confirm the target Deployment has the proposed desired, Ready and available replica counts.',
    'SelectorApplied': 'Read the target Service and confirm its selector matches the proposed value.',
    'ReadyEndpoints': 'Confirm the target Service has Ready, non-terminating endpoints backed by the intended Pods.',
    'LocalReadiness': 'Confirm the affected workload reports local readiness after the change.',
    'RolloutConverged': 'Confirm the Deployment controller observed the new generation and replacement Pods use the intended template.',
    'EffectiveUpstreamSetting': 'Confirm the new Pods use the proposed upstream value or the intended ConfigMap value.',
    'ItemLookup': 'Run the affected API item lookup and confirm HTTP success and the expected item.',
    'UnaffectedHealth': 'Confirm local health of the other workload.',
}
ACTION_CHECKS = {
    'ScaleDeployment': ('ReadyReplicas', 'ReadyEndpoints'),
    'UpdateServiceSelector': ('SelectorApplied', 'ReadyEndpoints'),
    'UpdateReadinessProbe': ('RolloutConverged', 'LocalReadiness', 'ReadyEndpoints'),
    'UpdateUpstreamConfiguration': ('RolloutConverged', 'EffectiveUpstreamSetting', 'LocalReadiness'),
}


def checks_for(action):
    return [*ACTION_CHECKS[action], 'ItemLookup', 'UnaffectedHealth']


def bounded_prose(value):
    return v3.prose(value) and len(value) <= 500


def sibling_pages(entries):
    """Check that visible pages partition one admitted named acquisition."""
    first = entries[0][0]
    evidence = first.get('evidenceId')
    shared = ('evidenceId', 'source', 'started', 'ended', 'status', 'limitation',
              'resourceVersion', 'targetIdentity', 'totalStoredRows')
    total = first.get('totalStoredRows')
    if (not v3.identifier(evidence) or first['source']['tool'] == 'list_workloads'
            or first.get('status') not in ('Success', 'Partial') or not v3.number(total, 1, 250 * 1024)
            or not all(k in first for k in shared)):
        return False
    offsets = {}
    for view, _, identity in entries:
        if (any(k not in view or view[k] != first[k] for k in shared) or identity != first['targetIdentity']
                or 'cursor' not in view or view['cursor'] is not None or 'nextOffset' not in view
                or not isinstance(view.get('viewId'), str)):
            return False
        prefix, _, suffix = view['viewId'].rpartition('/')
        if prefix != evidence or not suffix.isascii() or not suffix.isdecimal() or len(suffix) > 6:
            return False
        offset = int(suffix)
        end = offset + len(view['rows'])
        next_offset = view['nextOffset']
        if (str(offset) != suffix or offset in offsets or end <= offset or end > total
                or (next_offset is not None and type(next_offset) is not int)
                or next_offset != (end if end < total else None)):
            return False
        offsets[offset] = end
    expected = 0
    for offset, end in sorted(offsets.items()):
        if offset != expected:
            return False
        expected = end
    return expected == total


def binding(packet, action, name, parameters, *, acquisition_aware=False):
    kind = v3.ACTIONS[action]
    rows = v3.scoped_rows(packet['views'], kind, name)
    if not rows:
        return None, None, 'No visible state for the selected target.'
    latest = v3.recorded_time(rows[-1][0])
    latest_rows = [entry for entry in rows if v3.recorded_time(entry[0]) == latest]
    same_acquisition = acquisition_aware and len(latest_rows) > 1 and sibling_pages(latest_rows)
    if acquisition_aware and len(latest_rows) > 1 and not same_acquisition:
        return None, None, 'Latest target observations do not form one complete acquisition.'
    candidates = []
    for view, row, identity in latest_rows:
        if not (identity and v3.identifier(identity.get('uid'))
                and isinstance(identity.get('resourceVersion'), str) and identity['resourceVersion'].strip()):
            return None, None, 'Latest target identity or resource version is unavailable.'
        if view['source']['tool'] == 'list_workloads' and view['source'].get('cursor') is not None:
            return None, None, 'Latest target came from a continued inventory whose snapshot may be older.'
        if view['source']['tool'] != 'list_workloads' and (
                view.get('resourceVersion') != identity['resourceVersion']
                or view.get('targetIdentity') != identity):
            return None, None, 'Named resource identity and version do not match the same observation.'
        current = v3.observed_value(action, name, parameters, view, row)
        if current is None:
            # A resource page supplies replicas; a matching container page supplies
            # its probe or environment. An incomplete required record still fails.
            carries_record = row != {} if action in ('ScaleDeployment', 'UpdateServiceSelector') else any(
                container.get('name') == name for container in view['rows'])
            if same_acquisition and not carries_record:
                continue
            return None, None, 'Latest historical observation does not expose the selected action precondition.'
        target = dict(kind=kind, namespace=v3.SCOPE, name=name, uid=identity['uid'])
        pre = dict(viewId=view['viewId'], resourceVersion=identity['resourceVersion'], current=current)
        candidates.append((target, pre))
    if not candidates:
        return None, None, 'Latest historical observation does not expose the selected action precondition.'
    if same_acquisition:
        candidates.sort(key=lambda candidate: int(candidate[1]['viewId'].rsplit('/', 1)[1]))
    target, pre = candidates[0] if same_acquisition else candidates[-1]
    if any(other != target or guard['resourceVersion'] != pre['resourceVersion'] or guard['current'] != pre['current']
           or (not same_acquisition and guard['viewId'] != pre['viewId']) for other, guard in candidates):
        return None, None, 'Latest historical target observations are ambiguous or conflicting.'
    for view, row, identity in rows:
        if identity and (identity.get('uid'), identity.get('resourceVersion')) == (target['uid'], pre['resourceVersion']):
            value = v3.observed_value(action, name, parameters, view, row)
            if value is not None and value != pre['current']:
                return None, None, 'Observations of the same target version disagree about the historical state.'
    return target, pre, None


def prepare(packet, response, *, acquisition_aware=False):
    """Keep the original intent separate from the operational proposal."""
    if packet['diagnosis'] is None:
        return 'NoAction', 'No admitted diagnosis for this incident.', None
    if not v3.exact(response, 'intent') or not isinstance(response['intent'], dict):
        return 'InvalidProposal', 'Return exactly one intent object.', None
    intent = response['intent']
    action = intent.get('action')
    if intent.get('diagnosisRef') != packet['diagnosisRef']:
        return 'DeniedByPolicy', 'Intent references a different diagnosis.', None
    if action == 'NoAction':
        if not v3.exact(intent, 'diagnosisRef', 'action', 'reason') or not bounded_prose(intent['reason']):
            return 'InvalidProposal', 'NoAction requires a printable reason of at most 500 characters.', None
        if v3.command_text(intent['reason']):
            return 'DeniedByPolicy', 'Command text in the intent.', None
        return 'NoAction', intent['reason'], None
    if not isinstance(action, str) or action not in v3.ACTIONS:
        return 'DeniedByPolicy', 'Action outside the recommendation catalogue.', None
    if not v3.exact(intent, 'diagnosisRef', 'action', 'targetName', 'parameters', 'rationale', 'risk'):
        return 'InvalidProposal', 'Change intent requires targetName, parameters, rationale and risk.', None
    name = intent['targetName']
    if not isinstance(name, str) or name not in v3.APPS:
        return 'DeniedByPolicy', 'Selected target name is outside the lab scope.', None
    if not v3.parameters(action, name, intent['parameters']):
        return 'InvalidProposal', f'Parameters violate the {action} contract.', None
    for field in ('rationale', 'risk'):
        if not bounded_prose(intent[field]):
            return 'InvalidProposal', f'{field} must be printable and at most 500 characters.', None
        if v3.command_text(intent[field]):
            return 'DeniedByPolicy', f'Command text in {field}.', None
    target, pre, error = binding(packet, action, name, intent['parameters'], acquisition_aware=acquisition_aware)
    if error:
        return 'PreconditionsUnverified', error, None
    proposal = dict(version=2, diagnosisRef=packet['diagnosisRef'], action=action, target=target,
                    parameters=intent['parameters'], precondition=pre, rationale=intent['rationale'],
                    risk=intent['risk'], verification=checks_for(action))
    status, reason = evaluate(packet, proposal, acquisition_aware=acquisition_aware)
    return status, reason, proposal if status == 'PolicyAccepted' else None


def evaluate(packet, proposal, *, acquisition_aware=False):
    if not v3.exact(proposal, 'version', 'diagnosisRef', 'action', 'target', 'parameters', 'precondition',
                    'rationale', 'risk', 'verification') or not v3.number(proposal['version'], 2, 2):
        return 'InvalidProposal', 'Malformed v4 operational proposal.'
    action = proposal['action']
    if not isinstance(action, str) or action not in v3.ACTIONS:
        return 'DeniedByPolicy', 'Action outside the recommendation catalogue.'
    if proposal['verification'] != checks_for(action):
        return 'InvalidProposal', 'Recovery verification must match the mandatory action checks.'
    if not all(bounded_prose(proposal[k]) for k in ('rationale', 'risk')):
        return 'InvalidProposal', 'Rationale and risk must be printable and at most 500 characters.'
    # Apply every v3 guard to the same packet and binding. V4 independently
    # requires the expanded, ordered check set and rejects ambiguous bindings.
    legacy = dict(proposal, version=1, verification=[c for c in proposal['verification'] if c in v3.CHECKS])
    def authoritative(kind_action, name, parameters):
        return binding(packet, kind_action, name, parameters, acquisition_aware=True)

    status, reason = v3.evaluate(packet, legacy, historical_binding=authoritative if acquisition_aware else None)
    if status != 'PolicyAccepted':
        return status, reason
    if acquisition_aware:
        return 'PolicyAccepted', 'Historical binding, parameters and mandatory proposed recovery checks pass advisory policy.'
    target, pre, error = binding(packet, action, proposal['target']['name'], proposal['parameters'])
    if error:
        return 'PreconditionsUnverified', error
    if (proposal['target'], proposal['precondition']) != (target, pre):
        return 'DeniedByPolicy', 'Proposal differs from the authoritative historical binding.'
    return 'PolicyAccepted', 'Historical binding, parameters and mandatory proposed recovery checks pass advisory policy.'


def evaluate_receipt(packet, result):
    revision = result.get('policyRevision')
    if revision not in (None, POLICY_REVISION):
        return 'InvalidProposal', 'Unknown v4 policy revision.'
    return evaluate(packet, result['proposal'], acquisition_aware=revision == POLICY_REVISION)


def response_format(strict):
    def obj(**fields):
        return dict(type='object', additionalProperties=False, required=list(fields), properties=fields)

    def enum(*values):
        return dict(type='string', enum=list(values))

    string, integer = {'type': 'string'}, {'type': 'integer'}
    params = {
        'ScaleDeployment': obj(replicas=integer),
        'UpdateServiceSelector': obj(selector=obj(app=enum(*v3.APPS))),
        'UpdateReadinessProbe': obj(container=enum(*v3.APPS), path=enum('/health/ready'),
                                    port=integer, periodSeconds=integer, failureThreshold=integer),
        'UpdateUpstreamConfiguration': obj(container=enum('api'), key=enum(*v3.KEYS), setting=dict(anyOf=[
            obj(literal=string), obj(literal=integer), obj(configMap=enum('api-config'), key=enum(*v3.KEYS))])),
    }
    branches = [obj(diagnosisRef=string, action=enum('NoAction'), reason=string)]
    branches.extend(obj(diagnosisRef=string, action=enum(action), targetName=enum(*v3.APPS),
                        parameters=fields, rationale=string, risk=string) for action, fields in params.items())
    return dict(type='json_schema', json_schema=dict(name='recommendation_intent_v2', strict=strict,
                                                     schema=obj(intent=dict(anyOf=branches))))
