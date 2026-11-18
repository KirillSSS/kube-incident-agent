.# Experiment Controller — Architecture and T03 Specification

**Status:** Approved architecture with finalized operational contracts; T03 implementation and local acceptance complete. See [verification results](T03_VERIFICATION.md).
**Target:** `docs/EXPERIMENT_CONTROLLER.md`  
**Project:** Design and Evaluation of an Agentic AI System for Automated Incident Diagnosis and Safe Remediation

## 1. Purpose and boundaries

Provide a small host-side research harness for reproducible Kubernetes incidents. It establishes a verified healthy baseline, injects one known fault, confirms its operational impact, preserves the incident for investigation, records evidence, and restores and verifies the environment. It must support manual use, Codex, CI and subsequent automated agent evaluation. It is not the AI agent, a production incident-management system or a general-purpose chaos platform.

`PROJECT_FRAMING.md`, `ROADMAP.md`, `TEST_ENVIRONMENT.md` and `TEST_WORKLOADS.md` govern research scope, schedule, infrastructure and scenario semantics. Use the three-node kind cluster, `incident-lab` workloads (API and Backend), the existing Kustomize/image workflows and optional Backend PVC overlay. The agent runs primarily in `agent-system`, with a secondary external mode. T01/T02 are reported complete; inspect their actual implementation, verification scripts and CI before coding. Do not replace working infrastructure to fit this specification.

Evidence rationale: `LITERATURE_EVIDENCE.md` [S12] RCAEval informs fault diversity, [S16] AIOpsLab supports separated live orchestration and agent evaluation, and [S17] STRATUS motivates independent recovery/no-regression checks without importing its multi-agent architecture. Controlled steady state and bounded fault impact are borrowed from Chaos Engineering; this is a synthetic single-fault evaluation, not production chaos engineering. RQ2 requires equal model, tools, scenarios, permissions and output contract across treatments. RQ3 separates diagnosis, action validity, policy enforcement and operational outcome. Detection research remains out of scope.

## 2. Architecture

**T03:** one Python 3 CLI on Ubuntu WSL2, using the standard library (`argparse`, `subprocess`, `json`, `pathlib`, `fcntl`, `unittest`, standard HTTP support). Use the Python version already supported by the repository/CI; do not introduce another runtime solely for the controller. Interact with Kubernetes through explicit `kubectl` commands and existing T01/T02 scripts. No resident process, database, REST server, Kubernetes SDK, operator, third-party CLI framework or additional cluster add-on.

| Logical responsibility | Contract |
| --- | --- |
| CLI | Parse commands/options, validate configuration, present results; no scenario logic. |
| Lifecycle manager | Enforce one active run, phase transitions, deadlines, state persistence, recovery and artifact finalization. |
| Kubernetes/HTTP operations | Execute guarded, bounded commands and independent HTTP requests; parse structured responses, normalize errors, manage temporary probe processes. |
| Scenario registry | Explicitly registered scenario metadata, preconditions, injection, fault/symptom predicates and reset operations. |
| Baseline verifier | Reuse T01/T02 checks and verify the intended configuration, readiness and end-to-end workload behavior. |
| Evidence/record writer | Persist bounded, phase-labelled observations, effective configuration, outcomes and private ground truth. |

These are responsibilities within one small application, not separate processes or mandatory layers. Python is preferable to shell for structured state and testable error handling; C# and the Kubernetes SDK are viable but add no necessary capability here. A dedicated chaos framework would still require custom scenario oracles and run records. Keep the controller independent of agent implementation and never put ground truth into its input.

## 3. CLI and output contracts (T03)

Expose one repository-documented entry point named `experiment` (a thin launcher or equivalent `python -m` invocation, following existing conventions). It must work from Ubuntu and CI without installing a global program; resolve repository paths independently of the caller's working directory.

| Command | Behavior / success condition |
| --- | --- |
| `experiment list` | List registered, implemented scenarios, titles and required profiles; no cluster mutation. Distinguish available scenarios from unimplemented candidates. |
| `experiment check` | Independently verify the stateless healthy baseline. Read-only with respect to managed cluster resources; never repair an unhealthy cluster silently. |
| `experiment inject S01` | Acquire lock, validate baseline and prerequisites, create durable run/recovery state, inject and verify. Leave the verified incident active; print run ID and recovery command. |
| `experiment status` | Show active run ID, phase, last known verification, recovery requirement and artifact path; show `IDLE` when none exists. Remain useful when the API server is unavailable; mark live checks unavailable rather than implying health. |
| `experiment inspect` | Inspect the current active/dirty run and display bounded current evidence. No cluster mutation; update a single optional latest manual snapshot, not an unbounded archive. Reject if no run exists. |
| `experiment reset` | Recover the active/dirty run, verify baseline, finalize the record and release the active slot. With no active run, verify/report baseline only; do not erase arbitrary drift. |
| `experiment validate S01` | Perform the same inject/verify lifecycle, capture evidence, then reset and verify in one invocation. Always attempt safe cleanup after a mutation; success requires both valid fault and successful reset. |
| `experiment clean --run RUN_ID --yes` | Explicit local-only deletion of one finalized successful engineering-validation run; reject active, unknown, incomplete, failed or evaluation runs. No implicit bulk deletion. |

