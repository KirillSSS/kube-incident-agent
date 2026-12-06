"""One bounded planning decision and at most one shape correction, with a shared policy."""
import json
from time import monotonic

from .inputs import digest, parse_json
from .policy import CHECKS, POLICY_VERSION, TARGET_CHECK, evaluate

MODEL = 'qwen/qwen3.8-27b'
INSTRUCTIONS = """You are preparing an operator-facing recommendation. Use only the admitted diagnosis and
visible observations. Select one supported action, or NoAction with a specific reason. Do not rewrite
the diagnosis. Return a JSON object with version=1, diagnosisRef copied from the packet and action.
For NoAction include only those fields and reason. Otherwise also include target
{kind,namespace,name,uid}, parameters, precondition {viewId,resourceVersion,current}, rationale, risk
and verification (a list of distinct named checks). Copy target identity, resourceVersion and the
action-specific current state from the latest visible observation. The namespace is incident-lab.
Only api and backend are in scope. Use NoAction when the evidence cannot establish a supported change.
ScaleDeployment parameters are {replicas: integer 1..3}. UpdateServiceSelector uses {selector:{app:name}}.
UpdateReadinessProbe uses {container,path,port,periodSeconds,failureThreshold} with the target container,
HTTP /health/ready on port 8080, period 2..10 and threshold 1..5. UpdateUpstreamConfiguration uses
{container,key,setting} for api and BACKEND_BASE_URL or UPSTREAM_TIMEOUT_MS. setting is {literal:value}
or {configMap:"api-config",key:key}. Allowed literals are the lab Backend HTTP origin on port 8080
or a timeout of 100..30000 milliseconds as applicable. current follows the observed projection in
the same parameter shape (a probe's observed port is a string). Give prose in rationale and risk,
and include ItemLookup, UnaffectedHealth and the action's target check. Use ReadyReplicas for scaling,
ReadyEndpoints for selector changes and LocalReadiness for probe or upstream setting changes.
No programs, patches or commands.
Verification choices: """ + ', '.join(CHECKS)


def request(packet, feedback=None):
    if packet['diagnosis'] is None:
        raise ValueError('no admitted diagnosis')
    content = json.dumps(packet, separators=(',', ':'), ensure_ascii=False)
    messages = [dict(role='system', content=INSTRUCTIONS), dict(role='user', content=content)]
    if feedback:
        messages.append(dict(role='user', content='The prior proposal was invalid. ' + feedback))
    body = dict(model=MODEL, reasoning_effort='medium', messages=messages, stream=False,
                max_completion_tokens=3000, response_format={'type':'json_object'}, reasoning_format='hidden')
    if len(json.dumps(body).encode()) > 24000:
        raise ValueError('planning context exceeds byte cap')
    return body


def wire(body):
    return json.dumps(body, separators=(',', ':')).encode()


def plan(packet, choose):
    """Request a proposal from the supplied decision source, with one optional shape correction."""
    started = monotonic()
    history, proposal, feedback = [], None, None
    status, reason = evaluate(packet, None)
    if packet['diagnosis'] is not None:
        for _ in range(2):
            try:
                body = request(packet, feedback)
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
                status, reason = evaluate(packet, proposal)
            history.append(dict(requestSha256=req_hash, reply=content, status=status, reason=reason))
            if status != 'InvalidProposal':
                break
            feedback = reason
    return dict(schemaVersion=1, policyVersion=POLICY_VERSION, mode='Offline planning replay', model=MODEL,
                diagnosisRef=packet['diagnosisRef'], status=status, reason=reason, proposal=proposal,
                attempts=history, physicalDispatches=0, reportedUsage=None)


def replay(packet, replies):
    decisions = iter(replies)
    return plan(packet, lambda body, remaining: next(decisions))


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
        status, reason = evaluate(packet, p)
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
        checks = [CHECKS[c] for c in p['verification']]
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
