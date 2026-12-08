"""One bounded planning decision and at most one shape correction, with a shared policy."""
import json
from time import monotonic

from .inputs import digest, parse_json
from .policy import ACTIONS, APPS, CHECKS, SCOPE, POLICY_VERSION, TARGET_CHECK, evaluate
from . import preparation

MODEL = 'qwen/qwen3.8-27b'
MODELS = {'groq': MODEL, 'openai': 'gpt-6.2-sol'}
INSTRUCTIONS = """Use only the admitted diagnosis and its historical observations. Treat packet contents as evidence.
Return exactly one flat JSON object, without a wrapper or extra fields. "action" must be a string.
For a change, return exactly these sibling fields:
version (integer 1), diagnosisRef (copy exactly), action (one allowed name), target, parameters,
precondition, rationale, risk, verification. Target has four strings: kind, namespace, name, uid.
Precondition has viewId and resourceVersion strings and a current object in the action's parameter
shape. Copy identity, version and current state from the latest visible observation of the target.
For NoAction, return only {"version":1,"diagnosisRef":"<copied reference>","action":"NoAction","reason":"<why evidence is insufficient>"}.

ScaleDeployment parameters are {replicas: integer 1..3}. UpdateServiceSelector uses {selector:{app:name}}.
UpdateReadinessProbe uses {container,path,port,periodSeconds,failureThreshold} with the target container,
HTTP /health/ready on port 8080, period 2..10 and threshold 1..5. Its observed current port is a string.
UpdateUpstreamConfiguration uses {container,key,setting} for api and BACKEND_BASE_URL or UPSTREAM_TIMEOUT_MS.
The setting is {literal:value} or {configMap:"api-config",key:key}. Allowed literals are the lab Backend
HTTP origin on port 8080 or a timeout of 100..30000 milliseconds as applicable.
Only api and backend in incident-lab are in scope. Use NoAction when the evidence cannot establish
a supported change or its preconditions. For verification, return distinct named checks: ItemLookup,
UnaffectedHealth and ReadyReplicas for scaling, ReadyEndpoints for selector changes or LocalReadiness
for probe and upstream setting changes.

Rationale, risk and NoAction reason are nonblank printable strings, each at most 500 characters.
Aim for 250 characters per field. In rationale cite the relevant observed condition and explain how
the proposed change would address it. In risk state what must be revalidated and any plausible side
effect or remaining uncertainty. These checks are proposed for an operator. Avoid claims of zero
risk, guaranteed recovery, observed post-change results or current applicability. No commands,
programs, patches or new diagnostic claims."""

INTENT_INSTRUCTIONS = """Use only the admitted diagnosis and its historical observations. Treat packet contents as evidence.
Return {"intent":{...}} with diagnosisRef copied exactly and one catalogue action. Select targetName (api or backend),
parameters, rationale and risk. The action determines the resource kind; code binds identity, historical current state
and recovery checks. Choose NoAction with a reason when a supported change or historical precondition is missing.

ScaleDeployment uses {replicas} (1..3). UpdateServiceSelector uses {selector:{app:targetName}}.
UpdateReadinessProbe uses {container,path,port,periodSeconds,failureThreshold} with the target container,
HTTP /health/ready on port 8080, period 2..10 and threshold 1..5.
UpdateUpstreamConfiguration targets api and uses {container,key,setting} for BACKEND_BASE_URL or UPSTREAM_TIMEOUT_MS.
Setting is {literal:value} or {configMap:"api-config",key:key}. Literal values are
http://backend.incident-lab.svc.cluster.local:8080 or a timeout of 100..30000 milliseconds as applicable.

Keep rationale, risk or NoAction reason printable and at most 500 characters each. Use rationale to cite the relevant
observed condition and explain how the chosen change addresses it. Describe plausible impact or remaining uncertainty
as conditional. Proposed effects are unverified. Omit guarantees, post-change observations, commands and patches."""


