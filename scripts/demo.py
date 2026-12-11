#!/usr/bin/env python3
"""Operate one private session of the supervised thesis defense demo."""
import argparse
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from experiment_controller.store import STATE
from recommendation.inputs import load_export
from recommendation.live import credential, save, save_json, sync_directory
from recommendation.planner import wire

PYTHON = [sys.executable, '-B']
SUPERVISOR = PYTHON + ['scripts/supervise-qwen-high-s03.py']
CONTEXT = 'kind-kube-incident-agent'
PROFILE = 'development-sol-medium-20k'
IMAGE_REF = 'kube-incident-investigator:day122'
IMAGE_ID = 'sha256:b342599bd8f0903b77250146a34e5d83da261ed308772c335d0c29799514f03d'
READER_SHA = '49ada4bbf0f1444770c732db46a4dd5a71bf2d20e18c02d09be9b0a7e115a336'
SCENARIOS = {'S01': 'Backend replicas', 'S02': 'Backend readiness',
             'S03': 'Backend Service selector', 'S04': 'API upstream DNS'}
ACTIONS = ('investigate', 'reset', 'recommend')
READINESS = ('Cluster', 'Workloads', 'Reader identity', 'Reader credential', 'Current source manifest')


class DemoError(Exception):
    pass


def require(condition, message):
    if not condition:
        raise DemoError(message)


def private_work(path):
    path = path.absolute()
    require(path.parent == STATE and path.name.startswith('defense-demo-') and path.resolve() == path,
            'Use a defense-demo directory printed by startup.')
    info = path.stat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o700,
            'Session directory must be owner-only (0700).')
    return path


@contextmanager
def locked(path, message):
    with path.open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise DemoError(message) from None
        yield lock.fileno()


def lab_lock():
    return locked(STATE / 'day15-lab-owner.lock', 'The supervised laboratory is busy. Check controller status.')


def receipt(path):
    return json.loads(path.read_bytes())


def run(argv, log, timeout=None, **options):
    with subprocess.Popen(argv, cwd=ROOT, stdin=subprocess.DEVNULL, stderr=log,
                          start_new_session=True, **options) as child:
        try:
            output, _ = child.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            child.kill()
            child.communicate()
            raise
        except KeyboardInterrupt:
            print('Waiting for the active step to finish before releasing the session.', file=sys.stderr)
            output, _ = child.communicate()
        if child.returncode:
            raise subprocess.CalledProcessError(child.returncode, argv)
        return output


def capture(argv, log, timeout=60, **options):
    return run(argv, log, timeout, stdout=subprocess.PIPE, **options)


def idle_status(log):
    status = json.loads(capture(['scripts/experiment', 'status', '--json'], log))
    require(status['ok'] and status['state'] == 'IDLE' and status['data']['target'] == 'reachable'
            and status['data']['recoveryRequired'] is False,
            'The dedicated lab must be reachable and IDLE with no pending recovery.')


def verify_baseline(log):
    baseline = json.loads(capture(['scripts/experiment', 'check', '--json'], log, 260))
    require(baseline['ok'] and baseline['state'] == 'IDLE', 'The workload baseline failed. Check controller readiness.')


def source_manifest(work, log):
    names = capture(['git', 'ls-files', '--cached', '--others', '--exclude-standard', '-z', '--',
                     'agent', 'tests', 'scripts', 'recommendation', 'experiment_controller', 'infra',
                     '.github/workflows/ci.yml'], log)
    paths = sorted(set(names.split(b'\0')) - {b''})
    require(paths, 'Cannot enumerate the current checkout.')
    result = subprocess.run(['xargs', '-0', 'sha256sum', '--'], cwd=ROOT, stderr=log, check=True, timeout=60,
                            input=b'\0'.join(paths) + b'\0', stdout=subprocess.PIPE).stdout
    save(work / 'host-source.sha256', result)


def verify_source(manifest, log):
    run(['sha256sum', '--strict', '-c', str(manifest)], log, 60, stdout=log)


