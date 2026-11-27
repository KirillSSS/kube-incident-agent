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
    # Report state on any failed check, without masking the original exit code.
    trap '
      rc=$?
      echo "Cluster readiness check failed (exit $rc)." >&2
      for ns in kube-system local-path-storage; do
        "${k[@]}" -n "$ns" get deployments,daemonsets,jobs,pods -o wide >&2 || true
        "${k[@]}" -n "$ns" describe pods >&2 || true
        "${k[@]}" -n "$ns" get events --field-selector type=Warning >&2 || true
      done
      exit "$rc"
    ' ERR
    "${k[@]}" wait --for=condition=Ready nodes --all --timeout=180s
    "${k[@]}" get nodes -o wide
    nodes="$("${k[@]}" get nodes -o name)"
    [[ $(printf '%s\n' "$nodes" | wc -l) -eq 3 ]]
    [[ $("${k[@]}" get nodes -l node-role.kubernetes.io/control-plane -o name | wc -l) -eq 1 ]]
    "${k[@]}" get --raw='/readyz'
    printf '\n'
    "${k[@]}" version
    # Explicit baseline names detect deleted components, even if a list is empty.
    for component in kube-system/deployment/coredns kube-system/daemonset/kindnet \
      kube-system/daemonset/kube-proxy local-path-storage/deployment/local-path-provisioner; do
      IFS=/ read -r ns type workload <<< "$component"
      if [[ $type == deployment ]]; then
        count="$("${k[@]}" -n "$ns" get "$type/$workload" -o jsonpath='{.spec.replicas}')"
      else
        count="$("${k[@]}" -n "$ns" get "$type/$workload" -o jsonpath='{.status.desiredNumberScheduled}')"
      fi
      [[ $count =~ ^[1-9][0-9]*$ ]] || { echo "$component has no desired instances." >&2; false; }
      "${k[@]}" -n "$ns" rollout status "$type/$workload" --timeout=180s
    done
    for component in etcd kube-apiserver kube-controller-manager kube-scheduler; do
      "${k[@]}" -n kube-system wait --for=condition=Ready \
        "pod/$component-$name-control-plane" --timeout=180s
    done
    for ns in kube-system local-path-storage; do
      jobs="$("${k[@]}" -n "$ns" get jobs -o name)"
      while IFS= read -r job; do
        [[ -n $job ]] || continue
        "${k[@]}" -n "$ns" wait --for=condition=Complete "$job" --timeout=180s
      done <<< "$jobs"
      # Job Pods (including failed attempts of a completed Job) are validated
      # through Job completion above; ordinary/system Pods must actually be Ready.
      pods="$("${k[@]}" -n "$ns" get pods -o go-template='{{range .items}}{{.metadata.name}}{{" "}}{{range .metadata.ownerReferences}}{{if eq .kind "Job"}}job/{{.name}}{{end}}{{end}}{{"\n"}}{{end}}')"
      while read -r pod job_owner; do
        [[ -n $pod ]] || continue
        if [[ -n $job_owner ]]; then
          # Also catches orphaned Job Pods whose owner was absent from the list.
          "${k[@]}" -n "$ns" wait --for=condition=Complete "$job_owner" --timeout=180s
        else
          "${k[@]}" -n "$ns" wait --for=condition=Ready "pod/$pod" --timeout=180s
        fi
      done <<< "$pods"
    done
    "${k[@]}" get pods -A
    ;;
  delete)
    # Explicit opt-in; never delete another named cluster or prune Docker.
    [[ ${2:-} == --confirm ]] || { echo "Use: $0 delete --confirm" >&2; exit 1; }
    kind delete cluster --name "$name" --kubeconfig "$kubeconfig"
    ;;
  *) echo "Usage: $0 {create|check|delete --confirm}" >&2; exit 2 ;;
esac