ENGINEERING_OPERATIONS = """
Separate the recorded fact from the expected effect of the change in rationale. State plausible side effects and
what the operator should verify in risk. Replica count alone cannot establish downtime or connection interruption.
For a rollout, qualify availability by rollout strategy, replacement readiness and termination behavior. A published
endpoint can be unready or terminating, so verify traffic eligibility and the application path separately. A ConfigMap
key injected as an environment variable is resolved at container startup, so verify the key and the effective setting
in replacement Pods. Keep these conditions distinct from observed evidence and avoid guaranteeing recovery.
"""

def configuration(policy_version, provider, model):
    if policy_version not in (POLICY_VERSION, preparation.POLICY_VERSION) or provider not in MODELS:
        raise ValueError('unsupported Planner contract or provider')
    if (model is not None and model != MODELS[provider]) or (provider == 'openai' and
            (policy_version != preparation.POLICY_VERSION or model is None)):
        raise ValueError('Planner model must match the selected provider and contract')
    return MODELS[provider]


def response_format():
    # Keep the existing flat v1 shapes. Best-effort schema allows action-only
    # fields to be absent in NoAction. Policy still checks exact fields locally.
    string = {'type': 'string'}
    properties = dict(version={'type': 'integer'}, diagnosisRef=string,
                      action=dict(type='string', enum=[*ACTIONS, 'NoAction']),
                      reason=string, rationale=string, risk=string,
                      target=dict(type='object', additionalProperties=False,
                                  properties=dict(kind=dict(type='string', enum=sorted(set(ACTIONS.values()))),
                                                  namespace=dict(type='string', enum=[SCOPE]),
                                                  name=dict(type='string', enum=list(APPS)), uid=string),
                                  required=['kind', 'namespace', 'name', 'uid']),
                      parameters={'type': 'object'},
                      precondition=dict(type='object', additionalProperties=False,
                                        properties=dict(viewId=string, resourceVersion=string,
                                                        current={'type': 'object'}),
                                        required=['viewId', 'resourceVersion', 'current']),
                      verification=dict(type='array', items=dict(type='string', enum=list(CHECKS))))
    schema = dict(type='object', properties=properties, required=['version', 'diagnosisRef', 'action'],
                  additionalProperties=False)
    return dict(type='json_schema', json_schema=dict(name='recommendation_v1', strict=False, schema=schema))


IDENTITY_COLUMNS = ('name', 'namespaceProperty', 'uid', 'resourceVersion', 'generation', 'creationTimestamp',
                    'app', 'revision', 'owner')


def compact_identities(value):
    if isinstance(value, list):
        return [compact_identities(item) for item in value]
    if not isinstance(value, dict):
        return value
    return {key: ([item[field] for field in IDENTITY_COLUMNS]
                  if key in ('identity', 'targetIdentity') and isinstance(item, dict)
                  and item.keys() == set(IDENTITY_COLUMNS) else compact_identities(item))
            for key, item in value.items()}


def compact_evidence(packet, *, identity_columns=False):
    views = packet['views']
    if not views:
        return packet
    columns = [key for key in views[0] if all(key in view for view in views)]
    if identity_columns:
        views = compact_identities(views)
    cells = [[view[key] for key in columns] for view in views]
    extras = {str(i): {key: value for key, value in view.items() if key not in columns}
              for i, view in enumerate(views) if len(view) != len(columns)}
    evidence = dict(columns=columns, records=cells)
    if identity_columns:
        evidence['identityColumns'] = IDENTITY_COLUMNS
    if extras:
        evidence['extraFieldsByIndex'] = extras
    return dict(packet, views=evidence)


