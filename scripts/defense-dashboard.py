#!/usr/bin/env python3
"""Local view of verified receipts with optional supervised demo controls."""
import argparse
import base64
import csv
import fcntl
from hashlib import sha256
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import sys
from urllib.parse import parse_qsl, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from recommendation import inputs, policy, preparation
from recommendation.operator_report import UNVERIFIED_LABEL, UNVERIFIED_WARNING, unverified_proposal

STATE = Path.home() / '.local/state/kube-incident-agent/day119'
MAX_BYTES = 16 * 1024 * 1024
SECRET = re.compile(r'(?i)\b(?:sk-[\w-]{8,}|gsk_[\w-]{8,}|Bearer [\w.=-]+|eyJ[\w-]+\.[\w-]+\.[\w-]+)')
OBSERVATION_FIELDS = (
    'kind', 'desired', 'actual', 'ready', 'available', 'statusCode', 'failurePhase', 'failureKind',
    'endpointCount', 'conditions', 'appSelector', 'ports', 'name', 'phase',
    'ownership', 'controllerChain', 'readiness', 'liveness', 'environment', 'settings', 'reason',
    'failureSource', 'failureStatus', 'attribution',
)
STYLE = Path(__file__).with_suffix('.css').read_text()
VIEWS = {'overview': 'Overview', 'investigation': 'Investigation', 'recommendation': 'Recommendation',
         'history': 'Session History', 'research': 'Research'}
STUDY = ROOT / 'docs/research'


def read(path):
    if path.resolve() != path:
        raise ValueError('Artifact path must be canonical and contain no symlinks.')
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError('Expected a regular artifact file.')
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError('Artifact exceeds dashboard size limit.')
    return raw


def sealed(folder, names):
    pins = {}
    for line in read(folder / 'artifacts.sha256').decode().splitlines():
        pin, name = line.split('  ', 1)
        if name in pins or not re.fullmatch('[a-f0-9]{64}', pin):
            raise ValueError('Invalid artifact manifest.')
        pins[name] = pin
    data = {name: read(folder / name) for name in names}
    if any(sha256(raw).hexdigest() != pins.get(name) for name, raw in data.items()):
        raise ValueError('Sealed dashboard artifact failed verification.')
    return data


def safe(value):
    return escape(SECRET.sub('[redacted]', str(value)))


def pre(data):
    return '<pre>' + safe(json.dumps(data, ensure_ascii=False, indent=2)) + '</pre>'


def listed(values, ordered=False):
    tag = 'ol' if ordered else 'ul'
    return f'<{tag}>' + ''.join(f'<li>{item}</li>' for item in values) + f'</{tag}>'


def selected(row, keys):
    return {key: row[key] for key in keys if row.get(key) is not None}


def section(title, content):
    return f'<section class=panel><h2>{title}</h2>{content}</section>'


def badge(value, tone=''):
    return f'<span class="badge {tone}">{safe(value)}</span>'


def details(title, content):
    return f'<details><summary>{title}</summary>{content}</details>'


def facts(rows):
    return '<dl class=facts>' + ''.join(
        f'<dt>{safe(key)}</dt><dd>{safe(value)}</dd>' for key, value in rows) + '</dl>'


def url(prefix, view):
    return (prefix + ('/' + view if view != 'overview' else '')) or '/'


def action(path, label, primary=False):
    return f'<a class="button{" primary" if primary else ""}" href="{path}">{label}</a>'


def outcome_tone(status):
    if status in ('Admitted', 'PolicyAccepted', 'Success', 'Verified'):
        return 'good'
    if status in ('IncompleteInvestigation', 'Abstained', 'NoAction', 'Partial'):
        return 'warn'
    if status in ('Awaiting receipt', 'Unavailable'):
        return ''
    return 'bad'


def tool_label(source):
    fields = selected(source, ('tool', 'target', 'endpoint', 'name', 'app', 'section', 'previous', 'offset'))
    return ' · '.join(str(v) for v in fields.values())


def observation(row):
    summary = selected(row, OBSERVATION_FIELDS)
    if isinstance(row.get('identity'), dict):
        summary['identity'] = selected(row['identity'], ('name', 'uid', 'namespaceProperty', 'resourceVersion', 'owner'))
    if isinstance(row.get('target'), dict):
        summary['endpointTarget'] = selected(row['target'], ('kind', 'name', 'uid'))
    return summary


def observation_summary(rows):
    summaries = []
    for row in rows:
        identity = row.get('identity') or {}
        resource = '/'.join(filter(None, (row.get('kind'), identity.get('name'))))
        signals = []
        if row.get('statusCode') is not None:
            code = row['statusCode']
            signals.append(f'Observed HTTP {code}' + (' · application error' if code >= 400 else ''))
        if row.get('failurePhase'):
            signals.append('Transport failed ' + ('before HTTP response' if row['failurePhase'] == 'beforeResponse'
                                                     else 'while reading the response'))
        for key, label in (('desired', 'desired replicas'), ('ready', 'ready'), ('endpointCount', 'endpoints'),
                           ('phase', 'phase'), ('appSelector', 'app selector'), ('reason', 'reason')):
            if row.get(key) is not None:
                signals.append(f'{label} {row[key]}')
        if resource or signals:
            summaries.append(' · '.join(filter(None, (resource, ', '.join(signals)))))
    return ' / '.join(summaries[:3]) or (f'{len(rows)} projected rows' if rows else 'No matching observations')


def elapsed(ms):
    return f'{ms / 1000:.2f} s' if isinstance(ms, (int, float)) else 'Unavailable'


