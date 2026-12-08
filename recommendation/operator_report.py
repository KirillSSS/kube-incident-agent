"""Render a trusted diagnosis and recorded recommendation as historical operator Markdown."""
import html
import re

from .inputs import parse_json
from .policy import ACTIONS, APPS, CHECKS, evaluate, exact, scoped_rows
from . import preparation

UNVERIFIED_LABEL = 'Unverified proposal — requires manual review'
UNVERIFIED_WARNING = 'This proposal is unverified and is not authorized for execution.'
INTENT_DESCRIPTIONS = {
    'ScaleDeployment': 'The model proposed changing the desired replica count.',
    'UpdateServiceSelector': 'The model proposed changing which Pods the Service selects.',
    'UpdateReadinessProbe': 'The model proposed changing the Deployment readiness probe.',
    'UpdateUpstreamConfiguration': 'The model proposed changing the Deployment upstream configuration.',
}


def unverified_proposal(packet, result):
    """Project a rejected v4 intent into display-only, allowlisted facts."""
    if result['policyVersion'] != preparation.POLICY_VERSION or result['proposal'] is not None or result['status'] not in (
            'DeniedByPolicy', 'InvalidProposal', 'PreconditionsUnverified'):
        return None
    intent, attempts = result.get('intent'), result.get('attempts')
    if not exact(intent, 'diagnosisRef', 'action', 'targetName', 'parameters', 'rationale', 'risk'):
        return None
    if not isinstance(attempts, list) or not attempts or not isinstance(attempts[-1], dict):
        return None
    attempt = attempts[-1]
    if attempt.get('status') != result['status'] or attempt.get('reason') != result['reason']:
        return None
    raw = attempt.get('reply')
    if not isinstance(raw, str) or len(raw) > 24000 or intent['diagnosisRef'] != packet['diagnosisRef']:
        return None
    try:
        envelope = parse_json(raw)
    except (ValueError, RecursionError):
        return None
    if envelope != {'intent': intent} or not isinstance(intent['parameters'], dict):
        return None
    if not all(preparation.bounded_prose(intent[key]) for key in ('rationale', 'risk')):
        return None
    action, name = intent['action'], intent['targetName']
    if not isinstance(action, str) or action == 'NoAction' or not isinstance(name, str):
        return None
    kind = ACTIONS.get(action)
    rows = scoped_rows(packet['views'], kind, name) if kind and name in APPS else ()
    aliases = {view['viewId']: f'E{i:02d}' for i, view in enumerate(packet['views'], 1)}
    return {
        'Proposed action': action if kind else 'Outside the recommendation catalogue',
        'Target': f'{kind}/{name}' if kind and name in APPS else 'Unavailable within the supported scope',
        'Model intent': INTENT_DESCRIPTIONS.get(action, 'The model proposed a change outside the supported catalogue.'),
        'Historical target evidence': ', '.join(dict.fromkeys(aliases[view['viewId']] for view, _, identity in rows
                                                              if identity or view['source'].get('name') == name))
        or 'None established',
    }


def plain(value):
    """Render model-supplied prose as text, with no HTML, links or Markdown structure."""
    text = ' '.join(str(value).split())
    return html.escape(re.sub(r'([\\`*_{}\[\]#|!~])', r'\\\1', text), quote=False)


def code(value):
    return '`' + plain(value).replace('`', '&#96;') + '`'


def fields(mapping):
    values = []
    for key, value in mapping.items():
        if isinstance(value, dict):
            values.extend(f'{key}.{part}' for part in fields(value))
        else:
            values.append(f'{key}={value}')
    return values


def describe(view):
    source = view['source']
    parts = [source['tool']]
    for key in ('target', 'endpoint', 'name', 'app'):
        if source.get(key):
            parts.append(f'{key}={source[key]}')
    rows = view['rows']
    for row in rows[:3]:
        identity = row.get('identity') or {}
        if row.get('kind') and identity.get('name'):
            parts.append(f"{row['kind']}/{identity['name']}")
        for key in ('ready', 'desired', 'appSelector', 'endpointCount', 'statusCode', 'failurePhase', 'failureKind'):
            if row.get(key) is not None:
                parts.append(f'{key}={row[key]}')
    if source['tool'] == 'get_service_endpoints':
        endpoints = [row for row in rows if 'sliceUid' in row and row.get('addresses')]
        if endpoints:
            ready = sum((row.get('conditions') or {}).get('ready') is True for row in endpoints)
            parts.append(f'{ready}/{len(endpoints)} projected endpoints reported Ready')
    return plain(' · '.join(parts))