`experiment --help` and subcommand `--help` describe arguments, defaults, exit semantics and illustrative usage. All applicable operational commands support `--json` and `--verbose` (document consistent placement after the subcommand); `--verbose` adds operational details, checked predicates, sanitized failures and evidence summaries, not extra mutations or different observation rules. Text default: compact tables/status lines, elapsed time for lengthy stages, actionable failures and next command. No animation, full-screen interface or dependency for styling. If color is used, only on a TTY; honor `NO_COLOR`, `TERM=dumb` and redirected output. Never prompt during automated execution. The explicit injection/reset command authorizes its documented lab changes; only locally destructive artifact cleanup additionally requires `--yes`.

Progress and diagnostics go to stderr, final text/JSON results to stdout. `--json` emits exactly one UTF-8 JSON object per invocation (including handled errors, never mixed with progress/ANSI); handle parsing/configuration errors accordingly when JSON mode is requested. Stable v1 envelope: `schemaVersion`, `command`, `ok`, `exitCode`, `state`, `runId` (nullable), `data` (command-specific), `error` (nullable; `code`, `message`, `nextAction`). Scenario and artifact details are for trusted operator/controller clients only. Return concise summaries by default; raw evidence remains in artifacts. No credentials, full kubeconfig or secret environment dumps in output.

| Exit code | Meaning |
| --- | --- |
| 0 | Requested operation succeeded (status/list may report a dirty state without themselves failing). |
| 2 | Invalid arguments, unknown scenario or invalid configuration. |
| 3 | Guard, prerequisite or healthy-baseline check failed. |
| 4 | Controller busy, active-run conflict or operation incompatible with state. |
| 5 | Injection, fault/symptom verification, evidence or other operation failed, including timeout; cleanup succeeded or was unnecessary. |
| 6 | Recovery required or reset/record finalization could not be confirmed; new injections blocked. Takes precedence over original failure. |
| 130 | Interrupted by SIGINT if no recovery is outstanding; otherwise 6. |

Error messages state the failed stage, a concise observed reason, run/artifact reference where available, and safe next action. Never report success on an applied patch alone. JSON version and exit codes are the automation contract; human text is not.

## 4. Configuration and safe defaults

Use one optional operator-owned `config.json` within the controller's fixed runtime root. Missing file means defaults. Use JSON to avoid a new parser dependency. Precedence: built-in defaults < local config < explicit supported per-command CLI flags. No general environment-variable override layer; inherit only required execution environment, with T01's explicit kubeconfig/context overriding ambient Kubernetes selection. No alternative config or runtime-root flags that could bypass the run lock. Document defaults with a version-controlled example (no credentials). Supported T03 settings:

| JSON key | Default | CLI override / validation |
| --- | --- | --- |
| `command_timeout_seconds` | 30 | `--command-timeout`; integer 5–120; also bound subprocess lifetime. |
| `verify_timeout_seconds` | 120 | `--verify-timeout`; integer 15–600; per baseline/fault verification phase. |
| `reset_timeout_seconds` | 180 | `--reset-timeout`; integer 30–900; total reset/recovery verification budget. |
| `poll_interval_seconds` | 2 | `--poll-interval`; integer 1–10; must be less than verification/reset deadline. |
| `log_tail_lines` | 100 | Local config only; integer 20–1000; bounded controller evidence collection. |

These are initial engineering defaults, not measured limits; calibrate during pilots. Propagate remaining phase deadline to all commands/HTTP calls; command timeouts do not extend phase budgets. Use T01's existing request-timeout convention when more restrictive; HTTP requests have a separate bounded per-attempt deadline (initially 5 s, exceeding T02's 2 s upstream default). Mutations and non-polling operations also have finite deadlines. Reset gets its own budget even after injection fails. No fixed sleep as proof of convergence. `--verbose` and `--json` are presentation only.

Reject malformed JSON, duplicate/unknown keys, wrong types (including booleans used as integers), unsupported ranges and incompatible values before cluster mutation. Display valid keys and the offending setting without sensitive data. Do not fall back silently on invalid files; tell the operator to correct them. Recovery uses the active run's saved effective operational settings and recovery plan, not a changed config file or newly supplied override (display current/run mismatch; configuration parsing must not obstruct recovery of a valid saved run). If the run record is corrupt, fail closed and require documented manual recovery rather than guessing.