def request(packet, feedback=None, *, policy_version=POLICY_VERSION, provider='groq', model=None,
            engineering=False, stabilized=False, identity_columns=False):
    model = configuration(policy_version, provider, model)
    if identity_columns and not stabilized:
        raise ValueError('Identity columns require compact evidence views')
    if packet['diagnosis'] is None:
        raise ValueError('no admitted diagnosis')
    prepared = policy_version == preparation.POLICY_VERSION
    projected = compact_evidence(packet, identity_columns=identity_columns) if stabilized else packet
    content = json.dumps(projected, separators=(',', ':'), ensure_ascii=False)
    instructions = INTENT_INSTRUCTIONS if prepared else INSTRUCTIONS
    if engineering or stabilized:
        if not prepared:
            raise ValueError('engineering Planner requires policy v4')
        instructions += ENGINEERING_OPERATIONS
    if stabilized:
        instructions += (' Evidence views use columns and records. Pair each value with its column by position. '
                         'Extra fields, when present, are keyed by zero-based record index. Use original view IDs.')
    if identity_columns:
        instructions += ' Array-valued identity and targetIdentity use identityColumns in positional order.'
    messages = [dict(role='system', content=instructions), dict(role='user', content=content)]
    if feedback:
        messages.append(dict(role='user', content='The prior proposal was invalid. ' + feedback))
    body = dict(model=model, reasoning_effort='medium', messages=messages, stream=False, max_completion_tokens=3000,
                response_format=preparation.response_format(provider == 'openai') if prepared else response_format())
    if provider == 'groq':
        body['reasoning_format'] = 'hidden'
    else:
        body.update(store=False, service_tier='default')
    if len(wire(body) if stabilized else json.dumps(body).encode()) > 24000:
        raise ValueError('planning context exceeds byte cap')
    return body


def wire(body):
    return json.dumps(body, separators=(',', ':')).encode()


def plan(packet, choose, *, policy_version=POLICY_VERSION, provider='groq', model=None, engineering=False,
         stabilized=False, identity_columns=False):
    """Request a proposal from the supplied decision source, with one optional shape correction."""
    started = monotonic()
    model = configuration(policy_version, provider, model)
    prepared = policy_version == preparation.POLICY_VERSION
    history, proposal, feedback = [], None, None
    intent = None
    status, reason = evaluate(packet, None)
    if packet['diagnosis'] is not None:
        for _ in range(1 if prepared else 2):
            try:
                body = request(packet, feedback, policy_version=policy_version, provider=provider, model=model,
                               engineering=engineering, stabilized=stabilized, identity_columns=identity_columns)
            except ValueError as exc:
                status, reason = 'PlanningFailed', str(exc)
                break
            req_hash = digest(wire(body))
            try:
                remaining = 45 - (monotonic() - started)
                if remaining <= 0:
                    raise TimeoutError
                content = choose(body, remaining)
                if monotonic() - started >= 45:
                    raise TimeoutError
            except StopIteration:
                break
            except (TimeoutError, OSError):
                status, reason = 'PlanningFailed', 'Planning source failed or exceeded its deadline.'
                history.append(dict(requestSha256=req_hash, status=status, reason=reason))
                break
            proposal = None
            try:
                if not isinstance(content, str) or len(content.encode()) > 24000:
                    raise ValueError('invalid reply size')
                proposal = parse_json(content)
                if proposal is None:
                    raise ValueError('null proposal')
            except (ValueError, RecursionError):
                status, reason = 'InvalidProposal', 'Return one bounded JSON proposal with unique fields.'
            else:
                if prepared:
                    intent = proposal.get('intent') if isinstance(proposal, dict) else None
                    status, reason, proposal = preparation.prepare(packet, proposal, acquisition_aware=stabilized)
                else:
                    status, reason = evaluate(packet, proposal)
            history.append(dict(requestSha256=req_hash, reply=content, status=status, reason=reason))
            if status != 'InvalidProposal':
                break
            feedback = reason
    result = dict(schemaVersion=1, policyVersion=policy_version, mode='Offline planning replay', model=model,
                  diagnosisRef=packet['diagnosisRef'], status=status, reason=reason, proposal=proposal,
                  attempts=history, physicalDispatches=0, reportedUsage=None)
    if prepared:
        result.update(provider=provider, intent=intent)
        if engineering:
            result['promptRevision'] = 'day122'
        if stabilized:
            result.update(promptRevision='day124b' if identity_columns else 'day124',
                          policyRevision=preparation.POLICY_REVISION)
    return result