def timeline(records, views):
    labels = {view['viewId']: f'E{i:02}' for i, view in enumerate(views, 1)}
    groups = {}
    starts = {}
    iteration = 'Session'
    for event in records:
        iteration = f"Iteration {event['iteration']}" if event.get('iteration') else iteration
        lines = groups.setdefault(iteration, [])
        kind = event.get('type')
        time = event.get('time') or event.get('started') or event.get('ended')
        if kind == 'request':
            line = f"Model request reservation {event['attempt']}"
        elif kind == 'response':
            line = f"Provider HTTP {event['status']} · {event['finish']} · {elapsed(event.get('durationMs'))}"
        elif kind == 'toolStart':
            starts[event['callId']] = event
            # A matching acquisition below carries the invocation and its collection status.
            continue
        elif kind is None and 'rows' in event:
            starts.pop(event['callId'], None)
            links = ' '.join(f'<a href="#{labels[v["viewId"]]}">{labels[v["viewId"]]}</a>'
                             for v in views if v['evidenceId'] == event['evidenceId'])
            title = (f'{safe(tool_label(event["source"]))} · {elapsed(event.get("durationMs"))} '
                     + badge(event['status'], outcome_tone(event['status'])))
            technical = facts((('Started', event['started']), ('Ended', event['ended']),
                               ('Call ID', event['callId']), ('Evidence ID', event['evidenceId'])))
            technical += pre([observation(row) for row in event['rows']])
            lines.append('<li>' + details(title, technical) +
                         f'<p>{safe(observation_summary(event["rows"]))} {links}</p></li>')
            continue
        elif kind is None and 'originalCallId' in event:
            time = event['execution']['ended']
            line = 'Stored evidence retrieved · ' + labels.get(event['viewId'], event['viewId'])
            starts.pop(event['execution']['callId'], None)
        elif kind == 'reserveFinal' and 'withheld' in event:
            line = 'Batch withheld to reserve finalization · ' + ', '.join(
                tool_label(item['request']) for item in event['withheld']['toolRequests'])
        elif kind == 'attemptFailure':
            line = f"Provider attempt failed · {event['reason']}"
        elif kind == 'terminal':
            line = f"Reader finished · {event['result']['terminationReason']}"
        else:
            continue
        lines.append(f'<li>{safe(line)} <small>{safe(time or "Time unavailable")}</small></li>')
    for start in starts.values():
        groups.setdefault('Unmatched tool starts', []).append(
            f'<li>{safe(tool_label(start["tool"]))} · no collection receipt · {safe(start["started"])}</li>')
    rendered = ''.join(f'<div class=iteration><h3>{name}</h3><ol class=timeline>{"".join(lines)}</ol></div>'
                       for name, lines in groups.items() if lines)
    evidence = ''.join(
        f'<article class=evidence id="{labels[v["viewId"]]}"><h3>{labels[v["viewId"]]} · '
        f'{safe(tool_label(v["source"]))}</h3><p>{safe(observation_summary(v["rows"]))}</p>'
        + details('Evidence identifiers and projected payload', facts((('View ID', v['viewId']),
                  ('Started', v['started']), ('Ended', v['ended']))) + pre([observation(r) for r in v['rows']]))
        + '</article>' for v in views)
    return section('Chronological timeline', rendered or '<p>No recorded events.</p>') + section(
        'Evidence cited or available at finalization', evidence or '<p>No terminal views recorded.</p>')


def diagnosis_view(packet, meta, prefix, compact=False):
    diagnosis = packet['diagnosis']
    if diagnosis is None:
        return '<p>Admitted diagnosis unavailable.</p>'
    root = diagnosis['rootCauseEntity']
    content = (f"<h2>{safe(root['kind'])}/{safe(root['name'])}</h2>"
               f'<p class=muted>{safe(diagnosis["faultCategory"])}</p><p>{safe(diagnosis["causalMechanism"])}</p>')
    labels = {v['viewId']: f'E{i:02}' for i, v in enumerate(packet['views'], 1)}
    claims = []
    for claim in meta['claims']:
        refs = ' '.join(f'<a href="{url(prefix, "investigation")}#{labels[ref]}">{labels[ref]}</a>'
                        for ref in claim['evidenceViews'] if ref in labels)
        claims.append(f'{safe(claim["statement"])} {refs}')
    uncertain = [safe(line) for line in [*meta['limitations'], *meta['alternatives']]]
    return (content + '<h3>Supporting evidence</h3>' + (listed(claims[:2] if compact else claims)
            if claims else '<p>None recorded.</p>') +
            details('Uncertainty', listed(uncertain) if uncertain else '<p>No limitations supplied by the Reader.</p>'))


def verified_advisory(packet, meta, receipt):
    if receipt is None:
        return 'Awaiting receipt', 'Planner receipt pending or unavailable.', None, None
    result = receipt['planning']
    if (receipt['input'] != packet or receipt['admission'].get('exportSha256') != meta['exportSha256']
            or result['diagnosisRef'] != packet['diagnosisRef']):
        raise ValueError('Planner receipt is not bound to this export.')
    version, proposal = result['policyVersion'], result['proposal']
    if version not in (3, 4):
        raise ValueError('Unknown policy version.')
    status, reason = result['status'], result['reason']
    if status == 'PolicyAccepted':
        status, reason = preparation.evaluate_receipt(packet, result) if version == 4 else policy.evaluate(packet, proposal)
    return status, reason, proposal if status == 'PolicyAccepted' else None, result


OPERATIONS = {
    'ScaleDeployment': 'Scale Deployment', 'UpdateServiceSelector': 'Update Service selector',
    'UpdateReadinessProbe': 'Update readiness probe', 'UpdateUpstreamConfiguration': 'Update upstream configuration',
}


def state_fields(value):
    rows = []
    for key, item in value.items():
        name = re.sub(r'([a-z])([A-Z])', r'\1 \2', key).capitalize() if '_' not in key else key
        if key == 'replicas':
            name = 'Desired replicas'
        if isinstance(item, dict):
            for field, part in state_fields(item):
                rows.append((f'{name} / {field.lower()}', part))
        else:
            rows.append((name, 'Unavailable' if item is None else item))
    return rows