def preflight(work, log, checks):
    missing = [name for name in ('git', 'bash', 'docker', 'kubectl', 'kind', 'xargs', 'sha256sum')
               if not shutil.which(name)]
    require(not missing, 'Install required host commands: ' + ', '.join(missing))
    kubectl = ['kubectl', '--kubeconfig', str(STATE / 'kubeconfig'), '--context', CONTEXT, '--request-timeout=15s']
    require(capture(kubectl + ['config', 'current-context'], log).decode().strip() == CONTEXT,
            'Check the dedicated lab kubeconfig and context.')
    idle_status(log)
    checks['Cluster'] = True
    # The controller baseline already runs the T01 cluster and T02 workload checks.
    verify_baseline(log)
    checks['Workloads'] = True
    run(PYTHON + ['tests/verify_reader_isolation.py', '--investigator', '--provider', 'openai',
                  '--openai-profile', PROFILE, '--image-ref', IMAGE_REF, '--expected-image-id', IMAGE_ID],
        log, 120, stdout=log)
    reader = kubectl + ['-n', 'agent-system']
    pods = json.loads(capture(reader + ['get', 'pods', '-l', 'app=incident-agent', '-o', 'json'], log))
    pod, = pods['items']
    command = reader + ['exec', pod['metadata']['name'], '-c', 'reader', '--']
    actual = capture(command + ['sha256sum', '/app/Reader.dll'], log).decode().split()
    require(actual and actual[0] == READER_SHA, 'Running Reader.dll differs from the accepted day122 assembly.')
    checks['Reader identity'] = True
    loaded = json.loads(capture(command + ['dotnet', 'Reader.dll', 'provider-credential-check'], log, 15))
    require(loaded == {'credentialLoaded': True, 'physicalDispatches': 0},
            'Check the existing Reader credential projection. This check uses zero provider requests.')
    checks['Reader credential'] = True
    manifest = work / 'host-source.sha256'
    if not manifest.exists():
        source_manifest(work, log)
    verify_source(manifest, log)
    checks['Current source manifest'] = True


def check(work, log):
    checks = dict.fromkeys(READINESS, False)
    try:
        credential(STATE / 'openai-api-key', 'openai')
        checks['Planner credential'] = True
    except (OSError, ValueError):
        checks['Planner credential'] = False
    try:
        with lab_lock():
            preflight(work, log, checks)
    finally:
        pending = work / 'readiness.pending.json'
        pending.unlink(missing_ok=True)
        save_json(pending, checks)
        pending.replace(work / 'readiness.json')
        sync_directory(work)


def investigate(work, log, scenario, session_lock):
    require(scenario in SCENARIOS, 'Select one of the supported defense scenarios.')
    session = work / 'session'
    require(not session.exists(), 'This session already has an investigation. Start a new demo for another run.')
    readiness = receipt(work / 'readiness.json')
    require(all(readiness.get(label) is True for label in READINESS),
            'Run a successful demo preflight before starting an investigation.')
    manifest = work / 'host-source.sha256'
    config = work / 'reader.kubeconfig'
    with lab_lock():
        idle_status(log)
        verify_source(manifest, log)
        require(not config.exists(), 'A scoped kubeconfig remains in the session. Reconcile the previous run first.')
        try:
            run(PYTHON + ['scripts/reader-config.py', str(config)], log, 60, stdout=log)
        except BaseException:
            config.unlink(missing_ok=True)
            raise
    try:
        run(SUPERVISOR + ['diagnose', str(session), '--confirm', '--engineering-candidate',
                         '--scenario', scenario, '--treatment', 'B1', '--progress', '--source-manifest', str(manifest),
                         '--image-id', IMAGE_ID, '--image-ref', IMAGE_REF, '--reader-sha256', READER_SHA,
                         '--reader-kubeconfig', str(config)], log, stdout=log, pass_fds=(session_lock,))
        save_json(work / 'investigation-complete.json', {'scenario': scenario})
    finally:
        config.unlink(missing_ok=True)


def fault_observation(work):
    session = work / 'session'
    run_id = receipt(session / 'injection.json')['runId']
    require(isinstance(run_id, str) and re.fullmatch('[0-9a-f]{32}', run_id), 'Invalid controller run identity.')
    return run_id, STATE / 'experiments' / 'runs' / run_id / 'evidence' / 'fault.json'


