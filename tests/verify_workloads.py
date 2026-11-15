"""T02 healthy baseline checks. Storage mode also replaces the Backend Pod.

Uses only the Python standard library and the dedicated project kubeconfig.
No incident injection, credentials, or ground-truth management.
"""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid

STATE = Path(os.environ.get('XDG_STATE_HOME', Path.home() / '.local/state'))
K = ['kubectl', '--kubeconfig', str(STATE / 'kube-incident-agent/kubeconfig'),
     '--context', 'kind-kube-incident-agent', '--request-timeout=30s', '-n', 'incident-lab']


def kubectl(*args):
    return subprocess.check_output(K + list(args), text=True)


def resource(kind, name=None):
    return json.loads(kubectl('get', kind, *([name] if name else []), '-o', 'json'))


def request(url, path, status=200, method='GET', request_id=None):
    req = urllib.request.Request(url + path, method=method,
                                 headers={'X-Request-ID': request_id} if request_id else {})
    try:
        response = urllib.request.urlopen(req, timeout=10)
    except urllib.error.HTTPError as error:
        response = error
    with response:
        body = response.read()
        assert response.status == status, (path, response.status, body)
        if request_id:
            assert response.headers['X-Request-ID'] == request_id
        if body:
            assert response.headers.get_content_type() == 'application/json'
            return json.loads(body)