def markdown(packet, details, result, *, planner_metrics=None):
    diagnosis, incident = packet['diagnosis'], packet['incident']
    metrics = details.get('investigationMetrics', {})
    planner_metrics = planner_metrics or {}
    aliases = {view['viewId']: f'E{i:02d}' for i, view in enumerate(packet['views'], 1)}
    status, reason = result['status'], result['reason']
    proposal = result['proposal']
    prepared = result['policyVersion'] == preparation.POLICY_VERSION
    if status == 'PolicyAccepted':
        status, reason = preparation.evaluate_receipt(packet, result) if prepared else evaluate(packet, proposal)
    root = diagnosis['rootCauseEntity'] if diagnosis else None
    resource = f"{root['kind']}/{root['name']}" if root else 'Unresolved'
    lines = ['# Incident operator report', '',
             '> Historical evidence. Revalidate current conditions before considering a change.', '',
             '## Incident overview', '', '| Field | Value |', '| --- | --- |']
    window = (f"{metrics['started']} → {metrics['ended']}"
              if metrics.get('started') and metrics.get('ended') else 'Unknown')
    overview = dict(Investigation=details['outcome'], Admission=details.get('status', details['source']),
                    Policy=f"v{result['policyVersion']} {status}", Symptom=incident['symptom'],
                    Window=window, Namespace=incident['namespace'],
                    Resource=resource)
    overview['Action application'] = 'Advisory only. No action applied by the agent.'
    lines.extend(f'| {key} | {plain(value)} |' for key, value in overview.items())
    statuses = sorted({row['statusCode'] for v in packet['views']
                       if v['source'].get('target') == 'api' and v['source'].get('endpoint') == 'item'
                       for row in v['rows'] if type(row.get('statusCode')) is int})
    impact = (' The API item probes recorded ' + ', '.join(f'HTTP {s}' for s in statuses) + '.') if statuses else ''
    summary = (f"The investigation attributed the observed symptom to {diagnosis['faultCategory']} at {resource}."
               if root else 'The investigation ended without an admitted cause.') + impact
    action = (f"Advisory action for review is {proposal['action']}." if status == 'PolicyAccepted'
              else f"Recommendation outcome: {status}.")
    lines += ['', '## Executive summary', '', plain(summary), plain(action), '', '## Root cause', '']
    if diagnosis:
        lines += [f"**{plain(resource)} · {plain(diagnosis['faultCategory'])}**", '',
                  plain(diagnosis['causalMechanism'])]
    else:
        lines.append('No admitted root cause.')
    uncertainty = [*details['limitations'], *details.get('alternatives', [])]
    lines += ['', '## Key evidence', '']
    claims = details['claims']
    cited = {ref for claim in claims for ref in claim['evidenceViews']}
    focus = [v for v in packet['views'] if v['viewId'] in cited] or packet['views']
    if focus:
        lines += ['| View | Status | Recorded observation |', '| --- | --- | --- |']
        for view in focus[:6]:
            lines.append(f"| {aliases[view['viewId']]} | {plain(view['status'])} | {describe(view)} |")
    else:
        lines.append('No model-visible observations are available.')
    if claims:
        lines += ['', 'Model claims and cited views', '']
        lines.extend(f"- {plain(c['statement'])} ({', '.join(aliases.get(ref, code(ref)) for ref in c['evidenceViews'])})"
                     for c in claims)
    lines += ['', '## Remaining uncertainty', '']
    lines.extend(f'- {plain(item)}' for item in uncertainty)
    if not uncertainty:
        lines.append('No additional uncertainty recorded in the supplied diagnosis.')
    lines += ['', '## Recommended remediation', '', f"**{plain(status)}** — {plain(reason)}"]
    if status == 'PolicyAccepted':
        target, pre = proposal['target'], proposal['precondition']
        changes = [f"{key}={pre['current'][key]} → {value}" for key, value in proposal['parameters'].items()
                   if key in pre['current'] and isinstance(value, (str, int))]
        lines += ['', '**Operator review required.** Policy acceptance covers the recorded evidence and proposed checks.',
                  'A change requires separate operator authorization.',
                  f"**Action.** {code(proposal['action'])} on {code(target['kind'] + '/' + target['name'])}.",
                  '', '| State | Parameters |', '| --- | --- |',
                  '| Observed in the cited view | ' + ', '.join(map(code, fields(pre['current']))) + ' |',
                  '| Proposed | ' + ', '.join(map(code, fields(proposal['parameters']))) + ' |']
        if changes:
            lines += ['', ', '.join(map(code, changes))]
        lines += ['', f"**Planner rationale and expected effect.** {plain(proposal['rationale'])}",
                  '', f"**Historical precondition.** {aliases.get(pre['viewId'], code(pre['viewId']))}, "
                  f"UID {code(target['uid'])}, resource version {code(pre['resourceVersion'])}.",
                  '', '**Operator revalidation.** Read the live target and confirm its identity, version, '
                  'current state and supporting observations before considering the change.',
                  '', f"**Planner risk assessment.** {plain(proposal['risk'])}",
                  '', '### Proposed recovery verification', '']
        if prepared:
            lines.extend(f'- [ ] {preparation.RECOVERY_CHECKS[c]}' for c in proposal['verification'])
        else:
            lines.append('- [ ] Read the target and confirm the proposed parameters are in effect.')
            lines.extend(f'- [ ] {CHECKS[c]}' for c in proposal['verification'])
    else:
        lines += ['', 'No recovery procedure cleared for operator review.']
        summary = unverified_proposal(packet, result)
        if summary:
            lines += ['', f'### {UNVERIFIED_LABEL}', '', UNVERIFIED_WARNING, '']
            lines.extend(f'- **{label}.** {plain(value)}' for label, value in summary.items())
    lines += ['', 'Recovery verification status is unexecuted by the agent.']
    diagnostic_ms = metrics.get('elapsedMs')
    planner_seconds = planner_metrics.get('elapsedSeconds')
    def seconds(value):
        return f'{value:.3f} s' if value is not None else 'Unknown'
    lines += ['', '## Investigation metrics', '',
              '| Metric | Value |', '| --- | --- |']
    counts = metrics.get('operations', {})
    values = {'Diagnostic duration': seconds(None if diagnostic_ms is None else diagnostic_ms / 1000),
              'Planner duration': seconds(planner_seconds),
              'Diagnostic plus Planner processing': seconds(diagnostic_ms / 1000 + planner_seconds)
              if diagnostic_ms is not None and planner_seconds is not None else 'Unknown',
              'Diagnostic POST reservations / responses': f"{metrics['requests']} / {metrics['responses']}" if metrics else 'Unknown',
              'Planner physical POSTs': result.get('physicalDispatches'),
              'Tool executions': metrics.get('executedTools'), 'Kubernetes API operations': counts.get('kubernetesRequests'),
              'HTTP probes': counts.get('httpProbes'), 'Evidence retrievals': counts.get('evidenceRetrievals'),
              'Estimated expenditure': planner_metrics.get('estimatedExpenditure')}
    if result.get('provider'):
        values['Planner provider and model'] = f"{result['provider']} / {result['model']}"
    if result.get('providerOutcome'):
        values['Planner provider outcome'] = result['providerOutcome']
        values['Planner usage status'] = result.get('usageStatus')
    for key in ('input', 'output'):
        entry = metrics.get('tokens', {}).get(key)
        values[f'Diagnostic reported {key} tokens'] = (
            f"{entry['total']} ({entry['reported']}/{metrics['requests']} requests reported)" if entry else 'Unknown')
        reported = result.get('reportedUsage') or []
        known = [row[key] for row in reported if row and type(row.get(key)) is int]
        values[f'Planner reported {key} tokens'] = f'{sum(known)} ({len(known)}/{len(reported)} reported)' if known else 'Unknown'
    lines.extend(f'| {key} | {value if value is not None else "Unknown"} |' for key, value in values.items())
    lines += ['', '## Appendix — Historical observations and provenance', '',
              'The structured export and journal retain the full observations and provider accounting.', '',
              '| Alias | Original view | Evidence ID | Observation window | Status | Source and identities |',
              '| --- | --- | --- | --- | --- | --- |']
    for view in packet['views']:
        notes = ' · ' + plain(view['limitation']) if view.get('limitation') else ''
        identities = [row.get('identity') or (row.get('target') or {}).get('identity') for row in view['rows']]
        identity = view.get('targetIdentity')
        if identity:
            identities.append(identity)
        lineage = '; '.join(', '.join(fields(item)) for item in identities if item)
        begin = view.get('started') or 'Unknown'
        lines.append(f"| {aliases[view['viewId']]} | {code(view['viewId'])} | {code(view.get('evidenceId'))} | "
                     f"{plain(begin)} → {plain(view['ended'])} | {plain(view['status'])} | "
                     f"{describe(view)}{notes} {plain(lineage)} |")
    lines += ['', f"- Incident {code(incident['incidentId'])}, namespace {code(incident['namespace'])}",
              f"- Diagnostic provenance {plain(details['source'])}. " +
              ' / '.join(plain(metrics[k]) for k in ('provider', 'model', 'effort', 'treatment', 'profile') if metrics.get(k)),
              f"- Planner provenance {plain(result['model'])} / {plain(result['mode'])}",
              f"- Diagnostic input estimate across requests {metrics.get('inputEstimate', 'Unknown')}"]
    for key, entry in metrics.get('tokens', {}).items():
        value = f"{entry['total']} ({entry['reported']} reported)" if entry else 'Unknown'
        lines.append(f'- Diagnostic {key} tokens {value}')
    for index, usage in enumerate(result.get('reportedUsage') or [], 1):
        lines.append(f"- Planner attempt {index} tokens " + plain(', '.join(fields(usage)) if usage else 'Unknown'))
    lines.extend(['', f"- Evidence digest {code(details['artifact'])}",
                  f"- Diagnosis reference {code(result['diagnosisRef'])}"])
    for key, label in (('session', 'Diagnostic session'), ('exportSha256', 'Trusted export SHA-256'),
                       ('referenceSha256', 'Reference SHA-256')):
        if details.get(key):
            lines.append(f"- {label} {code(details[key])}")
    return '\n'.join(lines)
