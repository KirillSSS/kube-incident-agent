"""Supervise one authorized diagnostic session on a pinned lab profile."""
import argparse
import base64
from contextlib import nullcontext
from datetime import datetime, timezone
import fcntl
import json
import io
import tarfile
import os
from pathlib import Path
import subprocess
import sys
import time
from uuid import UUID, uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from experiment_controller.scenarios import REGISTRY
from recommendation.inputs import digest, load_export
from recommendation.live import save, save_json, sync_directory
from foundation_trace import (ALTERNATIVE, C1_TRANSPORT_SUFFIX, QWEN_HIGH_PREFIXES, QWEN_FINAL_PROVIDER,
                              SOL, SOL_PREFIXES, SOL_PROVIDER, SOL_20K_PROVIDER)
from verify_first_investigation import parse_json, require, timestamp, trace
from verify_s01 import verify_record

SCENARIOS = {'S01': 2, 'S02': 1, 'S03': 1, 'S04': 1, 'S05': 1, 'S08': 1, 'S09': 1}
SYMPTOM = 'Item lookup request failed'

STATE = Path.home() / '.local/state/kube-incident-agent'
K = ['kubectl', '--kubeconfig', str(STATE / 'kubeconfig'), '--context', 'kind-kube-incident-agent',
     '-n', 'agent-system']
PROFILE = 'development-qwen-high'
TAG = 'kube-incident-investigator:day18-qwen-high'
SETTINGS = dict(model=ALTERNATIVE, modelEffort='high', budgetVersion=4, inputLimit=16000, maxCompletion=6900,
                maxInput=60000, maxOutput=34500, maxIterations=12, maxAttempts=16, maxTools=20, maxOperations=60,
                wallSeconds=180, attemptSeconds=45, promptVersion=11, protocolVersion=1, foundationVersion=1,
                evidenceJournalVersion=2, reliabilityVersion=2, treatmentVersion=3, treatment='B1', dispatchLimit=5)
QWEN_FINAL_PROFILE = QWEN_FINAL_PROVIDER['providerProfile']
QWEN_FINAL_SETTINGS = dict(SETTINGS, **QWEN_FINAL_PROVIDER, budgetVersion=7, inputLimit=20000,
                           maxFinalCompletion=16000, maxOutput=43600)
SOL_PROFILE = SOL_PROVIDER['providerProfile']
SOL_SETTINGS = dict(SETTINGS, **SOL_PROVIDER, model=SOL, modelEffort='medium', budgetVersion=5)
SOL_TAG = 'kube-incident-investigator:day110-sol'
SOL_20K_PROFILE = SOL_20K_PROVIDER['providerProfile']
SOL_20K_SETTINGS = dict(SOL_SETTINGS, **SOL_20K_PROVIDER, budgetVersion=6, inputLimit=20000)
SOL_20K_TAG = 'kube-incident-investigator:day112-sol'

REMOTE = r'''
set -eu
umask 077
dir="/evidence/day18-$1"
mkdir "$dir"
printf '%s\n' "$$" > "$dir/wrapper"
export DAY18_INVOCATION="$1"
case "${4:-development-qwen-high}" in
  development-qwen-high|development-qwen-high-20k-final16k)
    test "${INVESTIGATION_PROVIDER:-groq}" = groq
    export GROQ_PROFILE="${4:-development-qwen-high}"
    model=qwen/qwen3.8-27b ;;
  development-sol-medium|development-sol-medium-20k)
    test "${INVESTIGATION_PROVIDER:-}" = openai
    test "${OPENAI_PROFILE:-}" = "$4"
    model=gpt-6.2-sol ;;
  *) exit 2 ;;
esac
case "${6:-B1}" in B1|C1) ;; *) exit 2 ;; esac
export INVESTIGATION_TREATMENT="${6:-B1}" INVESTIGATION_DISPATCH_LIMIT="$2"
set +e
timeout --signal=INT --kill-after=5s "$3" sh -ec '
  printf "%s\n" "$$" > "$1/reader"
  model="$2"
  shift 2
  exec dotnet Reader.dll investigate "$model" "$@"
' sh "$dir" "$model" ${5:+"$5"} 0<&0
rc=$?
printf '%s\n' "$rc" > "$dir/exit"
exit "$rc"
'''

STOPPED = r'''
set -eu
dir="/evidence/day18-$1"
for proc in /proc/[0-9]*; do
  if test -r "$proc/environ" && grep -zqx "DAY18_INVOCATION=$1" "$proc/environ" 2>/dev/null; then
    exit 1
  fi
done
cat "$dir/wrapper" "$dir/reader" "$dir/exit"
'''


