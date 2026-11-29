# T04 verification — 29 November 2026

## Status

**The two remaining follow-up findings are ready for final targeted review. Live acceptance remains blocked by T02.**
Docker Desktop 4.99.0 / Engine 29.9.3 was reachable from Ubuntu 22.04 WSL2
(linux/amd64). `kind get clusters` found the existing `kube-incident-agent`.
T01 passed with three Ready nodes, Kubernetes v1.36.4 and kubectl v1.36.1.
The controller reported IDLE, target reachable, no active run and no recovery required.

`bash scripts/workloads.sh verify base` exited 1 at the zero-restart assertion.
Both workload Pods were 1/1 Ready with restartCount 2. `scripts/experiment check --json`
therefore exited 3. Separate read-only T02 image checks matched both running images to
the accepted build `c22e6e9c6ca8f8c2bd2e1c0145f1008352c9795150c71d991387d87c4768d4f1`.
Each Service had its expected EndpointSlice address on port 8080. Operator port-forward
GETs returned both readiness responses and the expected API/Backend item-1 fixtures.
The workload verifiers and historical controller records were preserved. Restoration
of the zero-restart baseline needs a separate operator decision before deployment.
The cluster had no `agent-system` namespace. No manifests, image loads or injections
were performed during this review preparation.

## Reader contract

The image runs one readiness-only process. For engineering verification the operator
can open the same binary's `collect` command inside the Pod. Each invocation owns one
session. Send one newline-terminated JSON array of 1–3 independent typed requests per
line. Each response is an array of views or a validation rejection. Example input:

```json
[{"tool":"list_workloads"},{"tool":"list_pods","app":"backend"},{"tool":"get_service","name":"backend"}]
[{"tool":"get_deployment","name":"api","section":"containers"},{"tool":"get_config_map","name":"api-config"}]
[{"tool":"probe_http","target":"api","endpoint":"item"}]
```

Use a returned Pod name and UID for logs and direct Backend probes. Use the probe's
request ID to filter logs. Use the returned `cursor` with the original list query.
Use `{"tool":"get_evidence","evidenceId":"<UUID>","offset":5}` in the original
session, substituting the returned ID and `nextOffset`. The original source, call,
collection times, object identity/version when available and observation ID survive
historical retrieval. A live repeat makes another API request. ReplicaSet-to-Deployment
ownership is checked for inventory members, named Pod reads, logs and direct Pod probes. Checks across
resources are sequential and cannot provide an atomic cluster snapshot.

The reader uses core Events for a Pod UID previously verified in the same session, selected by subject and time, and a positive
projection of workload JSON logs, HTTP bodies and operational configuration. Unrecognized
Event messages are represented by null. Logs retain permitted individual records.
Views hold up to five rows and about 4,000 serialized row characters plus metadata.
Named Pod/Deployment overview and container views are independently selectable.
The reader requests one page of up to 50 resources per call. Log collection is capped
at 100 lines / 64 KiB, probe bodies at 4 KiB and Kubernetes responses at 2 MiB.
An observation retains up to 250 KiB of row data. Oversized composite rows split into field/index paths. Oversized scalar fields
or data beyond the collection budget are omitted with a collection limitation. View omission has a detail offset into stored rows.
Empty pages, transport failures and truncated pages carry distinct evidence.
The session journal is flushed to the bounded evidence volume before a view is returned.
An 8 MiB session budget or a persistence error terminates CLI collection.
Session history is available while the collector process lives. Journal files in
`emptyDir` survive that process, and are lost on Pod replacement.

Probes use GET on the two health paths or the service's fixed item path, port 8080,
with a generated correlation ID, fresh connections, redirects/proxies/cookies disabled.
The reader resolves target identity via the API and uses the ClusterIP or checked
Backend Pod IPv4 address. The approved kind topology uses the default Service
10.96.0.0/12 and Pod 10.244.0.0/16 ranges. An address outside these ranges fails closed.
External mode requires an explicit single-context JSON kubeconfig, an inline CA,
loopback HTTPS endpoint and reader token. Both modes verify the authenticated
username via SelfSubjectReview before collection.

## Offline verification

