#!/usr/bin/env python3
"""Read-only local view of a verified investigation export and advisory receipt."""
import argparse
import base64
import csv
from hashlib import sha256
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import re
import stat
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from recommendation import inputs, policy, preparation

STATE = Path.home() / '.local/state/kube-incident-agent/day119'
MAX_BYTES = 16 * 1024 * 1024
SECRET = re.compile(r'(?i)\b(?:sk-[\w-]{8,}|gsk_[\w-]{8,}|Bearer [\w.=-]+|eyJ[\w-]+\.[\w-]+\.[\w-]+)')
OBSERVATION_FIELDS = (
    'kind', 'desired', 'actual', 'ready', 'available', 'statusCode', 'failurePhase', 'failureKind',
    'endpointCount', 'conditions', 'appSelector', 'ports', 'name', 'phase',
    'ownership', 'controllerChain', 'readiness', 'liveness', 'environment', 'settings', 'reason',
    'failureSource', 'failureStatus', 'attribution',
)
STYLE = """
:root{color-scheme:light;--text:#142923;--muted:#415950;--line:#cddbd4;--accent:#185947}
*{box-sizing:border-box}body{margin:0;background:#f2f6f3;color:var(--text);font:16px/1.53 system-ui,sans-serif}
header{background:#102e26;color:#f5faf7;padding:2rem max(1.2rem,calc((100vw - 72rem)/2))}
main{max-width:74.4rem;margin:auto;padding:1.2rem;display:grid;grid-template-columns:1.2fr 1fr;gap:1rem}
h1,h2,h3,p{margin:0 0 .6rem}h1{font-size:clamp(1.7rem,5vw,2.7rem)}h2{font-size:1.25rem}
h3{font-size:1rem;margin-top:1rem}header p{color:#d5e8df}section,main>details{background:#fff;
border:1px solid var(--line);border-radius:.7rem;padding:1.15rem;min-width:0}
.wide{grid-column:1/-1}.badge{display:inline-block;background:#e2eee8;color:#164b3c;
font-weight:650;padding:.2rem .55rem;border-radius:.3rem;margin-bottom:.6rem}
ol,ul{margin:.65rem 0;padding-left:1.5rem}li+li{margin-top:.55rem}small{color:var(--muted)}
summary{cursor:pointer;color:var(--accent);font-weight:650}summary:focus-visible{outline:2px solid var(--accent)}
pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:.82rem;background:#edf3ef;padding:.65rem}
p,li{overflow-wrap:anywhere}table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:.4rem;
border-bottom:1px solid var(--line)}.scroll{overflow-x:auto}
@media(max-width:750px){main{grid-template-columns:1fr}}
"""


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


def section(title, content, wide=False):
    return f'<section{" class=wide" if wide else ""}><h2>{title}</h2>{content}</section>'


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


def timeline(records):
    lines = []
    for record in records:
        kind = record.get('type')
        time = record.get('time') or record.get('started') or record.get('ended')
        if kind == 'request':
            line = f"Model request reservation {record['attempt']} · iteration {record['iteration']}"
        elif kind == 'response':
            line = f"Provider receipt · HTTP {record['status']} · {record['finish']}"
        elif kind == 'toolStart':
            line = f"Tool started · {tool_label(record['tool'])}"
        elif kind is None and 'rows' in record:
            data = [item for row in record['rows'] if (item := observation(row))]
            lines.append(f"<li><details><summary>{safe(time)} · {safe(tool_label(record['source']))}"
                         f" · {safe(record['status'])} · {len(record['rows'])} rows</summary>"
                         f"<small>{safe(record['evidenceId'])}</small>{pre(data)}</details></li>")
            continue
        elif kind is None and 'originalCallId' in record:
            time = record['execution']['ended']
            line = f"Session evidence retrieved · {record['viewId']}"
        elif kind == 'reserveFinal' and 'withheld' in record:
            line = 'Batch withheld for finalization reserve · ' + ', '.join(
                tool_label(item['request']) for item in record['withheld']['toolRequests'])
        elif kind == 'attemptFailure':
            line = f"Provider attempt failed · {record['reason']}"
        elif kind == 'terminal':
            line = f"Reader finished · {record['result']['terminationReason']}"
        else:
            continue
        lines.append(f'<li><small>{safe(time)}</small> · {safe(line)}</li>')
    return '<ol>' + ''.join(lines) + '</ol>'