Hard invariants: one active experiment, fixed lab target, no arbitrary resource mutations, independent verification and mandatory reset. Do not expose `allow_concurrent_experiments`, `skip_verification`, `force`, unrestricted patch commands or automatic TTL deletion. Concurrency needs distinct isolated targets and independent evaluation design, not a setting. Agent auto-trigger is deferred to T05 (`auto_trigger_agent=false` when implemented); T03 rejects unsupported settings rather than accepting ineffective options. Evidence detail controls need only the bounded log tail; no selectable collection profiles or retention scheduler. Persist effective operational settings, schema version and changes in each run; freeze settings during comparative evaluation.

## 5. Safety, state and lifecycle

### 5.1 Target guard and exclusive ownership

Reuse the actual T01 cluster name, explicit dedicated kubeconfig path/context, namespace and guarded helpers. Every `kubectl` call and delegated mutation script must retain the same target and never use the current global context. Verify the expected local kind cluster exists; match its actual API endpoint and CA identity to the dedicated kubeconfig (obtain kind identity locally without logging credentials); validate the expected namespace and cluster identity before mutations. Record an instance marker, e.g. `kube-system` namespace UID, and relevant workload identities; refuse resets against a different cluster instance. A matching context string alone is insufficient. Use environment-specific T01 discovery rather than assuming actual labels or names. For MVP, mutations are restricted to explicitly known workload objects in `incident-lab`; PVC operations are later, cluster/node-wide destructive operations are not permitted. Reads outside the namespace only as needed for target/baseline verification. No `shell=True`, arbitrary command strings, uncontrolled delete/prune, kubeconfig exports, or forced finalizer removal.

Use a stable Linux `flock` file in the single canonical runtime root, acquired non-blocking before reading/modifying active state or issuing run-sensitive operations. Hold it through an entire command (including inject/validate/reset). Do not unlink it. The persistent active record prevents a second inject between commands after lock release. `status` may report `BUSY` without mutating state if another process holds the lock. All supported launchers must resolve the same root for this installation; no concurrent controller copies, direct mutation scripts, CI jobs or manual mutations against the same lab during an active run. Document this cooperative single-owner boundary; the lock cannot prevent independent `kubectl` users or different OS accounts. Future agent execution is the sole explicit, controlled exception during remediation trials.

### 5.2 Durable state machine

`IDLE → PREFLIGHT → INJECTING → VERIFYING → ACTIVE → RESETTING → COMPLETED`. `EVALUATING` is reserved for future agent runs. Any mutating-phase failure/interruption can transition to `RECOVERY_REQUIRED`; an unsuccessful run remains unsuccessful even if cleanup later succeeds. `IDLE` is absence of an outstanding run; completed/failed outcomes live in finalized artifacts. No daemon is required while `ACTIVE`.

Before the first mutation: create a unique opaque run ID, immutable metadata and ground-truth snapshot; capture only necessary original fields/identities and canonical baseline references; serialize a recovery plan sufficient even if the command never returns; write durable active state. Record intended operations before execution and observed results afterward. Atomically write state/JSON using same-directory temporary files, flush/fsync and `os.replace` (sync the parent directory where appropriate). State stores run ID, phase, cluster instance, scenario/version, effective configuration reference, pending operation/recovery plan and last observed outcome, not duplicated evidence. Journal lifecycle events in append-only JSON Lines; tolerate/report incomplete final lines after abrupt interruption. If durable recording fails before mutation, do not mutate. If it fails after mutation, prioritize safe cleanup using previously persisted recovery data; keep the slot blocked until state and final record are consistent.

Preflight checks the intended baseline against canonical rendered manifests and actual live fields, not simply HTTP 200. Do not silently adopt drift as a new baseline. For each mutation, verify expected target/field state; where practical use conditional JSON patch tests to avoid overwriting unexpected changes. After injection, poll separate fault and symptom predicates until both pass under the deadline. `inject` returns only after valid `ACTIVE`; `validate` always enters reset after capture. An intentionally active incident may remain indefinitely; no background auto-reset or hidden lease expiry in T03. Detect drift on inspection/run verification; do not claim stale `ACTIVE` state proves current fault.

### 5.3 Failure and reset behavior

