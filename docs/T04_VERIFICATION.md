# T04 verification — 30 November 2026

## Status

**T04 passed live acceptance on 30 November 2026. All four scenario verifiers and all four recovery checks passed.**

## Complete live acceptance — 30 November 2026

The working tree was clean at revision `ead7cbcceb01292fa8a3b52658b83b57206645ef`. Docker Desktop 4.99.0 and kind cluster `kube-incident-agent` were available. The preflight passed T01 and strict T02 and confirmed controller IDLE with no active run or recovery required.

| Check | Observed result |
| --- | --- |
| Deployment | The runtime Docker config ID was `sha256:444599ffd4933af9c8def152d58953cbe97ffdc04f2a3728029aaa3e0a1fdfc1`. The unchanged manifests used the same tag, so the operator restarted the reader Deployment after loading the image. Pod `incident-agent-6dcdc94888-xzlkj` became Ready with zero restarts. The live isolation checker matched its runtime digest `sha256:f380ef6c98ebe2d8f080d662ec31ab0712036b0cc2999a8ae4dc343cb4020fbf` to the Docker config via CRI. |
| Access and isolation | The actual scoped ServiceAccount credential passed the allowed-read checks. Secrets, unapproved ConfigMaps and ConfigMap listing, cross-namespace Pods, server-dry-run mutation, exec and port-forward returned authenticated 403s. Live mount, process privilege and private path checks passed. |
| Authentication and reachability | Workload inventory passed in both modes. In-cluster Backend Service and direct Pod readiness probes returned HTTP 200. Both external probes timed out before the workload sent an HTTP response. This reproduces the documented host-network reachability limitation. External API authentication and evidence collection succeeded. |
| Evidence contract | Two live Deployment reads retained the resource UID and produced distinct observation and execution IDs. Historical retrieval preserved provenance and recovered the retained detail row. Four journal entries matched the views and recorded two Kubernetes requests, two historical retrievals and zero HTTP probes. |

The existing independent verifier ran once per fault. Separate capture and audit steps compared the reader EndpointSlice summaries and rows with the API captures across all four runs. Slice UIDs, slice resource versions, member counts, addresses and readiness agreed. All four controller records reported verified reset, validity, comparability and complete controller evidence. Each reset was followed by a separate T01 and strict T02 check and an IDLE status check before proceeding.

| Scenario and controller run | Decisive reader evidence | Verified reset time (UTC, 29 November) |
| --- | --- | --- |
| S01 · `d0bb4dbe15a142d4a9d6927cf3427389` | Only the API Pod remained. Backend desired replicas were zero and actual replicas were omitted. The live API returned `endpoints: null` in a valid slice. The reader returned Success with its identity and zero endpoints. The API item probe returned 502 and local readiness returned 200. | 23:44:07 |
| S02 · `a2cdaf0664bc4b02a623884afa4a834d` | The replacement Backend Pod was Running and NotReady with `/readiness-missing`. Its fresh kubelet readiness Event reported HTTP 404 and matched the Pod UID. The sole slice member was explicitly unready and the API item probe returned 502. | 23:46:36 |
| S03 · `774026bc03c34aeb84d855e648e90dfe` | The mismatching Service selector and a valid slice with `endpoints: null` agreed with the reader's zero count. The direct Ready Backend Pod returned the 200 item fixture. A fresh Service probe returned `Unavailable` with a pre-response transport error. The API item probe returned 502. | 23:49:04 |
| S04 · `0fc59e8c3a5641ae84e977660283b6f0` | The replacement API Pod was Ready and its literal upstream hostname matched the fresh DNS error in the verified current-container log. The log and API 502 shared a request ID. The Backend slice member was Ready and direct Backend returned the 200 item fixture. | 23:51:23 |

The independent journal audit checked session and execution IDs, source and timestamps, and the original call linkage for historical retrieval. The fault sessions recorded 22 source observations, 48 Kubernetes requests, eight HTTP probes and one historical retrieval. The four separate baseline inventories recorded 20 Kubernetes requests. No new integration defect was observed in these runs.

The final T01 and strict T02 check passed at 23:51:44 UTC on 29 November with render SHA-256 `4744a5e48db8951777702b3a5b344c421d6ea7406a37f3b69f738b1db9b704e5`. The reader, API and Backend Pods were Ready with zero restarts. The controller was IDLE, reachable, with no run ID and `recoveryRequired=false`. The private receipts, captures, journal exports and audit results are under `t04-acceptance.5QhY3eEu` in the controller state root. Earlier records remain separately available. This completes the T04 live acceptance gate for T05.1.

