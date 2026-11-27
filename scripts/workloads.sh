#!/usr/bin/env bash
set -euo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"
state="${XDG_STATE_HOME:-$HOME/.local/state}/kube-incident-agent"
k=(kubectl --kubeconfig "$state/kubeconfig" --context kind-kube-incident-agent --request-timeout=30s)
export KIND_EXPERIMENTAL_PROVIDER=docker

source_id() {
  find workloads -type f ! -name '*.md' ! -path '*/bin/*' ! -path '*/obj/*' -print0 |
    LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum | cut -d' ' -f1
}

wait_ready() {
  "${k[@]}" -n incident-lab rollout status deployment/api --timeout=180s
  "${k[@]}" -n incident-lab rollout status deployment/backend --timeout=180s
}
render() {
  [[ -f .workloads/build-id ]] || { echo 'Run build first.' >&2; exit 1; }
  build_id="$(cat .workloads/build-id)"
  [[ $build_id =~ ^[a-f0-9]{64}$ ]]
  current_id="$(source_id)"
  [[ $build_id == "$current_id" ]] || { echo 'Workload sources changed; run build and load again.' >&2; exit 1; }
  mkdir -p .workloads/manifests
  cp -R infra/workloads/base infra/workloads/storage .workloads/manifests/
  sed -i "s/:build-required/:t02-$build_id/g" .workloads/manifests/base/{api,backend}.yaml
}

case "${1:-}" in
  source-id)
    source_id
    ;;
  render)
    render
    ;;
  build)
    mkdir -p .workloads
    build_id="$(source_id)"
    for service in Api Backend; do
      image="kube-incident-${service,,}:t02-$build_id"
      docker build -f "workloads/$service/Dockerfile" -t "$image" .
      image_id="$(docker image inspect "$image" --format '{{.Id}}')"
      printf '%s %s\n' "$image" "$image_id"
    done | tee .workloads/image-identities.txt
    printf '%s\n' "$build_id" > .workloads/build-id
    render
    ;;
  test)
    docker build -f workloads/Tests/Dockerfile -t kube-incident-contract-tests:t02 .
    docker run --rm --read-only --tmpfs /tmp:rw,noexec,nosuid,size=16m kube-incident-contract-tests:t02
    ;;
  load)
    render
    kind load docker-image --name kube-incident-agent \
      "kube-incident-api:t02-$build_id" "kube-incident-backend:t02-$build_id"
    ;;
  deploy)
    mode="${2:-base}"
    [[ $mode == base || $mode == storage ]]
    render
    "${k[@]}" get nodes kube-incident-agent-worker kube-incident-agent-worker2
    if [[ $mode == base ]]; then
      claim="$("${k[@]}" -n incident-lab get pvc backend-data --ignore-not-found -o name)"
      [[ -z $claim ]] || { echo 'Use storage-off to release and remove the existing storage overlay first.' >&2; exit 1; }
    else
      class="$("${k[@]}" get storageclass standard -o jsonpath='{.provisioner}/{.volumeBindingMode}/{.reclaimPolicy}')"
      [[ $class == rancher.io/local-path/WaitForFirstConsumer/Delete ]] || { echo 'StorageClass differs from the verified T02 baseline.' >&2; exit 1; }
    fi
    "${k[@]}" apply -k ".workloads/manifests/$mode"
    wait_ready
    ;;
  verify)
    python3 tests/verify_workloads.py "${2:-base}"
    ;;
  inspect)
    "${k[@]}" -n incident-lab get deploy,pods,svc,endpointslices,pvc -o wide
    "${k[@]}" -n incident-lab logs deployment/api --tail=20
    "${k[@]}" -n incident-lab logs deployment/backend --tail=20
    ;;
  storage-off)
    render
    # Remove the consumer before restoring base; wait until the old mount is gone.
    "${k[@]}" -n incident-lab delete deployment backend --ignore-not-found --wait=true --timeout=180s
    "${k[@]}" -n incident-lab wait --for=delete pod -l app=backend --timeout=180s
    pv="$("${k[@]}" -n incident-lab get pvc backend-data --ignore-not-found -o jsonpath='{.spec.volumeName}')"
    "${k[@]}" -n incident-lab delete pvc backend-data --ignore-not-found --wait=true --timeout=180s
    if [[ -n $pv ]]; then "${k[@]}" wait --for=delete "pv/$pv" --timeout=180s; fi
    "${k[@]}" apply -k .workloads/manifests/base
    wait_ready
    ;;
  cleanup)
    # Leave the namespace and unrelated objects intact; release the PVC last.
    "${k[@]}" -n incident-lab delete deployment api backend --ignore-not-found --wait=true --timeout=180s
    "${k[@]}" -n incident-lab wait --for=delete pod -l app=backend --timeout=180s
    pv="$("${k[@]}" -n incident-lab get pvc backend-data --ignore-not-found -o jsonpath='{.spec.volumeName}')"
    "${k[@]}" -n incident-lab delete pvc backend-data --ignore-not-found --wait=true --timeout=180s
    if [[ -n $pv ]]; then "${k[@]}" wait --for=delete "pv/$pv" --timeout=180s; fi
    "${k[@]}" -n incident-lab delete service/api service/backend configmap/api-config --ignore-not-found
    ;;
  *) echo 'Usage: bash scripts/workloads.sh {source-id|render|build|test|load|deploy [base|storage]|verify [base|storage]|inspect|storage-off|cleanup}' >&2; exit 2 ;;
esac
