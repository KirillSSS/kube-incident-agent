"""Verify sealed historical inputs and exercise the post-evaluation contracts offline."""
import base64
import csv
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from recommendation import inputs, planner, preparation
from treatment_trace import control_result, transport_statement
from verify_first_investigation import Projection

DATA = ROOT / 'docs/research/formal-evaluation/data'
ASSIGNMENTS_PIN = 'f12c6efa4abe74620ac39bb640ebf4b941d02901e19b646c177d85617e359ea7'


def check(condition, message):
    if not condition:
        raise ValueError(message)


def load(path):
    return inputs.parse_json(path.read_bytes())


def manifest(directory):
    subprocess.run(['sha256sum', '--strict', '--quiet', '-c', 'artifacts.sha256'], cwd=directory, check=True)


def diagnostic(root, slot):
    directory = root / slot / 'session'
    receipt = load(directory / 'admission.json')
    pin = directory / 'export.sha256'
    _, current = inputs.load_export(directory / 'export.json', pin.read_text().strip())
    check(current == receipt, f'{slot} admission changed')
    raw = (directory / 'agent.jsonl').read_bytes()
    check(raw == base64.b64decode(load(directory / 'export.json')['journal'], validate=True), 'journal/export mismatch')
    records = list(map(inputs.parse_json, raw.splitlines()))
    if records[-1]['result']['terminationReason'] != 'CorrectionLimit':
        return False
    rejected = [record for record in records if record.get('type') == 'rejected']
    check(len(rejected) == 2 and all(r['reason'] == 'ControlContract' for r in rejected), 'unexpected historical rejection')
    observations = {r['evidenceId']: r for r in records if 'source' in r and 'evidenceId' in r and 'rows' in r}
    visible = {}
    prior = dict(hypotheses=[])
    rejected_refs = []
    for r in records:
        if r.get('type') == 'request':
            context = inputs.parse_json(inputs.parse_json(r['body'])['messages'][1]['content'])
            prior = context['state']
            for value in context['views']:
                view = Projection(value)
                view.origin = observations[view['evidenceId']]
                visible[view['viewId']] = view
        if r.get('type') != 'rejected':
            continue
        prior_control = r['controlInput']['control']
        intent = r['shape']['intent']
        check(control_result(prior, intent, prior_control, r['controlInput']['claimViews'], visible) ==
              (r['reason'], r['rule']), 'historical correction did not reproduce')
        refs = {ref for h in prior_control['updates'] for ref in
                (h['support'] if h['status'] == 'Supported' else h['refute'] if h['status'] == 'Contradicted' else [])
                if transport_statement(visible[ref])}
        check(refs, 'rejection lacks a bound historical transport observation')
        rejected_refs.append(refs)
    shared = rejected_refs[0] & rejected_refs[1]
    check(shared, 'historical correction did not reuse the transport reference')
    for ref in shared:
        updates = [dict(slot=1, status='Supported', support=[ref], refute=[])]
        control = dict(updates=updates, leading=1, hasQuestion=True, assessment=None)
        # These are scripted counterfactual decisions over verified historical views.
        check(control_result(prior, 'Investigate', dict(control, updates=[
            dict(updates[0], statement=transport_statement(visible[ref]))]), None, visible, 4) == (None, None),
            'scoped transport observation was refused')
        for claim in ('The probe returned HTTP 503.', 'The Service was absent.', 'The probe proves the root cause.'):
            code, rule = control_result(prior, 'Investigate', dict(control, updates=[
                dict(updates[0], statement=claim)]), None, visible, 4)
            check(code == 'ControlContract' and ref in rule, 'unsupported claim or insufficient correction')
    return True


def historical_intent(proposal):
    fields = ('diagnosisRef', 'action', 'parameters', 'rationale', 'risk')
    intent = {key: proposal[key] for key in fields if key in proposal}
    check(proposal['target']['kind'] == preparation.v3.ACTIONS[proposal['action']] and
          proposal['target']['namespace'] == preparation.v3.SCOPE, 'historical target scope disagrees with action')
    intent['targetName'] = proposal['target']['name']
    return {'intent': intent}