def command(args, timeout=60, **kwargs):
    return subprocess.check_output(args, timeout=timeout, **kwargs)


def exp(action, *args):
    return parse_json(command(['scripts/experiment', action, *args, '--json'], timeout=260))


def pod_identity(pod=None):
    args = [pod] if pod else ['-l', 'app=incident-agent']
    raw = parse_json(command(K + ['get', 'pod', *args, '-o', 'json']))
    if not pod:
        raw, = raw['items']
    container, = raw['status']['containerStatuses']
    return dict(name=raw['metadata']['name'], uid=raw['metadata']['uid'],
                **{field: container[field] for field in ('containerID', 'imageID', 'restartCount')})


def launch(pod, invocation, allowance, remote_timeout, profile=PROFILE, *, treatment='B1', progress=False):
    return K + ['exec', '-i', pod, '--', 'sh', '-ec', REMOTE, 'sh', invocation, str(allowance), remote_timeout,
                profile, '--progress' if progress else '', treatment]


def stopped(instance, invocation):
    pod = instance['name']
    wrapper, reader, status = map(int, command(K + ['exec', pod, '--', 'sh', '-ec', STOPPED, 'sh', invocation], 15).splitlines())
    require(pod_identity(pod) == instance and wrapper > 0 and reader > 0 and wrapper != reader,
            'Pod/process identity changed')
    return dict(invocation=invocation, wrapperPid=wrapper, readerPid=reader, remoteExit=status)


def rehearsal(root, instance, profile=PROFILE, *, treatment='B1'):
    invocation = str(uuid4())
    args = launch(instance['name'], invocation, 0, '3s', profile, treatment=treatment)
    with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as child:
        try:
            child.wait(timeout=15)  # Keep stdin open so the CLI cannot start an investigation.
            save(root / 'rehearsal.stdout', child.stdout.read())
            save(root / 'rehearsal.stderr', child.stderr.read())
            receipt = stopped(instance, invocation)
            require(child.returncode == receipt['remoteExit'] == 124, 'watchdog rehearsal did not time out cleanly')
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()
    duplicate = subprocess.run(args, input=b'', capture_output=True, timeout=15)
    save(root / 'rehearsal-duplicate.stderr', duplicate.stderr)
    require(duplicate.returncode and b'File exists' in duplicate.stderr, 'remote duplicate fence failed')
    save_json(root / 'rehearsal.json', dict(receipt, duplicateRefused=True))


def captured(root, name, args, timeout, input=None, *, live_stderr=False):
    stderr_path = root / f'{name}.stderr'
    try:
        with (stderr_path.open('xb') if live_stderr else nullcontext(subprocess.PIPE)) as stderr:
            try:
                result = subprocess.run(args, input=input, stdout=subprocess.PIPE, stderr=stderr, timeout=timeout)
            finally:
                if live_stderr:
                    os.fsync(stderr.fileno())
                    sync_directory(root)
    except subprocess.TimeoutExpired as exc:
        save(root / f'{name}.stdout', exc.stdout or b'')
        if not live_stderr:
            save(stderr_path, exc.stderr or b'')
        save_json(root / f'{name}-process.json', dict(status='HostTimeout'))
        return None
    save(root / f'{name}.stdout', result.stdout)
    if not live_stderr:
        save(stderr_path, result.stderr)
    save_json(root / f'{name}-process.json', dict(exit=result.returncode))
    return result


def controller_change(root, action, scope, *args):
    save_json(root / f'{action}-reservation.json', scope)
    process = captured(root, action, ['scripts/experiment', action, *args, '--json'], 260)
    require(process is not None and process.returncode == 0, f'controller {action} requires reconciliation')
    return parse_json(process.stdout)


def controller_path(incoming):
    run = incoming['runId']
    require(isinstance(run, str) and len(run) == 32 and UUID(run).hex == run, 'invalid controller run ID')
    return STATE / 'experiments' / 'runs' / run


def verify_active(incoming, begin, finish):
    status = exp('status')
    require(status['state'] == 'ACTIVE' and status['runId'] == incoming['runId']
            and status['data']['target'] == 'reachable', 'controller run changed before export admission')
    lifecycle = [parse_json(line) for line in (controller_path(incoming) / 'lifecycle.jsonl').read_bytes().splitlines()]
    active = next(event for event in lifecycle if event['event'] == 'ACTIVE')
    require(timestamp(active['time']) <= begin <= finish <= datetime.now(timezone.utc), 'journal outside active fault window')