## Acceptance preflight — 30 November 2026

`HEAD` was `3694b5424257acac086d23593dc58721b4859a01`. The working tree had unstaged changes in `agent/Reader/KubernetesEvidence.cs`, `agent/Tests/ReviewContracts.cs` and this document. The correction and its regression test were outside the committed revision. The live acceptance precondition requires a committed correction and a clean working tree.

Docker Desktop 4.99.0 (Engine 29.9.3) and kind cluster `kube-incident-agent` were available. The candidate runtime image matched Docker config `sha256:444599ffd4933af9c8def152d58953cbe97ffdc04f2a3728029aaa3e0a1fdfc1`. The existing reader Pod `incident-agent-5d7f899c59-tkmdx` was Ready with zero restarts and runtime digest `sha256:4038343158731615acc043387097a49ef735db2f3db1fdbcd3453a418631d37e` from the previous deployment. `scripts/experiment check --json` passed T01 and strict T02 at 23:38:49 UTC on 29 November (00:38:49 local time on 30 November). The controller was IDLE, the target was reachable, and recovery was clear.

The preflight ended before deployment. Authentication, RBAC, isolation and evidence-contract results from the earlier deployment remain historical evidence. S01–S04 and per-scenario recovery checks are pending for the candidate. This attempt produced no new scenario defect observations. T05.1 readiness remains pending.

## EndpointSlice investigation and verification

The original S01 journal recorded one successful API exchange followed by the reader's incomplete-response guard. It retained no raw body. An exact-version list using the contemporaneous Pod inventory version (393417) returned Expired. In authorized diagnostic run `9628b51b64ed4788b28d1b7bdfdb231a`, the operator captured the Backend EndpointSlice list before injection and during the established fault, and repeated the deployed reader call during the fault. The controller verified reset and comparability. Strict T01/T02 passed afterward and the controller returned to IDLE. The private captures and recovery receipts are in `t04-endpointslice.kiRKzUph` under the controller state root.

The healthy slice had one addressed, ready endpoint. The fault list at resource version 397908 contained one controller-managed IPv4 slice with the same UID and explicit JSON null for `endpoints` and `ports`. The deployed reader reproduced Partial. Offline replay of the captured bytes through KubernetesClient 21.0.41 confirmed that the list metadata, items and slice metadata survived deserialization. Only `slice.Endpoints == null` triggered the old guard. The API server's discovery/v1 OpenAPI schema requires list `items`, slice `addressType` and endpoint `addresses`. Slice `endpoints` is optional. The Kubernetes reconciler maintains a placeholder when it has zero endpoints to publish. [API types for Kubernetes 1.36.4](https://github.com/kubernetes/api/blob/v0.36.4/discovery/v1/types.go) · [EndpointSlice reconciler](https://github.com/kubernetes/endpointslice/blob/v0.36.4/reconciler.go)

The reader now emits a slice summary with its identity and zero members for a null, omitted or empty optional endpoint array. A complete empty list of slices still yields zero rows. Field-specific Partial diagnostics cover missing list version, items, slice identity, address type and endpoint addresses. Existing pagination and readiness rules apply. Normalizing every null collection would also hide a missing required list. Accepting Partial in the verifier would allow a failed collection to satisfy the zero-endpoint predicate.

The same projection serves all four scenarios. S03 can also leave a Service with no matching Pods. A populated slice, including an explicitly unready endpoint, keeps its endpoint rows and conditions. Separate live empty-list queries for Pods, Deployments, Events and EndpointSlices each returned a versioned list with `items: []`. Their list completeness guards still apply.

Replay through the corrected provider produced Success for both captures, one endpoint on the healthy slice and zero on the fault slice, preserving the UID and observed versions. The Release .NET contracts passed on Ubuntu and in the network-disabled, read-only test container. All 71 Python regressions passed. The local candidate runtime Docker config is `sha256:444599ffd4933af9c8def152d58953cbe97ffdc04f2a3728029aaa3e0a1fdfc1` and the test config is `sha256:dc394361be9c4ed787478cf29fb52bf0970f0688ed0a7c80adcba8edb42401a0`. The cluster still runs the reader from the previous acceptance attempt. The next authorized acceptance starts with the candidate image check and S01. Remote CI is unverified.

## Resumed live acceptance