def recommendations(root, assignments):
    formal_verdicts = {row['slot']: row['policy'] for row in csv.DictReader((DATA / 'recommendations.csv').open())}
    resource_estimates = dict(groq=0, openai=0)
    retained = {}
    for row in assignments:
        slot = row['slot']
        directory = root / slot
        source = root / row['source'] / 'session'
        export_pin = (source / 'export.sha256').read_text().strip()
        packet, details = inputs.load_export(source / 'export.json', export_pin)
        if row['arm'] == 'B':
            reference = source / 'path-b/reference.json'
            try:
                packet, details = inputs.reference_packet(packet, details, reference, inputs.digest(reference.read_bytes()))
            except ValueError as error:
                check(slot == 'planner-R3-S02-B' and 'identity is absent' in str(error)
                      and load(directory / 'status.json')['maximumPosts'] == 0
                      and not (directory / 'reservation.json').exists(), 'unexpected reference admission failure')
                print(f'{slot} historical identity guard reproduced, zero POSTs')
                continue
        manifest(directory)
        original = load(directory / 'operator.json')
        original_body = load(directory / 'request.json')
        check(packet == original['input'] == inputs.parse_json(original_body['messages'][1]['content']),
              'historical Planner input differs from verified packet')
        content = load(directory / 'planner/01-response.json')['content']
        original_proposal = inputs.parse_json(content)
        old = planner.replay(packet, [content])
        check(old['status'] == formal_verdicts[slot] == original['planning']['status']
              and old['proposal'] == original['planning']['proposal'] == original_proposal, 'v3 replay changed')
        result = planner.replay(packet, [json.dumps(historical_intent(original_proposal))], policy_version=4)
        print(f'{slot} v3={old["status"]} reconstructed-v4={result["status"]} | {result["reason"]}')
        retained[slot] = (old, result)
        if row['round'] == '1':
            bodies = {provider: planner.request(packet, policy_version=4, provider=provider, model=model)
                      for provider, model in planner.MODELS.items()}
            check(bodies['openai']['messages'] == bodies['groq']['messages'], 'provider packets differ')
            for provider, body in bodies.items():
                estimate = 64 + (len(planner.wire(body)) + 1) // 2
                resource_estimates[provider] += estimate
    check(len(retained) == 15, 'incomplete historical Planner replay')
    for arm in ('A', 'B'):
        old, result = retained[f'planner-R1-S01-{arm}']
        check(old['status'] == result['status'] == 'PolicyAccepted'
              and 'ReadyEndpoints' in result['proposal']['verification'], 'S01 lacks a required Ready endpoint check')
    check(retained['planner-R1-S02-A'][1]['status'] == 'PreconditionsUnverified', 'Pod state crossed into Deployment binding')
    print(f'Eight R1 packets fit both v4 request bounds. Summed conservative input estimates: {resource_estimates}.')


def main():
    root = Path.home() / '.local/state/kube-incident-agent/day115/formal'
    data = (DATA / 'assignments.csv').read_bytes()
    check(inputs.digest(data) == ASSIGNMENTS_PIN and data == (root / 'assignments.csv').read_bytes(),
          'formal assignments differ from the freeze')
    assignments = list(csv.DictReader(data.decode().splitlines()))
    c1 = [row['slot'] for row in assignments if row['phase'] == 'formal'
          and row['configuration'] == 'sol' and row['arm'] == 'C1']
    failures = sum(diagnostic(root, slot) for slot in c1)
    check(len(c1) == 16 and failures == 12, 'historical C1 counts changed')
    print('Verified 16 historical C1 admissions and 12 paired transport rejections. V4 decisions were simulated.')
    recommendations(root, [row for row in assignments if row['configuration'] == 'planner'])


if __name__ == '__main__':
    main()
