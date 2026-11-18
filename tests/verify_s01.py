"""Opt-in destructive integration check for an exclusively reserved T01/T02 lab."""
import argparse
import json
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--confirm', required=True, action='store_true',
                        help='authorize one manual S01 trial and two validation cycles')
    parser.parse_args()
    require(experiment('status')['state'] == 'IDLE', 'An experiment owns the lab')
    experiment('check')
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
    for cycle in range(1, 3):
        trial = experiment('validate', 'S01')
        require(trial['data']['valid'] and trial['data']['reset'] == 'verified', 'Invalid cycle')
        print('Validation', cycle, trial['runId'], trial['data']['artifacts'], flush=True)
    require(experiment('status')['state'] == 'IDLE', 'Outstanding recovery')
    subprocess.run(['bash', 'scripts/cluster.sh', 'check'], cwd=ROOT, check=True, timeout=120)
    subprocess.run(['bash', 'scripts/workloads.sh', 'verify', 'base'], cwd=ROOT, check=True,
                   timeout=120)


if __name__ == '__main__':
    main()