def advisory(packet, meta, receipt, compact=False):
    status, reason, proposal, result = verified_advisory(packet, meta, receipt)
    heading = badge(status, outcome_tone(status))
    if result:
        heading += f' <small>Policy Gate v{result["policyVersion"]} · {safe(result["model"])}</small>'
    if not proposal:
        body = heading + f'<p>{safe(reason)}</p><p>No change cleared for operator review.</p>'
        summary = unverified_proposal(packet, result) if result else None
        if summary:
            body += f'<h3>{safe(UNVERIFIED_LABEL)}</h3><p>{safe(UNVERIFIED_WARNING)}</p>' + facts(summary.items())
        return body
    target = proposal['target']
    name = f'{target["kind"]}/{target["name"]}'
    op = f'{OPERATIONS[proposal["action"]]} · {name}'
    if compact:
        return (heading + f'<h3>{safe(op)}</h3>' + facts(state_fields(proposal['parameters']))
                + '<p class=muted>Advisory only · operator review required</p>')
    checks = preparation.RECOVERY_CHECKS if result['policyVersion'] == 4 else policy.CHECKS
    before = facts(state_fields(proposal['precondition']['current']))
    after = facts(state_fields(proposal['parameters']))
    return (heading + f'<p>{safe(reason)}</p><h2>{safe(op)}</h2>'
            '<p class=callout>Advisory only. Re-read the target and confirm its identity, resource version and current '
            'state. Obtain separate operator authorization before applying a change.</p>'
            '<div class=grid><div><h3>Historical observed state</h3>' + before +
            '</div><div><h3>Proposed state</h3>' + after + '</div></div>' +
            f'<h3>Planner rationale</h3><p>{safe(proposal["rationale"])}</p>'
            f'<h3>Operational risks and uncertainty</h3><p>{safe(proposal["risk"])}</p>'
            '<h3>Proposed verification · pending</h3><ul class=checks>' +
            ''.join(f'<li>{badge("Pending", "warn")} {safe(checks[key])}</li>' for key in proposal['verification']) +
            '</ul>' + details('Target identity, raw parameters and historical precondition',
                             pre(selected(proposal, ('target', 'parameters', 'precondition')))))


def accounting(metrics, records):
    tokens = metrics.get('tokens') or {}
    usage = [tokens.get(k) for k in ('input', 'output')]
    requests = metrics.get('requests')
    count = lambda value: f'{value:,}' if type(value) is int else 'Unavailable'
    reported = 'Unavailable'
    if all(usage):
        if all(v['reported'] == requests for v in usage):
            reported = count(sum(v['total'] for v in usage))
        else:
            reported = count(sum(v['total'] for v in usage)) + ' partial'
    cost = 'Unavailable'
    if metrics.get('provider') == 'openai' and metrics.get('model') == 'gpt-6.2-sol':
        replies = [r for r in records if r.get('type') in ('response', 'attemptFailure')]
        if len(replies) == requests and replies:
            paid = replies[-1]
            if all(type(paid.get(k)) is int for k in ('accountedInput', 'accountedOutput')):
                cost = f"${(5 * paid['accountedInput'] + 10 * paid['accountedOutput']) / 1e6:.4f}"
    return (('Request reservations', count(requests)), ('Tool results', count(metrics.get('tools'))),
            ('Reader duration', elapsed(metrics.get('elapsedMs'))), ('Reported tokens', reported),
            ('Reader estimated cost', cost))


def table(headers, rows, links=False):
    head = ''.join(f'<th scope=col>{safe(c)}</th>' for c in headers)
    body = ''.join('<tr>' + ''.join(f'<td>{value if links and i == 0 else safe(value)}</td>'
                                   for i, value in enumerate(row)) + '</tr>' for row in rows)
    return f'<div class=scroll tabindex="0"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def history_rows():
    with (STUDY / 'post-evaluation/execution.csv').open(newline='') as stream:
        return {r['slot']: r for r in csv.DictReader(stream) if r['block'].startswith('Diagnostic ')
                and re.fullmatch(r'D[12]-S0[1-4]-[BC]1', r['slot'])}


def replay_available(state, slot):
    folder = state / slot
    return all((folder / name).is_file() for name in ('artifacts.sha256', 'session/export.json', 'session/export.sha256'))


def historical(state):
    rows = []
    for slot, row in history_rows().items():
        available = replay_available(state, slot)
        name = f'<a href="/replay/{slot}">{slot}</a>' if available else slot
        rows.append((name, row['variant'], row['admission'] or 'Unavailable',
                     row['termination'] or row['outcome'], row['posts'], 'Diagnostic replay' if available else 'Unavailable'))
    staged_paths = ('Demo-S01/artifacts.sha256', 'Demo-S01/result.json', 'Demo-S01/export.json',
                    'Demo-S01/planner/01-response.json', 'continuation-final.kHSvvm/artifacts.sha256',
                    'continuation-final.kHSvvm/status.json', 'D1-S01-B1/session/recovery-verified.json',
                    'D1-S01-B1/session/diagnostic-reservation.json')
    available = replay_available(state, 'D1-S01-B1') and all((state / path).is_file() for path in staged_paths)
    staged = (action('/replay/defense', 'Open staged replay', True) if available
              else '<p>Sealed defense receipts unavailable. See the runbook for CLI fallbacks.</p>')
    return (section('Staged defense demonstration', '<p>Sealed diagnosis, Sol v4 Planner and controller recovery.</p>'
                    + staged) + section('Post-evaluation diagnostics',
                    '<p>Frozen technical results. Linked sessions are diagnosis replays. The staged defense replay includes the advisory.</p>'
                    + table(('Slot', 'Treatment', 'Admission', 'Terminal result', 'POSTs', 'Artifacts'), rows, links=True)))