def diagnosis_view(packet, meta):
    diagnosis = packet['diagnosis']
    content = '<p>Admitted diagnosis unavailable.</p>'
    if diagnosis:
        root = diagnosis['rootCauseEntity']
        content = (f"<p><strong>{safe(root['kind'])}/{safe(root['name'])}</strong> · "
                   f"{safe(diagnosis['faultCategory'])}</p><p>{safe(diagnosis['causalMechanism'])}</p>")
    claims = [safe(row['statement']) + ' · ' + safe(', '.join(row['evidenceViews'])) for row in meta['claims']]
    uncertain = [safe(line) for line in [*meta['limitations'], *meta['alternatives']]]
    return content + '<h3>Supporting claims and evidence references</h3>' + (
        listed(claims) if claims else '<p>None recorded.</p>') + '<h3>Uncertainty</h3>' + (
        listed(uncertain) if uncertain else '<p>No limitations supplied by the Reader.</p>')


def advisory(packet, meta, receipt):
    if receipt is None:
        return '<p>Planner receipt pending or unavailable.</p>'
    result = receipt['planning']
    if (receipt['input'] != packet or receipt['admission'].get('exportSha256') != meta['exportSha256']
            or result['diagnosisRef'] != packet['diagnosisRef']):
        raise ValueError('Planner receipt is not bound to this export.')
    version, proposal = result['policyVersion'], result['proposal']
    if version not in (3, 4):
        raise ValueError('Unknown policy version.')
    status, reason = result['status'], result['reason']
    if status == 'PolicyAccepted':
        evaluate = preparation.evaluate if version == 4 else policy.evaluate
        status, reason = evaluate(packet, proposal)
    heading = (f'<span class=badge>{safe(status)}</span> <small>Policy Gate v{version} · '
               f'{safe(result["model"])} · recorded mode {safe(result["mode"])}</small><p>{safe(reason)}</p>')
    if status != 'PolicyAccepted':
        return heading + '<p>No change cleared for operator review.</p>'
    checks = preparation.RECOVERY_CHECKS if version == 4 else policy.CHECKS
    return (heading + f"<p><strong>{safe(proposal['action'])}</strong> · "
            f"{safe(proposal['target']['kind'])}/{safe(proposal['target']['name'])}</p>"
            '<p>Advisory only. Operator authorization and a fresh state check are required.</p>'
            '<h3>Parameters and historical precondition</h3>' +
            pre(selected(proposal, ('target', 'parameters', 'precondition'))) +
            f"<h3>Planner rationale</h3><p>{safe(proposal['rationale'])}</p>"
            f"<h3>Potential risk</h3><p>{safe(proposal['risk'])}</p>"
            '<h3>Operator verification · pending</h3>' +
            listed('☐ ' + safe(checks[key]) for key in proposal['verification']))


def accounting(metrics, records, planning, planner_elapsed):
    known = ['input', 'output', 'cached']
    diagnostic = {
        'requestReservations': metrics['requests'], 'responses': metrics['responses'],
        'durationSeconds': round(metrics['elapsedMs'] / 1000, 3),
        'reportedTokens': selected(metrics['tokens'], known),
    }
    # Reuse Day 1.21's conservative Sol estimate and charge unknown deliveries at their reservation.
    if metrics['provider'] == 'openai' and metrics['model'] == 'gpt-6.2-sol':
        receipt = [r for r in records if r.get('type') in ('response', 'attemptFailure')]
        if len(receipt) == metrics['requests'] and receipt:
            end = receipt[-1]
            diagnostic['estimatedUSD'] = ((5 * end['accountedInput'] + 10 * end['accountedOutput']) / 1e6)
    result = '<h3>Diagnostic Agent</h3>' + pre(diagnostic)
    if planning:
        info = selected(planning, ('physicalDispatches', 'dispatchReservations', 'confirmedResponses', 'reportedUsage'))
        info['durationSeconds'] = planner_elapsed
        paid = planning.get('accountedUsage')
        if planning.get('model') == 'gpt-6.2-sol' and paid and planning.get('physicalDispatches', 0):
            info['estimatedUSD'] = (5 * paid['input'] + 10 * paid['output']) / 1e6
        result += '<h3>Planner</h3>' + pre(info)
    return result + '<small>Sol estimate uses the frozen $5/M input and $10/M output rates.</small>'