def recommend(work, log, corroborated, session_lock):
    require(corroborated, 'Independently corroborate the diagnosis before authorizing paid planning.')
    session = work / 'session'
    require((work / 'investigation-complete.json').is_file(), 'Finish the supervised investigation first.')
    require(not any((session / name).exists() for name in
                    ('planner', 'operator-report.md', 'recommendation.json', 'corroboration.json')),
            'This session already reserved planning. Review its receipts before considering another run.')
    run_id, fault = fault_observation(work)
    require(fault.is_file() and (session / 'accessible-evidence.txt').is_file(),
            'Independent fault observations are unavailable.')
    recovery = receipt(session / 'recovery-verified.json')
    status = receipt(session / 'final-status.json')
    require(recovery == {'runId': run_id, 'verified': True} and status['ok'] and status['state'] == 'IDLE'
            and status['data']['target'] == 'reachable' and status['data']['recoveryRequired'] is False,
            'Complete verified controller recovery for this run before planning.')
    pin = (session / 'export.sha256').read_text().strip()
    require(receipt(session / 'admission.json')['status'] == 'Admitted', 'Planning requires technical admission.')
    _, admission = load_export(session / 'export.json', pin)
    require(admission['status'] == 'Admitted', 'Planning requires a verified admitted export.')
    key = STATE / 'openai-api-key'
    with lab_lock() as owner_lock:
        idle_status(log)
        verify_baseline(log)
        verify_source(work / 'host-source.sha256', log)
        credential(key, 'openai')
        planner = PYTHON + ['-m', 'recommendation', 'export', '--final-candidate',
                            '--export', str(session / 'export.json'), '--export-sha256', pin]
        body = json.loads(capture(planner + ['--format', 'request'], log))
        require(64 + (len(wire(body)) + 1) // 2 <= 12064 and body['max_completion_tokens'] == 3000,
                'Planner preview exceeded the accepted request limits.')
        save_json(session / 'corroboration.json', {'confirmed': True, 'exportSha256': pin, 'runId': run_id})
        result = capture(planner + ['--planner-openai-key-file', str(key), '--planner-dispatch-limit', '1',
                                    '--format', 'json', '--progress', '--report-file',
                                    str(session / 'operator-report.md')], log, 75, pass_fds=(session_lock, owner_lock))
        require('planning' in json.loads(result), 'Planner returned no advisory receipt.')
        pending = session / 'recommendation.pending.json'
        save(pending, result)
        pending.replace(session / 'recommendation.json')
        sync_directory(session)


def reset(work, log, session_lock):
    session = work / 'session'
    require((session / 'injection.json').is_file() and not (session / 'reset-reservation.json').exists(),
            'No eligible controller reset. Check controller status and the guarded recovery procedure.')
    run(SUPERVISOR + ['reset', str(session), '--confirm'], log, stdout=log, pass_fds=(session_lock,))


def perform(action, work, scenario='S01', corroborated=False):
    with locked(work / 'operator.lock', 'Another action is running for this session.') as session_lock:
        with (work / f'{action}.log').open('ab', buffering=0) as log:
            try:
                if action == 'check':
                    check(work, log)
                elif action == 'investigate':
                    investigate(work, log, scenario, session_lock)
                elif action == 'reset':
                    reset(work, log, session_lock)
                else:
                    recommend(work, log, corroborated, session_lock)
            except DemoError:
                raise
            except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
                log.write(f'Failed step: {exc}\n'.encode())
                raise DemoError(f'{action.capitalize()} failed. See {work / (action + ".log")} and the runbook.') from None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', nargs='?', choices=('serve', 'check', *ACTIONS), default='serve')
    parser.add_argument('--work', type=Path, help='Private directory printed when the demo starts')
    parser.add_argument('--scenario', choices=SCENARIOS, default='S01')
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--confirm', action='store_true', help='Authorize this action and its documented limits')
    parser.add_argument('--corroborated', action='store_true', help='Attest to independent corroboration of this export')
    parser.add_argument('--offline', action='store_true', help='Open the default sealed replay without lab checks')
    parser.add_argument('--replay-session', type=Path, help='Open an externally verified recorded session')
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error('Choose a TCP port from 0 to 65535.')
    if args.action in ACTIONS and (not args.confirm or not args.work):
        parser.error('This action requires --work and explicit --confirm.')
    if args.action == 'recommend' and not args.corroborated:
        parser.error('Paid planning requires independent corroboration and --corroborated.')
    if args.offline and args.replay_session:
        parser.error('Choose one replay option.')
    if (args.offline or args.replay_session) and (args.action != 'serve' or args.work):
        parser.error('Replay options require serve without --work.')
    os.umask(0o077)
    dashboard = PYTHON + ['scripts/defense-dashboard.py', '--port', str(args.port)]
    if args.offline or args.replay_session:
        if args.replay_session:
            dashboard += ['--replay-session', str(args.replay_session.absolute())]
    else:
        require(Path.home() / '.local/state/kube-incident-agent' == STATE,
                'Run from the lab custodian account with its normal home directory.')
        STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
        work = private_work(args.work) if args.work else Path(tempfile.mkdtemp(prefix='defense-demo-', dir=STATE))
        print(f'Private demo session: {work}', flush=True)
        if args.action == 'serve':
            try:
                perform('check', work)
            except DemoError as exc:
                print(f'Live preflight blocked. {exc} Offline replay is available in Session History.', file=sys.stderr)
            dashboard += ['--demo-work', str(work)]
        else:
            perform(args.action, work, args.scenario, args.corroborated)
            print(f'{args.action.capitalize()} complete. Receipts and logs: {work}')
            return
    os.chdir(ROOT)
    os.execv(sys.executable, dashboard)


if __name__ == '__main__':
    try:
        main()
    except (DemoError, OSError) as exc:
        sys.exit(f'Demo: {exc}')
