"""Bounded commands, target authentication and independent baseline measurements."""
import hashlib
import json
import os
import signal
import subprocess
import sys
import time

from .store import ROOT, STATE, now

NAME = 'kube-incident-agent'
CONTEXT = 'kind-' + NAME
NS = 'incident-lab'
UPSTREAM = 'BACKEND_BASE_URL'
PROBE_PATH = '/spec/template/spec/containers/0/readinessProbe/httpGet/path'
API_ENV = '/spec/template/spec/containers/0/env/0'
BACKEND_COMMAND = '/spec/template/spec/containers/0/command'
BACKEND_HOSTNAME = '/spec/template/spec/nodeSelector/kubernetes.io~1hostname'
K = ['kubectl', '--kubeconfig', str(STATE / 'kubeconfig'), '--context', CONTEXT,
     '--request-timeout=30s', '-n', NS]


def contains(actual, intended):
    """Kubernetes defaults fields. Check declared values including ordered lists."""
    if isinstance(intended, dict):
        return isinstance(actual, dict) and all(k in actual and contains(actual[k], v)
                                                for k, v in intended.items())
    if isinstance(intended, list):
        return isinstance(actual, list) and len(actual) == len(intended) and all(
            contains(a, b) for a, b in zip(actual, intended))
    return actual == intended


def workload_fields(name, spec):
    container = next((c for c in spec['containers'] if c['name'] == name), {})
    if name == 'backend':
        return {'readinessPath': container.get('readinessProbe', {}).get('httpGet', {}).get('path')}
    return {'upstream': next((e for e in container.get('env', []) if e['name'] == UPSTREAM), None)}


