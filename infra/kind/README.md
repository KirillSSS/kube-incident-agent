# T01 local cluster

Run from the repository root in Ubuntu/WSL2 with Docker Desktop WSL integration.
Prerequisites: Docker daemon access, Linux kind v0.33.0, kubectl v1.36.x,
and Bash. `kubectl kustomize` supplies Kustomize; no standalone installation
is required for T01. No workloads or additional infrastructure are installed.

```bash
bash scripts/cluster.sh create
bash scripts/cluster.sh check
# Destructive: only after approving deletion of this project's cluster:
bash scripts/cluster.sh delete --confirm
bash scripts/cluster.sh create
bash scripts/cluster.sh check
```

The fixed cluster name is `kube-incident-agent`. Creation refuses an existing
cluster with that name. Ask the cluster owner before deleting any pre-existing
cluster. Deletion targets only that name; it does not prune images or volumes.
Creation may leave a partial cluster on failure; inspect it before explicitly
deleting and retrying. Run lifecycle operations sequentially.

The private kubeconfig is stored at
`${XDG_STATE_HOME:-$HOME/.local/state}/kube-incident-agent/kubeconfig`, outside
the repository. The default kubeconfig/current context is not changed. For
manual inspection, always supply both the dedicated kubeconfig and context:

```bash
kubectl --kubeconfig "${XDG_STATE_HOME:-$HOME/.local/state}/kube-incident-agent/kubeconfig" \
  --context kind-kube-incident-agent get nodes
```

The [kind v0.33.0 release](https://github.com/kubernetes-sigs/kind/releases/tag/v0.33.0)
publishes the v1.36.4 SHA-256 digest used on all three nodes in `cluster.yaml`.
The v1.36.1 client matches the server minor version and satisfies the official
[version skew policy](https://kubernetes.io/releases/version-skew-policy/).
The API listens on loopback. There are no extra port mappings or host mounts.

If Docker's Windows credential helper fails with `exec format error`, a public
image can be pre-pulled without changing user or machine configuration:

```bash
docker_config=$(mktemp -d)
docker --config "$docker_config" pull \
  kindest/node:v1.36.4@sha256:099e049362a1526b2db71494e1947aae99bd16290d7c895f2b7ea312e3cbfaed
rmdir "$docker_config"
```

Docker socket permission errors inside a restricted agent sandbox do not imply
that WSL integration is broken. Run in an authorized Ubuntu shell; do not change
socket permissions or Docker/WSL settings to bypass the sandbox.

`check` verifies node readiness/count/control-plane count, API readiness and
reports versions and system Pods. This is a smoke test, not sustained stability
validation. Inspect node pressure, Pod restarts/termination reasons, Events,
`docker stats --no-stream`, `free -h`, and Docker filesystem space during a longer
idle/use/resume observation. Docker stats avoids installing Metrics Server.
See [recorded verification](../../docs/T01_VERIFICATION.md) for actual results.