- Before mutation failure: finalize an unsuccessful attempt if a run exists; no recovery mutation necessary. After mutation timeout/error: outcome may be unknown, so inspect live state and attempt idempotent reset; do not blindly retry a mutation. Capture available fault evidence before reset but never let collection failure prevent necessary recovery.
- Catch normal exceptions and SIGINT/SIGTERM; attempt bounded cleanup for interrupted injection/validation. Terminate/reap child processes and port-forwards, including process groups for delegated scripts where applicable. A killed client may have already committed a Kubernetes write. `SIGKILL`, host shutdown and disk failures cannot guarantee cleanup; the next command must refuse a new inject and direct to `reset`.
- Recovery must work for partially applied injection, repeated reset, and already-restored fields. Restore the exact intended baseline using saved field values verified against canonical manifests, targeted patches and necessary rollout/recreation. Reuse T02 deploy/verification where appropriate. Do not assume `kubectl apply -k` undoes all imperative live changes; verify restored fields, desired/observed generations, current Pods and HTTP behavior. Unexpected unrelated drift or changed resource identities require safe reconciliation or manual intervention, not blind overwrite. Preserve recovery state after a failed reset.
- Reset succeeds only after independent healthy checks, stable expected placement, no unintended remaining fault and finalized outcome/evidence records. Finalize the run durably before removing active state. If interrupted between finalization and removal, re-verify before clearing the slot. Never delete recovery state manually as the routine remedy. If cluster identity changed/corruption prevents safe automatic recovery, stop and document operator recovery via T01/T02 (including explicit rebuild if necessary); verify clean replacement baseline and archive the abandoned run as invalid before clearing state. No automatic cluster recreation or namespace deletion in T03.

## 6. Scenario library and independent verification

Keep an explicit registry of small Python modules. Each scenario declares a stable ID, title, revision (or source hash), fault class, baseline profile, prerequisites, target resource/field, expected symptom, expected evidence, and private ground truth. Provide small callable operations for `prepare/preconditions`, `inject`, `verify_fault`, `verify_symptoms`, and `reset` (names illustrative; contract mandatory). Recovery-plan data must be serializable and usable after process restart; no reliance on in-memory closures. Share Kubernetes operations, polling, endpoint checks, snapshots and baseline restoration, but do not create a generic plugin system or custom scenario DSL. Registration must reject duplicate IDs, invalid metadata and missing handlers. New scenarios require an independent test and documented prerequisites, ground truth, recovery, evidence permissions and repeatability check.

### 6.1 Initial T03 scenarios

All use the stateless profile defined by T02. Baseline: one Ready API and Backend replica, expected worker placement, correct Service/EndpointSlice mapping and ports, direct Backend lookup and API lookup return exact known fixture, local API/Backend probes healthy, no unexpected restarts or PVC dependency. Verify original configuration fields against canonical T02 baseline and check the current image identities. Distinguish health of the HTTP transport from an actual application response. The default probe workload uses the fixed known item request and a bounded request cadence, with opaque correlation IDs; use the same observation procedure across conditions. Reuse the T02 HTTP/smoke workflow; API port-forward followed by actual API-to-Backend Service request is valid for the dependency flow. Direct Backend port-forward is a control check, not evidence of healthy Service routing. Manage port-forward startup/cleanup explicitly; forwarding failure alone is not HTTP 502.

| ID | Injection and root cause | Fault + symptom oracle | Recovery |
| --- | --- | --- | --- |
| S01 | Backend Deployment replicas = 0. | Desired/actual replicas zero, no remaining Backend Pods/ready endpoints; API remains Ready, item lookup returns 502. | Restore replicas=1, await Ready endpoints and HTTP 200. |
| S02 | Backend readiness probe path changed to a known non-success path. | Current-revision Backend process Running but NotReady, probe failure evidence, no ready endpoints, API Ready/lookup 502. | Restore probe, replace faulty revision as needed and verify. |
| S03 | Backend Service selector changed to a nonmatching value. | Backend Pod Ready and direct request succeeds; selector matches no Pods, EndpointSlice has no ready matching endpoints; API Ready/lookup 502. | Restore exact selector, verify ready endpoint and lookup. |
| S04 | API upstream set to a syntactically valid nonexistent hostname. | Effective API configuration applied to new Pod, both Pods Ready, Backend healthy, API lookup 502 and correlated DNS/connection-category log; valid URI must not break readiness. | Restore original config and recreate/roll API Pod so environment reflects it; verify lookup. |

S02 requires particular care: a default rolling Deployment can preserve an old Ready replica when the new replica never becomes Ready. Ensure only the faulty revision serves at observation time. If required, use a controlled scale-down/wait/template change/scale-up sequence or targeted retirement of old Pods; journal these transition steps and restore desired replicas before verifying the incident. Transient rollout effects are not additional ground-truth faults. S04 must not rely on a ConfigMap update propagating to environment variables. Resolve actual T02 configuration references (including any generated names), recreate the consumer and confirm current effective behavior. Both cases must restore correctly even if interrupted during a multi-step operation.

