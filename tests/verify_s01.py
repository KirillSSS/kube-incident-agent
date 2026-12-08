"""Opt-in destructive integration check for an exclusively reserved T01/T02 lab."""
import argparse
from datetime import datetime, timezone
import json
import os
import pwd
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiment_controller.evidence import recorded_evidence, timestamp
from experiment_controller.scenarios import REGISTRY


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


def manual_trial(scenario):
    injected = experiment('inject', scenario)
    run_id = injected['runId']
    print('Manual run', run_id, flush=True)
    try:
        status = experiment('status')
        require(status['state'] == 'ACTIVE' and status['runId'] == run_id, 'Lost persistent run')
        experiment('inject', scenario, expected=4)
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


def verify_record(trial, commit, scenario='S01', *, mode='validation'):
    run = Path(trial['data']['artifacts'])
    def record(name):
        return json.loads((run / name).read_text())

    meta, result = record('metadata.json'), record('result.json')
    # The supervised manual procedure independently verifies a pinned source manifest.
    require(meta['gitCommit'] == commit and (mode == 'manual' or meta['dirty'] is False), 'Revision mismatch')
    require(run.name == meta['runId'] == result['runId'] == trial['runId'] and meta['mode'] == mode,
            'Run identity or mode mismatch')
    require(result['valid'] and result['evidenceComplete'] and result['faultEstablished']
            and result['comparable'] and not result['interrupted'] and result['reset'] == 'verified',
            'Invalid final record')
    require(meta['identities'] == result['finalIdentities'], 'Protected identity mismatch')
    require(meta['runtimeImages'] == result['finalRuntimeImages'], 'Runtime identity mismatch')
    require(meta['scenario'] == scenario, 'Unexpected scenario')
    fault = record('evidence/fault.json')
    backend = fault['workloads']['backend']
    require(fault['http']['ready'] == 200 and fault['http']['status'] == 502,
            'Fault observations incomplete')
    if scenario == 'S01':
        require(backend['desired'] == backend['actual'] == 0 and not backend['pods']
                and not backend['readyEndpoints'], 'Fault observations incomplete')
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
            return timestamp(record[key])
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
            <= instant(result, 'end') <= times['COMPLETED'] <= timestamp(datetime.now(timezone.utc).isoformat()),
            'Observations outside the experiment lifecycle')
    require(second['requestId'] == fault['http']['requestId'], 'Final probe correlation mismatch')
    for sample in fault['samples']:
        require(sample.get('runId') == run.name, 'Sample belongs to another run')
        require(bool(sample['predicates']) and all(p['passed'] is True and p['expected'] == p['observed']
                    for p in sample['predicates'].values()), 'Fault predicate mismatch')
    if scenario == 'S01':
        expected = dict(desired=0, actual=0, currentGeneration=True, pods=0, readyEndpoints=0,
                        apiReady=True, localReadiness=200, itemStatus=502)
        for sample in fault['samples']:
            require(all(sample['predicates'][k] == dict(expected=v, observed=v, passed=True)
                        for k, v in expected.items()), 'S01 predicate mismatch')
        require(baseline['workloads']['api']['pods'][0]['uid'] ==
                recovery['workloads']['api']['pods'][0]['uid'] == result['finalPodUids']['api'],
                'Unaffected API Pod changed during S01')
    else:
        require(instant(fault) <= instant(fault, 'collectedAt') <= times['ACTIVE'],
                'Diagnostics collected outside fault verification')
        for sample in (first, second):
            observation = sample.get('observation')
            require(isinstance(observation, dict), 'Missing raw fault observation')
            require(instant(observation) == instant(sample)
                    and observation['http']['requestId'] == sample['requestId'],
                    'Fault sample observation correlation mismatch')
            if scenario not in ('S05', 'S08'):
                verify_core_sample(scenario, baseline, observation, meta['identities'], sample['predicates'])
        require(all(fault.get(key) == value for key, value in second['observation'].items()),
                'Final fault snapshot differs from the second raw observation')
        if scenario in ('S05', 'S08'):
            require(all(recorded_evidence(run, REGISTRY[scenario]).values()), 'Challenge evidence does not reconcile')
            require(baseline['workloads']['api']['pods'][0]['uid'] ==
                    recovery['workloads']['api']['pods'][0]['uid'] == result['finalPodUids']['api'],
                    'Unaffected API Pod changed during challenge')
        else:
            verify_core_recovery(scenario, baseline, fault, recovery, result)
            verify_core_diagnostics(scenario, fault, index, instant)
    for phase in ('baseline', 'recovery'):
        shot = record('evidence/' + phase + '.json')
        require(shot['baseline']['renderedSha256'] == meta['renderedSha256'], 'Baseline manifest mismatch')
        require(shot['http']['fixture'] and shot['http']['status'] == 200, 'Fixture mismatch')
        for name, workload in shot['workloads'].items():
            pod, = workload['pods']
            require(workload['desired'] == workload['actual'] == workload['ready'] == 1
                    and workload['readyEndpoints'] == [pod['uid']] and pod['ready']
                    and pod['images'] == meta['runtimeImages'][name], 'Unhealthy ' + name)


