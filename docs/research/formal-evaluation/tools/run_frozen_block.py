"""Dispatch frozen slot assignments serially through the existing lab supervisor and Planner."""
import base64
import csv
import fcntl
import hmac
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
from time import monotonic

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
from recommendation.inputs import digest, investigation_metrics, load_export, parse_json, reference_packet
from recommendation.live import save, save_json, sync_directory
from recommendation.planner import request, wire

sup = runpy.run_path('scripts/supervise-qwen-high-s03.py')
home = sup['STATE']
state = home / 'day115'
record = state / 'formal'
tag = 'kube-incident-investigator:day115'
keys = {'sol': home / 'openai-api-key', 'qwen': Path.home() / '.config/kube-incident-agent/groq-api-key'}
allocation = {'sol': 645000, 'qwen': 222400, 'planner': 22000}  # micro-USD
limits = {'sol': 9830000, 'qwen': 5000000}
profiles = {'sol': sup['SOL_20K_PROFILE'], 'qwen': sup['QWEN_FINAL_PROFILE']}
g5_dirs = {'sol': state / 'g5-sol-resume', 'qwen': state / 'g5-qwen'}
k = sup['K']
require = sup['require']
assignments = ROOT / 'docs/research/formal-evaluation/data/assignments.csv'


def get(path):
    return parse_json(path.read_bytes())


def execute(log, args, timeout, *, check=True):
    with log.open('xb') as out:
        try:
            proc = subprocess.run(args, stdout=out, stderr=subprocess.STDOUT, timeout=timeout)
        finally:
            os.fsync(out.fileno())
            sync_directory(log.parent)
    if check:
        require(proc.returncode == 0, f'command failed, see private {log.name}')
    return proc.returncode


def manifest(directory, name):
    lines = []
    for path in sorted(directory.rglob('*')):
        require(not path.is_symlink(), 'unexpected artifact symlink')
        if path.is_file() and path.name != name:
            lines.append(f'{digest(path.read_bytes())}  {path.relative_to(directory)}\n')
    save(directory / name, ''.join(lines).encode())


def check_manifest(directory, name):
    subprocess.run(['sha256sum', '--strict', '--quiet', '-c', name], cwd=directory, check=True)


def slots():
    with (record / 'assignments.csv').open() as stream:
        return list(csv.DictReader(stream))


def scope(kind):
    return 'sol' if kind == 'sol' else 'qwen'


def check_split(session):
    records = [parse_json(line) for line in (session / 'agent.jsonl').read_bytes().splitlines()]
    bodies = [parse_json(row['body']) for row in records if row.get('type') == 'request']
    caps = []
    for body in bodies:
        context = parse_json(body['messages'][1]['content'])
        cap = body['max_completion_tokens']
        protected = context['allowedIntents'] == 'Finalize or Abstain'
        require(cap == (16000 if protected else 6900), 'split cap outside its reservation phase')
        require(not protected or context['feedback'] is None, 'protected finalization correction dispatched')
        caps.append(cap)
    require(len(caps) <= 5 and sum(caps) <= 43600 and caps.count(16000) <= 1
            and (16000 not in caps or caps[-1] == 16000), 'split completion reservation violated')


def g5_passed(kind):
    directory = g5_dirs[kind]
    if not directory.is_dir():
        return False
    for row in slots():
        if row['phase'] == 'development' and row['configuration'] == kind:
            slot = directory / row['slot']
            if not (slot / 'artifacts.sha256').is_file():
                return False
            check_manifest(slot, 'artifacts.sha256')
            require(get(slot/'recovery-verified.json')['verified'], 'G5 recovery unverified')
            if kind == 'qwen':
                check_split(slot)
            outcome = get(slot/'admission.json')['outcome']
            if outcome in ('ProviderHttp401', 'ProviderHttp403', 'ProviderHttp429', 'UnexpectedModel', 'InconsistentProviderUsage'):
                return False
            ledger = get(slot/'diagnostic-accounting.json')['attempts']
            if not ledger or not any(a['disposition'] in ('stop', 'length') for a in ledger):
                return False
    return True