Run from the repository root on Ubuntu. Package restore needs NuGet access or
a populated cache. Tests use fake Kubernetes and probe HTTP handlers.

```bash
dotnet restore agent/Tests --locked-mode
dotnet run --project agent/Tests --no-restore -c Release
dotnet publish agent/Reader --no-restore -c Release -o /tmp/t04-publish
python3 -m unittest discover -s tests -p 'test_*.py'
kubectl kustomize .workloads/manifests/base > /tmp/t04-base.yaml
kubectl kustomize .workloads/manifests/storage > /tmp/t04-storage.yaml
kubectl kustomize infra/agent > /tmp/t04-reader.yaml
python3 tests/check_reader_render.py /tmp/t04-base.yaml /tmp/t04-reader.yaml
docker build -f agent/Dockerfile --target tests -t kube-incident-reader-tests:t04 agent
docker run --rm --network none --read-only --tmpfs /tmp:rw,noexec,nosuid,size=16m kube-incident-reader-tests:t04
docker build -f agent/Dockerfile -t kube-incident-reader:t04 agent
bash scripts/workloads.sh test
```

The initial offline run used temporary Linux SDK 10.0.404, locked KubernetesClient 21.0.41,
and checksum-verified kubectl v1.36.1. Release publish, the .NET tests, both renders,
the rendered ConfigMap allowlist comparison and all 59 Python regression tests passed.
Offline tests exercise batch rejection, cursor scope, historical detail and fresh IDs,
RBAC and missing-object responses, cancellation, timeout, projection and storage bounds,
Pod UID mismatch, configuration, Events, sanitized correlated logs and probe targets.

The 27 November pre-review pass recorded 61 Python tests, both reader builds and
230 workload assertions. It also checked the build context, normalized publish
timestamps, the external smoke stream and the rendered ConfigMap allowlist.
The table below identifies the revised images for acceptance.

## Independent review corrections

| Finding | Evidence contract and regression |
| --- | --- |
| H1 | A probe records the HTTP status as soon as headers arrive. A body deadline or I/O error yields Partial with that status and `failurePhase=responseBody`. Caller cancellation yields Cancelled and stops the batch. A pre-response failure has a null status and `failurePhase=beforeResponse`. S03 checks the Service UID, fresh connection, absence of headers and transport/interruption evidence. The typed boundary exercises 200 headers followed by the real eight-second deadline, caller cancellation and I/O failure, plus pre-header counterparts. |
| H2 | A primary Pod 404 yields NotFound. A failed ReplicaSet or Deployment lookup after a successful Pod read retains Pod identity/version, unresolved ownership and the failed operation, name and status. The result is Partial. A missing log subresource or failed identity check after collection preserves the observed Pod and marks log attribution unverified. Tests cover both ownership lookups across four tools and a nested log 404. |
| H3 | The host verifier applies the T03 scenario contracts to reader rows. Only explicit endpoint readiness false counts as unready. S02 requires a replacement Pod with Ready=False, a UID-matched container view and an Unhealthy kubelet readiness HTTP 404 Event for that Pod in the observation window. S04 compares the parsed literal origin with the hostname in a fresh, current-container API lookup log for the probe request ID. Tests include positive S01–S04 fixtures, liveness, wrong reporter/UID, unknown readiness, stale/future times, mismatched origin, stale correlation and incomplete HTTP responses. |
| M1 | Structured HTTP/log projections report restricted fields without retaining arbitrary names or values. A restricted body is Partial even if all expected fixture fields survived. Service summaries count selector conditions and policy exclusions. Additional permitted operational selectors are stored as detail rows accessible by offset. A cursor, a view offset and a collection-limit message distinguish another API page, retained detail and discarded data. Tests check secret canaries in the journal, historical selector detail, two nonempty EndpointSlice pages and the real 2 MiB handler with declared and streamed overflow. |
| M2 | An inventory row marked verified requires the Pod → ReplicaSet → approved Deployment UID chain. A session can query Events for that previously verified name/UID even after Pod removal. Event rows identify that historical attribution basis. Current and previous logs use the selected container ID, current ID, restart count and before/after Pod identity. Missing or changed identity suppresses unattributable log lines. Tests inspect the actual log query including previous, timestamps, tail, byte and time bounds, changed previous ID, Pod replacement, missing status and separate-session Event denial. |
| M3 | A historical view retains the original call ID, source, evidence/view IDs and observation times. Each successful retrieval appends a separate journal record referencing the original call and view. Aggregate one tool execution per journal `execution.callId` and sum that record’s `operations` once. A live probe plus one historical read produced two executions, one Kubernetes request, one HTTP probe and one evidence retrieval. Rejected inputs have a separate rejection record. |

