"""Inspect the admitted reader Pod and its filesystem with the guarded operator identity."""
import argparse
import json
from pathlib import Path
import subprocess

from verify_workloads import verify_image


def require(ok, reason):
    if not ok:
        raise SystemExit(reason)


def verify_spec(spec, investigator):
    require(spec['serviceAccountName'] == 'incident-agent-reader' and not spec.get('hostPID')
            and not spec.get('hostIPC') and not spec.get('hostNetwork'), 'Unexpected identity or host access')
    require(not spec.get('initContainers') and not spec.get('ephemeralContainers'), 'Unexpected additional container')
    reader, = spec['containers']
    pod_security = spec['securityContext']
    effective = {**pod_security, **reader['securityContext']}
    require(pod_security.get('fsGroup') == 1654 and effective.get('runAsUser') == 1654
            and effective.get('runAsGroup') == 1654 and effective.get('runAsNonRoot') is True
            and effective.get('seccompProfile') == {'type': 'RuntimeDefault'}, 'Unexpected effective process identity or seccomp')
    require(not reader.get('envFrom') and not reader.get('env'), 'Unexpected injected environment')
    volumes = {v['name']: v for v in spec['volumes']}
    mount_specs = {m['mountPath']: m for m in reader['volumeMounts']}
    require(len(mount_specs) == len(reader['volumeMounts']), 'Duplicate mount paths')
    mounts = {path: volumes[m['name']] for path, m in mount_specs.items()}
    sa_dir = '/var/run/secrets/kubernetes.io/serviceaccount'
    if investigator:
        secret = mounts.pop('/run/groq', {}).get('secret', {})
        mount = mount_specs.get('/run/groq', {})
        require(secret.get('secretName') == 'incident-agent-groq' and secret.get('defaultMode') == 0o440
                and secret.get('items') == [{'key': 'key', 'path': 'key'}]
                and not secret.get('optional') and mount.get('readOnly') is True
                and not mount.get('subPath') and not mount.get('subPathExpr'),
                'Unexpected provider credential projection')
    require(set(mounts) == {sa_dir, '/evidence'} and mounts['/evidence'].get('emptyDir') == {'sizeLimit': '64Mi'}, 'Unexpected mount')
    sources = mounts[sa_dir]['projected']['sources']
    require(all(set(s) in ({'serviceAccountToken'}, {'downwardAPI'}, {'configMap'}) and
                ('configMap' not in s or s['configMap']['name'] == 'kube-root-ca.crt') for s in sources),
            'Unexpected credential projection')
    security = reader['securityContext']
    require(security['readOnlyRootFilesystem'] and not security['allowPrivilegeEscalation']
            and security['capabilities']['drop'] == ['ALL'] and not security['capabilities'].get('add') and not security.get('privileged'), 'Unexpected privileges')


def verify_process(status):
    fields = dict(line.split(':', 1) for line in status.splitlines() if ':' in line)
    require(all(fields[k].split() == ['1654'] * 4 for k in ('Uid', 'Gid')), 'Unexpected PID 1 identity')
    require(fields['NoNewPrivs'].strip() == '1' and fields['Seccomp'].strip() == '2'
            and all(int(fields[k], 16) == 0 for k in ('CapEff', 'CapPrm', 'CapBnd', 'CapAmb', 'CapInh')),
            'Unexpected PID 1 security state')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--expected-image-id', required=True, help='Reviewed Docker image config ID')
    parser.add_argument('--investigator', action='store_true', help='Verify the T05.1 image and provider key projection')
    parser.add_argument('--image-ref', help='Explicitly pinned image reference for a development candidate')
    args = parser.parse_args()
    state = json.loads(subprocess.check_output(['scripts/experiment', 'status', '--json']))
    require(state['state'] == 'IDLE' and state['data']['target'] == 'reachable', 'Expected an idle dedicated cluster')
    kubectl = ['kubectl', '--kubeconfig', str(Path.home() / '.local/state/kube-incident-agent/kubeconfig'),
               '--context', 'kind-kube-incident-agent', '--request-timeout=15s', '-n', 'agent-system']
    pod, = json.loads(subprocess.check_output(kubectl + ['get', 'pods', '-l', 'app=incident-agent', '-o', 'json']))['items']
    deployment = json.loads(subprocess.check_output(kubectl + ['get', 'deployment/incident-agent', '-o', 'json']))
    default_ref = 'kube-incident-investigator:t05-1' if args.investigator else 'kube-incident-reader:t04'
    verify_image('reader', deployment, pod, (args.image_ref or default_ref, args.expected_image_id))
    verify_spec(pod['spec'], args.investigator)
    status = subprocess.check_output(kubectl + ['exec', pod['metadata']['name'], '--', 'cat', '/proc/1/status'], text=True)
    verify_process(status)
    if args.investigator:
        subprocess.run(kubectl + ['exec', pod['metadata']['name'], '-c', 'reader', '--', 'sh', '-ec',
                                   'test -f /run/groq/key && test -r /run/groq/key && test -s /run/groq/key'],
                       check=True)
    private = Path.home() / '.local/state/kube-incident-agent'
    for path in [private, Path.cwd(), '/app/experiment_controller', '/app/tests', '/root/.kube/config']:
        subprocess.run(kubectl + ['exec', pod['metadata']['name'], '--', 'test', '!', '-e', str(path)], check=True)
    print('Live reader identity, mounts, process privileges and private path isolation passed.')


if __name__ == '__main__':
    main()
