"""Opt-in host acceptance during an approved controller-owned manual run."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
from urllib.parse import urlsplit
import json
from pathlib import Path
import select
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiment_controller.evidence import timestamp
from experiment_controller.scenarios import s09


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


@contextmanager
def collector():
    kube = ['kubectl', '--kubeconfig', str(Path.home() / '.local/state/kube-incident-agent/kubeconfig'),
            '--context', 'kind-kube-incident-agent', '-n', 'agent-system']
    # The operator opens the stream. All evidence API calls use the Pod's projected credential.
    proc = subprocess.Popen(kube + ['exec', '-i', 'deployment/incident-agent', '-c', 'reader',
                                    '--', 'dotnet', 'Reader.dll', 'collect'],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        def tool(tool, **args):
            proc.stdin.write(json.dumps([dict(tool=tool, **args)]) + '\n')
            proc.stdin.flush()
            require(select.select([proc.stdout], [], [], 30)[0], 'Reader response timed out')
            response = json.loads(proc.stdout.readline())
            require(isinstance(response, list) and len(response) == 1, 'Tool request rejected')
            return response[0]

        def read(operation, *, outcomes=('Success',), with_view=False, expected_uid=None, **args):
            view = tool(operation, **args)
            require(view['status'] in outcomes and not view['cursor'], f'{operation}: {view["status"]}')
            original = view
            if expected_uid is not None:
                require(view['targetIdentity']['uid'] == expected_uid, 'Named read returned a different Pod')
            rows = list(view['rows'])
            while view['nextOffset'] is not None:
                view = tool('get_evidence', evidenceId=view['evidenceId'], offset=view['nextOffset'])
                require(view['evidenceId'] == original['evidenceId'] and view['status'] == original['status'],
                        'Changed observation in historical detail')
                rows.extend(view['rows'])
            return (rows, original) if with_view else rows
        yield read
    finally:
        proc.stdin.close()
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            raise


def observed_window(view, since):
    start, end = timestamp(view['started']), timestamp(view['ended'])
    require(since <= start <= end <= timestamp(datetime.now(timezone.utc).isoformat()), 'Invalid observation window')
    return start, end


def in_window(value, begin, end):
    try:
        return begin <= timestamp(value) <= end
    except (TypeError, ValueError):
        return False


def ready_condition(pod, expected):
    conditions = [c.get('status') for c in pod.get('conditions') or [] if c.get('type') == 'Ready']
    return conditions == [expected]


def no_ready_endpoints(endpoints):
    # discovery.k8s.io/v1 defines nil ready as ready.
    return all((ep.get('conditions') or {}).get('ready') is False for ep in endpoints)


def readiness_event(event, identity, begin, end):
    stamp = ((event.get('series') or {}).get('lastObservedTime') or event.get('lastTimestamp')
             or event.get('eventTime') or (event.get('identity') or {}).get('creationTimestamp'))
    return (event.get('involvedUid') == identity['uid'] and event.get('involvedName') == identity['name']
            and event.get('involvedNamespace') == 'incident-lab' and event.get('involvedKind') == 'Pod'
            and event.get('reason') == 'Unhealthy' and event.get('reporter') == 'kubelet'
            and event.get('message') == 'Readiness probe failed: HTTP probe failed with statuscode: 404'
            and in_window(stamp, begin, end) and in_window(event.get('observedAt'), timestamp(stamp), timestamp(stamp)))


def failed_before_response(row):
    return (row.get('target', {}).get('freshConnection') is True and 'statusCode' in row
            and row['statusCode'] is None and row.get('failurePhase') == 'beforeResponse'
            and row.get('failureKind') in ('interrupted', 'transportError'))


def upstream_failure(fields, correlation, host, begin, end):
    return (bool(correlation) and fields.get('requestId') == correlation and fields.get('service') == 'api'
            and fields.get('operation') == 'backend_lookup' and fields.get('errorCategory') in ('dns', 'connection')
            and (fields.get('upstreamHost') or '').rstrip('.') == host
            and in_window(fields.get('timestamp'), begin, end))


def baseline():
    with collector() as read:
        pods = read('list_pods')
        require(all(p.get('ownership') == 'verified' for p in pods), 'Unverified baseline inventory')
        identities = {p['identity']['app']: p['identity']['uid'] for p in pods}
        require(len(pods) == 2 and set(identities) == {'api', 'backend'}, 'Expected both baseline Pods')
        return identities


def verify(scenario, since, original):
    with collector() as read:
        pods = read('list_pods')
        require(all(p.get('ownership') == 'verified' for p in pods), 'Unverified Pod inventory')
        api, = [p for p in pods if p['identity']['app'] == 'api']
        backend = [p for p in pods if p['identity']['app'] == 'backend']
        require(ready_condition(api, 'True'), 'API readiness')
        require((api['identity']['uid'] != original['api']) == (scenario == 'S04'), 'API Pod revision')
        (lookup,), lookup_view = read('probe_http', target='api', endpoint='item', with_view=True)
        lookup_start, _ = observed_window(lookup_view, since)
        require(lookup['statusCode'] == 502, 'API lookup symptom')
        if scenario != 'S01':
            require(lookup['body'] == {'code': 'UPSTREAM_UNAVAILABLE', 'requestId': lookup['target']['requestId']},
                    'API upstream error fixture')
        endpoint_rows = read('get_service_endpoints', name='backend')
        endpoints = [row for row in endpoint_rows if 'target' in row]
        require(sum(row['endpointCount'] for row in endpoint_rows if 'endpointCount' in row) == len(endpoints),
                'Incomplete EndpointSlice projection')
        if scenario not in ('S04', 'S09'):
            require(no_ready_endpoints(endpoints), 'Unexpected ready endpoint')
        if scenario == 'S01':
            deployment = read('get_deployment', name='backend')[0]
            require(deployment['desired'] == 0 and deployment['actual'] in (None, 0) and not backend
                    and deployment['observedGeneration'] is not None
                    and deployment['observedGeneration'] == deployment['identity']['generation'], 'Replica evidence')
            health, = read('probe_http', target='api', endpoint='ready')
            require(health['statusCode'] == 200, 'Local API readiness')
            return
        pod, = backend
        ident = pod['identity']
        require((ident['uid'] != original['backend']) == (scenario in ('S02', 'S05', 'S08')), 'Backend Pod revision')
        if scenario == 'S02':
            spec = read('get_pod', name=ident['name'], section='containers', expected_uid=ident['uid'])[0]
            require(pod['phase'] == 'Running' and ready_condition(pod, 'False') and
                    spec['readiness']['path'] == '/readiness-missing', 'Pod readiness configuration')
            events, event_view = read('get_events', podUid=ident['uid'], with_view=True)
            _, end = observed_window(event_view, since)
            begin = max(since, timestamp(ident['creationTimestamp']))
            require(any(readiness_event(e, ident, begin, end) for e in events), 'Fresh Pod readiness Event')
            return
        if scenario in ('S05', 'S08'):
            require(not ready_condition(pod, 'True'), 'Replacement Backend unexpectedly Ready')
            if scenario == 'S08':
                require(pod['phase'] == 'Pending' and not pod.get('nodeName'), 'Replacement unexpectedly scheduled')
            return
        require(ready_condition(pod, 'True'), 'Healthy Backend Pod')
        direct, = read('probe_http', target='backend-pod', endpoint='item', name=ident['name'], uid=ident['uid'],
                       expected_uid=ident['uid'])
        require(direct['statusCode'] == 200 and direct['body'] == {
            'id': 'item-1', 'name': 'Item One', 'priceCents': 1250, 'available': True}, 'Direct Backend fixture')
        if scenario in ('S03', 'S09'):
            service, = read('get_service', name='backend')
            if scenario == 'S03':
                require(service['appSelector'] == 'unavailable-backend' and service['selectorKeyCount'] == 1
                        and not endpoints, 'Selector and empty endpoints')
            else:
                require(service['appSelector'] == 'backend' and service['selectorKeyCount'] == 1
                        and service['ports'] == [{'name': 'http', 'port': s09.ORIGINAL, 'targetPort': str(s09.BROKEN)}],
                        'Backend Service ports')
                require(any((ep.get('conditions') or {}).get('ready') is True
                            and (ep.get('target') or {}).get('uid') == ident['uid'] for ep in endpoints),
                        'Ready EndpointSlice member should still match the original Backend Pod')
            (failure,), view = read('probe_http', target='backend', endpoint='item',
                                    outcomes=('Unavailable', 'Timeout'), with_view=True)
            observed_window(view, since)
            require(failed_before_response(failure) and service['identity']['uid']
                    and failure['target']['identity']['uid'] == service['identity']['uid']
                    and failure['target']['identity']['name'] == 'backend', 'Fresh Service connection failure')
        else:
            api_id = api['identity']
            spec = read('get_pod', name=api_id['name'], section='containers', expected_uid=api_id['uid'])[0]
            env, = [e for e in spec['environment'] if e['name'] == 'BACKEND_BASE_URL']
            origin = urlsplit(env['value'] or '')
            host = (origin.hostname or '').rstrip('.')
            require(env['source'] == 'literal' and origin.scheme == 'http' and origin.port == 8080
                    and host == 'catalog-upstream-unavailable.incident-lab.svc.cluster.local', 'Effective API origin')
            correlation = lookup['target']['requestId']
            for attempt in range(3):
                logs, view = read('get_container_logs', name=api_id['name'], uid=api_id['uid'], container='api',
                                  requestId=correlation, outcomes=('Success', 'Partial'), with_view=True,
                                  expected_uid=api_id['uid'])
                _, end = observed_window(view, since)
                if (logs and logs[0].get('attribution') == 'verified' and logs[0].get('previous') is False
                        and logs[0].get('container') == 'api' and logs[0].get('containerId')
                        and any(upstream_failure(row.get('fields', {}), correlation, host, lookup_start, end)
                                for row in logs[1:])):
                    break
                if attempt < 2:
                    time.sleep(1)
            else:
                raise RuntimeError('Missing correlated upstream failure')



if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scenario', choices=['baseline', 'S01', 'S02', 'S03', 'S04', 'S05', 'S08', 'S09'])
    parser.add_argument('--since', type=timestamp, help='UTC timestamp immediately before injection')
    parser.add_argument('--run')
    parser.add_argument('--original', type=json.loads)
    args = parser.parse_args()
    status = json.loads(subprocess.check_output(['scripts/experiment', 'status', '--json']))
    if args.scenario == 'baseline':
        require(status['state'] == 'IDLE' and status['data']['target'] == 'reachable', 'Expected idle dedicated cluster')
        print(json.dumps(baseline()))
        raise SystemExit(0)
    require(args.since and args.run and args.original, 'Expected original Pod identities, run ID and injection time')
    require(status['state'] == 'ACTIVE' and status['runId'] == args.run and status['data']['target'] == 'reachable',
            'Expected active controller run on the dedicated cluster')
    verify(args.scenario, args.since, args.original)
    print(f'{args.scenario} reader evidence passed for {args.run}')