Release publish passed. The .NET contracts passed on the Ubuntu SDK and in the pinned non-root
test container with network disabled and a read-only root. All **70 Python tests**
passed, including the independent scenario counterexamples. The existing workload
container passed **230 assertions**. Base, storage and reader Kustomize rendering,
placeholder and ConfigMap checks, Python compilation, Bash syntax and whitespace
checks passed locally. Hosted GitHub Actions remains unverified.

| linux/amd64 image | Docker config ID from two clean builds |
| --- | --- |
| kube-incident-reader:t04 | `sha256:2c5502fc4d1ab8c2fd0a8fb8883ea00e2ee38e2be8e961969d7c8a008252d9f3` |
| kube-incident-reader-tests:t04 | `sha256:1509045bd8a63e73f81f704c5beda9bc568695195acc1cca89cc7d11139756e2` |

Both images run as 1654:1654. The inspected runtime contained the published
reader with DLL SHA-256 `bf627a73a4596ec11f42c8fdfdab2395e3a343df0b9ffcb3711628c49a039000`.
The checks for absence of /src and /tests passed. To repeat the identity check, add `--no-cache`
to each reader build above, build both twice and inspect after each pair with
`docker image inspect --format '{{.Id}}' kube-incident-reader:t04 kube-incident-reader-tests:t04`.

## Final targeted follow-up

Allowed operational ConfigMap values retain their existing types. Rejected
values appear as null, are named in `restrictedSettings` and count toward
`excludedSettingCount`. An absent key is missing from the settings map.
Deployment and Pod container views report `valueStatus` for each visible
environment entry (included, absent, reference or restricted). Restricted
entries increment `excludedEnvironmentCount`. A restricted operational
entry makes the observation Partial with a policy limitation. The original
allowlists still govern the sanitized values and references.

The typed reader contracts verified allowed values, missing values and the
reviewed out-of-policy origin and timeout for both ConfigMap and Deployment
reads. The journal contained neither rejected value. The Bash regression
executes the documented pre-deletion guards with stubs. A successful empty
PVC query continues, an existing PVC exits 1, and a failed empty query
propagates exit 23 without reaching the continuation marker.

## T02 baseline restoration (separate authorization required)

On 27 November all three Docker kind nodes started at 22:30:44 UTC. Both
workload containers on different workers last terminated at 22:30:45 with
exit 255 and reason Unknown. Their replacements started at 22:30:49/50.
System Pods also reported restarts at that time. The earlier container start
was 20 November 18:16:44 for both workloads. A shared runtime restart is the
likely explanation for the most recent increment. The Events list was empty,
so the precise shutdown trigger and first restart cause remain unverified.
The 28 November T01 check passed and controller status was IDLE/reachable.
Strict T02 stopped at its zero-restart assertion.

After separate authorization, reserve the dedicated cluster exclusively. Replace
just the two named stateless Pods, one at a time, using their existing controllers
and templates. Each single-replica service can be briefly unavailable. Run in
Bash from the repository root. Stop if an identity, profile or guard has changed.
The PVC check requires a successful query and an empty list before replacement.

