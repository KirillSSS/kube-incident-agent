#!/usr/bin/env bash
# Run the explicit IPv4-loopback reader profile from a non-root Ubuntu/WSL host.
set -euo pipefail
if [[ $# != 1 || $(id -u) == 0 ]]; then
  echo 'Run as a non-root user with one scoped reader kubeconfig path.' >&2
  exit 2
fi
config=$(realpath -e -- "$1")
[[ -f $config && -r $config ]] || { echo 'Expected a readable reader file.' >&2; exit 2; }
exec docker run --rm -i --network host --read-only --cap-drop ALL --security-opt no-new-privileges \
  --env DOTNET_SYSTEM_NET_DISABLEIPV6=1 --user "$(id -u):$(id -g)" \
  --tmpfs "/evidence:rw,nosuid,noexec,size=9m,uid=$(id -u)" \
  --mount "type=bind,src=$config,dst=/reader.json,readonly" \
  kube-incident-reader:t04 collect --reader-config /reader.json
