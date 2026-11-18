# T02 workloads

Two .NET 10 Minimal APIs run in `incident-lab`. No host SDK, NuGet packages,
database, agent credentials, or new cluster add-ons are needed. Prerequisites:
the T01 cluster, Linux Docker/kind/kubectl, Bash, Python 3 (verification only).
Run commands from the repository root in Ubuntu/WSL.

```bash
bash scripts/cluster.sh check
bash scripts/workloads.sh test
bash scripts/workloads.sh build
bash scripts/workloads.sh load
bash scripts/workloads.sh deploy base
bash scripts/workloads.sh verify base
bash scripts/workloads.sh inspect
```

Builds use digest-pinned official SDK/runtime images and no package feeds.
`build` computes a SHA-256 over workload source paths/content, tags both images
`t02-<hash>`, records Docker image IDs in `.workloads/image-identities.txt`, and
copies the versioned manifests into ignored `.workloads/manifests` with those
tags substituted. Keep the build-ID and image-ID records with evaluation runs.
Do not retag different images with an existing build tag. `load` imports the
images into this project's kind cluster; `imagePullPolicy: Never` prevents
accidental registry fallback. Source changes require build/load again.

`verify` first calls the same `source-id` command used by build/render and
requires `.workloads/build-id` to match the current sources (including contract
tests). It reads the existing image-identity record, requires exact expected
image references in both Deployment and Pod, and verifies Pod ownership through
ReplicaSet to Deployment. A healthy older build is rejected. Runtime image IDs
are reported separately from Docker config IDs: a read-only `crictl inspecti`
inside the dedicated kind node validates the config-ID/repoDigest relationship
against the build record. This requires local Docker access and the pinned kind
node tooling; it does not equate a manifest digest with a config digest or provide
cryptographic provenance. Missing records/metadata fail rather than weakening
verification. `source-id` prints the shared hash; `render` refreshes only generated
manifests and can be used in cluster-free CI after building.

The rendered manifests support ordinary Kustomize operations:

```bash
kubectl --kubeconfig "${XDG_STATE_HOME:-$HOME/.local/state}/kube-incident-agent/kubeconfig" \
  --context kind-kube-incident-agent apply -k .workloads/manifests/base
```

The source manifests intentionally use `:build-required` placeholders; build
and load before applying the rendered tree. Repeating deploy/verify preserves
the same healthy behavior. ConfigMap values are environment variables captured
at process start; a config change requires an explicit API rollout restart.
The script does not implement T03 reset or fault orchestration.

If the existing Windows credential helper cannot execute from Ubuntu, set
`DOCKER_CONFIG` to a temporary empty directory for public-image builds (as in
T01); do not change machine-wide Docker settings. No registry login is needed.

## Contracts

Both listen on port 8080. Health endpoints `/health/live` and `/health/ready`
are local only, return JSON with `status`, and do no DNS, peer, or filesystem
checks. No health request logs are emitted. API readiness stays healthy with
unavailable Backend or a valid nonexistent hostname. Malformed local config
fails startup. The default deployment has no PVC or storage environment setting.

| ID | Backend JSON | API JSON |
| --- | --- | --- |
| `item-1` | `{"id":"item-1","name":"Item One","priceCents":1250,"available":true}` | `{"itemId":"item-1","displayName":"Item One","priceCents":1250,"available":true}` |
| `item-2` | `{"id":"item-2","name":"Item Two","priceCents":2500,"available":false}` | `{"itemId":"item-2","displayName":"Item Two","priceCents":2500,"available":false}` |

Backend: `GET /internal/v1/items/{id}`; API: `GET /v1/items/{id}`. Valid IDs
match `item-[1-9][0-9]{0,5}`. Invalid ID: 400 `INVALID_ITEM_ID`; unknown valid
ID: 404 `ITEM_NOT_FOUND`. Errors have exactly `code` and `requestId`. API makes
one outbound call with no application retries or redirects: unexpected upstream
statuses map to 502 `UPSTREAM_ERROR`, invalid/incomplete/oversized payloads to
502 `UPSTREAM_BAD_PAYLOAD`, DNS/connection failures to 502
`UPSTREAM_UNAVAILABLE`, and deadline expiration to 504 `UPSTREAM_TIMEOUT`.
No cache or fallback catalog exists in API. JSON payloads are bounded to 4096
bytes, and required fields and semantic constraints are validated.

The API shares one outbound HttpClient and reuses each TCP connection for up
to 10 seconds. A Kubernetes Service selects a Backend endpoint when a connection
opens. Removing the endpoint can leave an established connection to a healthy
Pod usable. The age limit lets subsequent lookups observe routing changes even
under continuous traffic, while requests already in flight keep their normal
deadline. Ten seconds allows several lookups to share a connection and leaves
time for two independent fault samples within the default 120-second verification
window. Use the same workload build and connection policy across all compared runs.

API requires `BACKEND_BASE_URL` as an absolute HTTP(S) origin (no userinfo,
path beyond `/`, query, or fragment). `UPSTREAM_TIMEOUT_MS` defaults to 2000;
allowed range 100–30000. Both use normal ASP.NET listening configuration.
`X-Request-ID` accepts 1–64 ASCII letters/digits/`-_.`; absent or invalid values
are replaced by an opaque UUID. The response returns it and API forwards it to
Backend. JSON request logs contain UTC timestamp, service, request ID, route
template, method, status, duration; outbound logs add upstream host/status and
error category. No raw URL/query, environment, payload, exception or secret is
logged. DNS, connection, timeout, bad-payload and upstream-status evidence differ.

