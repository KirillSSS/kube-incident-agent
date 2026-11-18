"""Offline regression tests: no Docker daemon or Kubernetes cluster required."""
import copy
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import verify_workloads as verifier


ROOT = Path(__file__).resolve().parents[1]
CONFIG_ID = 'sha256:' + 'a' * 64
MANIFEST_ID = 'sha256:' + 'b' * 64


def owner(kind, uid):
    return {'kind': kind, 'uid': uid, 'controller': True}


def deployment(image):
    return {'metadata': {'uid': 'deployment-uid'}, 'spec': {'template': {'spec': {
        'containers': [{'name': 'backend', 'image': image}]}}}}


def pod(image, uid='new-uid'):
    return {'metadata': {'uid': uid, 'name': 'backend-' + uid,
                         'labels': {'app': 'backend'},
                         'ownerReferences': [owner('ReplicaSet', 'rs-uid')]},
            'spec': {'nodeName': 'kube-incident-agent-worker2',
                     'containers': [{'name': 'backend', 'image': image}]},
            'status': {'phase': 'Running', 'conditions': [{'type': 'Ready', 'status': 'True'}],
                       'containerStatuses': [{'name': 'backend', 'ready': True,
                                              'state': {'running': {}}, 'imageID': MANIFEST_ID}]}}


class BuildIdentityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'scripts').mkdir()
        shutil.copy(ROOT / 'scripts/workloads.sh', self.root / 'scripts/workloads.sh')
        (self.root / 'workloads').mkdir()
        self.source = self.root / 'workloads/Program.cs'
        self.source.write_text('// fixture\n')
        (self.root / '.workloads').mkdir()
        self.build = subprocess.check_output(['bash', str(self.root / 'scripts/workloads.sh'), 'source-id'], text=True).strip()
        self.ref = f'kube-incident-backend:t02-{self.build}'
        self.api_ref = f'kube-incident-api:t02-{self.build}'
        (self.root / '.workloads/build-id').write_text(self.build + '\n')
        self.record = self.root / '.workloads/image-identities.txt'
        self.record.write_text(f'{self.api_ref} {CONFIG_ID}\n{self.ref} {CONFIG_ID}\n')

    def expected(self):
        with redirect_stdout(io.StringIO()):
            return verifier.expected_build(self.root)

    def test_current_sources_and_both_record_formats(self):
        self.assertEqual(self.expected()['backend'], (self.ref, CONFIG_ID))
        self.record.write_text(f'[{self.api_ref} old-api:development] {CONFIG_ID}\n[{self.ref}] {CONFIG_ID}\n')
        self.assertEqual(self.expected()['backend'], (self.ref, CONFIG_ID))

    def test_source_changes_are_rejected_before_any_cluster_call(self):
        self.source.write_text('// changed without build\n')
        with patch.object(verifier, 'kubectl') as kubectl:
            with self.assertRaisesRegex(AssertionError, 'sources differ'):
                self.expected()
            kubectl.assert_not_called()

    def test_missing_stale_and_invalid_records_fail(self):
        for contents in ('', f'{self.ref} {CONFIG_ID}\n',
                         f'kube-incident-api:t02-{"0" * 64} {CONFIG_ID}\n',
                         f'{self.api_ref} not-a-digest\n'):
            with self.subTest(contents=contents):
                self.record.write_text(contents)
                with self.assertRaises(AssertionError):
                    self.expected()

    def test_documentation_and_build_outputs_do_not_change_identity(self):
        (self.root / 'workloads/README.md').write_text('Documentation only')
        (self.root / 'workloads/bin').mkdir()
        (self.root / 'workloads/bin/output').write_text('Generated output')
        self.assertEqual(self.expected()['backend'][0], self.ref)

    def test_deployment_and_pod_references_must_match_exactly(self):
        for target in ('deployment', 'pod'):
            with self.subTest(target=target):
                deploy, actual = deployment(self.ref), pod(self.ref)
                spec = deploy['spec']['template']['spec'] if target == 'deployment' else actual['spec']
                spec['containers'][0]['image'] = 'kube-incident-backend:t02-stale'
                with patch.object(verifier.subprocess, 'check_output') as inspect:
                    with self.assertRaisesRegex(AssertionError, 'configured image'):
                        verifier.verify_image('backend', deploy, actual, (self.ref, CONFIG_ID))
                    inspect.assert_not_called()

    def test_runtime_manifest_and_config_ids_are_distinct_but_verified(self):
        cri = {'status': {'id': CONFIG_ID, 'repoDigests': ['registry/import@' + MANIFEST_ID]}}
        for observed in (CONFIG_ID, 'containerd://' + CONFIG_ID, 'docker-pullable://registry/import@' + MANIFEST_ID):
            with self.subTest(observed=observed):
                actual = pod(self.ref)
                actual['status']['containerStatuses'][0]['imageID'] = observed
                with patch.object(verifier.subprocess, 'check_output', return_value=json.dumps(cri)) as inspect:
                    with redirect_stdout(io.StringIO()):
                        verifier.verify_image('backend', deployment(self.ref), actual, (self.ref, CONFIG_ID))
                    self.assertEqual(inspect.call_args.args[0],
                                     ['docker', 'exec', 'kube-incident-agent-worker2', 'crictl', 'inspecti', self.ref])

    def test_wrong_runtime_or_retagged_node_image_fails(self):
        for observed, node_id in ((MANIFEST_ID, 'sha256:' + 'c' * 64), ('sha256:' + 'c' * 64, CONFIG_ID), ('', CONFIG_ID)):
            with self.subTest(observed=observed, node_id=node_id):
                actual = pod(self.ref)
                actual['status']['containerStatuses'][0]['imageID'] = observed
                cri = {'status': {'id': node_id, 'repoDigests': ['registry/import@' + MANIFEST_ID]}}
                with patch.object(verifier.subprocess, 'check_output', return_value=json.dumps(cri)):
                    with self.assertRaisesRegex(AssertionError, 'runtime image'):
                        verifier.verify_image('backend', deployment(self.ref), actual, (self.ref, CONFIG_ID))