def research():
    formal = inputs.parse_json((STUDY / 'formal-evaluation/data/final-metrics.json').read_bytes())
    post = inputs.parse_json((STUDY / 'post-evaluation/final-metrics.json').read_bytes())
    screening = inputs.parse_json((STUDY / 'model-screening/data/configuration-results.json').read_bytes())
    rows = []
    for group in screening['configurations']:
        name = f'{group["model"]} · {group["effort"]}'
        valid, ground = group['structuralValidity'], group['groundedDiagnosis']
        rows.append((name, f'{valid["numerator"]}/{valid["denominator"]}',
                     f'{ground["numerator"]}/{ground["denominator"]}'))
    diagnosis = []
    for mode in ('B1', 'C1'):
        f, p = formal['sol'][mode], post['diagnosis'][mode]
        latency = p['resources']['latencySeconds']['median']
        cost = p['resources']['microUsdPerPrimarySuccess']
        diagnosis.append((mode, f'{f["success"]}/{f["executed"]}',
                          f'{p["primary"]["True"]}/{p["assigned"]}', f'{latency:.2f} s', f'${cost/1e6:.3f}'))
    planners = []
    for provider, label in (('openai', 'Sol Medium'), ('groq', 'Qwen Medium')):
        p = post['planner'][provider]
        planners.append((label, f'{p["primary"]["True"]}/{p["eligible"]}',
                         f'{p["dispositions"].get("PolicyAccepted", 0)}/{p["eligible"]}',
                         f'{p["resources"]["latencySeconds"]["median"]:.2f} s',
                         f'${p["resources"]["conservativeMicroUsd"]/1e6:.3f}'))
    return (section('Capability screening · offline packets', table(('Configuration', 'Valid', 'Grounded'), rows))
            + section('Sol diagnosis · separate cohorts', table(
                ('Treatment', 'Formal grounded', 'Post-evaluation grounded', 'Post median', 'Post USD / grounded'), diagnosis))
            + section('Matched Planner · post-evaluation', table(
                ('Model', 'Fully correct', 'Policy accepted', 'Median response', 'Estimated total USD'), planners)
                + '<p class=muted>Denominators are eligible assignments. The staged defense result is supplementary.</p>'))


def recorded_progress(session, waiting='Waiting for Reader progress or a terminal export.'):
    try:
        log = read(session / 'reader.stderr').decode('utf-8', errors='replace')
    except (OSError, ValueError):
        return f'<p>{waiting}</p>'
    # Match the Reader's sanitized progress channel. Terminal results come from
    # export admission, so exclude unverified result lines here.
    lines = [safe(line) for line in log.splitlines() if len(line) <= 360 and line.startswith(
        ('[INFO] Investigation started | ', '[STEP] iteration ', '[TOOL] ', '[PROVIDER] iteration '))]
    return listed(lines[-50:], ordered=True) if lines else f'<p>{waiting}</p>'


SUPERVISED = """<p>The console monitors one trusted supervisor directory. Start and recover the laboratory in the authorized terminal.</p>
<p>The Day 1.23 defense configuration is S01 with GPT-6.2 Sol Medium, B1 and the 20k profile.
S02, S03 and S04 are separate validation runs. S09 requires its controller pilot before a live diagnosis.
C1 and Groq profiles remain available through the existing CLI with separate approval.</p>
<p>For one Sol Reader session the supervisor caps dispatches at 5, aggregate input at 60,000 tokens and aggregate completion at
34,500 tokens, with a 180-second Reader deadline. Planning requires an independently corroborated diagnosis,
trusted export and separate authorization for one Sol POST. Recovery remains controller-owned.</p>
<p>Follow the preflight, exact command and guarded reset in the repository’s <code>docs/DEFENSE_RUNBOOK.md</code>.
Open the monitor in a second terminal using the session directory selected for the supervisor.</p>
<pre>python3 -B scripts/defense-dashboard.py --session "$session" --port 8766</pre>"""


def title(name, description=''):
    return f'<h1>{safe(name)}</h1>' + (f'<p class=subtitle>{safe(description)}</p>' if description else '')


def live_progress(session):
    for artifact, label in (
        ('export.sha256', 'The supervisor recorded an export.'),
        ('reader-process.json', 'Reader exited. The supervisor is checking quiescence and exporting evidence.'),
        ('diagnostic-reservation.json', 'Reader requests reserved. Waiting for Reader output.'),
        ('injection.json', 'Fault recorded. Verifying scenario evidence before Reader launch.'),
        ('inject-reservation.json', 'The controller is establishing the authorized scenario.'),
        ('rehearsal.json', 'Watchdog checks passed. Verifying the Reader baseline.'),
        ('baseline.json', 'Baseline verified. Checking Reader isolation, access and watchdog.'),
    ):
        if (session / artifact).is_file():
            return f'<p>{label}</p>' + recorded_progress(session, 'No Reader progress lines recorded yet.')
    return '<p>Preparing scoped Reader access and checking the laboratory baseline.</p>'


