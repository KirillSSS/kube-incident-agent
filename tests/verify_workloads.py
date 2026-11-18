"""T02 healthy baseline checks. Storage mode also replaces the Backend Pod.

Uses only the Python standard library and the dedicated project kubeconfig.
No incident injection, credentials, or ground-truth management.
"""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid

STATE = Path(os.environ.get('XDG_STATE_HOME', Path.home() / '.local/state'))
ROOT = Path(__file__).resolve().parents[1]
K = ['kubectl', '--kubeconfig', str(STATE / 'kube-incident-agent/kubeconfig'),
     '--context', 'kind-kube-incident-agent', '--request-timeout=30s', '-n', 'incident-lab']


def kubectl(*args):
    return subprocess.check_output(K + list(args), text=True)


def resource(kind, name=None):
    return json.loads(kubectl('get', kind, *([name] if name else []), '-o', 'json'))


def expected_build(root=ROOT):
    """Reuse the builder's hash and its existing image record; never infer from health."""
    current = subprocess.check_output(['bash', str(root / 'scripts/workloads.sh'), 'source-id'],
                                      cwd=root, text=True).strip()
    recorded = (root / '.workloads/build-id').read_text().strip()
    if not re.fullmatch('[a-f0-9]{64}', recorded) or current != recorded:
        raise AssertionError('Workload sources differ from the build record; build, load and deploy before verification.')
    images = {}
    for line in (root / '.workloads/image-identities.txt').read_text().splitlines():
        refs, image_id = line.rsplit(None, 1)
        if not re.fullmatch('sha256:[a-f0-9]{64}', image_id):
            raise AssertionError('Invalid Docker image ID in the build record')
        # Also read historical records produced by docker's {{.RepoTags}} format.
        for ref in refs.strip('[]').split():
            if ref in images:
                raise AssertionError('Duplicate image reference in the build record')
            images[ref] = image_id
    expected = {s: f'kube-incident-{s}:t02-{recorded}' for s in ('api', 'backend')}
    if not all(ref in images for ref in expected.values()):
        raise AssertionError('Image record does not contain both images for the expected build')
    print('Expected source build:', recorded)
    return {s: (ref, images[ref]) for s, ref in expected.items()}


def owned_by(obj, kind, uid):
    return any(o.get('kind') == kind and o.get('uid') == uid and o.get('controller') is True
               for o in obj['metadata'].get('ownerReferences', []))


def workload_pods(deployment, replica_sets, pods):
    owners = {rs['metadata']['uid'] for rs in replica_sets
              if owned_by(rs, 'Deployment', deployment['metadata']['uid'])}
    return [p for p in pods if any(owned_by(p, 'ReplicaSet', uid) for uid in owners)]


def verify_image(service, deployment, pod, expected):
    ref, image_id = expected
    for spec in (deployment['spec']['template']['spec'], pod['spec']):
        containers = [c for c in spec['containers'] if c['name'] == service]
        if len(containers) != 1 or containers[0]['image'] != ref:
            configured = [c['image'] for c in containers]
            raise AssertionError(f'{service}: configured image {configured} does not match expected build {ref}')
    node = pod['spec']['nodeName']
    if node not in ('kube-incident-agent-worker', 'kube-incident-agent-worker2'):
        raise AssertionError(f'Unexpected workload node: {node}')
    status = next(s for s in pod['status']['containerStatuses'] if s['name'] == service)
    runtime = status.get('imageID', '')
    if not runtime:
        raise AssertionError(f'{service}: runtime image ID is missing')
    # CRI's id is the Docker config ID in the pinned kind/containerd environment.
    # Pod imageID may instead be a repoDigest: validate that relationship explicitly.
    cri = json.loads(subprocess.check_output(
        ['docker', 'exec', node, 'crictl', 'inspecti', ref], text=True, timeout=30))['status']
    digests = {value.rsplit('@', 1)[-1].removeprefix('containerd://').removeprefix('docker://')
               .removeprefix('docker-pullable://')
               for value in [cri['id'], *cri.get('repoDigests', [])]}
    observed = runtime.rsplit('@', 1)[-1].removeprefix('containerd://').removeprefix('docker://').removeprefix('docker-pullable://')
    if cri['id'] != image_id or observed not in digests:
        raise AssertionError(f'{service}: runtime image differs from recorded Docker image {image_id}; observed {runtime}')
    print(service, 'configured:', ref, 'Docker config:', image_id, 'runtime:', runtime)


def wait_replacement(deployment, old_uid, expected_image, timeout=180):
    deadline = time.monotonic() + timeout
    last = []
    while True:
        pods = resource('pods')['items']
        replicas = resource('replicasets')['items']
        selected = [p for p in workload_pods(deployment, replicas, pods)
                    if p['metadata']['uid'] != old_uid and not p['metadata'].get('deletionTimestamp')]
        last = [(p['metadata']['name'], p.get('status', {}).get('phase')) for p in selected]
        if old_uid not in {p['metadata']['uid'] for p in pods} and len(selected) == 1:
            pod = selected[0]
            statuses = pod.get('status', {}).get('containerStatuses', [])
            ready = any(c['type'] == 'Ready' and c['status'] == 'True'
                        for c in pod.get('status', {}).get('conditions', []))
            if (pod.get('status', {}).get('phase') == 'Running' and ready and statuses
                    and all(s['ready'] and 'running' in s.get('state', {}) for s in statuses)
                    and any(c['name'] == 'backend' and c['image'] == expected_image for c in pod['spec']['containers'])):
                return pod
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError(f'Backend replacement did not become Ready; last candidates: {last}')
        time.sleep(min(0.25, remaining))


