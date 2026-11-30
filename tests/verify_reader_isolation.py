"""Inspect the admitted reader Pod and its filesystem with the guarded operator identity."""
import argparse
import json
from pathlib import Path
import subprocess

from verify_workloads import verify_image


def require(ok, reason):
    if not ok:
        raise SystemExit(reason)


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--expected-image-id', required=True, help='Reviewed Docker image config ID')
args = parser.parse_args()
state = json.loads(subprocess.check_output(['scripts/experiment', 'status', '--json']))
require(state['state'] == 'IDLE' and state['data']['target'] == 'reachable', 'Expected an idle dedicated cluster')
kubectl = ['kubectl', '--kubeconfig', str(Path.home() / '.local/state/kube-incident-agent/kubeconfig'),
           '--context', 'kind-kube-incident-agent', '--request-timeout=15s', '-n', 'agent-system']
pod, = json.loads(subprocess.check_output(kubectl + ['get', 'pods', '-l', 'app=incident-agent', '-o', 'json']))['items']
deployment = json.loads(subprocess.check_output(kubectl + ['get', 'deployment/incident-agent', '-o', 'json']))
verify_image('reader', deployment, pod, ('kube-incident-reader:t04', args.expected_image_id))
spec = pod['spec']
require(spec['serviceAccountName'] == 'incident-agent-reader' and not spec.get('hostPID')
        and not spec.get('hostIPC') and not spec.get('hostNetwork'), 'Unexpected identity or host access')
require(not spec.get('initContainers') and not spec.get('ephemeralContainers'), 'Unexpected additional container')
reader, = spec['containers']
require(not reader.get('envFrom') and not reader.get('env'), 'Unexpected injected environment')
volumes = {v['name']: v for v in spec['volumes']}
mounts = {m['mountPath']: volumes[m['name']] for m in reader['volumeMounts']}
sa_dir = '/var/run/secrets/kubernetes.io/serviceaccount'
require(set(mounts) == {sa_dir, '/evidence'} and 'emptyDir' in mounts['/evidence'], 'Unexpected mount')
sources = mounts[sa_dir]['projected']['sources']
require(all(set(s) in ({'serviceAccountToken'}, {'downwardAPI'}, {'configMap'}) and
            ('configMap' not in s or s['configMap']['name'] == 'kube-root-ca.crt') for s in sources),
        'Unexpected credential projection')
security = reader['securityContext']
require(security['readOnlyRootFilesystem'] and not security['allowPrivilegeEscalation']
        and security['capabilities']['drop'] == ['ALL'] and not security.get('privileged'), 'Unexpected privileges')
private = Path.home() / '.local/state/kube-incident-agent'
for path in [private, Path.cwd(), '/app/experiment_controller', '/app/tests', '/root/.kube/config']:
    subprocess.run(kubectl + ['exec', pod['metadata']['name'], '--', 'test', '!', '-e', str(path)], check=True)
print('Live reader identity, mounts, process privileges and private path isolation passed.')