def render(state, session, view='overview', slot=None, *, recorded=False, operator=None):
    prefix = f'/replay/{slot}' if slot else ''
    staged = slot in (None, 'defense')
    external = session and slot is None
    mode = ('Live' if operator else 'External session monitor') if external and not recorded else 'Offline replay'
    working = bool(operator and external and operator.running)
    controls = operator.panel(working, view) if operator and external else ''
    if view == 'history':
        return page(mode, title('Session History', 'Open a preserved diagnosis or the staged defense replay.')
                    + controls + historical(state), view, prefix, refresh=working, monitor_return=bool(session and slot))
    if view == 'research':
        return page(mode, title('Research', 'Frozen experiment cohorts and independently assessed outcomes.')
                    + controls + research(), view, prefix, refresh=working, monitor_return=bool(session and slot))

    result = recovery = launch = planner_elapsed = None
    if session and not slot:
        try:
            export = read(session / 'export.json')
            pin = read(session / 'export.sha256').decode().strip()
        except FileNotFoundError:
            process = optional(session / 'reader-process.json') or {}
            status = 'Terminal export pending'
            if process.get('status') == 'HostTimeout':
                status = 'Reader host timeout'
            elif process.get('exit'):
                status = f"Reader exited with code {process['exit']}"
            if operator and not working and status == 'Terminal export pending':
                status = 'Defense demonstration' if not session.exists() else 'Investigation export unavailable'
            body = controls if operator else (
                section('Supervisor progress', recorded_progress(session)) + section('Supervised investigation', SUPERVISED))
            return page(mode, title(status) + body,
                        view, prefix, refresh=working if operator else not recorded)
        result = optional(session / 'recommendation.json')
        if result:
            elapsed_receipt = result['planning'].get('providerElapsedSeconds')
            if type(elapsed_receipt) in (float, int) and 0 <= elapsed_receipt <= 60:
                planner_elapsed = elapsed_receipt
        recovery = optional(session / 'recovery-verified.json')
        launch = optional(session / 'diagnostic-reservation.json') if recovery else None
    else:
        folder = state / ('D1-S01-B1' if staged else slot)
        names = ('session/export.json', 'session/export.sha256')
        recovery_names = ('session/recovery-verified.json', 'session/diagnostic-reservation.json')
        if staged or all((folder / name).is_file() for name in recovery_names):
            names += recovery_names
        diagnostic = sealed(folder, names)
        export, pin = diagnostic['session/export.json'], diagnostic['session/export.sha256'].decode().strip()
        if 'session/recovery-verified.json' in diagnostic:
            recovery = json.loads(diagnostic['session/recovery-verified.json'])
            launch = json.loads(diagnostic['session/diagnostic-reservation.json'])
        if staged:
            planner = sealed(state / 'Demo-S01', ('export.json', 'result.json', 'planner/01-response.json'))
            final = sealed(state / 'continuation-final.kHSvvm', ('status.json',))
            if planner['export.json'] != export:
                raise ValueError('Staged export mismatch.')
            controller = json.loads(final['status.json'])
            if (controller['state'] != 'IDLE' or controller['data']['target'] != 'reachable'
                    or controller['data']['recoveryRequired'] is not False):
                raise ValueError('Unexpected sealed controller state.')
            result = json.loads(planner['result.json'])
            planner_elapsed = json.loads(planner['planner/01-response.json'])['elapsedSeconds']
    if sha256(export).hexdigest() != pin:
        raise ValueError('Export checksum mismatch.')
    receipt = inputs.parse_json(export)
    packet, meta = inputs.admit(receipt, 'Dashboard export', pin, with_metrics=True)
    records = [inputs.parse_json(line) for line in base64.b64decode(receipt['journal']).splitlines()]
    metrics = meta['investigationMetrics']
    incident = packet['incident']
    recovered = (recovery and launch and recovery.get('verified') is True
                 and recovery.get('runId') and recovery['runId'] == launch.get('runId')
                 and launch.get('incidentId') == incident['incidentId'])
    is_replay = mode == 'Offline replay'
    source = ('Live operator session' if operator and external else
              'Recorded supervisor session' if external and recorded else
              'Staged S01 replay · Day 1.19.1' if is_replay and staged else slot or 'Trusted supervisor session')
    reset = ('Verified by the Experiment Controller in this session.' if recovered
             else 'Bound controller recovery receipt unavailable.')
    diagnostic_only = not external and not staged
    planner_display = ('<p>This replay contains diagnostic evidence. The staged defense replay includes Planning and Policy Gate.</p>'
                       if diagnostic_only else None)
    if view == 'investigation':
        body = (title('Investigation', source) + controls + section('Model inference', diagnosis_view(packet, meta, prefix))
                + timeline(records, packet['views']))
    elif view == 'recommendation':
        planner_note = ''
        if result:
            planning = result['planning']
            planner_usage = planning.get('reportedUsage') or []
            totals = [attempt.get('total') for attempt in planner_usage if attempt]
            accounted = planning.get('accountedUsage') or {}
            cost = 'Unavailable'
            if planning.get('model') == 'gpt-6.2-sol' and planning.get('physicalDispatches') and all(
                    type(accounted.get(k)) is int for k in ('input', 'output')):
                cost = f"${(5 * accounted['input'] + 10 * accounted['output']) / 1e6:.4f}"
            planner_note = details('Planner usage receipt', facts((
                ('Provider dispatches', planning.get('physicalDispatches') if planning.get('physicalDispatches') is not None
                 else 'Unavailable'),
                ('Provider duration', f'{planner_elapsed:.2f} s' if planner_elapsed is not None else 'Unavailable'),
                ('Reported tokens', f'{sum(totals):,}' if totals and all(type(n) is int for n in totals) else 'Unavailable'),
                ('Estimated USD', cost))))
        body = title('Recommendation', source) + controls + section('Operational advisory', (planner_display or advisory(packet, meta, result))
                                                         + planner_note) + section('Controller recovery', f'<p>{reset}</p>')
    else:
        symptom = incident['symptom']
        api_observations = [r for r in records if r.get('source', {}).get('target') == 'api'
                            and r.get('source', {}).get('endpoint') == 'item']
        codes = sorted({row['statusCode'] for r in api_observations for row in r.get('rows', [])
                        if type(row.get('statusCode')) is int})
        lookup = 'API item lookup' if api_observations else ''
        if codes:
            lookup += ' · observed HTTP ' + ', '.join(map(str, codes))
        model = ' · '.join(str(v) for v in (metrics.get('model'), metrics.get('effort'), metrics.get('treatment'),
                                           metrics.get('profile')) if v)
        body = ('<div class=view-title><div>' + f'<p class=eyebrow>{safe(source)}</p>'
                + title(symptom, ' · '.join(filter(None, (lookup,
                                                          incident['namespace'], model)))) + '</div>'
                + action('/history', 'Choose recorded session') + '</div>')
        if is_replay:
            note = 'Replay of preserved receipts · zero new provider requests'
        elif not operator:
            note = 'Recorded supervisor artifacts · refresh to check for Planner and recovery receipts'
        else:
            note = 'Verified supervisor export'
        body += controls + (f'<p class=muted>{safe(note)} · {safe(metrics.get("started") or "Start unavailable")}</p>'
                 '<dl class=metrics>' + ''.join(f'<div><dt>{safe(k)}</dt><dd>{safe(v)}</dd></div>'
                                                for k, v in accounting(metrics, records)) + '</dl>')
        if not operator:
            verdict, _, _, planning = verified_advisory(packet, meta, result)
            if diagnostic_only:
                verdict = 'Unavailable'
            stages = (('Investigation', meta['status']),
                      ('Planner', 'Receipt recorded' if planning else 'Unavailable' if diagnostic_only else 'Awaiting receipt'),
                      ('Policy Gate', verdict), ('Controller recovery', 'Verified' if recovered else 'Unavailable'))
            body += ('<ol class=pipeline aria-label="Recorded component states">' +
                     ''.join(f'<li><strong>{name}</strong>{badge(status, "info" if status == "Receipt recorded" else outcome_tone(status))}</li>'
                             for name, status in stages) + '</ol>')
        body += ('<div class="grid workspace">' + section('Model inference', '<p class=eyebrow>Requires independent corroboration</p>'
                + diagnosis_view(packet, meta, prefix, True)
                + '<div class=actions>' + action(url(prefix, 'investigation'), 'Inspect investigation', True) + '</div>')
                + section('Recommendation', (planner_display or advisory(packet, meta, result, True)) + '<div class=actions>'
                          + action(url(prefix, 'recommendation'), 'Review advisory') + '</div><hr><small>' + reset
                          + (' The staged Planner followed controller reset.' if is_replay and staged else '') + '</small>')
                + '</div>' + ('' if operator else section('Supervised investigation',
                    details('Launch and recovery instructions', SUPERVISED)))
                + '<p><small>Sol cost estimates use frozen rates of $5 per million input tokens and $10 per million completion tokens.</small></p>')
        if not is_replay and not operator:
            body += '<div class=actions>' + action('/', 'Refresh receipts') + '</div>'
    return page(mode, body, view, prefix, refresh=working, monitor_return=bool(session and slot))


