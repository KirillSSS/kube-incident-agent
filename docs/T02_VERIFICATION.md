# T02 verification — 15 November 2026

Scope: `TEST_WORKLOADS.md` T02 criteria 1–10 and Environment Readiness Criterion
4. Work performed on `feature/k8s-test-environment` in the existing Ubuntu/WSL
repository. The user-supplied, untracked `TEST_WORKLOADS.md` was read and left
unchanged. No commits, pushes, machine-wide changes, or T03 implementation.

## Environment and decisions

Initial inspection: all three kind v1.36.4 nodes Ready; no `incident-lab`
namespace or pre-existing workloads/claims. Linux Docker/kind/kubectl available;
no host .NET SDK. The existing hostname labels identify worker and worker2,
so no node-label or T01 configuration changes were required. All kubectl
operations explicitly use the dedicated kubeconfig and `kind-kube-incident-agent`
context. Only named T02 resources in `incident-lab` were created/modified/deleted;
the existing provisioner handled associated PV data lifecycle.

The newer workload specification explicitly approves opt-in storage, superseding
the older environment document's deferred-storage wording. The default remains
stateless. No other architectural deviations were needed.

Builds/tests ran in pinned official .NET containers. Resolved with
`docker buildx imagetools inspect`; pulls/builds succeeded using a temporary
empty Docker config to avoid the existing incompatible Windows credential helper.
Actual SDK: **10.0.404**; ASP.NET Core and .NET runtime: **10.0.15**.

| Identity | Value |
| --- | --- |
| SDK manifest digest | `sha256:fe0fd4e93bd2fbb47c883b7a6369e5c8d3db8bf01cdc5981f6ee35fbdf3ff4fb` |
| Runtime manifest digest | `sha256:bfd912c83295ce66d4b706ebb8541b9f14259b0e76fbb88b2751f58ce2399d2e` |
| Final source build ID | `e412b7549e5c6d0ca8d9e9c127312940644535d8eace86b79e0fc3bb75b2a36d` |
| Final API Docker image ID | `sha256:2c9c269a61f644c38cbd04104727abb6a71037f60fea9df1f6e8f9049b5b324f` |
| Final Backend Docker image ID | `sha256:b7e38e37d6c7b3e2d50dad43891dbdad1bd6f50f43445c5da53fca4b15ddd361` |

Images are named `kube-incident-api:t02-<build ID>` and
`kube-incident-backend:t02-<build ID>`. `.workloads/image-identities.txt` records
local image IDs; generated manifests are ignored. Build sources, project files,
Dockerfiles, and NuGet configuration are version-controlled candidates. No
PackageReferences or package feeds are used. Repeating the initial builds hit
cache and returned identical tags/IDs; cross-machine bitwise image reproduction
without cache was not established. Record actual image IDs per evaluation run.

## Application tests

`DOCKER_CONFIG=/tmp/t02-docker-config bash scripts/workloads.sh test`:
**PASS: 206 application contract assertions** on the final source. The console
test harness runs actual HTTP processes as UID 1654 in an SDK container with a
read-only root and bounded temporary filesystem. No kind faults are injected.

Coverage: both exact fixture results; malformed/unknown IDs; encoded trailing
newline rejection; stable error shape; bounded/generated/forwarded correlation;
upstream 404 propagation; unexpected 400/401/403/429/500/503/302 → 502;
malformed/incomplete/oversized JSON → 502; connection refusal and real `.invalid`
DNS failure → 502; delayed fake Backend → 504; no application retries/redirects
on tested upstream responses; invalid configuration fails startup. API health
remains 200 with unavailable/invalid-DNS Backend and after timeout. Structured
logs distinguish DNS, connection and timeout; health logs are suppressed.

Storage tests: disabled routes 404; fresh checkpoint 404; idempotent PUT 204;
exact 13-byte file; GET after process replacement; real file permission denial
produces generic read/write errors while Backend readiness and catalog stay
healthy. The first test run had an invalid test-client non-ASCII header that the
.NET client refused before sending; replacing that test input with printable
unsafe punctuation fixed the harness. Final review tightened full-string ID
validation and added the encoded-newline cases before the final successful run.

## Executed cluster workflows

Commands used: `bash scripts/workloads.sh build`, `load`, `deploy base`,
`verify base`, `deploy storage`, `verify storage`, `storage-off`, `cleanup`,
and `inspect`'s underlying kubectl observations. Builds publish both projects
with warnings treated as errors. Both Kustomize configurations rendered
successfully using `kubectl kustomize`; deployment uses `kubectl apply -k`.