The run started from clean committed revision
`3694b5424257acac086d23593dc58721b4859a01` on Docker Desktop 4.99.0
(Engine 29.9.3) and kind Kubernetes v1.36.4. T01 and strict T02 passed
at 22:34:14 UTC. The Experiment Controller was IDLE, with no active run
or recovery required. The workload source build matched
`c22e6e9c6ca8f8c2bd2e1c0145f1008352c9795150c71d991387d87c4768d4f1`.
The baseline was already healthy after the earlier authorized restoration.

| Acceptance check | Observed result |
| --- | --- |
| Runtime image and isolation | The checked Docker config ID was `sha256:152b835f30381cce462cdd0619b475799a6eb0e35f39a34dfd245b5d5ecd4962`. Applying the same-tag manifests left the template unchanged, so the operator restarted only the reader Deployment. Pod `incident-agent-5d7f899c59-tkmdx` became Ready with zero restarts. CRI verified its runtime digest `sha256:4038343158731615acc043387097a49ef735db2f3db1fdbcd3453a418631d37e` against the Docker config. The admitted mounts, process privileges and absence of private controller, repository and administrative credential paths passed the isolation checker. |
| Effective RBAC | The short-lived token identified `system:serviceaccount:agent-system:incident-agent-reader`. Allowed reads passed for Pods, Services, Events, Deployments, ReplicaSets, EndpointSlices, approved ConfigMap and workload logs. Secrets, ConfigMap list and unapproved ConfigMap get, cross-namespace Pods, server-dry-run mutation, exec and port-forward returned authenticated 403s. The temporary kubeconfig was removed after the checks. |
| In-cluster and external modes | Both modes authenticated as the reader and completed the workload inventory. In-cluster Backend Service and direct Pod readiness each returned HTTP 200 with the expected body. The external container exited 0 and returned a fresh observation for each path with `Timeout`, null HTTP status, `failurePhase=beforeResponse` and `failureKind=interrupted`. These are external workload reachability results. |
| Evidence contract | Two live Backend Deployment reads returned the same resource UID with distinct call and evidence IDs and ordered timestamps. The initial view returned one of two retained rows and a detail offset. History preserved the original source, identity, resource version and collection times. Detail recovered the remaining row without another API call. Four journal execution entries matched the returned execution metadata and counted two Kubernetes requests, two historical retrievals and zero HTTP probes. Each separate smoke batch counted five Kubernetes requests and two HTTP probes. |
| S01 | Manual controller run `0a6c30d4b8074b2da8ed1a1fa1274793` established the fault. The reader returned a verified inventory containing only the API Pod and an API item probe with HTTP 502. Its `get_service_endpoints` observation returned `Partial`, `Required Kubernetes response fields missing`, zero rows and no cursor after one Kubernetes request. The independent reader verifier rejected that observation and stopped before the Deployment replica and local API readiness checks. The controller independently observed zero Backend endpoints in its fault snapshot. The reader's journal identifies the incomplete-response guard, but does not identify which response field triggered it. |
| S01 recovery | The wrapper reset the same run. The finalized controller record reported `reset=verified`, `valid=true` and `comparable=true` for its manual fault and recovery checks. The recovery snapshot showed one Backend endpoint. The post-reset T01 and strict T02 check passed at 22:45:43 UTC with render SHA-256 `4744a5e48db8951777702b3a5b344c421d6ea7406a37f3b69f738b1db9b704e5`. The controller returned to IDLE with no run ID and `recoveryRequired=false`. API Pod `api-5f67c7bf8-5csxk`, replacement Backend Pod `backend-5c89d6dcb7-s6m7k` and the corrected reader were Ready with zero restarts. The workload runtime images matched the pre-injection images. |
| S02–S04 | Skipped after the S01 acceptance failure. |

Private receipts and the exported S01 reader journals are retained under
`t04-final.9GNViKvc` in the local controller state root. The controller run
record and earlier acceptance and transport-diagnostic receipts are retained
separately. Hosted GitHub Actions was not checked during this run.

## Original live acceptance

The original 29 November live run tested clean committed revision
`070bada825816380c1e2e0089b131d2be1bd61d6`. Docker Desktop Engine 29.9.3 and
the dedicated kind cluster were reachable. All three Kubernetes v1.36.4 nodes
were Ready. The deployed reader Docker config ID was
`sha256:2c5502fc4d1ab8c2fd0a8fb8883ea00e2ee38e2be8e961969d7c8a008252d9f3`.
The Experiment Controller reported IDLE, no run ID and no recovery required.