```bash
set -euo pipefail
k=(kubectl --kubeconfig "$HOME/.local/state/kube-incident-agent/kubeconfig" --context kind-kube-incident-agent -n incident-lab --request-timeout=30s)
idle() {
  scripts/experiment status --json | python3 -c 'import json,sys; s=json.load(sys.stdin); sys.exit(s["state"]!="IDLE" or s["data"]["target"]!="reachable" or s["data"]["recoveryRequired"])'
}
idle
bash scripts/cluster.sh check
test "$(bash scripts/workloads.sh source-id)" = c22e6e9c6ca8f8c2bd2e1c0145f1008352c9795150c71d991387d87c4768d4f1
pvcs=$("${k[@]}" get pvc -o name) || exit $?
test -z "$pvcs" || exit 1
replace_reviewed_pod() {
  local app=$1 pod=$2 uid=$3
  idle
  PYTHONPATH=tests python3 - "$app" "$pod" "$uid" <<'PYGUARD'
import sys
from verify_workloads import expected_build, resource, verify_image, workload_pods
app, name, uid = sys.argv[1:]
d = resource("deployment", app)
assert d["spec"]["replicas"] == d["status"]["readyReplicas"] == 1
assert not d["spec"]["template"]["spec"].get("volumes")
p, = workload_pods(d, resource("replicasets")["items"], resource("pods")["items"])
assert (p["metadata"]["name"], p["metadata"]["uid"]) == (name, uid)
c, = p["status"]["containerStatuses"]
assert c["ready"] and c["restartCount"] == 2
verify_image(app, d, p, expected_build()[app])
PYGUARD
  "${k[@]}" delete pod "$pod" --wait=true --timeout=120s
  "${k[@]}" rollout status "deployment/$app" --timeout=180s
  "${k[@]}" get pods -l "app=$app" -o json | python3 -c '
import json,sys
p, = json.load(sys.stdin)["items"]
c, = p["status"]["containerStatuses"]
assert p["metadata"]["uid"] != sys.argv[1] and c["ready"] and c["restartCount"] == 0' "$uid"
}
replace_reviewed_pod backend backend-5c89d6dcb7-9tkqq 655cf39f-7826-4ca7-af67-420474f876e9
replace_reviewed_pod api api-5f67c7bf8-75n4s ced2e5cf-ac31-41ca-9a81-352c9c716f3f
bash scripts/workloads.sh verify base
scripts/experiment check --json
```

## Deployment and permissions (pending live acceptance)

Reserve the dedicated lab exclusively. Run the following in Bash **after deployment
approval**, with Docker, kind and kubectl available, and accepted T03 workloads already
healthy. Stop on any failed guard. Run once for the new Deployment.

```bash
set -euo pipefail
k=(kubectl --kubeconfig "$HOME/.local/state/kube-incident-agent/kubeconfig" --context kind-kube-incident-agent --request-timeout=30s)
scripts/experiment status --json | python3 -c 'import json,sys; s=json.load(sys.stdin); sys.exit(s["state"]!="IDLE" or s["data"]["target"]!="reachable")'
bash scripts/cluster.sh check
bash scripts/workloads.sh verify base
scripts/experiment check
expected=sha256:2c5502fc4d1ab8c2fd0a8fb8883ea00e2ee38e2be8e961969d7c8a008252d9f3
test "$(docker image inspect --format '{{.Id}}' kube-incident-reader:t04)" = "$expected"
kind load docker-image --name kube-incident-agent kube-incident-reader:t04
"${k[@]}" apply -k infra/agent
"${k[@]}" -n agent-system rollout status deployment/incident-agent --timeout=120s
"${k[@]}" -n agent-system get pods -l app=incident-agent -o custom-columns=NAME:.metadata.name,IMAGE:.status.containerStatuses[0].imageID
umask 077
receipts=$(mktemp -d "$HOME/.local/state/kube-incident-agent/t04-review.XXXXXXXX")
python3 tests/verify_reader_isolation.py --expected-image-id "$expected" | tee "$receipts/isolation-and-image.txt"
reader_dir=$(mktemp -d)
trap 'rm -f -- "$reader_dir/kubeconfig"; rmdir -- "$reader_dir"' EXIT
python3 scripts/reader-config.py "$reader_dir/kubeconfig"
bash scripts/verify-reader.sh "$reader_dir/kubeconfig" | tee "$receipts/rbac.txt"
# Resolve the current Pod identity on the healthy baseline. The reader rechecks ownership.
smoke=$("${k[@]}" -n incident-lab get pods -l app=backend -o json | python3 -c '
import json,sys
p, = json.load(sys.stdin)["items"]
m = p["metadata"]
print(json.dumps([{"tool":"list_workloads"},{"tool":"probe_http","endpoint":"ready","target":"backend"},
                  {"tool":"probe_http","endpoint":"ready","target":"backend-pod","name":m["name"],"uid":m["uid"]}]))')
printf '%s\n' "$smoke" | "${k[@]}" -n agent-system exec -i deployment/incident-agent -- dotnet Reader.dll collect |
  tee "$receipts/in-cluster.json" | python3 tests/check_reader_smoke.py
```