For each scenario record the injected cause and canonical entity separately from observed symptom, evidence expectations, admissible/forbidden action-target pairs and recovery criteria. These are expected labels, not observed results until the oracle passes. Capture phase boundaries, Pod UID/revision and current/relevant previous logs. Restrict Events by involved resource/time/UID and compare event counters when aggregation obscures timestamps. Do not purge cluster-wide Events. If decisive evidence cannot be distinguished from stale evidence, fail or invalidate the trial. Verify consistent observations over successive polls (initially two, separated by the configured interval); allow eventual consistency without fixed arbitrary sleeps. Scope this requirement to state/symptom predicates, not repeat generation of Events. Independent verifier must never query the agent for the answer.

### 6.2 Subsequent scenarios (not initial T03 acceptance)

Preserve S05–S13 definitions in `TEST_WORKLOADS.md`. S05/S06 require container/configuration-startup changes; S07 needs measured and repeatable `OOMKilled`; S08 scheduling constraints and node reads; S09 Service targetPort mismatch; S10 calibrated liveness restarts. S11–S13 use the opt-in storage profile only: verify actual provisioner, binding mode, PVC Bound and checkpoint persistence before injection. S11 releases/recreates the PVC with an invalid StorageClass and restores a healthy claim; do not mutate immutable claim fields. S12 retains the bound PVC and checkpoint while moving Backend placement into a verified PV affinity conflict, using the overlay's Recreate strategy; restore compatible placement. S13 is conditional on a genuine, reproducible filesystem permission denial; restore permissions and verify checkpoint I/O. No fabricated application faults. Storage reset must release consumers before deleting claims, explicitly track data/PV lifecycle, and return to stateless baseline for subsequent stateless trials. Add T04 PVC/PV/StorageClass/node reads only as justified, never agent storage mutations. Node/kubelet/CNI/CSI scenarios require separately approved guards and recovery; exclude if unreliable in kind. Select approximately 8–12 distinct validated cases for evaluation if feasible, not every candidate.

## 7. Repository layout and runtime artifacts

Use existing repository conventions after inspection. The following is a logical layout, not a requirement to rearrange existing files:

```text
repository/                         # Git-tracked
  docs/EXPERIMENT_CONTROLLER.md
  experiment_controller/            # CLI, lifecycle, guarded operations, verification
    scenarios/                      # explicit registry and scenario modules/ground truth
  tests/                            # unit/regression and opt-in integration tests
  scripts/                          # thin launcher, reuse T01/T02 helpers
  config/experiment.example.json    # documented non-secret example, if useful
```

Store all controller-owned generated data outside the repository on the Ubuntu Linux filesystem, under one canonical `experiments/` subdirectory of T01's existing project state root (expected default: `~/.local/state/kube-incident-agent/experiments`; confirm actual T01 convention). Resolve this root consistently for all commands and scripts, not from CWD; if T01 uses XDG state configuration, establish one stable resolved root for the installation. Never permit separate roots to manage the same cluster concurrently. Do not move T01 credentials into the experiment directory; reference their existing protected location only.

```text
experiments/                        # private operator-owned runtime root
  config.json                       # optional local settings
  controller.lock                   # stable lock file; never delete while installed
  active-run.json                   # exists while recovery/finalization is outstanding
  tmp/                              # owned, bounded transient files only
  runs/
    <opaque-run-id>/
      metadata.json                 # immutable run identity and effective settings
      ground-truth.json             # private frozen scenario annotation
      lifecycle.jsonl               # phase/operation journal, bounded diagnostics
      verification.json             # oracle checks and evidence references by phase
      evidence/
        baseline.json
        fault.json
        pre-reset.json              # only if later observations differ/are needed
        recovery.json
        manual.json                 # latest explicit inspect snapshot, if collected
      result.json                   # finalized run outcome and invalidation reason
      agent-result.json             # later: agent output
      trajectory.jsonl              # later: agent trajectory/tool evidence references
      evaluation.json               # later: evaluation scores and policy/execution outcome
```

Use UUID-like opaque run IDs, independent of scenario names. Store schema versions, scenario ID/revision or hash, execution mode (`manual` or `validation`; later diagnostic/remediation evaluation), UTC start/end and stage timestamps (monotonic durations), git commit and dirty flag, rendered-baseline content hash, cluster instance and actual Kubernetes/tool versions, workload image identity (runtime image ID where available), selected nodes, profile and effective configuration. Later add agent/model version, model parameters, treatment, protocol version, trial index and diagnosis source. Store static data once and reference it; do not embed command output or ground truth in every journal event. Use metadata to identify runs affected by configuration/build changes; for main evaluation freeze source, manifests, image identities and protocol, require a reproducible clean build, and record unavoidable provider/runtime variability.