def request(url, path, status=200, method='GET', request_id=None, timeout=5):
    req = urllib.request.Request(url + path, method=method,
                                 headers={'X-Request-ID': request_id} if request_id else {})
    try:
        response = urllib.request.urlopen(req, timeout=timeout)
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
def forward(service, pod_name=None):
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    process = subprocess.Popen(K + ['port-forward', '--address=127.0.0.1',
                                   ('pod/' + pod_name) if pod_name else ('svc/' + service), f'{port}:8080'],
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


def verify_routing(service, spec, slices, pod_uid):
    if spec.get('publishNotReadyAddresses', False) is not False:
        raise AssertionError(f'{service} publishes unready addresses')
    endpoints = [e for s in slices for e in (s.get('endpoints') or [])]
    assert len(endpoints) == 1 and (endpoints[0].get('conditions') or {}).get('ready') is not False
    assert endpoints[0]['targetRef']['uid'] == pod_uid
    for group in slices:
        if group.get('endpoints'):
            assert [p['port'] for p in (group.get('ports') or [])] == [8080]


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else 'base'
    assert mode in ('base', 'storage')
    expected = expected_build()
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
        for probe, path in [('livenessProbe', '/health/live'), ('readinessProbe', '/health/ready')]:
            assert container[probe]['httpGet'] == {'path': path, 'port': 8080, 'scheme': 'HTTP'}
        pods = resource('pods')['items']
        selected = [pod for pod in workload_pods(deploy, resource('replicasets')['items'], pods)
                    if not pod['metadata'].get('deletionTimestamp')]
        assert len(selected) == 1
        pod = selected[0]
        assert pod['spec']['nodeName'] == node
        assert all(s['ready'] and s['restartCount'] == 0 for s in pod['status']['containerStatuses'])
        verify_image(service, deploy, pod, expected[service])
        print(service, pod['metadata']['name'], node, pod['status']['containerStatuses'][0]['imageID'])
        svc = resource('service', service)['spec']
        assert svc['type'] == 'ClusterIP' and svc['selector'] == {'app': service}
        assert svc['ports'][0]['port'] == svc['ports'][0]['targetPort'] == 8080
        slices = json.loads(kubectl('get', 'endpointslices', '-l', 'kubernetes.io/service-name=' + service, '-o', 'json'))['items']
        verify_routing(service, svc, slices, pod['metadata']['uid'])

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
        deployment = resource('deployment', 'backend')
        old, = [p for p in workload_pods(deployment, resource('replicasets')['items'], resource('pods')['items'])
                if not p['metadata'].get('deletionTimestamp')]
        kubectl('delete', 'pod', old['metadata']['name'], '--wait=true', '--timeout=180s')
        new = wait_replacement(deployment, old['metadata']['uid'], expected['backend'][0])
        verify_image('backend', deployment, new, expected['backend'])
        assert resource('pvc', 'backend-data')['metadata']['uid'] == claim['metadata']['uid']
        with forward('backend', pod_name=new['metadata']['name']) as backend:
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


def probe():
    """One independent correlated readiness and business measurement for T03."""
    correlation = uuid.uuid4().hex
    with forward('api') as api:
        request(api, '/health/ready')
        req = urllib.request.Request(api + '/v1/items/item-1', headers={'X-Request-ID': correlation})
        try:
            response = urllib.request.urlopen(req, timeout=5)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            body = json.loads(response.read(4097))
            assert response.headers['X-Request-ID'] == correlation
            # Only expected fixture fields and recognized error codes enter private evidence.
            fixture = {'itemId': 'item-1', 'displayName': 'Item One', 'priceCents': 1250, 'available': True}
            print(json.dumps(dict(ready=200, status=response.status, requestId=correlation,
                                  fixture=body == fixture, code=body.get('code') if body.get('code')
                                  in ('UPSTREAM_UNAVAILABLE', 'UPSTREAM_TIMEOUT', 'UPSTREAM_ERROR') else None)))


def probe_backend(pod_name):
    """Measure Backend independently of its Service selector."""
    correlation = uuid.uuid4().hex
    with forward('backend', pod_name=pod_name) as backend:
        request(backend, '/health/ready')
        body = request(backend, '/internal/v1/items/item-1', request_id=correlation)
    fixture = {'id': 'item-1', 'name': 'Item One', 'priceCents': 1250, 'available': True}
    print(json.dumps(dict(pod=pod_name, ready=200, status=200, fixture=body == fixture,
                          requestId=correlation)))


if __name__ == '__main__':
    if sys.argv[1:] == ['probe']:
        probe()
    elif len(sys.argv) == 3 and sys.argv[1] == 'probe-backend':
        probe_backend(sys.argv[2])
    else:
        main()