## Inspect manually

Define an explicitly scoped helper in an Ubuntu shell:

```bash
k() { kubectl --kubeconfig "${XDG_STATE_HOME:-$HOME/.local/state}/kube-incident-agent/kubeconfig" --context kind-kube-incident-agent "$@"; }
k -n incident-lab get deploy,pods,svc,endpointslices -o wide
k -n incident-lab describe pod -l app=backend
k -n incident-lab logs deployment/api --tail=20
k -n incident-lab logs deployment/backend --tail=20
# Previous logs are available only if that container actually restarted:
k -n incident-lab logs deployment/backend --previous
k -n incident-lab port-forward --address=127.0.0.1 svc/api 18080:8080
# In a second shell:
curl -i http://127.0.0.1:18080/health/ready
curl -i -H 'X-Request-ID: manual-check' http://127.0.0.1:18080/v1/items/item-1
```

Placement uses existing `kubernetes.io/hostname` labels: API on
`kube-incident-agent-worker`, Backend on `kube-incident-agent-worker2`.
There is no `spec.nodeName` or node-label mutation. Resources per Pod:
100m/128Mi requests, 500m/256Mi limits. Both run as UID/GID 1654, capabilities
dropped, RuntimeDefault seccomp, no privilege escalation or service-account
token, and read-only root filesystem. No writable `/tmp` is needed at runtime;
.NET diagnostic IPC is disabled. Services are ClusterIP only.

## Optional checkpoint storage

```bash
bash scripts/workloads.sh deploy storage
# Includes checkpoint PUT/GET and intentional healthy Backend Pod replacement:
bash scripts/workloads.sh verify storage
bash scripts/workloads.sh inspect
# Releases consumer, deletes PVC and waits for PV cleanup, restores exact base:
bash scripts/workloads.sh storage-off
bash scripts/workloads.sh verify base
```

The overlay patches the same Backend, sets `STORAGE_DIR=/data`, mounts the one
`backend-data` PVC, and uses Recreate with one replica. The verified class is
`standard` / `rancher.io/local-path` / `WaitForFirstConsumer` / Delete. The claim
requests 64Mi Filesystem/ReadWriteOnce, bound to worker2. This is node-local
hostPath storage: 64Mi is **not an enforced quota**, RWO is node-scoped, and node
or cluster replacement may lose data. It supplies no CSI attach/detach or HA.

Backend `PUT /internal/v1/storage/checkpoint` writes exactly the fixed 13-byte
UTF-8 `checkpoint-v1` to `/data/checkpoint.txt`, returns 204, and is idempotent.
GET returns `{"value":"checkpoint-v1"}`, or 404 `CHECKPOINT_NOT_FOUND` before
the first write. Both routes return 404 in base mode. No client-selected path or
payload is processed. Actual read/write failures return generic 500
`STORAGE_IO_ERROR`; local readiness and catalog behavior are unaffected. Writes
are serialized in-process, not a crash-atomic durable transaction guarantee.

The existing provisioner created `/data` as root:root mode 0777, permitting the
non-root Backend to create its app-owned checkpoint. No privileged initializer
or ownership repair is installed, and `fsGroup` is not claimed to repair this
hostPath. This is a non-sensitive academic fixture, not multi-tenant storage.
`verify storage` inspects class/PVC/PV topology, replaces the Backend Pod, and
polls for disappearance of the old UID plus a different, non-terminating Ready
Pod owned by the expected Deployment through a ReplicaSet. The polling window
is 180 seconds, with the existing per-request kubectl timeout. Image identity is
rechecked and the checkpoint GET targets that specific replacement Pod, with
the retained claim UID verified. No fixed sleep or rollout-status shortcut
stands in for Pod replacement. Use `storage-off` rather than applying base
alone: plain apply does not prune the old PVC. The deployment helper refuses
base mode while that claim exists. Removing storage intentionally discards data.

## Cleanup and tests

```bash
# Deletes only named T02 Deployments, Services, ConfigMap and storage claim/data:
bash scripts/workloads.sh cleanup
bash scripts/workloads.sh deploy base
bash scripts/workloads.sh verify base
python3 tests/test_cluster_check.py
```

Cleanup leaves the namespace, unrelated objects, node labels, images and cluster
intact. It waits for Backend Pods to release storage before deleting the claim.
Run lifecycle operations sequentially; no concurrency or experiment reset
framework is provided. `test` compiles and runs the dependency-free .NET console
integration suite in an SDK container as non-root with a read-only root. Its
fake HTTP server and real filesystem permission checks are isolated from kind.
`verify` uses Python's standard library, local port-forwards, and the actual
cluster. Storage verification replaces only the Backend Pod; base verification
does not modify resources. See [actual results](../docs/T02_VERIFICATION.md).

See [CI coverage and limitations](../docs/CI.md) for the cluster-free GitHub
Actions quality gate and local commands. Pod replacement/storage tests remain
explicit local integration operations; they are not run by CI.