class Cluster:
    def __init__(self, config, verbose=False):
        self.config = config
        self.verbose = verbose
        self.phase('verify')

    def phase(self, name):
        self.end = time.monotonic() + self.config[name + '_timeout_seconds']

    def remaining(self):
        left = self.end - time.monotonic()
        if left <= 0:
            raise TimeoutError('phase deadline expired')
        return left

    def pause(self):
        time.sleep(min(self.remaining(), self.config['poll_interval_seconds']))

    def run(self, args, stdin=None):
        timeout = min(self.remaining(), self.config['command_timeout_seconds'])
        started = time.monotonic()
        env = {k: os.environ[k] for k in ('PATH', 'HOME', 'USER', 'LANG', 'XDG_RUNTIME_DIR')
               if k in os.environ}
        env.update(XDG_STATE_HOME=str(STATE.parent), KIND_EXPERIMENTAL_PROVIDER='docker')
        proc = subprocess.Popen(args, cwd=ROOT, env=env, stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, start_new_session=True)
        try:
            out, err = proc.communicate(stdin, timeout=timeout)
        except BaseException as exc:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.communicate()
            if isinstance(exc, subprocess.TimeoutExpired):
                raise TimeoutError(f'{args[0]} exceeded its command budget') from None
            raise
        if self.verbose:
            print(f'{args[0]} exit={proc.returncode} elapsed={time.monotonic()-started:.2f}s',
                  file=sys.stderr)
        if proc.returncode:
            reason = 'command failed'
            if args[:2] == ['bash', 'scripts/workloads.sh'] and 'configured image' in err:
                reason = 'deployed image differs from the current build'
            raise RuntimeError(f'{args[0]} {args[-2] if args[0] == "bash" else ""}: {reason} (exit {proc.returncode})')
        return out

    def get(self, resource, *args):
        return json.loads(self.run(K + ['get', resource, *args, '-o', 'json']))

    def guard(self, expected=None):
        # Read only the selected cluster descriptor. Never persist credential material.
        local = self.run(['kind', 'get', 'kubeconfig', '--name', NAME])
        view = ['config', 'view', '--raw', '--minify', '-o', 'json']
        context = self.run(['kubectl', '--kubeconfig', str(STATE / 'kubeconfig'),
                            'config', 'current-context']).strip()
        if context != CONTEXT:
            raise ValueError('Dedicated kubeconfig context mismatch')
        actual = json.loads(self.run(K + view))
        known = json.loads(self.run(['kubectl', '--kubeconfig=/dev/stdin', '--context',
                                     CONTEXT, *view], local))
        a = actual['clusters'][0]['cluster']
        b = known['clusters'][0]['cluster']
        if (not b.get('certificate-authority-data') or not b.get('server')
                or a != b or actual['contexts'] != known['contexts']):
            raise ValueError('Dedicated target endpoint, context or CA mismatch')
        ids = {name: self.get('namespace', name)['metadata']['uid'] for name in ('kube-system', NS)}
        for kind, name in [('deployment', 'backend'), ('deployment', 'api'), ('service', 'backend'),
                           ('service', 'api'), ('configmap', 'api-config')]:
            ids[kind + '/' + name] = self.get(kind, name)['metadata']['uid']
        if expected is not None and ids != expected:
            raise ValueError('Cluster instance or managed resource identity changed')
        return ids

    def canonical(self):
        build = (ROOT / '.workloads/build-id').read_text().strip()
        rendered = self.run(K + ['kustomize', 'infra/workloads/base']).replace(
            ':build-required', ':t02-' + build)
        stream = self.run(K + ['create', '--dry-run=client', '--validate=false',
                               '-f', '-', '-o', 'json'], rendered).strip()
        while stream:
            obj, end = json.JSONDecoder().raw_decode(stream)
            stream = stream[end:].strip()
            kind, name = obj['kind'], obj['metadata']['name']
            actual = self.get(kind, name)
            if kind == 'Namespace' and not contains(actual['metadata']['labels'], obj['metadata']['labels']):
                raise ValueError('Namespace labels differ from base')
            if kind == 'Service' and actual['spec'].get('publishNotReadyAddresses', False) is not False:
                raise ValueError(f'Service/{name} publishes unready addresses')
            if kind == 'Deployment':
                intended = obj['spec']['template']['spec']
                live = actual['spec']['template']['spec']
                for key in ('nodeSelector', 'volumes', 'initContainers', 'affinity', 'hostNetwork'):
                    if intended.get(key) != live.get(key):
                        raise ValueError(f'Deployment/{name} unexpected {key}')
                for key in ('args', 'command', 'env', 'envFrom', 'volumeMounts'):
                    if intended['containers'][0].get(key) != live['containers'][0].get(key):
                        raise ValueError(f'Deployment/{name} unexpected container {key}')
            if not contains(actual, {
                    key: obj[key] for key in ('spec',) if key in obj}):
                raise ValueError(f'{kind}/{name} differs from rendered base')
            if kind == 'ConfigMap' and obj['data'] != actual['data']:
                raise ValueError('Unexpected configuration in api-config')
        return hashlib.sha256(rendered.encode()).hexdigest()

    def baseline(self):
        digest = self.canonical()
        self.run(['bash', 'scripts/cluster.sh', 'check'])
        smoke = self.run(['bash', 'scripts/workloads.sh', 'verify', 'base'])
        return dict(renderedSha256=digest, checks=['T01 cluster check', 'T02 verify base'],
                    smoke=smoke.strip().splitlines()[-1], time=now())

    def snapshot(self):
        deployments = self.get('deployments')['items']
        pods = self.get('pods')['items']
        slices = self.get('endpointslices')['items']
        sets = self.get('replicasets')['items']
        records = {}
        for d in deployments:
            name = d['metadata']['name']
            if name not in ('api', 'backend'):
                continue
            uid = d['metadata']['uid']
            owners = {rs['metadata']['uid'] for rs in sets if any(
                r['uid'] == uid and r.get('controller') is True
                for r in rs['metadata'].get('ownerReferences', []))}
            members = [p for p in pods if p['metadata'].get('labels', {}).get('app') == name
                       or any(r['uid'] in owners for r in p['metadata'].get('ownerReferences', []))]
            records[name] = dict(uid=uid, resourceVersion=d['metadata']['resourceVersion'], desired=d['spec']['replicas'],
                generation=d['metadata']['generation'], observed=d['status'].get('observedGeneration'),
                actual=d['status'].get('replicas', 0), updated=d['status'].get('updatedReplicas', 0),
                **workload_fields(name, d['spec'].get('template', {}).get('spec', {'containers': []})), ready=d['status'].get('readyReplicas', 0),
                pods=[dict(name=p['metadata']['name'], uid=p['metadata']['uid'],
                           revision=p['metadata'].get('labels', {}).get('pod-template-hash'),
                           owned=any(r['uid'] in owners and r.get('controller') is True
                                     for r in p['metadata'].get('ownerReferences', [])),
                           terminating=bool(p['metadata'].get('deletionTimestamp')),
                           createdAt=p['metadata'].get('creationTimestamp'),
                           running=any(s['name'] == name and 'running' in s.get('state', {})
                                       for s in p.get('status', {}).get('containerStatuses', [])),
                           **workload_fields(name, p['spec']),
                           owners=[owner['uid'] for owner in p['metadata'].get('ownerReferences', [])],
                           restarts=sum(s['restartCount'] for s in p.get('status', {}).get('containerStatuses', [])),
                           node=p['spec'].get('nodeName'), phase=p.get('status', {}).get('phase'),
                           ready=any(c['type']=='Ready' and c['status']=='True'
                                     for c in p.get('status', {}).get('conditions', [])),
                           images=[s.get('imageID') for s in p.get('status', {}).get('containerStatuses', [])])
                      for p in members],
                readyEndpoints=[e.get('targetRef', {}).get('uid') for s in slices
                    if s['metadata']['labels'].get('kubernetes.io/service-name') == name
                    for e in (s.get('endpoints') or []) if (e.get('conditions') or {}).get('ready') is not False])
        services = self.get('services')['items']
        backend = next((svc for svc in services if svc['metadata']['name'] == 'backend'), {})
        return dict(time=now(), workloads=records, backendServiceUid=backend.get('metadata', {}).get('uid'),
                    backendSelector=backend.get('spec', {}).get('selector'),
                    backendPorts=backend.get('spec', {}).get('ports'),
                    backendEndpointPorts=[port.get('port') for s in slices
                        if s['metadata']['labels'].get('kubernetes.io/service-name') == 'backend'
                        and any((ep.get('conditions') or {}).get('ready') is True
                                for ep in s.get('endpoints') or [])
                        for port in s.get('ports') or [] if port.get('name') == 'http'],
                    serviceNames=[svc['metadata']['name'] for svc in services],
                    podAppLabels=[p['metadata'].get('labels', {}).get('app') for p in pods],
                    backendEndpointCount=sum(len(s.get('endpoints') or []) for s in slices
                                             if s['metadata']['labels'].get('kubernetes.io/service-name') == 'backend'),
                    backendSelectorMatches=sum(
                        bool(backend.get('spec', {}).get('selector')) and all(
                            p['metadata'].get('labels', {}).get(k) == v
                            for k, v in backend['spec']['selector'].items()) for p in pods))

    def probe(self, backend_pod=None):
        args = ['probe-backend', backend_pod] if backend_pod else ['probe']
        return json.loads(self.run([sys.executable, 'tests/verify_workloads.py', *args]))

    def change_fields(self, resource, uid, version, changes, guards):
        allowed = {
            'deployment/backend': {'/spec/replicas', PROBE_PATH, BACKEND_COMMAND, BACKEND_HOSTNAME},
            'service/backend': {'/spec/selector', '/spec/ports/0/targetPort'},
            'deployment/api': {API_ENV},
        }
        if not changes or any(path not in allowed.get(resource, ()) for path, _, _ in changes):
            raise ValueError('Unexpected mutation target')
        tests = [('/metadata/uid', uid), ('/metadata/resourceVersion', version), *guards]
        tests += [(path, old) for path, old, _ in changes if path != BACKEND_COMMAND or old is not None]
        patch = [dict(op='test', path=path, value=value) for path, value in tests]
        for path, old, new in changes:
            if path == BACKEND_COMMAND and new is None:
                patch.append(dict(op='remove', path=path))
            else:
                op = 'add' if path == BACKEND_COMMAND and old is None else 'replace'
                patch.append(dict(op=op, path=path, value=new))
        self.run(K + ['patch', resource, '--type=json', '-p', json.dumps(patch)])

    def patch(self, uid, old, new, version):
        self.change_fields('deployment/backend', uid, version, [('/spec/replicas', old, new)], ())