class ReplacementTests(unittest.TestCase):
    def setUp(self):
        self.ref = 'kube-incident-backend:t02-' + 'd' * 64
        self.deployment = deployment(self.ref)
        self.rs = {'metadata': {'uid': 'rs-uid', 'ownerReferences': [owner('Deployment', 'deployment-uid')]}}

    def wait(self, snapshots, timeout=20, replica_set=None):
        snapshots = iter(snapshots)
        last = []
        def resource(kind):
            nonlocal last
            if kind == 'replicasets':
                return {'items': [replica_set or self.rs]}
            last = next(snapshots, last)
            return {'items': copy.deepcopy(last)}
        clock = iter(range(1000))
        with patch.object(verifier, 'resource', side_effect=resource), \
             patch.object(verifier.time, 'monotonic', side_effect=lambda: next(clock)), \
             patch.object(verifier.time, 'sleep'):
            return verifier.wait_replacement(self.deployment, 'old-uid', self.ref, timeout)

    def test_delayed_creation_and_readiness_and_old_pod_disappearance(self):
        old = pod(self.ref, 'old-uid')
        new = pod(self.ref)
        pending = copy.deepcopy(new)
        pending['status'] = {'phase': 'Pending'}
        terminating = copy.deepcopy(new)
        terminating['metadata']['deletionTimestamp'] = 'now'
        unrelated = copy.deepcopy(new)
        unrelated['metadata']['ownerReferences'] = [owner('ReplicaSet', 'unrelated-rs')]
        result = self.wait([[old, new], [], [unrelated], [pending], [terminating], [new]])
        self.assertEqual(result['metadata']['uid'], 'new-uid')

    def test_unready_stale_wrong_image_or_wrong_owner_times_out(self):
        ready = pod(self.ref)
        unready = copy.deepcopy(ready)
        unready['status']['conditions'][0]['status'] = 'False'
        wrong_image = pod('kube-incident-backend:t02-wrong')
        wrong_owner = copy.deepcopy(ready)
        wrong_owner['metadata']['ownerReferences'] = [owner('ReplicaSet', 'unrelated-rs')]
        for candidates in ([], [pod(self.ref, 'old-uid')], [unready], [wrong_image], [wrong_owner]):
            with self.subTest(candidates=candidates):
                with self.assertRaisesRegex(TimeoutError, 'replacement did not become Ready'):
                    self.wait([candidates], timeout=3)

    def test_replica_set_must_belong_to_expected_deployment(self):
        wrong_rs = copy.deepcopy(self.rs)
        wrong_rs['metadata']['ownerReferences'] = [owner('Deployment', 'another-deployment')]
        with self.assertRaises(TimeoutError):
            self.wait([[pod(self.ref)]], timeout=3, replica_set=wrong_rs)


if __name__ == '__main__':
    unittest.main(verbosity=2)


class ServiceRoutingTests(unittest.TestCase):
    def test_effective_readiness_with_empty_neighbor_slices(self):
        for conditions in ({}, {'ready': None}, {'ready': True}):
            populated = dict(endpoints=[{'conditions': conditions, 'targetRef': {'uid': 'pod'}}],
                             ports=[{'port': 8080}])
            verifier.verify_routing('backend', {}, [{'endpoints': None}, {'endpoints': []}, populated], 'pod')
            with self.assertRaisesRegex(AssertionError, 'publishes unready'):
                verifier.verify_routing('backend', {'publishNotReadyAddresses': True}, [populated], 'pod')
        populated['endpoints'][0]['conditions'] = {'ready': False}
        with self.assertRaises(AssertionError):
            verifier.verify_routing('backend', {}, [populated], 'pod')