def optional(path):
    try:
        return inputs.parse_json(read(path))
    except FileNotFoundError:
        return None


def checkpoint(path):
    # Supervisor receipt files can be absent or still being written while polling.
    try:
        value = optional(path)
    except (OSError, ValueError, RecursionError):
        return {}
    return value if isinstance(value, dict) else {}


def page(mode, body, view='overview', prefix='', refresh=False, monitor_return=False):
    update = '<meta http-equiv="refresh" content="5">' if refresh else ''
    tabs = ''.join(f'<a href="{url(prefix, key)}"{" aria-current=page" if key == view else ""}>{name}</a>'
                   for key, name in VIEWS.items())
    monitor = action('/', 'Return to session monitor') if monitor_return else ''
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f'{update}<title>{VIEWS[view]} · Incident Console</title><style>{STYLE}</style></head>'
            '<body><a class=skip href="#main">Skip to content</a><header><div class="frame top">'
            f'<a class=brand href="{url(prefix, "overview")}">Kubernetes Incident Console</a>'
            f'<div class=row>{badge(mode)}{monitor}</div></div></header><nav aria-label="Console"><div class="frame tabs">{tabs}</div></nav>'
            f'<main class=frame id=main>{body}</main></body></html>').encode()


def route(path):
    if path == '/':
        return 'overview', None
    parts = path.split('/')
    if len(parts) == 2 and parts[1] in VIEWS:
        return parts[1], None
    if len(parts) in (3, 4) and parts[1] == 'replay' and (parts[2] == 'defense' or parts[2] in history_rows()):
        view = parts[3] if len(parts) == 4 else 'overview'
        if view in VIEWS:
            return view, parts[2]
    return None


