"""Execute frozen Day 1.19 blocks from the repository root."""
import csv
import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path.cwd()))
from recommendation import inputs, planner
from recommendation.live import save, save_json, wire

HERE = Path(__file__).resolve().parent
STATE = Path.home() / '.local/state/kube-incident-agent'
ROOT = STATE / 'day119'
FORMAL = STATE / 'day115/formal'
CONTEXT = 'kind-kube-incident-agent'
K = ['kubectl', '--kubeconfig', str(STATE / 'kubeconfig'), '--context', CONTEXT, '-n', 'agent-system']
TAG = 'kube-incident-investigator:day118-post-evaluation'
IMAGE = 'sha256:c9a2be3a37787c114abfb9b393c1df588cd5498e05fc42f98cc6e121987dece4'
READER = 'ad1336bb1adbfe087a9b5c898117fcc23a64968d8167df22ebbc4739e3bc56db'
KEYS = {'openai': STATE / 'openai-api-key', 'groq': Path.home() / '.config/kube-incident-agent/groq-api-key'}
SUPERVISOR = ['python3', '-B', 'scripts/supervise-qwen-high-s03.py']


def get(path):
    return json.loads(path.read_bytes())


def cmd(*args, timeout=120):
    return subprocess.check_output(args, timeout=timeout)


def logged(args, stdout, stderr=None, timeout=600):
    with stdout.open('xb') as out, (stderr or stdout.with_suffix('.stderr')).open('xb') as err:
        return subprocess.run(args, stdout=out, stderr=err, timeout=timeout).returncode


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def verify(directory, name='artifacts.sha256'):
    subprocess.run(['sha256sum', '-c', '--strict', '--quiet', name], cwd=directory, check=True)


def seal(directory, name='artifacts.sha256'):
    files = sorted(p for p in directory.rglob('*') if p.is_file() and p.name != name)
    save(directory / name, ''.join(f'{inputs.digest(p.read_bytes())}  {p.relative_to(directory)}\n'
                                  for p in files).encode())
    verify(directory, name)


def status():
    value = json.loads(cmd('scripts/experiment', 'status', '--json'))
    require(value['state'] == 'IDLE' and value['data']['target'] == 'reachable'
            and value['data']['recoveryRequired'] is False, 'Lab must be idle and reachable')
    return value


def rows():
    return list(csv.DictReader((ROOT / 'assignments.csv').read_text().splitlines()))