| Acceptance check | Live result |
| --- | --- |
| T02 restoration | The PVC query succeeded with an empty result. The reviewed guards confirmed both old Pod identities, ownership, stateless profile and accepted workload images. Only those Pods were replaced, Backend first. Replacements `backend-5c89d6dcb7-86lzp` and `api-5f67c7bf8-5csxk` were Ready with zero restarts. T01, strict T02 and the controller baseline check passed. |
| Workload identity | Source build `c22e6e9c6ca8f8c2bd2e1c0145f1008352c9795150c71d991387d87c4768d4f1`. API Docker config `sha256:d665b17ab636b4f0ab464205f2c88c26528e8cce4d428f3f3642117e740d002f` and Backend Docker config `sha256:b7e38e37d6c7b3e2d50dad43891dbdad1bd6f50f43445c5da53fca4b15ddd361` matched the runtime identity checks. |
| Agent deployment and isolation | Deployment Ready. Pod `incident-agent-5b8b4bd884-kqp2c` reported runtime digest `sha256:47f43d143e98d531444f4aa6808b455bb3a405dc55f23f02509d2d9643d5751a`, verified against the reviewed Docker config by CRI. The isolation checker passed the reader identity, admitted mounts and privileges, and absence of private controller, repository and administrative credential paths. |
| Scoped reader RBAC | Actual short-lived reader token passed identity and allowed read checks for Pods, Services, Events, Deployments, ReplicaSets, EndpointSlices, approved ConfigMap and workload logs. Authenticated 403 checks passed for Secret reads, unapproved ConfigMaps, cross-namespace Pods, server-dry-run mutation, exec and port-forward. |
| In-cluster reader | Deployment inventory succeeded with the projected reader identity. Backend Service and direct Backend Pod readiness probes each returned HTTP 200 with the expected body. |
| External reader | The external container exited with code 1 and the generic message `Reader initialization, transport or evidence persistence failed.` It emitted zero JSON bytes, so the smoke validator failed to decode input. This stopped the original acceptance run. The follow-up below diagnoses this failure. |
| Evidence contract and S01–S04 | The stop-on-first-failure rule left the dedicated live provenance, completeness, freshness and accounting check pending. S01, S02, S03 and S04 were each unrun. No incident recovery was needed. |

Final `scripts/experiment check --json` passed T01 and strict T02 at 20:31:39 UTC
with baseline render SHA-256
`4744a5e48db8951777702b3a5b344c421d6ea7406a37f3b69f738b1db9b704e5`.
The reader remained Ready with zero restarts. The controller reported IDLE,
reachable and `recoveryRequired=false`. Private receipts were retained under
`t04-review.TJujvbgG` in the existing local controller state root. Hosted GitHub
Actions was unverified at that point.

## External reader failure investigation

The operator's scoped `kubectl auth whoami` identified the expected reader.
Inside the original restricted container UID 1000 could read the mode-0600
credential and write to the evidence tmpfs. Running the original image with
empty stdin reproduced exit 1 before collection or journal access. OpenSSL
verified the same API certificate, CA and IP over TLS 1.3. A temporary diagnostic
build recorded exception types and method names without exception text.
The .NET HTTP client failed in TCP connect with `ConnectionRefused` during
SelfSubjectReview. The endpoint was loopback and .NET bypassed the proxy.
Explicitly excluding loopback from proxying reproduced the refusal.

On Docker Desktop 4.99.0 with the WSL2 backend, an AF_INET socket reached
127.0.0.1:38301. A dual-mode AF_INET6 socket targeting the IPv4-mapped form
of that address received a refusal. Enabling the .NET IPv4-only setting in
the same container made the identity check succeed with the same credential.
This establishes an address-family-dependent failure of the host-network
loopback path in this lab. The earlier successful TCP check exercised IPv4.
The measurements do not identify a specific internal Docker forwarding bug.