Initial stateless verify passed with API on `kube-incident-agent-worker` and
Backend on `kube-incident-agent-worker2`. Both fixture IDs returned exact values
through API and directly from Backend; invalid IDs returned 400 and unknown IDs
404. Services were ClusterIP with matching selectors, numeric port 8080, one
ready EndpointSlice backend per Service. Correlated IDs were found in both
services' Kubernetes logs and response headers.

Security assertions passed against live Deployment/Pod specs: non-root UID/GID
1654, RuntimeDefault seccomp, drop ALL, no escalation, read-only root, no service
account token, explicit requests/limits and local-only probes. `kubectl exec`
confirmed UID/GID 1654, `/app` non-writable and no token file. No startupProbe was
needed: all observed starts completed within the rollout timeout without restarts.

Measured initial runtime `/proc/1/status`: API RSS **82,308 KiB** (80.4 MiB),
Backend RSS **78,620 KiB** (76.8 MiB). Per-Pod requests 100m/128Mi, limits
500m/256Mi. WSL: 3.1 GiB used, 12 GiB available, 4 GiB swap unused. Node-container
snapshot: control-plane 641.1 MiB/24.21% CPU, worker 237.4 MiB/6.00%, worker2
210.1 MiB/3.78%. CPU values are instantaneous Docker percentages, not service CPU
peaks. These support baseline smoke feasibility, not load-test sizing.

## Storage observations

Verified StorageClass `standard`: default=true, provisioner
`rancher.io/local-path`, `WaitForFirstConsumer`, reclaim policy Delete.
Claim: 64Mi, ReadWriteOnce, Filesystem, Bound. PV hostPath is under
`/var/local-path-provisioner` on worker2; required PV node affinity is
`kubernetes.io/hostname In [kube-incident-agent-worker2]`. Automated storage
verification asserts these settings and the actual overlay mount/strategy.

The existing provisioner created `/data` root:root mode 0777, mounted read/write;
UID 1654 created app:app mode 0644 `checkpoint.txt` (13 bytes). `fsGroup` did not
change ownership and is not relied on to repair hostPath. No privileged init
container, extra provisioner, or weakened base security was added.

Two initial cycles passed checkpoint PUT 204 → GET fixed value → Backend Pod
replacement → GET same value with unchanged claim UID:

- PVC `a8ff342e-71d0-4432-bc9a-f82f655e4de1`, PV
  `pvc-a8ff342e-71d0-4432-bc9a-f82f655e4de1`;
  `backend-76bfc9c68-s5gfr` → `backend-76bfc9c68-tltpz`.
- Fresh PVC `18248459-a3a9-480e-854c-82a234e1b9d9`;
  `backend-76bfc9c68-rtv6t` → `backend-76bfc9c68-nx4v2`.

After each, `storage-off` removed the consuming Deployment, waited for Pods to
release the mount, deleted the PVC, waited for PV deletion, and restored base.
The first hostPath directory was independently confirmed absent with
`docker exec ... test ! -d <exact directory>`. Base verification then confirmed
no PVC, STORAGE_DIR, volume or mount and checkpoint routes 404. Attempting
`deploy base` with an existing claim correctly failed with an instruction to use
`storage-off`. Full named-resource cleanup followed by base redeployment also
passed. Namespace and T01 infrastructure were retained.

Storage is node-local, not durable across node/cluster loss. The PVC's 64Mi is
not an enforced filesystem quota; RWO does not enforce single-Pod exclusivity.
The checkpoint is serialized and idempotent, not an atomic transaction or a
production persistence guarantee. Kubernetes scheduling, binding/topology and
real filesystem evidence are available for later T03 pilots; none of the
candidate incidents has been validated merely by these healthy tests.

## Final build and acceptance review

After the strict ID-validation correction, the final build above was loaded and
passed base verification, storage verification with another retained-claim Pod
replacement, storage removal, and base verification again. Final storage PVC
was `55ce7d45-c89a-4337-9956-dd63e6344855`; Backend replacement was
`backend-b86d5c9f-r7xrx` → `backend-b86d5c9f-znch7`. That PVC and its PV were then
deleted after release.

At **20:32:13 UTC**, final `bash scripts/cluster.sh check` exited 0:
all three nodes Ready, all four T01 controllers rolled out, all 13 system Pods
Ready, API `/readyz` `ok`. All node pressure conditions False. Final workloads:

- `api-7785899d76-j4c7n`: Ready, zero restarts, worker.
- `backend-b9b48fb8f-xh9z4`: Ready, zero restarts, worker2.
- No PVC in `incident-lab` and no remaining PV. Final base verification exited 0,
  with correlation `smoke-e73ae4c692f94de0861cd0eb0f471777` in both logs.
- API runtime imageID reported the kind import manifest
  `sha256:08ddc63357ebd2242b8faa225ce118c5543b75a8bab04e32d92735146d8e5d83`;
  Backend reported its Docker image ID from the table above. A kind import
  manifest digest can differ from a Docker image config ID.

Warning Events retained two transient connection-refused readiness probes during
earlier Backend startup/replacement. Both affected Pods subsequently became
Ready and had no restarts; no OOM, eviction, or sustained unhealthy state was
observed. These are not claimed as a warning-free or sustained stability test.

| T02 criterion | Status and evidence |
| --- | --- |
| 1. Builds and containers | Passed: pinned multi-stage .NET builds, both containers run, source tags and image IDs recorded |
| 2. Deployment and placement | Passed: apply-k, one Ready replica each on distinct verified workers; final T01 check passed |
| 3. Deterministic contracts | Passed: both fixture IDs, direct/through API, 400/404 assertions in container and cluster tests |
| 4. Independent health | Passed: API local health with unavailable/DNS-invalid Backend; Backend health with actual storage permission denial |
| 5. Upstream error mapping | Passed: real connection/DNS failures, controlled HTTP statuses/payloads and timeout; generic error bodies |
| 6. Correlation/logging | Passed: bounded IDs in responses, both processes' JSON logs and kubectl logs |
| 7. Kubernetes/security/resources | Passed: live assertions on probes, placement, resources, ClusterIP/selectors/EndpointSlices/security; zero observed restarts/OOM |
| 8. Operational repeatability | Passed: documented build/load/apply/inspect/port-forward/cleanup; cleanup/redeploy and repeated healthy checks; no commit made as explicitly instructed |
| 9. Storage overlay | Passed: actual class/binding/PV affinity, non-root mount writes, repeated PUT/GET and retained-claim Pod replacement, including final build |
| 10. Independent stateless base | Passed: consumer release before PVC/PV deletion; base restored without env/mount/claim; storage routes 404 and normal lookups healthy |

Final static checks: `bash -n scripts/workloads.sh`, Python compilation of the
cluster verifier, and `git diff --check` passed. Existing T01 regression suite
`python3 tests/test_cluster_check.py` passed both tests (13 mocked scenarios).
A working-tree credential-pattern scan (excluding Git metadata, generated
artifacts and build outputs) found no key/certificate/token/private-key matches;
this is not an exhaustive secret audit. No credentials or kubeconfig were added.

Environment Readiness Criterion 4 is satisfied for the observed healthy
baseline. Remaining limits: no load/soak/Windows responsiveness guarantee, no
cluster-loss persistence, and no incident/recovery qualification. T03 owns
controlled injection/reset, private ground truth and scenario pilots; T04 owns
agent RBAC/evidence access (including approved storage reads). Agent/Groq and
remediation integration remain later work. None was started here.

## T02 hardening and CI — 16 November 2026

This section records new review corrections; the 15 November results above are
historical observations, not evidence that every later source revision was
deployed. The starting branch was `feature/k8s-test-environment`, with a clean
working tree. T01/bootstrap and workload manifests/application contracts were
not changed. No T03 controller, injection framework or Skill was added.

Corrections:

- Build, rendering and verification now share `workloads.sh source-id`; no
  second source-hash implementation or image metadata file was introduced.
  Verification requires the existing source/build record, both expected image
  records, exact Deployment/Pod references, and the Pod → ReplicaSet → Deployment
  owner chain. Historical and simplified image-record formats are supported.
- The configured image reference, Docker config ID, and observed Pod imageID
  are checked/reported separately. Read-only `crictl inspecti` in the dedicated
  kind node must link the observed config/manifest ID to the recorded Docker
  ID; missing/mismatched metadata fails. The Docker inspect command is bounded
  to 30 seconds. This is a check for the pinned local kind/containerd provider,
  not signed supply-chain provenance or a generic multi-runtime verifier.