def verify_core_sample(scenario, baseline, shot, identities, recorded):
    api, backend = (shot['workloads'][name] for name in ('api', 'backend'))
    api_pod, = api['pods']
    backend_pod, = backend['pods']
    initial_api, initial_backend = (baseline['workloads'][name]['pods'][0] for name in ('api', 'backend'))
    require(shot['backendServiceUid'] == identities['service/backend'], 'Backend Service identity mismatch')
    for name, workload, original, observed, replaced in (
            ('api', api, initial_api, api_pod, scenario == 'S04'),
            ('backend', backend, initial_backend, backend_pod, scenario == 'S02')):
        require(workload['uid'] == identities['deployment/' + name]
                and workload['observed'] == workload['generation']
                and workload['desired'] == workload['updated'] == workload['actual'] == 1
                and observed['images'] == original['images'] and observed['node'] == original['node']
                and observed['owned'] is True and observed['terminating'] is False and observed['running'] is True
                and observed['phase'] == 'Running' and observed['restarts'] == 0,
                'Non-current or contaminated fault workload')
        require(bool(observed['revision']) and (observed['revision'] != original['revision']) == replaced
                and (observed['uid'] != original['uid']) == replaced, 'Unexpected fault Pod identity')
    http = shot['http']
    require(api['ready'] == 1 and api_pod['ready'] is True and api['readyEndpoints'] == [api_pod['uid']]
            and http['ready'] == 200 and http['status'] == 502
            and http['code'] == 'UPSTREAM_UNAVAILABLE', 'API readiness or error mismatch')
    expected = dict(apiReady=True, localReadiness=200, itemStatus=502, upstreamError='UPSTREAM_UNAVAILABLE')
    if scenario in ('S03', 'S04', 'S09'):
        direct = shot['backendHttp']
        require(backend['ready'] == 1 and backend_pod['ready'] is True and direct['pod'] == backend_pod['name']
                and direct['ready'] == direct['status'] == 200 and direct['fixture'] is True
                and isinstance(direct['requestId'], str) and direct['requestId'],
                'Direct Backend evidence is missing or failed')
        expected.update(backendReady=True, backendUnchanged=True, directBackend=True)
    if scenario == 'S02':
        require(backend['readinessPath'] == backend_pod['readinessPath'] == '/readiness-missing'
                and backend_pod['ready'] is False and backend['ready'] == 0 and not backend['readyEndpoints']
                and shot['backendSelector'] == {'app': 'backend'}, 'Readiness fault mismatch')
        expected.update(apiUnchanged=True, currentBackend=True, backendReplaced=True, backendRunning=True,
                        backendReady=False, deploymentReadyReplicas=0, templateProbePath='/readiness-missing',
                        podProbePath='/readiness-missing', readyEndpoints=0, selector={'app': 'backend'})
    elif scenario == 'S03':
        require(shot['backendSelector'] == {'app': 'unavailable-backend'}
                and shot['backendSelectorMatches'] == shot['backendEndpointCount'] == 0
                and not backend['readyEndpoints'], 'Broken Service routing did not converge')
        expected.update(apiUnchanged=True, selector={'app': 'unavailable-backend'}, matchedPods=0, endpoints=0)
    elif scenario == 'S09':
        port, = shot['backendPorts']
        require(shot['backendSelector'] == {'app': 'backend'}
                and (port['name'], port['protocol'], port['port'], port['targetPort']) == ('http', 'TCP', 8080, 18080)
                and shot['backendEndpointPorts'] == [18080]
                and backend['readyEndpoints'] == [backend_pod['uid']], 'Service port fault did not converge')
        expected.update(apiUnchanged=True, selector={'app': 'backend'}, targetPort=18080, readyEndpointPorts=[18080])
    else:
        host = 'catalog-upstream-unavailable.incident-lab.svc.cluster.local'
        value = {'name': 'BACKEND_BASE_URL', 'value': f'http://{host}.:8080'}
        require(api['upstream'] == api_pod['upstream'] == value
                and host.split('.')[0] not in shot['serviceNames']
                and backend['readyEndpoints'] == [backend_pod['uid']], 'Effective API origin mismatch')
        expected.update(apiReplaced=True, templateUpstream=value, podUpstream=value, missingService=True)
    require(recorded == {key: dict(expected=value, observed=value, passed=True) for key, value in expected.items()},
            'Fault sample predicates do not match independently verified observations')