def freeze(kind):
    require(g5_passed(kind), f'{kind} G5 material prerequisites have yet to pass')
    pin = record / f'{kind}-freeze.json'
    if pin.exists():
        return get(pin)
    g5 = g5_dirs[kind]
    source = g5/'source.sha256'
    subprocess.run(['sha256sum', '--strict', '--quiet', '-c', str(source)], check=True)
    require(digest(assignments.read_bytes()) == digest((g5/'assignments.csv').read_bytes()) ==
            digest((record/'assignments.csv').read_bytes()), 'prospective assignment source changed')
    settings = sup['SOL_20K_SETTINGS' if kind == 'sol' else 'QWEN_FINAL_SETTINGS']
    diag = next(row for row in slots() if row['phase']=='development' and row['configuration']==kind)
    development = g5 / diag['slot']
    baseline = get(development/'controller/metadata.json')
    frozen = dict(base=(g5/'start-revision').read_text().strip(), settings=settings,
                  releaseImage=(g5/'image.id').read_text().strip(), readerSha256=(g5/'reader.sha256').read_text().strip(),
                  testImage='sha256:89c576beb43545bc7ebb1d8a28b06cb2723961def05786e546f56101e9ceeef6',
                  sourceSha256=digest(source.read_bytes()), renderedReaderSha256=digest((g5/'investigator.yaml').read_bytes()),
                  renderedBaselineSha256=baseline['renderedSha256'], workloadImages=baseline['runtimeImages'],
                  assignmentsSha256=digest(assignments.read_bytes()), scenarios=sup['SCENARIOS'], symptom=sup['SYMPTOM'],
                  protocolSha256=digest((assignments.parents[2]/'FORMAL_EVALUATION_PROTOCOL.md').read_bytes()),
                  guideSha256=digest((assignments.parents[1]/'SEMANTIC_EVALUATION_GUIDE.md').read_bytes()),
                  oracleSha256=digest((record/'oracle.json').read_bytes()),
                  rubricSha256=digest((record/'rubric.json').read_bytes()),
                  runnerSha256=digest(Path(__file__).read_bytes()))
    save_json(pin, frozen)
    return frozen


def ensure_idle():
    status = sup['exp']('status')
    require(status['state']=='IDLE' and status['data']['target']=='reachable' and status['data']['recoveryRequired'] is False,
            'controlled lab is not safely idle')