@contextmanager
def forward(service):
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    process = subprocess.Popen(K + ['port-forward', '--address=127.0.0.1',
                                   'svc/' + service, f'{port}:8080'],
                               stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    url = f'http://127.0.0.1:{port}'
    try:
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError(process.stderr.read())
            try:
                request(url, '/health/ready')
                break
            except (OSError, AssertionError):
                time.sleep(0.1)
        else:
            raise TimeoutError('port-forward readiness timed out')
        yield url
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        process.stderr.close()


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else 'base'
    assert mode in ('base', 'storage')
    for service, node in [('api', 'kube-incident-agent-worker'), ('backend', 'kube-incident-agent-worker2')]:
        kubectl('rollout', 'status', 'deployment/' + service, '--timeout=180s')
        deploy = resource('deployment', service)
        assert deploy['spec']['replicas'] == deploy['status']['readyReplicas'] == 1
        pod_spec = deploy['spec']['template']['spec']
        assert pod_spec['automountServiceAccountToken'] is False
        assert pod_spec['securityContext'] == {
            'runAsNonRoot': True, 'runAsUser': 1654, 'runAsGroup': 1654,
            'seccompProfile': {'type': 'RuntimeDefault'}, **({'fsGroup': 1654} if mode == 'storage' and service == 'backend' else {})}
        container = pod_spec['containers'][0]
        assert container['securityContext'] == {'allowPrivilegeEscalation': False,
                'readOnlyRootFilesystem': True, 'capabilities': {'drop': ['ALL']}}
        assert container['resources'] == {'requests': {'cpu': '100m', 'memory': '128Mi'},
                                          'limits': {'cpu': '500m', 'memory': '256Mi'}}
        assert container['imagePullPolicy'] == 'Never'
        assert ':t02-' in container['image']
        for probe, path in [('livenessProbe', '/health/live'), ('readinessProbe', '/health/ready')]:
            assert container[probe]['httpGet'] == {'path': path, 'port': 8080, 'scheme': 'HTTP'}
        pods = resource('pods')['items']
        selected = [pod for pod in pods if pod['metadata']['labels'].get('app') == service and not pod['metadata'].get('deletionTimestamp')]
        assert len(selected) == 1
        pod = selected[0]
        assert pod['spec']['nodeName'] == node
        assert all(s['ready'] and s['restartCount'] == 0 for s in pod['status']['containerStatuses'])
        print(service, pod['metadata']['name'], node, pod['status']['containerStatuses'][0]['imageID'])
        svc = resource('service', service)['spec']
        assert svc['type'] == 'ClusterIP' and svc['selector'] == {'app': service}
        assert svc['ports'][0]['port'] == svc['ports'][0]['targetPort'] == 8080
        slices = json.loads(kubectl('get', 'endpointslices', '-l', 'kubernetes.io/service-name=' + service, '-o', 'json'))['items']
        endpoints = [e for s in slices for e in s.get('endpoints', [])]
        assert len(endpoints) == 1 and endpoints[0]['conditions']['ready'] is True
        assert all(p['port'] == 8080 for s in slices for p in s['ports'])

    correlation = 'smoke-' + uuid.uuid4().hex
    with forward('api') as api, forward('backend') as backend:
        for url in (api, backend):
            request(url, '/health/live')
            request(url, '/health/ready')
        for item_id, name, price, available in [('item-1', 'Item One', 1250, True), ('item-2', 'Item Two', 2500, False)]:
            assert request(api, '/v1/items/' + item_id, request_id=correlation) == {
                'itemId': item_id, 'displayName': name, 'priceCents': price, 'available': available}
            assert request(backend, '/internal/v1/items/' + item_id) == {
                'id': item_id, 'name': name, 'priceCents': price, 'available': available}
        for url, prefix in [(api, '/v1/items/'), (backend, '/internal/v1/items/')]:
            for item_id, status, code in [('invalid', 400, 'INVALID_ITEM_ID'), ('item-999', 404, 'ITEM_NOT_FOUND')]:
                assert request(url, prefix + item_id, status)['code'] == code
        if mode == 'storage':
            claim = resource('pvc', 'backend-data')
            assert claim['status']['phase'] == 'Bound'
            assert claim['spec']['storageClassName'] == 'standard'
            assert claim['spec']['accessModes'] == ['ReadWriteOnce']
            assert claim['spec']['volumeMode'] == 'Filesystem'
            storage_class = resource('storageclass', 'standard')
            assert storage_class['provisioner'] == 'rancher.io/local-path'
            assert storage_class['volumeBindingMode'] == 'WaitForFirstConsumer'
            volume = resource('pv', claim['spec']['volumeName'])
            terms = volume['spec']['nodeAffinity']['required']['nodeSelectorTerms']
            assert any(e['key'] == 'kubernetes.io/hostname' and e['operator'] == 'In'
                       and e['values'] == ['kube-incident-agent-worker2']
                       for term in terms for e in term['matchExpressions'])
            deployment = resource('deployment', 'backend')['spec']
            assert deployment['strategy']['type'] == 'Recreate'
            template = deployment['template']['spec']
            assert template['containers'][0]['env'] == [{'name': 'STORAGE_DIR', 'value': '/data'}]
            assert template['containers'][0]['volumeMounts'] == [{'name': 'data', 'mountPath': '/data'}]
            assert template['volumes'] == [{'name': 'data', 'persistentVolumeClaim': {'claimName': 'backend-data'}}]
            print('PVC:', claim['metadata']['uid'], 'PV:', claim['spec']['volumeName'])
            request(backend, '/internal/v1/storage/checkpoint', 204, 'PUT')
            request(backend, '/internal/v1/storage/checkpoint', 204, 'PUT')
            assert request(backend, '/internal/v1/storage/checkpoint') == {'value': 'checkpoint-v1'}
        else:
            request(backend, '/internal/v1/storage/checkpoint', 404)
            request(backend, '/internal/v1/storage/checkpoint', 404, 'PUT')
            assert not resource('pvc')['items'], 'Stateless baseline has a leftover PVC'
            spec = resource('deployment', 'backend')['spec']['template']['spec']
            assert not spec.get('volumes') and not spec['containers'][0].get('volumeMounts')
            assert not spec['containers'][0].get('env')

    if mode == 'storage':
        pods = resource('pods')['items']
        old = next(p for p in pods if p['metadata']['labels'].get('app') == 'backend')
        kubectl('delete', 'pod', old['metadata']['name'], '--wait=true', '--timeout=180s')
        kubectl('rollout', 'status', 'deployment/backend', '--timeout=180s')
        new = next(p for p in resource('pods')['items'] if p['metadata']['labels'].get('app') == 'backend')
        assert new['metadata']['uid'] != old['metadata']['uid']
        assert resource('pvc', 'backend-data')['metadata']['uid'] == claim['metadata']['uid']
        with forward('backend') as backend:
            assert request(backend, '/internal/v1/storage/checkpoint') == {'value': 'checkpoint-v1'}
        with forward('api') as api:
            request(api, '/v1/items/item-1', request_id=correlation)
        print('Persistence across Pod replacement:', old['metadata']['name'], '->', new['metadata']['name'])

    deadline = time.monotonic() + 10
    while True:
        logs = {s: kubectl('logs', 'deployment/' + s, '--tail=200') for s in ('api', 'backend')}
        if all(correlation in log for log in logs.values()):
            break
        if time.monotonic() >= deadline:
            raise AssertionError('Correlation missing from service logs')
        time.sleep(0.1)
    for service, log in logs.items():
        records = [json.loads(line) for line in log.splitlines() if correlation in line]
        assert all(r['service'] == service and r['requestId'] == correlation and 'durationMs' in r for r in records)
    print(f'PASS: {mode} contracts, health, placement, security, endpoints and correlation; requestId={correlation}')


if __name__ == '__main__':
    main()