def historical():
    with (ROOT / 'docs/research/post-evaluation/execution.csv').open(newline='') as stream:
        rows = [r for r in csv.DictReader(stream) if r['block'].startswith('Diagnostic ')]
    fields = ('slot', 'variant', 'admission', 'entity', 'posts')
    table = ''.join('<tr>' + ''.join(f'<td>{safe(row[key])}</td>' for key in fields) + '</tr>' for row in rows)
    return ('<details class=wide><summary>Historical evidence · Day 1.19–1.21</summary>'
            '<p>Frozen technical results. Admission and semantic correctness are assessed separately.</p>'
            '<div class=scroll><table><thead><tr><th>Slot</th><th>Mode</th><th>Admission</th>'
            '<th>Entity</th><th>Requests</th></tr></thead><tbody>' + table + '</tbody></table></div></details>')


def recorded_progress(session):
    try:
        log = read(session / 'reader.stderr').decode('utf-8', errors='replace')
    except FileNotFoundError:
        return '<p>Waiting for Reader progress or a terminal export.</p>'
    # Match the Reader's sanitized progress channel. Terminal results come from
    # export admission, so exclude unverified result lines here.
    lines = [safe(line) for line in log.splitlines() if len(line) <= 360 and line.startswith(
        ('[INFO] Investigation started | ', '[STEP] iteration ', '[TOOL] ', '[PROVIDER] iteration '))]
    return listed(lines[-50:], ordered=True) if lines else '<p>Waiting for Reader progress or a terminal export.</p>'