def deployment(kind, frozen):
    g5 = g5_dirs[kind]
    with (home/'day15-lab-owner.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        ensure_idle()
        manifest_path = g5/'investigator.yaml'
        require(digest(manifest_path.read_bytes()) == frozen['renderedReaderSha256'], 'deployment manifest changed')
        image = subprocess.check_output(['docker','image','inspect','--format','{{.Id}}',tag], text=True).strip()
        require(image == frozen['releaseImage'], 'reader image tag changed')
        provider = 'openai' if kind=='sol' else 'groq'
        secret = parse_json(subprocess.check_output(k+['get','secret',f'incident-agent-{provider}','-o','json']))
        require(secret['type']=='Opaque' and set(secret['data'])=={'key'} and
                hmac.compare_digest(base64.b64decode(secret['data']['key'],validate=True).strip(),
                                    keys[kind].read_bytes().strip()), 'provider custody changed')
        del secret
        deploy = parse_json(subprocess.check_output(k+['get','deployment/incident-agent','-o','json']))
        reader = deploy['spec']['template']['spec']['containers'][0]
        if reader['image']==tag and any(v['mountPath']==f'/run/{provider}' for v in reader['volumeMounts']):
            subprocess.run(k+['rollout','status','deployment/incident-agent','--timeout=120s'],check=True,timeout=135)
            return
        dest = Path(tempfile.mkdtemp(prefix='rollout-', dir=record))
        save_json(dest/'prior-deployment.json', deploy)
        save(dest/'prior-evidence.tar', subprocess.check_output(k+['exec','deployment/incident-agent','--',
                                                                 'tar','-C','/evidence','-cf','-','.'],timeout=60))
        manifest(dest, 'artifacts.sha256')
        check_manifest(dest,'artifacts.sha256')
        # The admitted overlay contains an incident-lab Role and RoleBinding as well as agent-system objects.
        execute(dest/'apply.log', k[:-2]+['apply','-f',str(manifest_path)],60)
        execute(dest/'rollout.log', k+['rollout','status','deployment/incident-agent','--timeout=120s'],135)


def reserve_usage(session, configuration):
    if not (session/'artifacts.sha256').exists():
        return allocation[configuration]
    check_manifest(session,'artifacts.sha256')
    charges = []
    for item in get(session/'diagnostic-accounting.json')['attempts']:
        u = item['reportedUsage']
        if not u or u.get('inconsistent') or u.get('input') is None or u.get('output') is None:
            return allocation[configuration]
        if configuration == 'sol':
            charges.append(u['input'] * 5 + u['output'] * 10)
        else:
            charges.append((4*u['input'] + 4)//5 + u['output'] * 4)
    return sum(charges)


def reserved(kind):
    result = 0
    for row in slots():
        config, name = row['configuration'], row['slot']
        if scope(config) != kind:
            continue
        if row['phase'] == 'development':
            path = g5_dirs[config]/name
            if (path/'diagnostic-reservation.json').exists():
                result += reserve_usage(path, config)
        elif (record/name/'reservation.json').exists():
            resolution = record/name/'accounting.json'
            result += get(resolution)['accountedMicroUsd'] if resolution.exists() else allocation[config]
    return result


def provider_signal(session):
    receipts = get(session/'diagnostic-accounting.json')['attempts']
    if not receipts:
        return
    q = receipts[-1].get('quota') or {}
    if receipts[-1]['disposition'] == 'http_error':
        records = [parse_json(line) for line in (session/'agent.jsonl').read_bytes().splitlines()]
        reply = [r for r in records if r.get('type')=='response'][-1]
        if reply.get('status') in (401, 403, 429):
            return f"Provider HTTP {reply['status']}"
    if q.get('remainingDailyRequests') == 0:
        return 'Provider daily request window exhausted'


def diagnostic(row, frozen):
    began = monotonic()
    slot = record/row['slot']
    slot.mkdir()
    sync_directory(record)
    session = slot/'session'
    config = row['configuration']
    g5 = g5_dirs[config]
    require(digest((g5/'source.sha256').read_bytes()) == frozen['sourceSha256'], 'source manifest pin changed')
    subprocess.run(['sha256sum','--strict','--quiet','-c',str(g5/'source.sha256')],check=True)
    ensure_idle()
    build = (ROOT/'.workloads/build-id').read_text().strip()
    rendered = subprocess.check_output(k+['kustomize','infra/workloads/base'])
    require(digest(rendered.replace(b':build-required', (':t02-'+build).encode())) ==
            frozen['renderedBaselineSha256'], 'frozen workload manifest drift')
    with tempfile.TemporaryDirectory(prefix='day115-reader-') as tmp:
        kubeconfig = Path(tmp)/'kubeconfig'
        execute(slot/'token.log',['python3','-B','scripts/reader-config.py',str(kubeconfig)],45)
        save_json(slot/'reservation.json', dict(slot=row['slot'], maxPosts=5, microUsd=allocation[config]))
        rc = execute(slot/'diagnose.log',['python3','-B','scripts/supervise-qwen-high-s03.py','diagnose',str(session),
             '--confirm','--scenario',row['scenario'],'--treatment',row['arm'],'--progress','--profile',profiles[config],
             '--source-manifest',str(g5/'source.sha256'),'--image-id',frozen['releaseImage'],'--image-ref',tag,
             '--reader-sha256',frozen['readerSha256'],'--reader-kubeconfig',str(kubeconfig)],600,check=False)
    if (session/'injection.json').is_file():
        injection = get(session/'injection.json')
        controller = sup['controller_path'](injection)
        meta = get(controller/'metadata.json')
        require(meta['renderedSha256']==frozen['renderedBaselineSha256'] and
                meta['runtimeImages']==frozen['workloadImages'], 'frozen workload drift')
        manifest(session,'pre-reset.sha256')
        execute(slot/'reset.log',['python3','-B','scripts/supervise-qwen-high-s03.py','reset',str(session),'--confirm'],450)
        shutil.copytree(controller, session/'controller')
        check_manifest(session,'pre-reset.sha256')
        manifest(session,'artifacts.sha256')
        check_manifest(session,'artifacts.sha256')
    require(rc == 0 and (session/'recovery-verified.json').is_file(), 'diagnostic or controller receipt requires reconciliation')
    if config == 'qwen':
        check_split(session)
    accounting = reserve_usage(session,config)
    if accounting > allocation[config]:
        save_json(slot/'accounting.json',dict(accountedMicroUsd=accounting))
        return 'Provider-reported usage exceeded financial reservation'
    save_json(slot/'accounting.json',dict(accountedMicroUsd=accounting))
    admission = get(session/'admission.json')
    save_json(slot/'status.json',dict(eligible=True, execution='completed', admission=admission['status'],
                                     outcome=admission['outcome'], maximumPosts=5,
                                     fullWorkflowSeconds=monotonic()-began))
    print(row['slot'], admission['status'], admission['outcome'], 'controller recovered', flush=True)
    return provider_signal(session)


def registered_context(source):
    check_manifest(source,'artifacts.sha256')
    require(get(source/'recovery-verified.json')['verified'], 'source recovery unverified')
    export = source/'export.json'
    pin = (source/'export.sha256').read_text().strip()
    return export, pin, load_export(export,pin)


def planner_pair(pair):
    require((record/'sol-freeze.json').is_file(), 'Sol source freeze missing')
    source = record/pair[0]['source']/'session'
    if not (source/'recovery-verified.json').is_file():
        return
    export,pin,(packet,details) = registered_context(source)
    scenario = pair[0]['scenario']
    oracle = get(record/'oracle.json')[scenario]
    require(digest((record/'oracle.json').read_bytes())==get(record/'sol-freeze.json')['oracleSha256'], 'oracle custody changed')
    meta = get(source/'controller/metadata.json')
    require(meta['scenario']==scenario and meta['revision']==int(pair[0]['revision']), 'wrong assigned source scenario')
    kind,name,category,mechanism = (oracle[k] for k in ('kind','name','category','mechanism'))
    diagnosis = dict(rootCauseEntity=dict(kind=kind, name=name, namespace=packet['incident']['namespace'],
                                         uid=meta['identities'][f'{kind.lower()}/{name}']),
                     faultCategory=category,causalMechanism=mechanism)
    # Live CLI follows the canonical path-specific reservation root.
    ref = source/'path-b'/'reference.json'
    if not ref.exists():
        ref.parent.mkdir()
        save_json(ref,dict(exportSha256=pin,incidentId=packet['incident']['incidentId'],diagnosis=diagnosis))
    ref_pin=digest(ref.read_bytes())
    try:
        matched,_=reference_packet(packet,details,ref,ref_pin)
    except ValueError:
        matched=None
    available = {}
    for arm, candidate in (('A',packet if packet['diagnosis'] else None),('B',matched)):
        if candidate:
            try:
                available[arm] = request(candidate)
            except ValueError:
                available[arm] = None
    a_body, b_body = available.get('A'), available.get('B')
    if a_body and b_body:
        aa,bb=[parse_json(body['messages'][1]['content']) for body in (a_body,b_body)]
        require(all(json.dumps(aa[k])==json.dumps(bb[k]) for k in ('incident','views')), 'different matched Planner evidence')
    for row in pair:
        arm = row['arm']
        slot = record/row['slot']
        if slot.exists():
            continue
        slot.mkdir()
        sync_directory(record)
        body = a_body if arm=='A' else b_body
        if body is None:
            reason = ('PlannerContextOverByteCap' if arm in available else
                      'MissingPathADiagnosis' if arm=='A' else 'ReferenceIdentityUnavailable')
            save_json(slot/'status.json',dict(eligible=arm=='A' or arm in available,
                      execution='incomplete', maximumPosts=0, outcome=reason))
            print(row['slot'], get(slot/'status.json')['outcome'], flush=True)
            continue
        save(slot/'request.json',wire(body))
        save_json(slot/'reservation.json',dict(slot=row['slot'], maxPosts=1,microUsd=allocation['planner']))
        cmd=['python3','-B','-m','recommendation','export','--export',str(export),'--export-sha256',pin,
             '--planner-key-file',str(keys['qwen']),'--planner-dispatch-limit','1','--format','json',
             '--report-file',str(slot/'report.md')]
        if arm=='B':
            cmd += ['--reference',str(ref),'--reference-sha256',ref_pin]
        execute(slot/'operator.json',cmd,65)
        received=get(slot/'operator.json')['planning']
        receipt_dir=(source if arm=='A' else ref.parent)/'planner'
        shutil.copytree(receipt_dir, slot/'planner')
        reserved_path=slot/'planner/01-reserved.json'
        response_path=slot/'planner/01-response.json'
        charge=allocation['planner']
        reply={}
        if reserved_path.is_file():
            require(get(reserved_path)['requestSha256']==digest(wire(body)), 'reserved Planner request differs from prepared packet')
        if response_path.is_file():
            reply=get(response_path)
            usage=reply.get('reportedUsage')
            if usage and None not in (usage.get('input'),usage.get('output')):
                charge=(4*usage['input']+4)//5+4*usage['output']
        save_json(slot/'accounting.json',dict(accountedMicroUsd=charge))
        save_json(slot/'status.json',dict(eligible=True,execution='completed',outcome=received['status'],maximumPosts=1))
        manifest(slot,'artifacts.sha256')
        check_manifest(slot,'artifacts.sha256')
        print(row['slot'],received['status'],flush=True)
        if reply.get('http') in (401,403,429):
            return f"Planner HTTP {reply['http']}"
        if charge>allocation['planner']:
            return 'Planner usage exceeded financial reservation'


def run(block):
    rows = [r for r in slots() if r['block']==block]
    require(rows and len(rows)%2==0, 'invalid assignment block')
    config=rows[0]['configuration']
    if config != 'planner':
        frozen=freeze(config)
        deployment(config,frozen)
    for position in range(0,len(rows),2):
        pair=rows[position:position+2]
        require(pair[0]['pair']==pair[1]['pair'], 'pair sequence mismatch')
        for r in pair:
            entry=record/r['slot']
            if entry.exists():
                require((entry/'status.json').is_file(), f"{r['slot']} requires manual reconciliation")
        pending=[r for r in pair if not (record/r['slot']).exists()]
        if not pending:
            continue
        kind=scope(config)
        if (record/f'{kind}-provider-stop.json').exists():
            return
        prior=reserved(kind)
        need=allocation[config]*len(pending)
        if prior+need>limits[kind]:
            save_json(record/f'{block}-financial-stop.json',dict(next=pair[0]['pair'], heldMicroUsd=prior,
                         requiredMicroUsd=need, ceilingMicroUsd=limits[kind]))
            print(block,'financial stop',prior,need,flush=True)
            return
        if config=='planner':
            failure=planner_pair(pair)
            if failure:
                save_json(record/f'{kind}-provider-stop.json',dict(reason=failure,block=block))
                return
        else:
            for row in pending:
                failure=diagnostic(row,frozen)
                if failure:
                    save_json(record/f'{kind}-provider-stop.json',dict(reason=failure,block=block,slot=row['slot']))
                    return


def main():
    os.umask(0o077)
    arg=sys.argv[1]
    require(arg in ('init','amend-runner','freeze-sol','freeze-qwen','sol-core','planner-core','qwen-core','sol-extension','planner-extension','qwen-extension'),
            'unknown formal block')
    with (state/'execution.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if arg=='init':
            ensure_idle()
            record.mkdir()
            sync_directory(state)
            save(record/'assignments.csv',assignments.read_bytes())
            save(record/'oracle.json',Path('/tmp/day115-oracle.json').read_bytes())
            save(record/'rubric.json',Path('/tmp/day115-rubric.json').read_bytes())
            save(record/'runner.py',Path(__file__).read_bytes())
        elif arg == 'amend-runner':
            ensure_idle()
            require(not any((record / row['slot']).exists() for row in slots() if row['phase'] == 'formal'),
                    'runner amendment requires zero formal slots started')
            prior = (record / 'runner.py').read_bytes()
            updated = Path(__file__).read_bytes()
            require(digest(prior) == get(record / 'sol-freeze.json')['runnerSha256'],
                    'original runner differs from the pre-dispatch freeze')
            save(record / 'runner-v2.py', updated)
            save_json(record / 'runner-amendment.json', dict(previousSha256=digest(prior),
                      amendedSha256=digest(updated), formalSlotsStarted=0,
                      change='Apply the same rendered deployment at its declared namespaces and wait for rollout.'))
        else:
            pinned = record / 'runner.py'
            if (record / 'runner-amendment.json').is_file():
                update = get(record / 'runner-amendment.json')
                require(update['previousSha256'] == digest(pinned.read_bytes()) and update['formalSlotsStarted'] == 0,
                        'invalid pre-dispatch runner amendment')
                pinned = record / 'runner-v2.py'
                require(update['amendedSha256'] == digest(pinned.read_bytes()), 'runner amendment pin differs')
            require(digest(pinned.read_bytes()) == digest(Path(__file__).read_bytes()),
                    'frozen runner differs from the invoked copy')
            if arg.startswith('freeze-'):
                ensure_idle()
                print(json.dumps({key: value for key, value in freeze(arg[7:]).items()
                                  if key.endswith('Sha256') or key.endswith('Image')}))
            else:
                run(arg)

if __name__=='__main__':
    main()