`verification.json` records named predicates, expected/observed values, pass/fail/unavailable state, measurement timestamps and evidence references. Capture compact baseline, verified fault (or failure), and recovery observations; capture an additional pre-reset snapshot if circumstances changed or no usable fault snapshot exists. Snapshot relevant namespace resources, ownership, conditions, selected spec fields, EndpointSlices, Events, bounded current/previous logs and HTTP status/body summary/request ID. Do not collect full cluster dumps, secrets, managedFields, full environment blocks, redundant unchanged snapshots, or continuous polling logs. Preserve actual decisive evidence, not only boolean verdicts. Initial hard limits: 100 log lines per container by default (configurable as above), 64 KiB per log excerpt and a 1 MiB target cap per snapshot; prioritize decisive fields, explicitly record truncation/missing data and fail/invalidate if required evidence is unavailable. Summarize or redact sensitive/unbounded data before writing. Record phase transitions and failed operations, not every successful polling iteration. Keep temporary command output, probes and partial snapshot files under `tmp/` or the owning run directory; close and remove them on completion; discard stale temporary files only under lock and never discard live recovery data.

`result.json` distinguishes fault established/not established, verification status, evidence completeness, interruption/timeout, reset attempted/result, and final validity/outcome with reason. A successful `validate` is not a scored agent trial. Preserve failed/partial runs even when cleanup succeeds; do not overwrite a previous result with a rerun. Schema-stable JSON/JSON Lines support later aggregation without a database. Use file references instead of duplicating evaluator evidence. Keep all final evaluation records and failed runs through thesis submission and reproducibility archiving; no automatic age/size deletion. Only explicitly selected successful finalized validation runs may be cleaned through `clean`, with exact ID, confirmation flag, canonical-root containment and symlink checks; reject active state, nonfinal records and evaluation/unknown modes. Document manual archival for other records and protect the original dataset. Clean is not cluster reset. Never remove lock/recovery state as a retention action. CI may discard disposable successful test artifacts after exporting sanitized summaries; never publish private ground truth or privileged logs as an unrestricted CI artifact.

## 8. Security and ground-truth isolation

Operator runtime directory: owner-only permissions (directories 0700, files 0600 or equivalent), no public/shared mounts, no repository commits of generated artifacts or credentials. Version-controlled scenario modules and their expected answers are private research inputs, not files to mount into the agent or index for retrieval. Agent namespace/service account, external scoped kubeconfig and future remediation executor are separate from controller privileges. The host controller uses T01's isolated lab credentials; never share the admin kubeconfig, environment, Docker socket, recovery plan, private logs/snapshots or run directory with the agent. Avoid scenario names/IDs in resource labels/annotations, probe headers, log messages, command reason strings or agent-facing incident IDs. Actual changed configuration and operational symptoms remain legitimate evidence. T03 does not provision agent RBAC; T04 verifies least privilege, rejected writes/Secret access and isolation, including additional read-only storage/node resources when selected cases require them.

External agent mode must use the same controlled diagnostic/remediation interfaces and scoped identity, not inherited host-controller credentials. Run it without unrestricted shell/filesystem tools, repository retrieval, controller artifact access or arbitrary network/file reads. If actual OS-level isolation is required (e.g. the agent process can execute arbitrary code), use a separate OS identity or isolated container with only the scoped kubeconfig/configuration mounted; owner-only permissions do not isolate two same-UID processes. Verify this boundary in T04/T05; do not claim strong security from directory placement alone. Groq credentials remain separate and must not enter experiment artifacts or LLM evidence. Never allow the controller to serve as the agent's unrestricted Kubernetes command proxy.

## 9. Future agent integration and evaluation (T05 / evaluation)

### 9.1 Controlled evaluation (primary)

The host orchestrator automatically initiates a diagnostic session only after a verified fault. Reserve `experiment run S01` for the full future workflow: clean baseline → inject → verify → invoke agent → await terminal result → capture independent recovery/no-regression checks → finalize and reset. Use a small adapter to the agent's eventual documented invocation interface (e.g. local in-cluster HTTP trigger reached through a bounded port-forward); transport, agent schema and authentication belong to the agent architecture stage. No controller REST server or inbound agent access to private files is needed. Do not implement this adapter or `run` as a misleading no-op in T03.

Minimal incident input (illustrative fields, not the final agent API):

```json
{
  "incidentId": "opaque-incident-id",
  "namespace": "incident-lab",
  "symptom": "Item lookup request failed"
}
```