The external launcher sets `DOTNET_SYSTEM_NET_DISABLEIPV6=1` for its child
container. The external profile pins its API to IPv4 loopback and its permitted
probe addresses to IPv4 lab ranges. A global image setting would also affect
in-cluster execution. A custom socket connector would add transport code to
the SDK path. The launcher retains the SDK's certificate and identity checks
and introduces no alternate endpoint, route or credential.
[.NET networking configuration](https://learn.microsoft.com/en-us/dotnet/core/runtime-config/networking)

Startup errors now identify the failing stage. Transport, certificate validation,
HTTP rejection, unexpected identity and journal-write errors have separate
sanitized diagnostics on stderr. A failed journal append terminates collection
before a view can be emitted. The external launcher regression checks its
networking and isolation arguments, stdin/stdout behavior and exit propagation.

The corrected external smoke authenticated, listed the two workloads and
returned structured observations for both probes. The Backend Service and Pod
each timed out before response headers from the external container. Both returned
HTTP 200 in a separate smoke through the existing deployed reader. The external
inventory view matched its flushed journal entry, including evidence and session
IDs, rows, execution and one Kubernetes request. Omitting the writable evidence
volume produced exit 1 with no view. A forbidden host, an unrelated CA and a
dummy bearer token produced configuration, TLS and HTTP 401 diagnostics
respectively. Diagnostic receipts are in `t04-external.7K8pd9Tv`, separate from
the original failed run. No agent redeployment or incident injection took place.
The original reader was still deployed during those diagnostics. See the resumed
live acceptance above for the corrected deployment and scenario results. Hosted
GitHub Actions was not dispatched during the investigation.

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
The table below records the images from the external transport correction.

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
test container with network disabled and a read-only root. All **71 Python tests**
passed, including the independent scenario counterexamples. The prior acceptance preparation recorded **230 workload assertions**.
This transport follow-up used the existing workload build. Base, storage and reader Kustomize rendering,
placeholder and ConfigMap checks, Python compilation, Bash syntax and whitespace
checks passed locally. Hosted GitHub Actions remains unverified.

| linux/amd64 image | Docker config ID from two clean builds |
| --- | --- |
| kube-incident-reader:t04 | `sha256:152b835f30381cce462cdd0619b475799a6eb0e35f39a34dfd245b5d5ecd4962` |
| kube-incident-reader-tests:t04 | `sha256:20fefa1aabf39ca9184b403d16d10fcd11f668905b9691b1744782075476bcb3` |

Both images run as 1654:1654. The inspected runtime contained the published
reader with DLL SHA-256 `719f481f100f46f70b88fca5e5758bd7ccaeb1843242aaf49491e458fc507143`.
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

## Deployment and permissions procedure

Reserve the dedicated lab exclusively. Run the following in Bash **after deployment
approval**, with Docker, kind and kubectl available, and accepted T03 workloads already
healthy. Stop on any failed guard. For an updated local image using the same tag,
restart the reader Deployment if applying the manifests leaves its generation
unchanged. The isolation checker then verifies the running image via CRI.

```bash
set -euo pipefail
k=(kubectl --kubeconfig "$HOME/.local/state/kube-incident-agent/kubeconfig" --context kind-kube-incident-agent --request-timeout=30s)
scripts/experiment status --json | python3 -c 'import json,sys; s=json.load(sys.stdin); sys.exit(s["state"]!="IDLE" or s["data"]["target"]!="reachable" or s["data"]["recoveryRequired"])'
bash scripts/cluster.sh check
bash scripts/workloads.sh verify base
scripts/experiment check
expected=sha256:444599ffd4933af9c8def152d58953cbe97ffdc04f2a3728029aaa3e0a1fdfc1
test "$(docker image inspect --format '{{.Id}}' kube-incident-reader:t04)" = "$expected"
previous_generation=$("${k[@]}" -n agent-system get deployment/incident-agent --ignore-not-found -o jsonpath='{.metadata.generation}')
kind load docker-image --name kube-incident-agent kube-incident-reader:t04
"${k[@]}" apply -k infra/agent
generation=$("${k[@]}" -n agent-system get deployment/incident-agent -o jsonpath='{.metadata.generation}')
if [[ -n $previous_generation && $previous_generation == "$generation" ]]; then
  "${k[@]}" -n agent-system rollout restart deployment/incident-agent
fi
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

Run the external smoke on the Ubuntu/WSL host with the reviewed reader image.
The dedicated loopback API must be reachable from a host-network Docker
container. The launcher requests IPv4 sockets for this process, runs as the
non-root host user and mounts only the scoped credential and bounded evidence
tmpfs. Continue in the same Bash shell. Save stdout and validate it after the
reader exits successfully, so a startup failure keeps its own diagnostic.

```bash
printf '%s\n' "$smoke" | bash scripts/external-reader.sh "$reader_dir/kubeconfig" > "$receipts/external.json"
python3 tests/check_reader_smoke.py --external < "$receipts/external.json"
rm -- "$reader_dir/kubeconfig"
rmdir -- "$reader_dir"
trap - EXIT
```

## Scenario acceptance procedure (opt-in)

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
