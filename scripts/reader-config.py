"""Write a short-lived, token-only external reader kubeconfig to a new private file."""
import json
import os
from pathlib import Path
import subprocess
import sys


def main(path):
    context = 'kind-kube-incident-agent'
    admin = ['kubectl', '--kubeconfig', str(Path.home() / '.local/state/kube-incident-agent/kubeconfig'),
             '--context', context, '--request-timeout=15s']
    state = json.loads(subprocess.check_output(['scripts/experiment', 'status', '--json']))
    if state['state'] != 'IDLE' or state['data']['target'] != 'reachable':
        raise SystemExit('Dedicated controller target must be reachable and idle')
    # Select only public cluster connection data. Never request the admin user entry.
    cluster = json.loads(subprocess.check_output(admin + [
        'config', 'view', '--raw', '--minify', '-o', 'jsonpath={.clusters[0].cluster}']))
    if set(cluster) != {'server', 'certificate-authority-data'}:
        raise SystemExit('Unexpected cluster connection settings')
    token = subprocess.check_output(admin + ['-n', 'agent-system', 'create', 'token',
                                             'incident-agent-reader', '--duration=15m'], text=True).strip()
    config = {'apiVersion': 'v1', 'kind': 'Config', 'current-context': context,
              'clusters': [{'name': context, 'cluster': cluster}],
              'users': [{'name': 'reader', 'user': {'token': token}}],
              'contexts': [{'name': context, 'context': {
                  'cluster': context, 'user': 'reader', 'namespace': 'incident-lab'}}]}
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'w') as out:
        json.dump(config, out)


if __name__ == '__main__':
    main(sys.argv[1])