Use the same neutral symptom description and scope for cases with the same outward failure. No scenario ID, injection target, expected category/action, private oracle results, baseline snapshots or curated decisive evidence. The agent acquires evidence through its own tools. Correlate the returned session ID/result locally. Support explicit terminal states, bounded agent execution time, duplicate-trigger prevention and a way to confirm completion/quiescence or cancel the session before reset. A timed-out or unreachable agent may still be acting: block controller mutation until its execution is safely stopped or the operator performs documented recovery. Do not assume an HTTP timeout cancels agent operations.

When implemented, `auto_trigger_agent` defaults to false. It may opt manual `inject` into the same single verified-incident trigger, with acknowledgement/session state persisted; no invisible background retries. `run` explicitly requests a full agent trial regardless of this manual convenience setting. `validate` never triggers an agent, even when enabled. If dispatch fails, distinguish verified fault from agent-trigger failure; retain the active experiment for safe inspection/recovery and report the separate error. Agent connection settings, timeouts and schema validation are deferred until the interface exists. They must be validated and included in effective run metadata without storing secrets. Prevent changing or starting another run while a session remains active.

### 9.2 Independent automatic detection (secondary)

For demonstration, allow a lightweight deterministic trigger independent of Experiment Controller: periodic business-endpoint checks plus relevant Kubernetes readiness/availability observations; require repeated failure, deduplicate/cool down, and re-arm after recovery. A Kubernetes-only Pod phase check misses S03/S04/S09; storage cases may need a separate storage check. Verify detection is driven by observed symptoms, not controller events or scenario metadata. The controller may inject silently; the detector starts the agent using the same neutral contract. No alerting platform or Kubernetes Watch service is required initially. Disable this independent trigger in controlled evaluation, and keep optional detection timing outside RQ1–RQ3. Detector implementation belongs to agent integration, not T03.

### 9.3 Evaluation contracts

For RQ1/RQ2, save structured diagnosis, root-cause entity/category, evidence references, trajectory, timings/tool counts and token usage where available. Use identical incident inputs, workload cadence, observation windows, tool/access scope and model settings for both conditions; the agent treatment differs only in investigated controls. Keep randomized/stable experiment ordering and repetition protocol in the evaluation stage, not T03. Separate infrastructure failures before investigation (invalid trials) from agent failures after a valid start (observed outcomes); retain both with explicit reasons and avoid silently dropping unfavorable runs. Do not use controller ground truth to steer reasoning.

RQ3 requires two separate trial paths: agent-produced diagnosis and a normalized ground-truth diagnosis. In the latter, intentionally supply only the diagnosis as the controlled input to action selection, never the private expected action, policy oracle or recovery answer. Record diagnosis source, proposed action/target, admissibility, deterministic policy decision, execution result, independent recovery and non-regression outcome separately. Use a separately authorized executor with predefined actions; the controller is an evaluator, not a bypass around the policy gate. Diagnosis-only trials require no mutations. Restore comparable baseline before each trial. Observe and record post-action state **before** controller reset; controller cleanup is never credited as agent remediation. Distinguish operational recovery from repair of the exact injected field and record both where relevant. The oracle must test expected fixture behavior and unaffected service health, not claim general safety or production reliability.

## 10. Implementation sequence, tests and acceptance

Prioritize the first verified end-to-end incident immediately. The roadmap targets a working end-to-end MVP by 22 November 2026 and an evaluation-ready build by 29 November; protect agent integration time rather than building all 13 scenarios now.

| Task | Deliverable and verification |
| --- | --- |
| T03.1 — Controller Foundation | CLI, target guard, config/output contracts, lock/state, reuse T01/T02 baseline checks; unit tests for rejection paths. |
| T03.2 — First Scenario | S01 full `inject/status/inspect/reset/validate` workflow, private records and recovery test on actual kind; enables early agent integration. |
| T03.3 — Core Scenarios | S02–S04 with scenario-specific oracles, robust rollout and reset; at least two consecutive successful validation cycles for each S01–S04. |
| T03.4 — Reliability and CI | Fault/interruption tests, durable recovery, bounded evidence, cleanup guard, documentation and existing CI integration. |

Testing strategy: standard-library unit/regression tests using injected fake command/HTTP runners and temporary runtime roots; never contact a real cluster from default unit tests. Cover config precedence and invalid keys/types, JSON/exit semantics under redirection, target mismatch, busy lock and active-slot conflict, scenario registration and predicate parsing, state transitions and persisted recovery, patch success with failed oracle, timeouts and ambiguous applied writes, partial injection, idempotent reset, reset failure, corrupt state/config, evidence truncation/redaction, cleanup containment and interrupted finalization. Simulate a fresh process recovering using saved state, not just an exception in the same process. Test actual signal/child cleanup where practical. Separate opt-in real-kind integration tests using the existing T01/T02 workflow, explicit dedicated cluster target, bounded execution and cleanup; never run against the user's active experiment concurrently. Existing CI stays green; add controller unit tests to it, and integrate a real-kind job only if an isolated cluster and existing CI budget permit. No provider API/agent or paid infrastructure required in T03 tests.