def verify_artifacts(root, incoming, incident, journal, result, settings=SETTINGS):
    records = list(map(parse_json, journal.splitlines()))
    start = records[0]
    require(all(start.get(key) == value for key, value in settings.items()) and 'replayMode' not in start,
            'unapproved effective runtime configuration')
    begin, finish = trace(journal, incident, result, foundation=True)
    verify_active(incoming, begin, finish)
    path = root / 'export.json'
    save_json(path, dict(incident=incident, result=result, journal=base64.b64encode(journal).decode()))
    pin = digest(path.read_bytes())
    _, admission = load_export(path, pin)
    save_json(root / 'admission.json', admission)
    requests = [r for r in records if r.get('type') == 'request']
    outcomes = {r['attempt']: r for r in records if r.get('type') in ('response', 'attemptFailure')}
    ledger = []
    for r in requests:
        outcome = outcomes.get(r['attempt'], {})
        ledger.append(dict(attempt=r['attempt'], iteration=r['iteration'], estimate=r['estimate'],
                           reportedUsage=outcome.get('usage'), accountedInputTotal=outcome.get('accountedInput'),
                           accountedOutputTotal=outcome.get('accountedOutput'),
                           reservedOutput=parse_json(r['body'])['max_completion_tokens'], disposition=outcome.get('finish', outcome.get('reason')),
                           quota=outcome.get('quota'), requestId=outcome.get('requestId'),
                           reportedModel=outcome.get('reportedModel')))
    save_json(root / 'diagnostic-accounting.json', dict(attempts=ledger, maximumDispatches=settings['dispatchLimit']))
    save(root / 'export.sha256', (pin + '\n').encode())
    return admission


