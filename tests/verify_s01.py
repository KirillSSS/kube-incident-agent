"""Opt-in destructive integration check for an exclusively reserved T01/T02 lab."""
import argparse
from datetime import datetime, timezone
import json
import os
import pwd
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def experiment(*args, expected=0):
    process = subprocess.run([str(ROOT / 'scripts/experiment'), *args, '--json'],
                             cwd=ROOT, text=True, stdout=subprocess.PIPE)
    result = json.loads(process.stdout)
    if process.returncode != expected or result['exitCode'] != expected:
        raise RuntimeError(result)
    return result


def require(predicate, message):
    if not predicate:
        raise RuntimeError(message)


def manual_trial():
    injected = experiment('inject', 'S01')
    run_id = injected['runId']
    print('Manual run', run_id, flush=True)
    try:
        status = experiment('status')
        require(status['state'] == 'ACTIVE' and status['runId'] == run_id, 'Lost persistent run')
        experiment('inject', 'S01', expected=4)
        observation = experiment('inspect')['data']
        require(observation['faultPresent'], 'Current fault predicates failed')
        print('Observed', json.dumps(observation['predicates']), flush=True)
    finally:
        require(experiment('status')['runId'] == run_id, 'Run ownership changed')
        recovered = experiment('reset')
        require(recovered['data']['valid'] and recovered['data']['reset'] == 'verified',
                'Manual trial invalid')


def clean_commit():
    if subprocess.check_output(['git', 'status', '--porcelain'], cwd=ROOT):
        raise RuntimeError('Commit and review this checkout before acceptance testing')
    return subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()


def verify_record(trial, commit):
    run = Path(trial['data']['artifacts'])
    def record(name):
        return json.loads((run / name).read_text())

    meta, result = record('metadata.json'), record('result.json')
    require(meta['gitCommit'] == commit and meta['dirty'] is False, 'Revision mismatch')
    require(run.name == meta['runId'] == result['runId'] == trial['runId'] and meta['mode'] == 'validation',
            'Run identity or mode mismatch')
    require(result['valid'] and result['evidenceComplete'] and result['faultEstablished']
            and result['comparable'] and not result['interrupted'] and result['reset'] == 'verified',
            'Invalid final record')
    require(meta['identities'] == result['finalIdentities'], 'Protected identity mismatch')
    require(meta['runtimeImages'] == result['finalRuntimeImages'], 'Runtime identity mismatch')
    fault = record('evidence/fault.json')
    backend = fault['workloads']['backend']
    require(backend['desired'] == backend['actual'] == 0 and not backend['pods']
            and not backend['readyEndpoints'] and fault['http']['ready'] == 200
            and fault['http']['status'] == 502, 'Fault observations incomplete')
    expected = dict(desired=0, actual=0, currentGeneration=True, pods=0, readyEndpoints=0,
                    apiReady=True, localReadiness=200, itemStatus=502)
    require(len(fault['samples']) == 2 and len({s['requestId'] for s in fault['samples']}) == 2,
            'Missing distinct fault samples')
    verification = record('verification.json')
    require(verification['runId'] == run.name, 'Verification index belongs to another run')
    index = verification['phases']
    require(index['fault']['evidence'] == 'evidence/fault.json'
            and index['fault'].get('time') == fault.get('time')
            and index['fault']['predicates'] == fault['samples'][-1]['predicates'],
            'Verification index differs from original fault sample')
    journal = [json.loads(line) for line in (run / 'lifecycle.jsonl').read_text().splitlines()]
    events = [row['event'] for row in journal]
    require(events.count('COMPLETED') == 1 and events[-1] == 'COMPLETED', 'Finalization mismatch')
    def instant(record, key='time'):
        try:
            value = record[key]
            parsed = datetime.fromisoformat(value[:-1] + '+00:00' if value.endswith('Z') else value)
            require(parsed.utcoffset() is not None, 'Timestamp lacks timezone')
            return parsed
        except (KeyError, TypeError, ValueError, AttributeError):
            raise RuntimeError('Missing or invalid ' + key + ' timestamp') from None

    required = ('PREFLIGHT', 'INJECTING', 'VERIFYING', 'ACTIVE', 'RESETTING', 'COMPLETED')
    require([event for event in events if event in required] == list(required), 'Invalid lifecycle order')
    times = {row['event']: instant(row) for row in journal}
    baseline, recovery = record('evidence/baseline.json'), record('evidence/recovery.json')
    for phase, shot in [('baseline', baseline), ('fault', fault), ('recovery', recovery)]:
        entry = index[phase]
        require(entry.get('runId') == shot.get('runId') == run.name
                and entry['evidence'] == f'evidence/{phase}.json' and instant(entry) == instant(shot),
                'Evidence owner or time mismatch for ' + phase)
    first, second = fault['samples']
    require(instant(meta, 'start') <= instant(baseline) <= times['PREFLIGHT']
            <= times['INJECTING'] <= times['VERIFYING'] <= instant(first) < instant(second)
            == instant(fault) <= times['ACTIVE'] <= times['RESETTING'] <= instant(recovery)
            <= instant(result, 'end') <= times['COMPLETED'] <= datetime.now(timezone.utc),
            'Observations outside the experiment lifecycle')
    require(second['requestId'] == fault['http']['requestId'], 'Final probe correlation mismatch')
    for sample in fault['samples']:
        require(sample.get('runId') == run.name, 'Sample belongs to another run')
        require(all(sample['predicates'][k] == dict(expected=v, observed=v, passed=True)
                    for k, v in expected.items()), 'Fault predicate mismatch')
    for phase in ('baseline', 'recovery'):
        shot = record('evidence/' + phase + '.json')
        require(shot['baseline']['renderedSha256'] == meta['renderedSha256'], 'Baseline manifest mismatch')
        require(shot['http']['fixture'] and shot['http']['status'] == 200, 'Fixture mismatch')
        for name, workload in shot['workloads'].items():
            pod, = workload['pods']
            require(workload['desired'] == workload['actual'] == workload['ready'] == 1
                    and workload['readyEndpoints'] == [pod['uid']] and pod['ready']
                    and pod['images'] == meta['runtimeImages'][name], 'Unhealthy ' + name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--confirm', required=True, action='store_true',
                        help='authorize disruptive S01 trials on the dedicated lab')
    parser.add_argument('--validations-only', action='store_true',
                        help='run exactly two validations, skipping the manual trial')
    args = parser.parse_args()
    commit = clean_commit()
    require(experiment('status')['state'] == 'IDLE', 'An experiment owns the lab')
    experiment('check')
    if not args.validations_only:
        manual_trial()
    for cycle in range(1, 3):
        require(clean_commit() == commit, 'Checkout changed')
        trial = experiment('validate', 'S01')
        verify_record(trial, commit)
        require(trial['data']['valid'] and trial['data']['reset'] == 'verified', 'Invalid cycle')
        print('Validation', cycle, trial['runId'], trial['data']['artifacts'], flush=True)
    require(clean_commit() == commit, 'Checkout changed')
    require(experiment('status')['state'] == 'IDLE', 'Outstanding recovery')
    state_home = Path(pwd.getpwuid(os.getuid()).pw_dir) / '.local/state'
    env = dict(os.environ, XDG_STATE_HOME=str(state_home))
    subprocess.run(['bash', 'scripts/cluster.sh', 'check'], cwd=ROOT, env=env, check=True, timeout=120)
    subprocess.run(['bash', 'scripts/workloads.sh', 'verify', 'base'], cwd=ROOT, env=env, check=True,
                   timeout=120)


if __name__ == '__main__':
    main()