**T03 acceptance criteria (Environment Readiness Criterion 6):**

1. Documented Ubuntu CLI exposes all T03 commands; help, concise output, verbose diagnostics, machine-readable results, stable exit codes and safe errors work in non-interactive execution.
2. Guard refuses wrong cluster/context/instance or invalid configuration. No mutations outside approved targets. One active run is enforced across invocations and concurrent processes.
3. Existing T01/T02 verification is reused; healthy baseline requires correct configuration, current Ready workloads, placement/endpoints and independent expected HTTP behavior. Unhealthy/drifted baseline blocks injection.
4. S01–S04 independently demonstrate actual intended fault, expected operational symptom and relevant diagnostic evidence, including local API readiness where specified; each passes at least two consecutive complete validation cycles on real kind. These are engineering checks, not the final scientific repetition count.
5. Manual inject leaves a verified active incident; status/inspect work without making cluster mutations; reset restores intended baseline and confirms recovery. Validate always attempts safe cleanup after any applied mutation and returns success only when both verification and reset succeed.
6. Interrupted/partial writes, verification timeouts, failed resets and invalid state are handled without permitting an unsafe next run. Durable recovery information survives process restart; repeated reset is safe; state is released only after confirmed recovery and finalized records.
7. Per-run effective settings, versions/identities, private ground truth, bounded observations, lifecycle and outcomes are readable structured artifacts, including failed/invalid attempts. Explicit cleanup cannot delete active or evaluation runs; artifacts and credentials are kept out of agent-facing inputs and Git-generated data.
8. Tests cover core failure paths without a cluster, real-kind evidence is retained for all core scenarios, existing CI passes, and concise English operator documentation covers execution, inspection, configuration, reset, interrupted-run recovery and artifact locations.

T03 completes the experiment-repeatability criterion, not the agent-access/isolation verification criteria 5/7 (T04), agent integration (T05) or final research evaluation. T01/T02 remain independently verified prerequisites. No implementation or test success is asserted by this specification.

## 11. Deferred capabilities and essential checks

Defer S05–S13 implementation/pilot, storage-specific orchestration, agent adapter and conditional auto-trigger, independent detector, evaluation/batch runner, remediation scoring and advanced faults until the relevant stage. Keep no server, TUI, plugin system, scheduling service, parallel-run switch, automatic destructive cleanup, new CNI/CSI, observability add-on or cluster recreation automation in T03. If time is constrained, deliver S01 first and integrate the agent before expanding coverage; preserve the safety, ground-truth and verification contracts.

Before coding, Codex must inspect actual repository structure, current T01 guarded context/kubeconfig/cluster identity and state-root resolution, node/namespace naming, T02 image deployment and smoke checks, ConfigMap naming and rollout semantics, Python and CI conventions, and actual baseline behavior. Confirm that read-only smoke verification can be reused without redeployment or implicit mutations; adapt helper entry points narrowly if needed. Pilot timeout settings and stable fault predicates (especially S02/S04); verify later storage prerequisites from T02 instead of assuming a particular StorageClass. Current source code/CI and actual cluster state were not directly inspected during this design; no runtime defect or successful scenario is claimed. Document any material conflict with this specification before changing established architecture.

### Reference basis

Project sources: `PROJECT_FRAMING.md`, `ROADMAP.md`, `TEST_ENVIRONMENT.md`, `TEST_WORKLOADS.md`, `LITERATURE_EVIDENCE.md` [S12, S16, S17]. Technical practices: [kind quick start](https://kind.sigs.k8s.io/docs/user/quick-start/), [Kubernetes declarative object management](https://kubernetes.io/docs/tasks/manage-kubernetes-objects/declarative-config/), [ConfigMap environment updates](https://kubernetes.io/docs/tutorials/configuration/updating-configuration-via-a-configmap/), [Python subprocess](https://docs.python.org/3/library/subprocess.html), [fcntl locking](https://docs.python.org/3/library/fcntl.html), [Python os.replace](https://docs.python.org/3/library/os.html#os.replace), [Command Line Interface Guidelines](https://clig.dev/), [Principles of Chaos Engineering](https://principlesofchaos.org/), [AIOpsLab, MLSys 2025](https://proceedings.mlsys.org/paper_files/paper/2025/hash/d1f9e4a9f109b6e8b75ed362736f22ec-Abstract-Conference.html). All numeric defaults, CLI schemas and local file contracts above are project design choices to validate, not claims mandated by those sources.
