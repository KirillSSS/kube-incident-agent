"""Exercise the documented PVC guard without contacting Kubernetes."""
from pathlib import Path
import subprocess
import unittest


class RestorationPvcGuardTest(unittest.TestCase):
    def test_pvc_query_must_succeed_and_be_empty(self):
        report = Path(__file__).resolve().parents[1] / 'docs/T04_VERIFICATION.md'
        restore = report.read_text().split('## T02 baseline restoration', 1)[1]
        runbook = restore.split('```bash\n', 1)[1].split('```', 1)[0]
        before_replacement = runbook.split('replace_reviewed_pod() {', 1)[0]
        for code, output, expected in ((0, '', 0), (0, 'persistentvolumeclaim/data', 1), (23, '', 23)):
            with self.subTest(query_status=code, output=output):
                shell = r'''
kubectl() {
  [[ "${*: -4}" == "get pvc -o name" ]] || return 99
  printf '%s' "$query_output"
  return "$query_status"
}
scripts/experiment() {
  printf '%s\n' '{"state":"IDLE","data":{"target":"reachable","recoveryRequired":false}}'
}
bash() {
  case "$*" in
    "scripts/cluster.sh check") return 0 ;;
    "scripts/workloads.sh source-id") printf '%s\n' c22e6e9c6ca8f8c2bd2e1c0145f1008352c9795150c71d991387d87c4768d4f1 ;;
    *) return 99 ;;
  esac
}
query_status=$1
query_output=$2
'''
                result = subprocess.run(
                    ['bash', '-c', shell + before_replacement + '\nprintf "%s" continuation',
                     'pvc-guard-test', str(code), output], capture_output=True, text=True, check=False)
                self.assertEqual(result.returncode, expected, result.stderr)
                self.assertEqual(result.stdout, 'continuation' if expected == 0 else '')