class Operator:
    def __init__(self, work):
        # The standalone replay remains usable with no live operator configuration.
        from demo import READINESS, SCENARIOS, private_work

        self.work = private_work(work)
        self.session = self.work / 'session'
        self.scenarios = SCENARIOS
        self.readiness = READINESS
        self.token = secrets.token_urlsafe(32)
        self.job = None
        self.active_action = None
        self.failed_action = None
        self.status = ''

    @property
    def running(self):
        if self.job is not None:
            if self.job.poll() is None:
                return True
            message, _ = self.job.communicate()
            self.status = message.strip() or 'Action finished. Review the session receipts.'
            self.failed_action = self.active_action if self.job.returncode else None
            self.active_action = None
            self.job = None
        # Also monitor a CLI action running against this session.
        try:
            with (self.work / 'operator.lock').open('rb') as lock:
                fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        except FileNotFoundError:
            pass
        return False

    def workflow(self, readiness, running, *, allow_planning=True):
        from demo import DemoError, fault_observation

        session = self.session
        complete = (self.work / 'investigation-complete.json').is_file()
        admission = checkpoint(session / 'admission.json')
        try:
            run_id, fault = fault_observation(self.work)
        except (DemoError, OSError, ValueError, TypeError, KeyError):
            run_id, fault = None, None
        recovered = run_id and checkpoint(session / 'recovery-verified.json') == {'runId': run_id, 'verified': True}
        final = checkpoint(session / 'final-status.json')
        data = final.get('data') or {}
        reset_ready = bool(run_id and not recovered and not (session / 'reset-reservation.json').exists())
        reservation = session / 'diagnostic-reservation.json'
        if reset_ready and reservation.exists():
            launch = checkpoint(reservation)
            archive = checkpoint(session / 'archive.json')
            quiet = checkpoint(session / 'quiescent.json')
            invocation = launch.get('invocation')
            reset_ready = (bool(invocation) and run_id == launch.get('runId') == archive.get('runId')
                           and invocation == quiet.get('invocation') == archive.get('invocation')
                           and (session / 'evidence.tar').is_file())
        pending_plan = any((session / name).exists() for name in ('planner', 'operator-report.md', 'corroboration.json'))
        result = checkpoint(session / 'recommendation.json')
        ready = {
            'investigate': not session.exists() and all(readiness.get(label) is True for label in self.readiness),
            'reset': reset_ready,
            'recommend': bool(allow_planning and not pending_plan and not (session / 'recommendation.json').exists()
                              and complete and admission.get('status') == 'Admitted' and recovered
                              and (session / 'export.json').is_file() and (session / 'export.sha256').is_file()
                              and fault.is_file() and (session / 'accessible-evidence.txt').is_file()
                              and final.get('ok') is True and final.get('state') == 'IDLE'
                              and data.get('target') == 'reachable' and data.get('recoveryRequired') is False
                              and readiness.get('Planner credential') is True),
        }
        stages = {
            stage: 'Ready' if can_start else 'Blocked' for stage, can_start in ready.items()
        }
        if (session / 'diagnosis-failure.json').exists():
            stages['investigate'] = 'Failed'
        if (session / 'reset-reservation.json').exists():
            stages['reset'] = 'Failed'
        if pending_plan or (session / 'recommendation.json').exists():
            stages['recommend'] = 'Failed'
        if self.failed_action:
            stages[self.failed_action] = 'Failed'
        if complete:
            stages['investigate'] = 'Completed'
        if recovered:
            stages['reset'] = 'Completed'
        if result and (result.get('planning') or {}).get('status') not in (None, 'PlanningFailed'):
            stages['recommend'] = 'Completed'
        if running and self.active_action:
            stages[self.active_action] = 'Running'
        return ready, stages, fault

    def submit(self, path, body):
        name = path.removeprefix('/actions/')
        if path != f'/actions/{name}' or name not in ('investigate', 'reset', 'recommend'):
            return 404
        required = {'csrf', 'confirm'}
        if name == 'investigate':
            required.add('scenario')
        elif name == 'recommend':
            required.add('corroborated')
        try:
            pairs = parse_qsl(body.decode('ascii'), strict_parsing=True, errors='strict', max_num_fields=4)
        except ValueError:
            return 400
        fields = dict(pairs)
        if len(pairs) != len(required) or fields.keys() != required:
            return 400
        if not secrets.compare_digest(fields['csrf'].encode(), self.token.encode()):
            return 403
        if (fields['confirm'] != 'yes' or name == 'investigate' and fields['scenario'] not in self.scenarios
                or name == 'recommend' and fields['corroborated'] != 'yes'):
            return 400
        if self.running:
            return 409
        ready, _, _ = self.workflow(checkpoint(self.work / 'readiness.json'), False)
        if not ready[name]:
            return 409
        argv = [sys.executable, '-B', 'scripts/demo.py', name, '--work', str(self.work), '--confirm']
        if name == 'investigate':
            argv += ['--scenario', fields['scenario']]
        elif name == 'recommend':
            argv += ['--corroborated']
        self.job = subprocess.Popen(argv, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, start_new_session=True, text=True, errors='replace')
        self.active_action = name
        self.failed_action = None
        self.status = {'investigate': 'Investigation running', 'reset': 'Controller recovery running',
                       'recommend': 'Planner running'}[name]
        return 303

    def panel(self, running, view, *, allow_planning=True):
        readiness = checkpoint(self.work / 'readiness.json')
        ready, stages, fault = self.workflow(readiness, running, allow_planning=allow_planning)
        available = {stage for stage, can_start in ready.items() if not running and can_start}
        indicators = ''.join(badge(f"{label} · {'verified' if passed else 'unavailable'}", 'good' if passed else 'warn')
                             for label, passed in readiness.items())
        content = (f'<p class="row">{indicators}</p>'
                   '<small>Readiness reflects the last preflight. Actions recheck their own prerequisites.</small>')
        tones = {'Completed': 'good', 'Failed': 'bad', 'Ready': 'info', 'Running': 'info', 'Blocked': 'warn'}
        labels = {'investigate': 'Investigation', 'reset': 'Controller recovery', 'recommend': 'Planner'}
        content += ('<ol class="pipeline demo-pipeline" aria-label="Live workflow">' + ''.join(
            f'<li><strong>{labels[stage]}</strong>{badge(state, tones[state])}</li>' for stage, state in stages.items())
            + '</ol>')
        status = 'CLI action running' if running and self.job is None else self.status
        if status:
            content += f'<p class=callout role=status>{safe(status)}</p>'

        def form(name, label, confirmation, fields=''):
            return (f'<form method=post action="/actions/{name}" class=operator-form>'
                    f'<input type=hidden name=csrf value="{self.token}">{fields}'
                    f'<label><input type=checkbox name=confirm value=yes required> {confirmation}</label>'
                    f'<button type=submit class="button primary">{label}</button></form>')

        if 'investigate' in available:
            options = ''.join(f'<option value="{key}">{key} · {safe(label)}</option>'
                              for key, label in self.scenarios.items())
            content += form('investigate', 'Start Investigation',
                            'Authorize one scenario injection and up to five paid Reader requests in the dedicated lab.',
                            f'<label>Scenario <select name=scenario>{options}</select></label>')
        elif 'reset' in available or 'recommend' in available:
            if 'reset' in available:
                content += form('reset', 'Reset Laboratory',
                                'Authorize the guarded controller reset for this session.')
            if fault and (self.work / 'investigation-complete.json').is_file():
                shot = checkpoint(fault)
                observation = '<p>Compare these controller observations with the model diagnosis and historical target state.</p>'
                workloads = shot.get('workloads') or {}
                if shot.get('runId') == fault.parent.parent.name and 'api' in workloads and 'backend' in workloads:
                    api, backend = workloads['api'], workloads['backend']
                    upstream = (api.get('upstream') or {}).get('value') or ''
                    observation += facts((
                        ('API item lookup HTTP', (shot.get('http') or {}).get('status')),
                        ('API replicas ready / desired', f"{api.get('ready')} / {api.get('desired')}"),
                        ('Backend replicas ready / desired', f"{backend.get('ready')} / {backend.get('desired')}"),
                        ('Backend readiness path', backend.get('readinessPath')),
                        ('Backend Service selector', shot.get('backendSelector')),
                        ('Backend endpoint count', shot.get('backendEndpointCount')),
                        ('API upstream hostname', urlsplit(upstream).hostname if isinstance(upstream, str) else None),
                    ))
                observation += f'<p>Full controller capture on the custodian host</p><pre>{safe(fault)}</pre>'
                observation += action('/investigation', 'Inspect investigation')
                content += details('Independent fault observations', observation)
            if 'recommend' in available:
                content += form('recommend', 'Run Recommendation', 'Authorize one paid Planner request.',
                                '<label><input type=checkbox name=corroborated value=yes required> '
                                'I independently corroborated this diagnosis and historical target state '
                                'against the controller fault observations.</label>')
        elif not running and not self.session.exists():
            content += '<p>Live setup is blocked. Check the printed preflight log or open a recorded demonstration.</p>'
        elif not running and stages['reset'] != 'Completed':
            content += ('<p>Use the guarded reset and controller interruption procedure in '
                        '<code>docs/DEFENSE_RUNBOOK.md</code> to reconcile this session.</p>')
        elif not running and stages['recommend'] == 'Blocked':
            content += '<p>Planning requires verified recovery, technical admission, independent evidence and a Planner credential.</p>'
        if running and (self.active_action == 'investigate' or stages['investigate'] == 'Blocked'):
            content += section('Supervisor progress', live_progress(self.session))
        elif (self.session / 'reader.stderr').is_file():
            content += details('Reader progress', recorded_progress(self.session))
        return section('Demo controls', content + '<div class=actions>'
                       + action(url('', view), 'Refresh status') + action('/history', 'Offline Replay') + '</div>')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--state', type=Path, default=STATE, help='Custodian Day 1.19 directory')
    source.add_argument('--session', type=Path, help='Trusted supervisor session directory to poll')
    source.add_argument('--replay-session', type=Path, help='Display an externally verified recorded session as replay')
    source.add_argument('--demo-work', type=Path, help=argparse.SUPPRESS)
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error('Choose a TCP port from 0 to 65535.')
    operator = Operator(args.demo_work) if args.demo_work else None
    session_path = operator.session if operator else args.session or args.replay_session
    state, session = args.state.absolute(), session_path.absolute() if session_path else None

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(4)

        def valid_host(self):
            return self.headers.get_all('Host') in ([f'127.0.0.1:{server.server_port}'],
                                                   [f'localhost:{server.server_port}'])

        def do_POST(self):
            if operator is None:
                self.send_error(404)
                return
            if not self.valid_host() or self.headers.get_all('Origin') != [f"http://{self.headers['Host']}"]:
                self.send_error(403)
                return
            lengths = self.headers.get_all('Content-Length', [])
            if (len(lengths) != 1 or not re.fullmatch('[0-9]{1,3}', lengths[0]) or not 1 <= int(lengths[0]) <= 512
                    or self.headers.get_all('Content-Type') != ['application/x-www-form-urlencoded']
                    or self.headers.get('Transfer-Encoding') is not None):
                self.send_error(400)
                return
            try:
                length = int(lengths[0])
                body = self.rfile.read(length)
                status = operator.submit(self.path, body) if len(body) == length else 400
            except (OSError, ValueError, TypeError, KeyError):
                self.send_error(503, 'Action unavailable. Review the session files and CLI fallback.')
                return
            if status != 303:
                self.send_error(status, 'Action busy or prerequisites incomplete.' if status == 409 else None)
                return
            self.send_response(303)
            self.send_header('Location', '/')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', '0')
            self.end_headers()

        def do_GET(self):
            if not self.valid_host():
                self.send_error(403)
                return
            page_route = route(self.path)
            if page_route is None:
                self.send_error(404)
                return
            view, slot = page_route
            try:
                payload = render(state, session, view, slot, recorded=bool(args.replay_session), operator=operator)
                status = 200
            except (OSError, ValueError, TypeError, KeyError, RecursionError):
                mode = ('Live' if operator else 'External session monitor') if (operator or args.session) and not slot else 'Offline replay'
                working = bool(operator and not slot and operator.running)
                controls = operator.panel(working, view, allow_planning=False) if operator and not slot else ''
                payload = page(mode, title('Artifact unavailable') + controls + section('Receipt custody',
                               '<p>The required receipt is missing, incomplete or failed integrity verification.</p>'
                               + action('/history', 'Open Session History')), view, f'/replay/{slot}' if slot else '',
                               refresh=working)
                status = 503
            self.send_response(status)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Security-Policy',
                             "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; "
                             "form-action 'self'; base-uri 'none'")
            self.send_header('Content-Length', str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    try:
        listener = HTTPServer(('127.0.0.1', args.port), Handler)
    except OSError as exc:
        parser.exit(1, f'Could not start the loopback dashboard on port {args.port}. {exc}\n')
    with listener as server:
        print(f'http://127.0.0.1:{server.server_port}/', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
