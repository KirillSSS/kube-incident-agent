"""Render a trusted diagnosis and recorded recommendation as historical operator Markdown."""
import html
import re

from .policy import CHECKS, evaluate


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
    return plain(' · '.join(parts))


def markdown(packet, details, result):
    diagnosis, incident = packet['diagnosis'], packet['incident']
    metrics = details.get('investigationMetrics', {})
    status, reason = result['status'], result['reason']
    proposal = result['proposal']
    if status == 'PolicyAccepted':
        status, reason = evaluate(packet, proposal)
    root = diagnosis['rootCauseEntity'] if diagnosis else None
    resource = f"{root['kind']}/{root['name']}" if root else 'Unresolved'
    lines = ['# Incident operator report', '',
             '> Historical evidence. Revalidate current conditions before considering a change.', '',
             '## Incident overview', '', '| Field | Value |', '| --- | --- |']
    overview = dict(Incident=incident['incidentId'], Symptom=incident['symptom'],
                    Namespace=incident['namespace'], Resource=resource, Investigation=details['outcome'],
                    Admission=details.get('status', details['source']), Policy=f"v{result['policyVersion']} {status}")
    overview['Investigation model and mode'] = ' / '.join(str(metrics[k]) for k in
        ('provider', 'model', 'effort', 'treatment', 'profile') if metrics.get(k)) or 'Unavailable'
    overview['Planner'] = f"{result['model']} / {result['mode']}"
    lines.extend(f'| {key} | {plain(value)} |' for key, value in overview.items())
    statuses = sorted({row['statusCode'] for v in packet['views']
                       if v['source'].get('target') == 'api' and v['source'].get('endpoint') == 'item'
                       for row in v['rows'] if type(row.get('statusCode')) is int})
    impact = (' The API item probes recorded ' + ', '.join(f'HTTP {s}' for s in statuses) + '.') if statuses else ''
    summary = (f"The investigation attributed the observed symptom to {diagnosis['faultCategory']} at {resource}."
               if root else 'The investigation ended without an admitted cause.') + impact
    action = (f"Advisory action for review: {proposal['action']}." if status == 'PolicyAccepted'
              else f"Recommendation outcome: {status}.")
    lines += ['', '## Executive summary', '', plain(summary), plain(action), '', '## Root cause', '']
    if diagnosis:
        lines += [f"**{plain(resource)} · {plain(diagnosis['faultCategory'])}**", '',
                  plain(diagnosis['causalMechanism'])]
    else:
        lines.append('No admitted root cause.')
    uncertainty = [*details['limitations'], *details.get('alternatives', [])]
    if uncertainty:
        lines += ['', '### Uncertainty', '', *(f'- {plain(item)}' for item in uncertainty)]
    lines += ['', '## Key evidence', '']
    claims = details['claims']
    if claims:
        lines.extend(f"- {plain(c['statement'])} ({', '.join(map(code, c['evidenceViews']))})" for c in claims[:5])
    elif packet['views']:
        lines.extend(f"- {describe(v)} · {plain(v['status'])} ({code(v['viewId'])})" for v in packet['views'][:5])
    else:
        lines.append('No model-visible observations are available.')
    lines += ['', '## Recommended remediation', '', f"**{plain(status)}** — {plain(reason)}"]
    if status == 'PolicyAccepted':
        target, pre = proposal['target'], proposal['precondition']
        lines += ['', f"**Action.** {code(proposal['action'])} on {code(target['kind'] + '/' + target['name'])}.",
                  '', '| State | Parameters |', '| --- | --- |',
                  '| Observed in the cited view | ' + ', '.join(map(code, fields(pre['current']))) + ' |',
                  '| Proposed | ' + ', '.join(map(code, fields(proposal['parameters']))) + ' |',
                  '', f"**Rationale.** {plain(proposal['rationale'])}",
                  '', f"**Operational risk.** {plain(proposal['risk'])}",
                  '', f"**Precondition.** View {code(pre['viewId'])}, UID {code(target['uid'])}, "
                  f"resource version {code(pre['resourceVersion'])}. Re-read the live resource and confirm "
                  'its identity, version, current state and supporting observations before considering the change.',
                  '', '### Proposed recovery verification', '',
                  '1. Read the target and confirm the proposed parameters are in effect.']
        lines.extend(f'{i}. {CHECKS[c]}' for i, c in enumerate(proposal['verification'], 2))
    else:
        lines += ['', 'No recovery procedure cleared for operator review.']
    lines += ['', 'No infrastructure changes were applied by the agent. Recovery has not been verified by the agent.',
              '', '## Investigation metrics', '',
              '| Metric | Value |', '| --- | --- |']
    duration = metrics.get('elapsedMs')
    values = {'Diagnostic duration': f'{float(duration) / 1000:.3f} s' if duration is not None else 'Unknown',
              'Diagnostic POST reservations / responses': f"{metrics['requests']} / {metrics['responses']}" if metrics else 'Unknown',
              'Recorded tools / terminal evidence views': f"{metrics.get('tools', 'Unknown')} / {len(packet['views'])}",
              'Diagnostic input estimate across requests': metrics.get('inputEstimate') if metrics else None}
    for key, entry in metrics.get('tokens', {}).items():
        values[f'Diagnostic reported {key} tokens'] = (
            f"{entry['total']} ({entry['reported']}/{metrics['requests']} requests reported)" if entry else 'Unknown')
    values['Planner physical POSTs'] = result.get('physicalDispatches')
    for index, usage in enumerate(result.get('reportedUsage') or [], 1):
        for key, count in (usage or {}).items():
            values[f'Planner attempt {index} reported {key} tokens'] = count
    lines.extend(f'| {key} | {value if value is not None else "Unknown"} |' for key, value in values.items())
    lines += ['', '## Appendix — Historical observations and provenance', '',
              'The structured export and journal retain the full observations and provider accounting.', '',
              '| Evidence reference | Recorded time | Status | Observation |', '| --- | --- | --- | --- |']
    for view in packet['views']:
        notes = ' · ' + plain(view['limitation']) if view.get('limitation') else ''
        lines.append(f"| {code(view['viewId'])} | {plain(view['ended'])} | {plain(view['status'])} | {describe(view)}{notes} |")
    if len(claims) > 5:
        lines.extend(['', 'Additional diagnosis claims', '',
                      *(f"- {plain(c['statement'])} ({', '.join(map(code, c['evidenceViews']))})" for c in claims[5:])])
    lines.extend(['', f"- Evidence digest {code(details['artifact'])}",
                  f"- Diagnosis reference {code(result['diagnosisRef'])}"])
    for key, label in (('session', 'Diagnostic session'), ('exportSha256', 'Trusted export SHA-256')):
        if details.get(key):
            lines.append(f"- {label} {code(details[key])}")
    return '\n'.join(lines)
