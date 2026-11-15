#!/usr/bin/env bash
set -euo pipefail

root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
name=kube-incident-agent
# Keep credentials outside Git and avoid changing the user's current context.
state="${XDG_STATE_HOME:-$HOME/.local/state}/kube-incident-agent"
kubeconfig="$state/kubeconfig"
export KIND_EXPERIMENTAL_PROVIDER=docker

case "${1:-}" in
  create)
    docker info >/dev/null
    clusters="$(kind get clusters)"
    if [[ $'\n'"$clusters"$'\n' == *$'\n'"$name"$'\n'* ]]; then
      echo "Cluster $name already exists; refusing to replace it." >&2
      exit 1
    fi
    mkdir -p "$state"
    chmod 700 "$state"
    umask 077
    kind create cluster --name "$name" --config "$root/infra/kind/cluster.yaml" \
      --kubeconfig "$kubeconfig" --wait 180s
    ;;
  check)
    k=(kubectl --kubeconfig "$kubeconfig" --context "kind-$name" --request-timeout=30s)
    "${k[@]}" wait --for=condition=Ready nodes --all --timeout=180s
    "${k[@]}" get nodes -o wide
    nodes="$("${k[@]}" get nodes -o name)"
    [[ $(printf '%s\n' "$nodes" | wc -l) -eq 3 ]]
    [[ $("${k[@]}" get nodes -l node-role.kubernetes.io/control-plane -o name | wc -l) -eq 1 ]]
    "${k[@]}" get --raw='/readyz'
    printf '\n'
    "${k[@]}" version
    "${k[@]}" get pods -A
    ;;
  delete)
    # Explicit opt-in; never delete another named cluster or prune Docker.
    [[ ${2:-} == --confirm ]] || { echo "Use: $0 delete --confirm" >&2; exit 1; }
    kind delete cluster --name "$name" --kubeconfig "$kubeconfig"
    ;;
  *) echo "Usage: $0 {create|check|delete --confirm}" >&2; exit 2 ;;
esac