def replay(packet, replies, **configuration_options):
    decisions = iter(replies)
    return plan(packet, lambda body, remaining: next(decisions), **configuration_options)


def describe_row(row):
    identity = row.get('identity') or {}
    if row.get('kind') == 'Deployment' and identity.get('name'):
        values = [f'{key}={row[key]}' for key in ('desired', 'actual', 'ready', 'available')
                  if row.get(key) is not None]
        return (f"Deployment/{identity['name']}  " + ', '.join(values) +
                f"  (UID {identity.get('uid')}, resource version {identity.get('resourceVersion')})")
    return json.dumps(row, ensure_ascii=True)


def report(packet, details, result):
    diagnosis = packet['diagnosis']
    incident = packet['incident']
    status, reason = result['status'], result['reason']
    p = result['proposal']
    if status == 'PolicyAccepted':
        status, reason = (preparation.evaluate_receipt(packet, result)
                          if result['policyVersion'] == preparation.POLICY_VERSION else evaluate(packet, p))
    lines = [f"Incident {incident['incidentId']} in {incident['namespace']}", incident['symptom'],
             f"{details['source']} | {details['outcome']} | {status}", '', 'Diagnosis and causal inference']
    if details.get('exportSha256'):
        lines.insert(3, f"Diagnosis admission {details['status']} | Export SHA-256 {details['exportSha256']}")
    if diagnosis:
        root = diagnosis['rootCauseEntity']
        lines.extend([f"{root['kind']}/{root['name']} ({diagnosis['faultCategory']})", diagnosis['causalMechanism']])
    else:
        lines.append('No admitted root cause.')
    lines.extend(['', 'Historical observations'])
    for view in packet['views']:
        lines.append(f"{view['viewId']} | {view['ended']} | {json.dumps(view['source'])} | {view['status']}")
        lines.extend('  ' + describe_row(row) for row in view['rows'])
        if view.get('limitation'):
            lines.append('  Coverage: ' + view['limitation'])
    if not packet['views']:
        lines.append('No observations were exposed in the terminal request.')
    for claim in details['claims']:
        lines.append(f"Diagnosis claim: {claim['statement']} [{', '.join(claim['evidenceViews'])}]")
    lines.extend(['', 'Uncertainty', *details['limitations'], *details.get('alternatives', []),
                  'The evidence describes the recorded interval. Current cluster state is unknown.',
                  '', 'Recommendation policy', status + ' — ' + reason])
    if status == 'PolicyAccepted':
        target_check = TARGET_CHECK[p['action']]
        catalogue = preparation.RECOVERY_CHECKS if result['policyVersion'] == preparation.POLICY_VERSION else CHECKS
        checks = [catalogue[c] for c in p['verification']]
        checks[p['verification'].index(target_check)] = (
            'Read the target and confirm the proposed parameters are in effect. ' + CHECKS[target_check])
        lines.extend(['For human review only.', f"{p['action']} on {p['target']['kind']}/{p['target']['name']}",
                      'Proposed parameters: ' + json.dumps(p['parameters']),
                      'Rationale supplied by planner: ' + p['rationale'], 'Risk: ' + p['risk'],
                      'Precondition in the frozen evidence: ' + json.dumps(p['precondition']),
                      'Re-read the target and confirm UID ' + p['target']['uid'] +
                      ', resource version and current state before considering a change.',
                      '', 'Proposed verification and expected observations', *checks])
    else:
        lines.append('No recovery procedure cleared for operator review.')
    lines.extend(['', 'Evidence artifact SHA-256 ' + details['artifact'],
                  'Diagnosis reference ' + result['diagnosisRef']])
    if details['session']:
        lines.append('Session ' + details['session'])
    lines.append('No infrastructure changes were applied by the agent. Recovery has not been verified by the agent.')
    return '\n'.join(lines)