The Role in `incident-lab` grants get/list on Pods, Services, core Events, Deployments,
ReplicaSets and EndpointSlices, get on pods/log and get on ConfigMap/api-config.
The rendered workload check fails if approved names drift. The binding names only
`agent-system:incident-agent-reader`. The live permission verifier uses its token,
checks whoami, performs allowed reads, requires authenticated 403s for Secrets,
unapproved ConfigMaps, cross-namespace Pods, a server-dry-run patch and subresource
requests against a nonexistent Pod. The isolation verifier inspects the admitted Pod's
mounts, identity and filesystem. It checks the Pod's observed imageID against
the node's CRI digests and the reviewed Docker config ID. Record actual results and the deployed image ID
before accepting these boundaries.

For an external smoke test on a Linux Docker host with access to the dedicated
loopback API, mount only the short-lived reader file into the built image. The
container runs as the file owner's non-root UID. External Service and Pod network
reachability must be measured separately. Docker Desktop host networking may need
explicit platform support. A credential-free TCP check from the runtime image reached
the dedicated host endpoint 127.0.0.1:38301 in this environment. TLS authentication
and both workload probe paths remain pending. Keep comparative trials in-cluster.
Continue in the same Bash shell:

```bash
printf '%s\n' "$smoke" |
  docker run --rm -i --network host --read-only --cap-drop ALL --security-opt no-new-privileges \
    --user "$(id -u):$(id -g)" --tmpfs "/evidence:rw,nosuid,noexec,size=9m,uid=$(id -u)" \
    --mount "type=bind,src=$reader_dir/kubeconfig,dst=/reader.json,readonly" \
    kube-incident-reader:t04 collect --reader-config /reader.json |
  tee "$receipts/external.json" | python3 tests/check_reader_smoke.py --external
rm -- "$reader_dir/kubeconfig"
rmdir -- "$reader_dir"
trap - EXIT
```

## Scenario acceptance (opt-in, pending)

After **explicit injection and recovery approval**, run each command from the root
under exclusive lab ownership. The wrapper uses the existing controller to inject,
checks the active run ID before verification and reset, then verifies recovery.
An interrupted/unsuccessful injection can leave a reserved slot. Inspect
`scripts/experiment status --json` and follow [controller recovery](CONTROLLER_OPERATIONS.md).
Retain the controller records. The host verifier has the scenario assertions.
The reader receives only diagnostic requests.

```bash
set -euo pipefail
for scenario in S01 S02 S03 S04; do
  bash scripts/verify-reader-scenario.sh "$scenario" --inject-and-reset | tee "$receipts/$scenario.txt"
done
scripts/experiment status --json | tee "$receipts/final-status.json" |
  python3 -c 'import json,sys; s=json.load(sys.stdin); sys.exit(s["state"]!="IDLE" or s["data"]["target"]!="reachable" or s["data"]["recoveryRequired"])'
```

| Scenario | Required live reader observations |
| --- | --- |
| S01 | Zero desired replicas, zero reported replicas or omitted zero status, no Backend Pods or ready endpoints, local API ready, item lookup 502. |
| S02 | Running/NotReady Backend, incorrect readiness path, fresh kubelet HTTP 404 readiness Event for that UID, no ready endpoint and API 502. |
| S03 | Mismatching app selector, empty endpoints, Ready Backend Pod with direct 200 fixture, fresh Backend Service failure before response headers and API 502. |
| S04 | Ready API Pod with literal upstream origin, API 502, same request ID and effective hostname in its upstream failure log, healthy direct Backend fixture. |

Close T04 after the image, actual credential, mount isolation, external mode and all
four live checks have recorded results. T05.1 can consume the typed contracts once
the live acceptance gate is met.