def verify_core_recovery(scenario, baseline, fault, recovery, result):
    affected = {'S02': 'backend', 'S03': None, 'S04': 'api', 'S09': None}[scenario]
    for name in ('api', 'backend'):
        original, = baseline['workloads'][name]['pods']
        restored, = recovery['workloads'][name]['pods']
        if name != affected:
            require(original['uid'] == restored['uid'] == result['finalPodUids'][name],
                    'Unaffected Pod identity changed during recovery')
    if affected:
        initial, = baseline['workloads'][affected]['pods']
        broken, = fault['workloads'][affected]['pods']
        restored, = recovery['workloads'][affected]['pods']
        field = 'readinessPath' if scenario == 'S02' else 'upstream'
        baseline_value = '/health/ready' if scenario == 'S02' else initial[field]
        require(restored[field] == initial[field] == baseline_value and restored['uid'] != broken['uid'],
                'Original Pod configuration or recovery rollout missing')
    if scenario == 'S03':
        require(recovery['backendSelector'] == baseline['backendSelector'] == {'app': 'backend'},
                'Service selector was not restored')
    if scenario == 'S09':
        require(recovery['backendPorts'] == baseline['backendPorts']
                and recovery['backendEndpointPorts'] == baseline['backendEndpointPorts'] == [8080]
                and recovery['backendSelector'] == baseline['backendSelector'], 'Service port or routing was not restored')


def verify_core_diagnostics(scenario, fault, index, instant):
    if scenario in ('S03', 'S09'):
        return
    if scenario == 'S02':
        backend_pod, = fault['workloads']['backend']['pods']
        require(any(e['uid'] == backend_pod['uid'] and e['reason'] == 'Unhealthy'
                    and e['reporter'] == 'kubelet' and e['readinessHttp404']
                    and instant(backend_pod, 'createdAt') <= instant(e) <= instant(fault, 'collectedAt')
                    for e in fault['events']), 'Required kubelet readiness event missing')
        decisive, predicate = 'probe_failure', 'readinessEvent'
    else:
        api_pod, = fault['workloads']['api']['pods']
        host = 'catalog-upstream-unavailable.incident-lab.svc.cluster.local'
        require(any(row.get('requestId') == fault['http']['requestId']
                    and row.get('service') == 'api' and row.get('operation') == 'backend_lookup'
                    and row.get('errorCategory') in ('dns', 'connection')
                    and str(row.get('upstreamHost', '')).rstrip('.') == host
                    and instant(fault) <= instant(row, 'timestamp') <= instant(fault, 'collectedAt')
                    for row in fault['logs'][api_pod['name']]['lines']),
                'Fresh correlated API upstream error missing')
        decisive, predicate = 'upstream_log', 'correlatedUpstreamFailure'
    entry = index[decisive]
    require(entry['runId'] == fault['runId'] and instant(entry) == instant(fault)
            and entry['evidence'] == 'evidence/fault.json'
            and entry['predicates'] == {predicate: dict(expected=True, observed=True, passed=True)},
            'Scenario-specific diagnostic record mismatch')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--confirm', required=True, action='store_true',
                        help='authorize disruptive scenario trials on the dedicated lab')
    parser.add_argument('--validations-only', action='store_true',
                        help='run exactly two validations, skipping the manual trial')
    parser.add_argument('--scenario', choices=REGISTRY, default='S01',
                        help='scenario to verify (default: S01)')
    args = parser.parse_args()
    commit = clean_commit()
    require(experiment('status')['state'] == 'IDLE', 'An experiment owns the lab')
    experiment('check')
    if not args.validations_only:
        manual_trial(args.scenario)
    for cycle in range(1, 3):
        require(clean_commit() == commit, 'Checkout changed')
        trial = experiment('validate', args.scenario)
        verify_record(trial, commit, args.scenario)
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