def diagnose(args, root):
    profile = args.profile
    sol = profile in (SOL_PROFILE, SOL_20K_PROFILE)
    settings, tag = {PROFILE: (SETTINGS, TAG), QWEN_FINAL_PROFILE: (QWEN_FINAL_SETTINGS, TAG), SOL_PROFILE: (SOL_SETTINGS, SOL_TAG),
                     SOL_20K_PROFILE: (SOL_20K_SETTINGS, SOL_20K_TAG)}[profile]
    settings = dict(settings, treatment=args.treatment)
    if args.engineering_candidate:
        settings['viewBudgetVersion'] = 1
    prefixes = SOL_PREFIXES if sol else QWEN_HIGH_PREFIXES
    request_pin = dict(requestConfigurationSha256=prefixes[args.treatment][0])
    if args.post_evaluation_c1:
        settings['treatmentVersion'] = 4
        # The independent verifier binds the original wire hash and the exact v4 suffix.
        request_pin = dict(requestConfiguration=dict(baseSha256=prefixes[args.treatment][0],
                                                     systemSuffixSha256=digest(C1_TRANSPORT_SUFFIX.encode())))
    allowance = settings['dispatchLimit']
    tag = args.image_ref or tag
    scenario = args.scenario
    require(REGISTRY[scenario].META['revision'] == SCENARIOS[scenario], 'unapproved scenario revision')
    status = exp('status')
    require(status['state'] == 'IDLE' and status['data']['target'] == 'reachable'
            and status['data']['recoveryRequired'] is False, 'expected an idle dedicated lab')
    save_json(root / 'baseline.json', exp('check'))
    source = args.source_manifest.read_bytes()
    save(root / 'source.sha256', source)
    command(['sha256sum', '--strict', '-c', str(root / 'source.sha256')])
    commit = command(['git', 'rev-parse', 'HEAD']).decode().strip()
    save_json(root / 'candidate.json', dict(base=commit, sourceSha256=digest(source), releaseImageId=args.image_id,
              readerSha256=args.reader_sha256, imageRef=tag, settings=settings,
              profile=profile, scenario=scenario, scenarioRevision=SCENARIOS[scenario], **request_pin))
    isolation = command(['python3', '-B', 'tests/verify_reader_isolation.py', '--investigator',
                         '--provider', 'openai' if sol else 'groq',
                         *(['--openai-profile', profile] if sol else []),
                         '--image-ref', tag, '--expected-image-id', args.image_id], 120)
    save(root / 'isolation.txt', isolation)
    save(root / 'rbac.txt', command(['bash', 'scripts/verify-reader.sh', str(args.reader_kubeconfig)], 120))
    instance = pod_identity()
    pod = instance['name']
    actual_hash = command(K + ['exec', pod, '--', 'sha256sum', '/app/Reader.dll']).decode().split()[0]
    require(actual_hash == args.reader_sha256, 'running Reader.dll differs from offline candidate')
    save_json(root / 'instance.json', instance)
    credential = command(K + ['exec', pod, '--', 'dotnet', 'Reader.dll', 'provider-credential-check'], 15)
    require(parse_json(credential) == dict(credentialLoaded=True, physicalDispatches=0), 'credential check failed')
    save(root / 'credential.json', credential)
    rehearsal(root, instance, profile, treatment=args.treatment)
    baseline = command(['python3', '-B', 'tests/verify_reader_scenario.py', 'baseline'], 120).decode().strip()
    incident = dict(schemaVersion=1, incidentId=str(uuid4()), namespace='incident-lab', symptom=SYMPTOM)
    save_json(root / 'incident.json', incident)
    invocation = str(uuid4())
    require(pod_identity(pod) == instance and not exp('status')['data']['recoveryRequired'], 'pre-injection identity changed')
    since = datetime.now(timezone.utc).isoformat()
    incoming = controller_change(root, 'inject', dict(scenario=scenario, instance=instance), scenario)
    save_json(root / 'injection.json', incoming)
    require(incoming['state'] == 'ACTIVE' and incoming['data']['verified'], f'{scenario} injection incomplete')
    evidence = command(['python3', '-B', 'tests/verify_reader_scenario.py', scenario, '--run', incoming['runId'],
                        '--since', since, '--original', baseline], 120)
    save(root / 'accessible-evidence.txt', evidence)
    meta = parse_json((controller_path(incoming) / 'metadata.json').read_bytes())
    require(meta['scenario'] == scenario and meta['revision'] == SCENARIOS[scenario]
            and meta['gitCommit'] == commit and meta['mode'] == 'manual', 'unapproved controller run')
    require(pod_identity(pod) == instance, 'Pod changed before dispatch reservation')
    command(['sha256sum', '--strict', '-c', str(root / 'source.sha256')])
    save_json(root / 'diagnostic-reservation.json', dict(maximumDispatches=allowance, instance=instance,
                  invocation=invocation, runId=incoming['runId'], incidentId=incident['incidentId'], profile=profile, treatment=args.treatment))
    started = time.monotonic()
    process = captured(root, 'reader', launch(pod, invocation, allowance, '185s', profile, treatment=args.treatment, progress=args.progress),
                       205, (root / 'incident.json').read_bytes(), live_stderr=args.progress)
    receipt = stopped(instance, invocation)
    save_json(root / 'quiescent.json', dict(receipt, elapsedSeconds=time.monotonic() - started))
    archive = command(K + ['exec', pod, '--', 'tar', '-C', '/evidence', '-cf', '-', '.'])
    require(pod_identity(pod) == instance, 'Pod changed during export')
    save(root / 'evidence.tar', archive)
    save_json(root / 'archive.json', dict(sha256=digest(archive), runId=incoming['runId'], invocation=invocation))
    require(process is not None and process.returncode == receipt['remoteExit'], 'reader process status unverified')
    result = parse_json(process.stdout)
    sid = result['sessionId']
    require(str(UUID(sid)) == sid, 'invalid journal session name')
    journal = command(K + ['exec', pod, '--', 'cat', f'/evidence/{sid}.jsonl'])
    require(pod_identity(pod) == instance, 'Pod changed during journal export')
    with tarfile.open(fileobj=io.BytesIO(archive)) as bundle:
        member, = [item for item in bundle if item.name in (f'./{sid}.jsonl', f'{sid}.jsonl')]
        require(member.isfile() and bundle.extractfile(member).read() == journal, 'archive journal mismatch')
    save(root / 'agent.jsonl', journal)
    command(['sha256sum', '--strict', '-c', str(root / 'source.sha256')])
    try:
        admission = verify_artifacts(root, incoming, incident, journal, result, settings)
    except (ValueError, KeyError, TypeError, IndexError):
        save_json(root / 'admission-failure.json', dict(status='InvalidDiagnosis', session=sid))
        raise
    print(f"{admission['status']} / {admission['outcome']}")