def freeze():
    ROOT.mkdir(mode=0o700)
    for name in ('assignments.csv', 'PROTOCOL.md', 'run.py'):
        save(ROOT / name, (HERE / name).read_bytes())
    save(ROOT / 'rubric.md', (HERE.parent / 'formal-evaluation/SEMANTIC_EVALUATION_GUIDE.md').read_bytes())
    names = cmd('git', 'ls-files', '-z', 'agent', 'tests', 'scripts', 'recommendation', 'experiment_controller',
                'infra', '.github/workflows/ci.yml').decode().strip('\0').split('\0')
    source = ''.join(f'{inputs.digest(Path(p).read_bytes())}  {p}\n' for p in sorted(names)).encode()
    save(ROOT / 'source.sha256', source)
    require(cmd('git', 'rev-parse', '--short', 'HEAD').decode().strip() == 'b8ac420', 'Candidate commit drift')
    require(not cmd('git', 'status', '--porcelain', '--', *names), 'Candidate files changed')
    require(cmd('docker', 'image', 'inspect', '--format', '{{.Id}}', TAG).decode().strip() == IMAGE, 'Image drift')
    require(cmd('docker', 'run', '--pull=never', '--rm', '--network', 'none', '--read-only',
                '--entrypoint', 'sha256sum', TAG, '/app/Reader.dll').decode().split()[0] == READER, 'Assembly drift')
    rendered = cmd(*K, 'kustomize', 'infra/investigator-openai-20k')
    old = b'image: kube-incident-investigator:day112-sol\n'
    require(rendered.count(old) == 1, 'Unexpected image rendering')
    save(ROOT / 'deployment.yaml', rendered.replace(old, f'image: {TAG}\n'.encode()))
    save_json(ROOT / 'freeze.json', dict(candidate=cmd('git', 'rev-parse', 'HEAD').decode().strip(),
              image=IMAGE, reader=READER, context=CONTEXT))
    pins = {}
    for row in rows():
        if not row['block'].startswith('Planner'):
            continue
        if row['eligible'] == 'no':
            source = FORMAL / 'sol-R3-S02-B1/session'
            packet, details = inputs.load_export(source/'export.json', (source/'export.sha256').read_text().strip())
            reference = source/'path-b/reference.json'
            try:
                inputs.reference_packet(packet, details, reference, inputs.digest(reference.read_bytes()))
            except ValueError as exc:
                require('identity is absent' in str(exc), 'Unexpected eligibility failure')
            else:
                raise RuntimeError('Ineligible packet unexpectedly admitted')
            continue
        _, _, _, _, body = historical_input(row)
        pins[row['slot']] = inputs.digest(wire(body))
        require(64 + (len(wire(body))+1)//2 <= 12064, 'Planner reservation bound exceeded')
    save_json(ROOT / 'planner-pins.json', pins)
    seal(ROOT, 'freeze.sha256')


def deployment():
    if (ROOT / 'deployment-ready.json').exists():
        return
    with (STATE / 'day15-lab-owner.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        require(cmd(*K, 'config', 'current-context').decode().strip() == CONTEXT, 'Wrong context')
        receipt = Path(tempfile.mkdtemp(prefix='deployment-', dir=ROOT))
        save_json(receipt / 'initial-status.json', status())
        save(receipt / 'initial-check.json', cmd('scripts/experiment', 'check', '--json'))
        current = cmd(*K, 'get', 'deployment', 'incident-agent', '-o', 'json')
        save(receipt / 'prior-deployment.json', current)
        if json.loads(current)['spec']['template']['spec']['containers'][0]['image'] != TAG:
            save(receipt / 'prior-evidence.tar', cmd(*K, 'exec', 'deployment/incident-agent', '--',
                                                 'tar', '-C', '/evidence', '-cf', '-', '.'))
            require(bool(cmd('tar', '-tf', str(receipt / 'prior-evidence.tar'))), 'Missing prior evidence archive index')
            seal(receipt, 'pre-rollout.sha256')
        save(receipt / 'load.log', cmd('kind', 'load', 'docker-image', '--name', 'kube-incident-agent', TAG))
        # The overlay contains namespaced objects in both agent-system and incident-lab.
        save(receipt / 'apply.log', cmd(*K[:-2], 'apply', '-f', str(ROOT / 'deployment.yaml')))
        save(receipt / 'rollout.log', cmd(*K, 'rollout', 'status', 'deployment/incident-agent',
                                         '--timeout=120s', timeout=135))
        seal(receipt)
        save_json(ROOT / 'deployment-ready.json', dict(verified=True))


def maximum(row):
    return 645000 if row['block'].startswith('Diagnostic') else (90320 if row['provider']=='openai' else 21652)


def charge(requests, rate, cap):
    reported = [r.get('reportedUsage') for r in requests]
    if any(not u or u.get('inconsistent') or type(u.get('input')) is not int or type(u.get('output')) is not int
           for u in reported):
        return cap
    return sum(rate(u['input'], u['output']) for u in reported)


def diagnostic(row, slot):
    session = slot / 'session'
    started = time.monotonic()
    status()
    with tempfile.TemporaryDirectory(prefix='day119-reader-') as tmp:
        token = Path(tmp) / 'kubeconfig'
        require(logged(['python3', '-B', 'scripts/reader-config.py', str(token)], slot / 'token.log', timeout=45)==0,
                'Scoped Reader configuration failed')
        args = SUPERVISOR + ['diagnose', str(session), '--confirm', '--scenario', row['scenario'],
               '--treatment', row['variant'], '--profile', 'development-sol-medium-20k', '--progress',
               '--image-ref', TAG, '--image-id', IMAGE, '--reader-sha256', READER,
               '--source-manifest', str(ROOT / 'source.sha256'), '--reader-kubeconfig', str(token)]
        if row['variant'] == 'C1':
            args += ['--post-evaluation-c1']
        rc = logged(args, slot / 'diagnose.log')
    if (session / 'injection.json').is_file():
        seal(session, 'pre-reset.sha256')
        require(logged(SUPERVISOR + ['reset', str(session), '--confirm'], slot / 'reset.log') == 0,
                'Guarded reset requires reconciliation')
        controller = get(session / 'injection.json')['runId']
        shutil.copytree(STATE / 'experiments/runs' / controller, session / 'controller')
        verify(session, 'pre-reset.sha256')
    require(rc == 0, 'Diagnostic supervision failed')
    return diagnostic_receipt(row, session, round(time.monotonic()-started, 2))


def diagnostic_receipt(row, session, elapsed=None):
    require(get(session/'recovery-verified.json')['verified'], 'Diagnostic recovery unverified')
    verify(session, 'pre-reset.sha256')
    attempts = get(session / 'diagnostic-accounting.json')['attempts']
    value = charge(attempts, lambda i, o: i*5+o*10, maximum(row))
    result = get(session / 'reader.stdout')
    admission = get(session / 'admission.json')
    events = [json.loads(line) for line in (session / 'agent.jsonl').read_text().splitlines()]
    provider_stop = any(r.get('status') in (401,403,429) for r in events if r.get('type') == 'response')
    provider_stop |= any(r.get('type') == 'request' and not any(
        o.get('type') == 'response' and o['attempt'] == r['attempt'] for o in events) for r in events)
    return dict(outcome=result['outcome'], termination=result['terminationReason'], posts=len(attempts),
                microUsd=value, admission=admission['status'], recovered=True, seconds=elapsed,
                stopProvider=bool(provider_stop))


def historical_input(row):
    historical = FORMAL / row['pair'].replace('P','planner-R',1)
    verify(historical)
    original = FORMAL / f"sol-R{row['pair'][1]}-{row['scenario']}-B1/session"
    admission = get(historical/'operator.json')['admission']
    export_pin, ref_pin = admission['exportSha256'], admission.get('referenceSha256')
    packet, details = inputs.load_export(original/'export.json', export_pin)
    reference = original/'path-b/reference.json'
    if row['variant'] == 'B':
        packet, _ = inputs.reference_packet(packet, details, reference, ref_pin)
    require(packet == get(historical/'operator.json')['input'], 'Historical packet drift')
    bodies = {p: planner.request(packet, policy_version=4, provider=p, model=m) for p,m in planner.MODELS.items()}
    require(bodies['openai']['messages'] == bodies['groq']['messages'] and
            bodies['openai']['response_format']['json_schema']['schema'] ==
            bodies['groq']['response_format']['json_schema']['schema'], 'Matched Planner inputs changed')
    return original, export_pin, reference, ref_pin, bodies[row['provider']]


def plan(row, slot):
    demo = row['block'] == 'Demonstration'
    arm, provider = row['variant'], row['provider']
    if demo:
        original = ROOT / 'D1-S01-B1/session'
        if not (original/'admission.json').exists() or get(original/'admission.json')['status'] != 'Admitted':
            return dict(outcome='DesignatedDiagnosisUnavailable', posts=0, microUsd=0)
        verify(original.parent)
        export_pin = (original/'export.sha256').read_text().strip()
        packet, _ = inputs.load_export(original/'export.json', export_pin)
        body = planner.request(packet, policy_version=4, provider=provider, model=planner.MODELS[provider])
    else:
        original, export_pin, reference, ref_pin, body = historical_input(row)
        require(inputs.digest(wire(body)) == get(ROOT/'planner-pins.json')[row['slot']], 'Frozen request changed')
    save(slot/'request.json', wire(body))
    shutil.copyfile(original/'export.json', slot/'export.json')
    args = ['python3','-B','-m','recommendation','export','--export',str(slot/'export.json'),
            '--export-sha256',export_pin,'--planner-contract','4','--planner-provider',provider,
            '--planner-model',planner.MODELS[provider],'--planner-dispatch-limit','1','--format','json',
            '--progress','--report-file',str(slot/'report.md'),
            '--planner-openai-key-file' if provider=='openai' else '--planner-key-file',str(KEYS[provider])]
    receipt_root = slot
    if not demo and arm == 'B':
        receipt_root = slot/'path-b'
        receipt_root.mkdir()
        shutil.copyfile(reference, receipt_root/'reference.json')
        args += ['--reference',str(receipt_root/'reference.json'),'--reference-sha256',ref_pin]
    require(logged(args, slot/'result.json', timeout=70)==0, 'Planner CLI failed')
    result = get(slot/'result.json')['planning']
    directory = receipt_root/'planner'
    reply_path = directory/'01-response.json'
    reserved = directory/'01-reserved.json'
    reply = get(reply_path) if reply_path.exists() else {}
    if reserved.exists():
        require(get(reserved)['requestSha256'] == inputs.digest((slot/'request.json').read_bytes()), 'Planner request drift')
    cap = maximum(row)
    rates = (lambda i,o: 5*i+10*o) if provider == 'openai' else (lambda i,o: (4*i+4)//5+4*o)
    posts = result['physicalDispatches']
    if reply.get('usageStatus') == 'Reported':
        value = charge([reply], rates, cap)
    else:
        value = cap if reserved.exists() or posts != 0 else 0
    signal = posts is None or reply.get('http') in (401,403,429) or result.get('providerOutcome') in ('CredentialUnavailable','DeliveryUncertain')
    return dict(outcome=result['status'], providerOutcome=result.get('providerOutcome'), posts=posts,
                microUsd=value, stopProvider=signal)


def block(name):
    verify(ROOT, 'freeze.sha256')
    current = inputs.digest((HERE/'run.py').read_bytes())
    original = inputs.digest((ROOT/'run.py').read_bytes())
    if current != original:
        amendment = get(ROOT/'runner-amendment.json')
        require(amendment['original'] == original and amendment['revised'] == current and
                (HERE/'run.py').read_bytes() == (ROOT/'runner-amended.py').read_bytes(),
                'Runner differs from the frozen and amended snapshots')
    selected = [r for r in rows() if r['block']==name and r['eligible']!='no']
    if not selected:
        raise SystemExit('Unknown block')
    provider_holds = set()
    for row in rows():
        slot = ROOT / row['slot']
        p = slot/'status.json'
        if p.exists() and get(p).get('stopProvider'):
            provider_holds.add(row['provider'])
    for row in selected:
        slot = ROOT/row['slot']
        if slot.exists():
            if not (slot/'status.json').is_file():
                raise RuntimeError(f'Unresolved assignment {row["slot"]}')
            continue
        if row['provider'] in provider_holds:
            print(row['slot'], 'provider held', flush=True)
            continue
        liabilities = 0
        for other in rows():
            p = ROOT/other['slot']
            if p.exists():
                if (p/'artifacts.sha256').exists():
                    verify(p)
                    liabilities += get(p/'status.json')['microUsd']
                else:
                    liabilities += maximum(other)
        remaining_pair = [r for r in selected if r['pair']==row['pair'] and not (ROOT/r['slot']).exists()]
        if any(r['provider'] in provider_holds for r in remaining_pair):
            print(row['slot'], 'matched provider unavailable', flush=True)
            continue
        reserve = sum(maximum(r) for r in remaining_pair)
        if liabilities+reserve > 6500000:
            print(row['slot'], 'block stopped at financial ceiling', flush=True)
            break
        if name.startswith('Diagnostic'):
            deployment()
        slot.mkdir()
        save_json(slot/'reservation.json', dict(microUsd=maximum(row), matchedRemaining=reserve, priorMicroUsd=liabilities))
        print(row['slot'], 'started', flush=True)
        result = diagnostic(row,slot) if name.startswith('Diagnostic') else plan(row,slot)
        save_json(slot/'status.json', result)
        seal(slot)
        print(row['slot'], result, flush=True)
        if result.get('stopProvider'):
            provider_holds.add(row['provider'])
        require(result['microUsd'] <= maximum(row), 'Reported usage exceeds reservation')
    if name.startswith('Diagnostic'):
        print('Lab', status()['state'], flush=True)


if __name__ == '__main__':
    os.umask(0o077)
    if sys.argv[1] == 'freeze':
        freeze()
    else:
        with (ROOT/'execution.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            block(sys.argv[1])
