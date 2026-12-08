#!/usr/bin/env bash
set -euo pipefail
# Caller owns this token-only kubeconfig. Probe operations with the actual credential.
k=(kubectl --kubeconfig "${1:?reader kubeconfig required}" --context kind-kube-incident-agent --request-timeout=10s)
scripts/experiment status --json | python3 -c 'import json,sys; s=json.load(sys.stdin); sys.exit(s["state"]!="IDLE" or s["data"]["target"]!="reachable")'
# Compare public cluster data before using this credential for any request.
admin=(kubectl --kubeconfig "$HOME/.local/state/kube-incident-agent/kubeconfig" --context kind-kube-incident-agent)
cluster=$("${admin[@]}" config view --minify --raw -o 'jsonpath={.clusters[0].cluster}')
python3 - "$1" "$cluster" <<'PYTHON'
import json
import sys
from pathlib import Path
cfg = json.loads(Path(sys.argv[1]).read_text())
context = 'kind-kube-incident-agent'
valid = (cfg.get('clusters') == [{'name': context, 'cluster': json.loads(sys.argv[2])}]
         and cfg.get('current-context') == context
         and cfg.get('contexts') == [{'name': context, 'context': {
             'cluster': context, 'user': 'reader', 'namespace': 'incident-lab'}}])
user, = cfg['users']
if not valid or user.get('name') != 'reader' or set(user['user']) != {'token'} or not user['user']['token']:
    sys.exit('Expected token-only scoped reader configuration for the guarded cluster')
PYTHON
reader=system:serviceaccount:agent-system:incident-agent-reader
[[ $("${k[@]}" auth whoami -o jsonpath='{.status.userInfo.username}') == "$reader" ]]
for resource in pods services events deployments.apps replicasets.apps endpointslices.discovery.k8s.io; do
  names=$("${k[@]}" -n incident-lab get "$resource" -o name)
  # Events may expire even on a healthy baseline. A scoped GET must still be authorized.
  if [[ -n $names ]]; then
    "${k[@]}" -n incident-lab get "${names%%$'\n'*}" -o name >/dev/null
  else
    "${k[@]}" -n incident-lab get "$resource/t04-nonexistent" --ignore-not-found -o name >/dev/null
  fi
done
"${k[@]}" -n incident-lab get configmap/api-config -o name >/dev/null
"${k[@]}" -n incident-lab logs deployment/api -c api --tail=1 >/dev/null

denied() {
  local error
  if error=$("${k[@]}" "$@" 2>&1 >/dev/null); then
    echo "Unexpected reader access" >&2
    return 1
  fi
  [[ $error == *Forbidden* && $error == *"$reader"* ]] || {
    echo "Denial was not an authenticated 403" >&2
    return 1
  }
}
denied -n agent-system get secret/incident-agent-groq -o name
denied -n incident-lab get secrets -o name
denied -n incident-lab get secret/t04-nonexistent -o name
denied -n incident-lab get configmaps -o name
denied -n incident-lab get configmap/unapproved -o name
denied -n default get pods -o name
denied -n incident-lab patch deployment/backend --type=merge -p '{"spec":{"replicas":1}}' --dry-run=server
for subresource in exec portforward; do
  denied create --raw="/api/v1/namespaces/incident-lab/pods/t04-nonexistent/$subresource" -f /dev/null
done
echo "Scoped reader allowed reads and authenticated denials passed."