def render(state, session):
    label = ('External session · read-only artifact polling' if session else
             'Offline replay · sealed Day 1.19.1 live receipts · zero new provider requests')
    if session:
        try:
            export = read(session / 'export.json')
            pin = read(session / 'export.sha256').decode().strip()
        except FileNotFoundError:
            return page(label, section('Terminal export pending',
                                       '<p>Recorded supervisor progress. The supervisor publishes the verified '
                                       'journal after Reader exit.</p>' + recorded_progress(session), True), True)
        result = optional(session / 'recommendation.json')
        recovery = optional(session / 'recovery-verified.json')
        launch = optional(session / 'diagnostic-reservation.json') if recovery else None
        planner_elapsed = None
    else:
        diagnostic = sealed(state / 'D1-S01-B1', ('session/export.json', 'session/export.sha256',
                                                  'session/recovery-verified.json',
                                                  'session/diagnostic-reservation.json'))
        planner = sealed(state / 'Demo-S01', ('export.json', 'result.json', 'planner/01-response.json'))
        final = sealed(state / 'continuation-final.kHSvvm', ('status.json',))
        export, pin = diagnostic['session/export.json'], diagnostic['session/export.sha256'].decode().strip()
        if planner['export.json'] != export:
            raise ValueError('Staged export mismatch.')
        controller = json.loads(final['status.json'])
        if (controller['state'] != 'IDLE' or controller['data']['target'] != 'reachable'
                or controller['data']['recoveryRequired'] is not False):
            raise ValueError('Unexpected sealed controller state.')
        result = json.loads(planner['result.json'])
        recovery = json.loads(diagnostic['session/recovery-verified.json'])
        launch = json.loads(diagnostic['session/diagnostic-reservation.json'])
        planner_elapsed = json.loads(planner['planner/01-response.json'])['elapsedSeconds']
    if sha256(export).hexdigest() != pin:
        raise ValueError('Export checksum mismatch.')
    receipt = inputs.parse_json(export)
    packet, meta = inputs.admit(receipt, 'Dashboard export', pin, with_metrics=True)
    records = [inputs.parse_json(line) for line in base64.b64decode(receipt['journal']).splitlines()]
    metrics = meta['investigationMetrics']
    incident = packet['incident']
    observed_api = any(r.get('source', {}).get('target') == 'api'
                       and r.get('source', {}).get('endpoint') == 'item' for r in records)
    affected = ('API item lookup' if observed_api else 'Application attribution pending') + ' · ' + incident['namespace']
    status = (f"<span class=badge>{safe(meta['status'])}</span><p>{safe(incident['symptom'])}</p>"
              f"<p>{safe(affected)} · {safe(metrics['model'])} · {safe(metrics['effort'])} · "
              f"{safe(metrics['treatment'])} · {safe(metrics['profile'])}</p>"
              f"<small>Recorded interval {safe(metrics['started'])} → {safe(metrics['ended'])}</small>")
    if not session:
        status += '<p><small>Recorded sequence: diagnosis → controller reset → staged Planner.</small></p>'
    recovered = (recovery and launch and recovery.get('verified') is True
                 and recovery.get('runId') and recovery['runId'] == launch.get('runId')
                 and launch.get('incidentId') == incident['incidentId'])
    reset = ('Verified by the Experiment Controller in this session.' if recovered
             else 'Bound controller recovery receipt unavailable.')
    views = [f"<details><summary>{safe(tool_label(v['source']))} · {safe(v['status'])}</summary>"
             f"<small>{safe(v['viewId'])}</small>{pre([observation(r) for r in v['rows']])}</details>"
             for v in packet['views']]
    return page(label, section('Investigation status', status, True) +
                section('Diagnosis and inference', diagnosis_view(packet, meta)) +
                section('Recommendation Planner', advisory(packet, meta, result)) +
                section('Investigation timeline', timeline(records)) +
                section('Terminal evidence views', ''.join(views) or '<p>None recorded.</p>') +
                section('Recorded usage', accounting(metrics, records, result and result['planning'], planner_elapsed)) +
                section('Laboratory recovery', f'<p>{reset}</p>') + historical(), bool(session))


def optional(path):
    try:
        return inputs.parse_json(read(path))
    except FileNotFoundError:
        return None


def page(label, body, refresh=False):
    update = '<meta http-equiv="refresh" content="5">' if refresh else ''
    return ('<!doctype html><html lang="en"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f'{update}<title>Incident investigation</title><style>{STYLE}</style>'
            f'<header><p>{label}</p><h1>Incident investigation</h1></header><main>{body}</main></html>').encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--state', type=Path, default=STATE, help='Custodian Day 1.19 directory')
    source.add_argument('--session', type=Path, help='Trusted supervisor session directory to poll')
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    state, session = args.state.absolute(), args.session.absolute() if args.session else None
    try:
        snapshot = render(state, None) if session is None else None
    except (OSError, ValueError, TypeError, KeyError) as error:
        parser.exit(1, f'Sealed dashboard replay unavailable ({type(error).__name__}). Check custody.\n')

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.headers.get('Host') not in (f'127.0.0.1:{server.server_port}', f'localhost:{server.server_port}'):
                self.send_error(403)
                return
            if self.path != '/':
                self.send_error(404)
                return
            try:
                payload = snapshot if session is None else render(state, session)
                status = 200
            except (OSError, ValueError, TypeError, KeyError, RecursionError):
                payload = page('External session · read-only artifact polling', section('Artifact verification pending or failed',
                               '<p>Check the supervisor terminal and receipt custody.</p>', True), True)
                status = 503
            self.send_response(status)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Security-Policy', "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'")
            self.send_header('Content-Length', str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    with HTTPServer(('127.0.0.1', args.port), Handler) as server:
        print(f'http://127.0.0.1:{server.server_port}/', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