- Storage Pod replacement no longer relies on rollout status immediately after
  deletion. A bounded poll requires the old UID to disappear and a new,
  non-terminating Running/Ready Pod with the expected image and controller owner
  chain. The retained claim is rechecked; persistence GET targets that Pod.
  The poll has a 180-second window, plus in-flight API requests bounded by the
  existing kubectl request timeout. No fixed delay substitutes for readiness.
- The .NET log assertions use a five-second condition poll. Focused tests cover
  eventual condition arrival and timeout. Added contract coverage exercises
  headers followed by a slow body, valid JSON padded to 4095/4096/4097 bytes,
  client cancellation followed by a successful request, and actual filesystem
  permission restoration followed by successful checkpoint operations.

New verification results:

| Command/check | Actual result |
| --- | --- |
| `python3 -m unittest discover -s tests -p 'test_*.py' -v` | Passed 12 test methods: existing T01 regressions and 10 new workload-verifier tests with subcases |
| `DOCKER_CONFIG=/tmp/t02-docker-config bash scripts/workloads.sh test` | Passed: 225 application contract assertions |
| Same built contract test image with `docker run --cpus=2 ...` | Passed: 225 assertions; timing-sensitive cases also passed with two CPUs |
| `bash scripts/workloads.sh build` | Both runtime images built; source tag and actual image IDs recorded; no image loading/deployment |
| `bash scripts/workloads.sh render` and both generated `kubectl kustomize` configurations | Passed, no unresolved image placeholders |
| CI's official v1.36.1 CLI download/checksum and render commands | Passed in `/tmp`; client v1.36.1, bundled Kustomize v5.8.1 |
| Checksum-verified actionlint v1.7.12 | Passed after correcting an unsupported job-level `runner` context in the first workflow draft |
| Bash syntax, Python compilation, latest-commit non-Markdown whitespace check, working-tree `git diff --check` | Passed |

Offline identity regressions reject changed sources, missing/stale records,
incorrect Deployment or Pod tags, retagged node images, missing runtime IDs and
unrelated manifest IDs. Positive cases accept the historical build-record
format and correctly related config/manifest IDs. Replacement regressions model
delayed controller creation, old/new Pod overlap, Pending/unready/terminating
Pods, wrong images, and wrong Pod/ReplicaSet ownership; failures time out without
real waiting or contacting Kubernetes. No real Pod was deleted for these tests.

Two actual stale-build detections were demonstrated:

1. After modifying contract tests but before rebuilding, `verify base` exited 1
   with `Workload sources differ from the build record`, before cluster access.
2. After rebuilding, `verify base` exited 1 because the Deployment still uses
   the historical `e412b754...` tag rather than expected `d776562a...`.

The new source build ID is
`d776562ac51c1d7ac4ed3ca82df9b0d32507cd4bb84c7634aba7858cc873dcee`.
Contract tests are part of the existing source fingerprint, so test changes
advance this ID even though production app sources are unchanged. Both runtime
Docker image IDs remained identical to the historical table above; the build
reference still must match for repeatable evaluation records. Do not bypass
the identity gate simply because HTTP behavior is healthy.

At approximately **19:32 UTC**, the unchanged historical deployment passed
separately labelled, read-only health/HTTP/runtime-metadata checks. Both Pods
remained Ready with zero restarts, on their original workers, and no PVC existed.
`bash scripts/cluster.sh check` exited 0: three nodes Ready, API ready, all four
system rollouts and 13 system Pods healthy. The runtime relationship was checked
against the historical build's known IDs, including the API's distinct import
manifest digest. This is intentionally **not** a current-source identity pass.

No `load`, `deploy`, `verify storage`, `storage-off`, `cleanup`, Pod deletion,
PVC removal or cluster recreation was executed for hardening. Current-build
load/deployment refresh requires approval because it rolls workload Pods; that
approval was requested but had not been received when these observations were
recorded. Full persistence/replacement integration remains historical evidence
plus new offline regression coverage, not a newly executed live test.

The new [CI workflow and coverage](CI.md) run the existing console suite, Python
regressions, builds and offline rendering without a kind cluster or secrets.
Actual GitHub-hosted execution and branch-protection enforcement remain pending
commit/push and maintainer configuration; neither was performed automatically.
There are no unresolved code defects identified by these checks. Before T03
trials, refresh the local workload build references with explicit approval and
obtain a passing current-build verifier result. A repository-specific Codex
Skill is deferred until T03 establishes a validated experiment lifecycle.