def reset(root):
    incoming = parse_json((root / 'injection.json').read_bytes())
    current = exp('status')
    require(current['state'] == 'ACTIVE' and current['runId'] == incoming['runId']
            and current['data']['target'] == 'reachable', 'unsafe reset identity')
    reservation = root / 'diagnostic-reservation.json'
    if reservation.exists():
        launch_record = parse_json(reservation.read_bytes())
        archive = parse_json((root / 'archive.json').read_bytes())
        receipt = parse_json((root / 'quiescent.json').read_bytes())
        require(archive['runId'] == launch_record['runId'] == incoming['runId']
                and archive['invocation'] == receipt['invocation'] == launch_record['invocation']
                and archive['sha256'] == digest((root / 'evidence.tar').read_bytes()), 'missing or mismatched durable export')
        verified = stopped(launch_record['instance'], launch_record['invocation'])
        require(all(receipt.get(key) == value for key, value in verified.items()), 'quiescence changed')
    run = controller_path(incoming)
    meta = parse_json((run / 'metadata.json').read_bytes())
    scenario = parse_json((root / 'inject-reservation.json').read_bytes())['scenario']
    commit = parse_json((root / 'candidate.json').read_bytes())['base']
    require(scenario in SCENARIOS and meta['scenario'] == scenario and meta['mode'] == 'manual'
            and meta['revision'] == SCENARIOS[scenario]
            and meta['runId'] == run.name and meta['gitCommit'] == commit, 'controller binding changed')
    result = controller_change(root, 'reset', dict(runId=incoming['runId']))
    save_json(root / 'reset.json', result)
    save_json(root / 'postflight.json', exp('check'))
    status = exp('status')
    save_json(root / 'final-status.json', status)
    require(status['state'] == 'IDLE' and status['data']['target'] == 'reachable'
            and status['data']['recoveryRequired'] is False, 'controller recovery unconfirmed')
    result = parse_json((run / 'result.json').read_bytes())
    require(result['runId'] == run.name
            and meta['identities'] == result['finalIdentities'] and meta['runtimeImages'] == result['finalRuntimeImages']
            and result['valid'] and result['evidenceComplete'] and result['comparable']
            and result['faultEstablished'] and result['reset'] == 'verified' and not result['interrupted'],
            'controller recovery receipt invalid')
    verify_record(dict(runId=run.name, data=dict(artifacts=run)), commit, scenario, mode='manual')
    save_json(root / 'recovery-verified.json', dict(runId=run.name, verified=True))
    print(f'{scenario} controller recovery verified.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('diagnose', 'reset'))
    parser.add_argument('receipt_dir', type=Path)
    parser.add_argument('--confirm', action='store_true', required=True)
    parser.add_argument('--source-manifest', type=Path)
    parser.add_argument('--image-id')
    parser.add_argument('--image-ref', help='Deployed image reference verified against --image-id')
    parser.add_argument('--reader-sha256')
    parser.add_argument('--reader-kubeconfig', type=Path)
    parser.add_argument('--engineering-candidate', action='store_true',
                        help='Require the Day 1.22 journal view budget contract')
    parser.add_argument('--profile', choices=(PROFILE, QWEN_FINAL_PROFILE, SOL_PROFILE, SOL_20K_PROFILE))
    parser.add_argument('--scenario', choices=SCENARIOS)
    parser.add_argument('--treatment', choices=('B1', 'C1'), default='B1')
    parser.add_argument('--post-evaluation-c1', action='store_true', help='Require the C1 v4 evidence contract')
    parser.add_argument('--progress', action='store_true', help='Write live Reader progress to receipt directory stderr')
    args = parser.parse_args()
    args.profile = args.profile or (SOL_20K_PROFILE if args.engineering_candidate else PROFILE)
    args.scenario = args.scenario or ('S01' if args.engineering_candidate else 'S03')
    if args.post_evaluation_c1 and (args.action != 'diagnose' or args.treatment != 'C1'):
        parser.error('--post-evaluation-c1 requires diagnose and --treatment C1')
    if args.action == 'diagnose' and not all((args.source_manifest, args.image_id, args.reader_sha256, args.reader_kubeconfig)):
        parser.error('diagnose requires the approved source manifest, image and assembly identities and temporary scoped kubeconfig')
    root = args.receipt_dir.resolve()
    require(not root.is_relative_to(ROOT), 'use a private receipt directory outside the source checkout')
    os.chdir(ROOT)
    os.umask(0o077)
    with (STATE / 'day15-lab-owner.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.action == 'diagnose':
            root.mkdir(mode=0o700)
            sync_directory(root.parent)
            try:
                diagnose(args, root)
            except Exception as exc:
                save_json(root / 'diagnosis-failure.json', dict(status='UnverifiedInvestigation', error=type(exc).__name__))
                raise
        else:
            reset(root)


if __name__ == '__main__':
    main()
