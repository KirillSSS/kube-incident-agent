"""Readiness regression tests using a fake kubectl; never contact a cluster."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
MOCK = r'''#!/usr/bin/env python3
import os
import sys

args = sys.argv[1:]
with open(os.environ['CALL_LOG'], 'a') as log:
    log.write(repr(args) + '\n')
assert args[:5] == ['--kubeconfig', os.environ['XDG_STATE_HOME'] + '/kube-incident-agent/kubeconfig',
                    '--context', 'kind-kube-incident-agent', '--request-timeout=30s']
args = args[5:]
ns = ''
if args[0] == '-n':
    ns, args = args[1], args[2:]
scenario = os.environ['SCENARIO']
def fail(message):
    print(message, file=sys.stderr)
    sys.exit(1)
if args[0] == 'get' and args[1] == 'nodes':
    if '-o' in args and args[args.index('-o') + 1] == 'name':
        print('node/control-plane' if '-l' in args else 'node/control-plane\nnode/worker\nnode/worker2')
elif args[0] == 'get' and args[1] in ('deployment/coredns', 'daemonset/kindnet',
                                     'daemonset/kube-proxy', 'deployment/local-path-provisioner'):
    if scenario == 'missing' and args[1] == 'deployment/coredns':
        fail('NotFound: deployment/coredns')
    zero = scenario == 'zero' or (scenario == 'daemonset_zero' and args[1] == 'daemonset/kindnet')
    print('0' if zero else '3')
elif args[:2] == ['rollout', 'status']:
    assert '--timeout=180s' in args
    if scenario == 'deployment_timeout' and args[2] == 'deployment/coredns':
        fail('deployment rollout timed out')
    if scenario == 'daemonset_timeout' and args[2] == 'daemonset/kindnet':
        fail('daemonset rollout timed out')
elif args[:2] == ['get', 'jobs']:
    if scenario in ('completed_job', 'failed_job', 'active_job') and ns == 'kube-system':
        print('job/bootstrap')
elif args[:2] == ['get', 'pods'] and '-o' in args and 'go-template' in args[-1]:
    if scenario == 'list_error':
        fail('API list failed')
    print('system-pod')
    if scenario == 'completed_job' and ns == 'kube-system':
        print('completed-pod job/bootstrap\nfailed-retry-pod job/bootstrap')
    if scenario == 'orphan_job' and ns == 'kube-system':
        print('orphan-pod job/missing')
elif args[0] == 'wait':
    assert '--timeout=180s' in args
    if 'job/bootstrap' in args:
        assert '--for=condition=Complete' in args
        if scenario in ('failed_job', 'active_job'):
            fail('Job did not complete within timeout')
    if 'job/missing' in args:
        fail('NotFound: job/missing')
    if 'pod/system-pod' in args and scenario == 'crashloop':
        fail('Ready timed out: CrashLoopBackOff')
    if any(a.startswith('pod/etcd-') for a in args) and scenario == 'static_missing':
        fail('NotFound: etcd Pod')
elif args[0] in ('get', 'describe', 'version'):
    pass  # API readyz, human-readable status and failure diagnostics.
else:
    fail('Unexpected kubectl invocation: ' + repr(args))
'''


class ClusterCheckTests(unittest.TestCase):
    def run_check(self, scenario):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            kubectl = path / 'kubectl'
            kubectl.write_text(MOCK)
            kubectl.chmod(0o755)
            log = path / 'calls'
            env = dict(os.environ, PATH=f'{path}:{os.environ["PATH"]}',
                       XDG_STATE_HOME=str(path / 'state'),
                       CALL_LOG=str(log), SCENARIO=scenario)
            result = subprocess.run(['bash', str(ROOT / 'scripts/cluster.sh'), 'check'],
                                    env=env, capture_output=True, text=True, timeout=10)
            return result, log.read_text()

    def test_healthy_and_completed_jobs(self):
        for scenario in ('healthy', 'completed_job'):
            with self.subTest(scenario=scenario):
                result, log = self.run_check(scenario)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("'rollout', 'status', 'deployment/coredns'", log)
                self.assertIn("'rollout', 'status', 'daemonset/kindnet'", log)
                self.assertIn("'rollout', 'status', 'daemonset/kube-proxy'", log)
                self.assertIn("'rollout', 'status', 'deployment/local-path-provisioner'", log)
                self.assertIn("'wait', '--for=condition=Ready', 'pod/system-pod'", log)
                if scenario == 'completed_job':
                    self.assertIn("'wait', '--for=condition=Complete', 'job/bootstrap'", log)
                    self.assertNotIn("'pod/completed-pod'", log)
                    self.assertNotIn("'pod/failed-retry-pod'", log)

    def test_unhealthy_missing_and_api_failures(self):
        for scenario in ('missing', 'zero', 'daemonset_zero', 'deployment_timeout', 'daemonset_timeout',
                         'crashloop', 'static_missing', 'failed_job', 'active_job',
                         'orphan_job', 'list_error'):
            with self.subTest(scenario=scenario):
                result, log = self.run_check(scenario)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('Cluster readiness check failed', result.stderr)
                self.assertIn("'get', 'deployments,daemonsets,jobs,pods'", log)
                self.assertIn("'describe', 'pods'", log)
                self.assertIn("'get', 'events'", log)


if __name__ == '__main__':
    unittest.main(verbosity=2)
