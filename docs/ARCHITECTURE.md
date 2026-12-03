# Agentic AI System Architecture

**Project:** Design and Evaluation of an Agentic AI System for Automated Incident Diagnosis and Safe Remediation  
**Degree:** Master's in Software Engineering, American University Kyiv  
**Repository path:** `docs/ARCHITECTURE.md`  
**Date:** 27 November 2026  
**Status:** Approved architecture (owner approved the final consolidated review and efficiency refinements); implementation and pilot validation pending.

## 1. Authority, scope and decision status

This specification governs the agent, its diagnostic and remediation boundaries, integration with the existing experimental platform, and implementation acceptance. It is the durable engineering contract for Codex, not a report of implemented agent capabilities or measured research results.

| Source | Authority |
| --- | --- |
| [PROJECT_FRAMING.md](PROJECT_FRAMING.md) | Research objectives, contribution, scope and RQ1–RQ3. |
| [ROADMAP.md](ROADMAP.md) | Schedule, priorities and scope protection. |
| [LITERATURE_EVIDENCE.md](LITERATURE_EVIDENCE.md) | Verified literature evidence and limitations; not runtime requirements or agent input. |
| [TEST_ENVIRONMENT.md](TEST_ENVIRONMENT.md), [TEST_WORKLOADS.md](TEST_WORKLOADS.md) | Lab topology, workload contracts, deployment and candidate scenarios. |
| [T01_VERIFICATION.md](T01_VERIFICATION.md), [T02_VERIFICATION.md](T02_VERIFICATION.md), [T03_VERIFICATION.md](T03_VERIFICATION.md) | Recorded implementation and engineering verification, including superseding build identities. |
| [EXPERIMENT_CONTROLLER.md](EXPERIMENT_CONTROLLER.md), [CONTROLLER_OPERATIONS.md](CONTROLLER_OPERATIONS.md) | Existing controller behavior, private artifacts, guarded mutation, recovery and operational interfaces. |
| [LLM_STRATEGY.md](LLM_STRATEGY.md) | Model selection, provider evidence, economics, model comparison strategy and LLM-specific research rationale. This architecture governs runtime protocol, context, controls, budgets and integration. |
| This document | Latest approved architecture decisions, including the resolutions of previously open design choices in the LLM strategy. |

Use the actual repository and verified implementation for existing interfaces and paths. Do not silently override an established contract or infer an unimplemented capability from a design document. Report material incompatibilities before modifying the architecture or existing T01–T03 behavior. Section 17 records source reconciliation and remaining validation gates. The separate independent LLM review mentioned in `LLM_STRATEGY.md` was not available; its conclusions are not attributed or assumed here.

Requirement labels: **MVP** = initial working agent; **EVAL** = required before the relevant formal integrated evaluation; **OPTIONAL** = only when justified by time or measured need; **DEFERRED** = not part of current delivery; **PILOT** = approved direction with unverified implementation choice or tuning parameter. Unless otherwise marked, an architectural invariant applies whenever the corresponding capability is implemented. Numerical defaults are starting configurations, not experimental findings or immutable requirements.

### 1.1 Objectives and boundaries

- **RQ1 — Diagnostic effectiveness:** diagnose representative, independently established Kubernetes faults using tool-acquired operational evidence; identify the root-cause entity, fault category and causal mechanism.
- **RQ2 — Investigation controls:** compare a competent tool-using baseline with an otherwise equivalent controlled treatment adding explicit hypothesis state, evidence sufficiency and progress/termination controls. Both remain subject to common safety and hard resource bounds.
- **RQ3 — Remediation decisions:** separate diagnosis error from action-selection error using agent-produced and normalized ground-truth diagnoses; assess typed proposals, deterministic policy, selected live execution and independently verified recovery.

The system investigates an existing incident, not its detection accuracy. It does not claim production MTTR improvements, universal RCA correctness, general autonomous safety or superiority to human operators. It is a single-developer local laboratory prototype; no unrestricted shell, arbitrary infrastructure writes, public-cloud integration, multi-cluster management, model training, production-grade HA or broad incident-management platform. Optional incident triggering is a demonstration capability, not a research question.

Design principles: collect selectively; retain permitted primary evidence and its provenance; treat LLM outputs and operational data as untrusted; keep execution and authorization deterministic; permit flexible investigation rather than hard-coded scenario recipes; bound all operations; preserve failed trials; minimize complexity and redundant context. RCAgent, Roy et al., AIOpsLab and STRATUS motivate flexible evidence acquisition, factual reliability and live recovery-aware evaluation (literature sources S14–S17); S19–S20 are relevant but provisional preprints. None establishes the effectiveness of this project's controls. Do not claim novelty solely from agentic tool use, context compaction or a live evaluation harness.

## 2. System architecture and deployment

Use a single-agent modular monolith, a custom bounded investigation loop, and a separate trusted remediation executor. Reuse the implemented host controller, not a second experimental platform.

```mermaid
flowchart TD
  C[Trusted host Experiment Controller] -->|neutral incident / status / cancel| A[Read-only Agent API and Session Manager]
  A --> I[Investigation Engine and Treatment Policy]
  I --> B[Context Builder]
  B --> E[Evidence Store]
  I --> L[LLM Client]
  L --> P[Hosted Groq / later OpenAI]
  I --> T[Validated Diagnostic Tools]
  T -->|read and controlled GET probes| K[Kubernetes API / incident-lab workloads]
  T --> E
  I --> D[Diagnosis Validator / Remediation Planner]
  D -->|typed proposal only| C
  A -->|incremental trace export| C
  C -->|trusted authorization + proposal| X[Separate Policy Gate and Executor]
  X -->|conditional scoped mutation| K
  C -->|independent checks and reset| K
  C --> V[Private ground truth and evaluation artifacts]
```

Arrows indicate interactions, not permission inheritance. Agent and hosted LLM cannot access the private evaluator or executor interface. The controller's privileged identity is never used to bypass the execution policy for an agent proposal.

| Logical responsibility | Contract |
| --- | --- |
| Incident Endpoint / Session Manager | Authenticated start/status/cancel/result/export; exclusive active session, ownership and quiescence. |
| Investigation Engine | Orchestrate decisions, validation, tools, evidence commits, budgets, failure and termination. |
| Investigation Policy | Treatment-specific state, sufficiency gates and progress intervention; no scenario oracle. |
| Context Builder | Stable prompt segments, deterministic evidence selection, bounded context and visibility manifest. |
| Evidence Store | Immutable sanitized observations, identifiable projections, historical retrieval and provenance. |
| Diagnostic Tool Registry / Executor | Typed allowlisted operation definitions, whole-decision validation, bounded execution and partial failures. |
| Kubernetes Evidence Provider | Scoped Kubernetes reads and controlled workload probes; identity and freshness metadata. |
| LLM Client | Provider adapter, structured response handling, token estimation/usage reconciliation, quotas and bounded retry. |
| Diagnosis Validator | Common structural/reference checks; controlled grounding requirements enforced without claiming semantic truth. |
| Remediation Planner | Separate model task selecting a typed recommendation from a frozen diagnosis. |
| Policy Gate / Remediation Executor | Trusted host process validating authorization, fresh preconditions and conditional write; no LLM. |
| Run Journal | Incremental lifecycle, decisions, context, evidence, execution and usage records. |
| Experiment Controller / evaluator | Existing lab ownership, injection, independent oracles, dispatch, recovery/reset and private scoring. |

These are logical responsibilities, not mandatory classes or projects. Keep straightforward code and dependency injection; do not introduce a framework merely for orchestration.

### 2.1 Stack and environment

- C#/.NET 10, ASP.NET Core Minimal API, hosted background service, built-in DI, `System.Text.Json`, official Kubernetes C# client, long-lived `HttpClient` or `IHttpClientFactory` with provider-specific configuration. Verify exact package/API compatibility before pinning. Reuse the existing .NET build/container conventions; no host SDK assumed.
- Existing Python standard-library Experiment Controller and guarded CLI; extend it with a small invocation/export adapter. Docker, kind, Kubernetes YAML and existing Kustomize workflow. JSON/JSONL files instead of database, queue or distributed cache.
- Primary environment: Windows/Ubuntu WSL2, Docker Desktop, one control-plane and two workers, Kubernetes v1.36.4 and kubectl v1.36.1 as recorded at T03. Dedicated context `kind-kube-incident-agent`; current checkout documented in `CONTROLLER_OPERATIONS.md`. Preserve pinned image and existing T01/T02 target guards; do not use ambient kubeconfig or change cluster topology for convenience.
- `incident-lab`: API and Backend Deployments on separate workers, ClusterIP Services, structured logs, local readiness independent of downstream availability. The stateless base is primary; opt-in Backend PVC overlay exists but its fault cases are not validated. Actual build identity and accepted fault definitions are governed by T03, not copied into agent code. The accepted T03 commit is `b4f469e47e2231e08e8445ddfef4be138f147b37`; eight independent engineering validation cycles passed (two per S01–S04). They are not scientific agent trials. Use the corrected workload build and its 10-second API connection lifetime consistently, or revalidate a changed build.
- `agent-system`: one agent Deployment replica and internal ClusterIP Service; non-root, restricted capabilities, no privilege escalation, read-only root filesystem where compatible, modest resource requests/limits, bounded writable artifact volume. No public Ingress, controller files or admin credentials. No rollout or second agent instance during an active trial. Outbound HTTPS to configured hosted inference provider is required.
- External mode uses the same binary and tools with explicitly scoped kubeconfig, no inherited admin context. Prefer isolated container or separate OS identity with only required credentials/configuration; same-UID filesystem permissions are not isolation. Verify DNS, Service/Pod IP reachability separately. If a probe is unreachable, report that limitation rather than broadening permissions or silently substituting a different test. Primary comparative trials are in-cluster; do not mix execution modes within a comparison.

## 3. Incident and session contracts

**MVP:** authenticated invocation, one active session, structured result and cooperative cancellation. **EVAL:** durable controller binding, incremental export and reset barrier (Section 12).

Neutral incident input (illustrative wire representation, schema version 1):

```json
{"schemaVersion":1,"incidentId":"opaque-incident-id","namespace":"incident-lab","symptom":"Item lookup request failed"}
```

Use identical neutral symptoms/scope for incidents with the same outward failure. No scenario ID, expected fault, injection target, private snapshots, expected action or curated oracle evidence. Freeze trusted treatment, model, protocol, limits and requested mode at admission, separately from model-visible symptom text; the model cannot change them.

| Endpoint | Required behavior |
| --- | --- |
| `POST /v1/investigations` | Validate input/config, reserve session atomically, return 202 and session/instance identity; dispatch once. |
| `GET /v1/investigations/{id}` | Phase, progress, instance identity, terminal and quiescence status. |
| `GET /v1/investigations/{id}/result` | Terminal structured result and trace completeness; nonterminal distinguished explicitly. |
| `GET /v1/investigations/{id}/artifacts` | Authenticated bounded export after sequence checkpoint. |
| `POST /v1/investigations/{id}/cancel` | Idempotent request for cooperative cancellation, not proof of completion. |
| `GET /health/ready` | Service readiness, no sensitive metadata. |

Use bearer authentication for operational endpoints, provisioned separately from provider keys; controller reaches the internal service via bounded local port-forward or the equivalent configured external transport. Reject unknown session and malformed requests explicitly. Same incident ID and identical input/configuration returns the existing session; different parameters or another incident during active execution returns conflict. Incident identity is independent of private run ID. No pending queue or parallel investigations. Retain the binding for the lifetime of the installation/session record; see restart limitation in Section 17.

```text
Accepted -> Investigating -> FinalizingDiagnosis
         -> [PlanningRemediation] -> PersistingResult -> Terminal/Quiescent
Any active phase -> Cancelling or failure -> PersistingResult -> Terminal/Quiescent
Process loss -> controller records Interrupted after reconciliation
```

Lifecycle phase is separate from diagnosis and remediation outcome. Planning is omitted for diagnosis-only runs. Execution is external to agent session. The session owns all tasks and cancellation tokens. Propagate cancellation/deadlines to LLM, reads, probes, batch operations and pending work; do not start fire-and-forget tasks. Set `quiescent=true` only when no local operation can subsequently interact with workloads and terminal state is recorded. If persistence fails, stop new actions and report incomplete trace/failure; the controller must still establish quiescence independently before reset. A cancelled HTTP call may continue consuming hosted inference resources but cannot lead to a subsequent local tool operation. Network timeout is not quiescence.

No automatic resume or transparent re-run after process loss. Persist a controller-side binding to the original agent instance; distinguish process/container restart from Pod replacement. In-memory reasoning plus local bounded journal is sufficient; do not add a database or resume engine. Fail closed on ambiguous dispatch/restart (Section 12).

## 4. Investigation loop and decision protocol

**MVP:** application-level structured JSON decisions, one logical decision per analytical iteration, read-only tools, final diagnosis or abstention. **EVAL:** full controlled state, evidence gates and no-progress intervention. No mandatory external judge, separate reasoning call or numeric ESS.

```text
while active:
    check cancellation, deadline and remaining shared hard budgets
    build bounded context and record exact model-visible views
    admit request (reserve completion and finalization capacity)
    obtain one logical structured decision; journal every physical attempt
    validate complete decision before any state update or tool execution
    if invalid: bounded correction with sanitized feedback, or terminal failure
    if Investigate: execute admitted independent tool batch; commit observations
                   update state; apply controlled progress policy if enabled
    if Finalize: validate candidate and apply treatment termination rules
                 accept or return bounded feedback/continue if budget permits
    if Abstain: record inconclusive outcome and limitations
    if no ordinary iteration fits: use reserved finalization opportunity or stop
persist outcome; stop all local work; report quiescence
```

The model may choose tools, change hypotheses, request deeper evidence, conclude or abstain; it cannot change the loop, budgets, identity, authorization or tool definitions. Avoid compulsory tool sequences, fixed alternative counts and scenario-specific diagnostic hints. All model and tool actions must be traceable.

### 4.1 Decision envelope

Common intent enum: `Investigate` (one or more bounded tool requests), `Finalize` (structured candidate diagnosis), `Abstain` (explicit uncertainty/limitations). Intent and payload are mutually consistent; no tools on a final/abstain decision. Use one versioned envelope for both treatments. Controlled-specific fields are required where applicable in Controlled and optional in Baseline.

```json
{
  "intent": "Investigate",
  "hypothesisUpdates": [{
    "hypothesisId": "H02",
    "statement": "Service routing may be misconfigured",
    "status": "Plausible",
    "supportingEvidenceIds": ["E003"],
    "contradictingEvidenceIds": []
  }],
  "unresolvedQuestions": ["Does the selector match observed pod labels?"],
  "toolRequests": [{"tool":"get_service","arguments":{"name":"backend"},
                    "purpose":"Inspect the current service selector"}]
}
```

This is illustrative, not a scenario recipe or a complete JSON Schema. Add typed candidate diagnosis, evidence assessment and optional retention hints in the appropriate intents. Runtime assigns session, decision, attempt, tool-call, evidence and view IDs. Model-proposed hypothesis handles are validated and mapped to runtime records. Evidence references must resolve to views actually exposed; bare observation IDs may identify observations for retrieval, but do not grant knowledge of unexposed fields.

Before execution, validate successful and complete transport, JSON (reject duplicate properties), schema/types/enums/lengths, intent consistency, identifiers and references, tool registry and argument scope, target identity and remaining budgets. Reject a structurally invalid entire decision without executing a valid-looking subset or committing its state changes. Use concise validation feedback for a bounded correction attempt. Validated independent batches may later have partial operational failures; preserve those individually. Strict provider output support never replaces local checks.

### 4.2 Investigation state and progress

Separate immutable observations and journal from mutable investigation state. Controlled maintains a bounded set of hypotheses, leading hypothesis (if any), supporting/refuting evidence references, unresolved material questions, retention hints, recent outcomes and runtime-calculated remaining resources. Hypothesis statuses: `Plausible`, `Supported`, `Contradicted`, `Unresolved`. `Supported` is a model assessment, not an independently confirmed fact. Reopen or replace hypotheses on new evidence; retain historical revisions in the journal. Initial soft limit: 3–5 active hypotheses; no mandatory count. Use compact updates, not repeated long narratives. Baseline can reason and retain observations but is not required to maintain this explicit hypothesis registry.

For both treatments record normalized action identity and meaningful observation changes (not merely new IDs, timestamps or metadata churn). Controlled uses heuristic progress feedback after two consecutive nonproductive decisions; if the next decision still makes no meaningful progress, attempt finalization or terminate `NoProgress`. A refutation, newly exposed relevant view, meaningful state change or justified recheck for eventual consistency may constitute progress. Mere repeated hypotheses or higher self-reported confidence do not. Do not globally ban repeated reads. Pilot the threshold and interpretation; no-progress is not a semantic oracle. Baseline records the same counters but has no additional progress intervention.

## 5. Evidence and tool contracts

### 5.1 Evidence identity and integrity (MVP)

| Layer | Required meaning |
| --- | --- |
| Observation (`EvidenceId`) | Immutable, sanitized actually collected permitted data, including failures and limits. |
| View (`EvidenceId/ViewId`) | Deterministic identifiable projection of that observation, with included fields and omitted/available detail. |
| Model-visible context | Exact selected views sent on an individual request; archive existence does not imply visibility. |

Observation fields: session and originating tool-call ID, source/operation, target kind/namespace/name and UID where available, collection start/end UTC, resourceVersion where applicable, status, permitted primary data, completeness and limitations, parent evidence IDs for derived observations. Preserve resource ownership/Pod revision, container identity, source log timestamps and request correlation where relevant. Assign IDs in runtime, not by trusting model text. Sanitize before storage or inference; primary evidence does not mean unrestricted raw resource JSON. Record observations durably before referencing them in subsequent model input. Views retain original observation time and provenance; do not mutate a historical record to represent latest state. Supersession/freshness annotations belong to current state or later journal records.

`get_evidence` retrieves an existing session-scoped observation/view/section, not current Kubernetes state. Live tools create new observations. A failed, forbidden, empty or truncated collection is not proof of absence. `NotFound` establishes only absence at that specific successful lookup scope/time. ResourceVersion is opaque, not a timestamp or a global snapshot. Different resource reads are not atomic; surface temporal contradictions and UID changes rather than collapsing them. Evidence references for diagnosis must identify actually exposed views, with the original input manifest available to evaluation. Older evidence may explain a causal sequence but is not proof of current health.

### 5.2 Initial static tool catalogue (MVP)

All tools use typed arguments, fixed namespace/scope, bounded collection, structured statuses and tool-specific permitted fields. No raw kubectl, shell, arbitrary JSONPath, file access or user-supplied HTTP URLs. Keep the same enabled catalogue for all comparable trials; do not expose tools based on private scenario identity.

| Tool | Essential evidence / arguments |
| --- | --- |
| `list_workloads` | Compact Deployment inventory, replicas, conditions and identity. |
| `get_deployment` | Named Deployment; relevant spec/status, template, probes and permitted configuration. |
| `list_pods` | Bounded inventory, validated scope/filter; UID, ownership, readiness, restarts. |
| `get_pod` | Named Pod; container state, current/previous termination, labels, probes, scheduling and permitted env references. |
| `get_service` | Named Service; selector, ports and targetPort. |
| `get_service_endpoints` | Named Service; associated EndpointSlices, target identities and endpoint conditions. |
| `get_events` | Allowed resource/time scope; involved UID, reason, message, event times/series counts. |
| `get_container_logs` | Observed Pod/container, current or previous, bounded time/tail, optional correlation filter. |
| `get_config_map` | Approved non-sensitive names/keys only; distinguish literal configuration and references. |
| `probe_http` | Allowlisted logical target and predefined GET endpoint; response status, bounded sanitized body/fixture, timing and request ID. |
| `get_evidence` | Existing observation/view ID, permitted section or bounded detail lookup. |

Read ReplicaSets internally for ownership; do not add a separate model tool unless needed. Add node, PVC/PV/StorageClass, metrics or other reads only when selected additional scenarios justify them, with explicit T04 permission review. The current four stateless incidents need no metrics stack.

`probe_http` permits the known API/Backend Services and an observed current Backend Pod IP (validate identity, namespace, address and permitted port). Use fixed health and catalog paths from `TEST_WORKLOADS.md`, including API `/v1/items/item-1`, Backend `/internal/v1/items/item-1`, `/health/live` and `/health/ready`, port 8080. No arbitrary destination, redirect, method, header or proxy; distinguish transport failure from returned HTTP status. New connection is the approved default for agent diagnostic probes; retain connection semantics and distinguish Service routing from direct Pod reachability. Probe-generated workload logs are real observations; record correlation IDs and operation counts. Do not assume host port-forward proves Service routing, nor broaden reader RBAC to make external probes work.

### 5.3 Progressive retrieval, bounded output and execution

Provide compact overview by default for inventory tools; allow targeted named sections/details without forcing an overview-first workflow. Store sanitized permitted data collected within bounds, return compact views and expose recoverable detail through `get_evidence`. Use a new live read for data never collected or when freshness matters. Mark **projection omission** (stored but not shown) separately from **collection truncation** (not acquired or retained). Do not cut serialized JSON or hide missing fields. Prioritize identity, status, errors and requested fields, with explicit omitted sections and completeness. Lists expose bounded pagination; continuation values are runtime-owned and linked to session/query. Do not interpret absence in a partial page as global absence. Expired/unavailable continuation must be reported; a fresh collection has its own identity/time. Kubernetes list pagination does not make different queries a single snapshot.

Starting limits (PILOT; separate from controller limits): 100 log lines and 64 KiB log excerpt; 256 KiB sanitized stored observation; target 800 and normal max 1,500 estimated tokens per model-visible view; list page size 50, up to three pages per collection operation. Large observations return smaller typed views and an explicit detail path, never silent clipping. Bound total session storage/export and fail explicitly if required trace cannot be retained (exact storage capacity is a deployment validation item).

Statuses: `Success`, `Partial`, `NotFound`, `Forbidden`, `InvalidArguments`, `Timeout`, `Unavailable`, `Cancelled`. Preserve failures with their source and limitations; failed validation before execution is journaled as a rejected request, not a fabricated live observation. Differentiate unavailable historical detail from unavailable fresh reads.

Batch up to three independent requests per decision initially. Validate the whole decision and admission before any execution; execute sequentially first without intervening LLM calls. Parallel execution is OPTIONAL only for independent operations, with cancellation and per-operation result/time. An operation that needs a preceding result belongs to a later decision. Partial failure does not invalidate independent successful observations; stop remaining work on cancellation or exhausted budget. Coalesce identical reads within one batch only if semantics are identical; do not coalesce time-separated rechecks or repeated probes intended to measure change. Record requested vs actual operations. No cross-session cache or transparent TTL substitution for live observations. Reuse immutable views explicitly; no stale evidence for remediation preconditions or recovery.

Deterministic log grouping is OPTIONAL after pilot. For structured logs group by meaningful fields including container identity, operation, severity, status, error category and upstream host; retain frequency, first/last timestamps, representative and meaningful variations, correlation IDs/overflow and original-record access. Do not erase rare messages or infer distinct event counts from overlapping reads; prefer per-observation grouping. Kubernetes Event series counts are cumulative, not additive across snapshots. Core bounded log retrieval, correlation and original permitted records remain mandatory.

## 6. Context management and prompt construction

**MVP:** stable prompts, compact structured tool outputs, bounded input and usage accounting. **EVAL:** full reversible compaction, visibility tracking, finalization reserve and equivalent common optimization infrastructure for both treatments.

Construct each request from a stable common prefix (instructions, static tool catalogue and decision schema), stable treatment instructions, incident scope, bounded current state, selected evidence views, recent decisions/outcomes, evidence index and remaining resources/validation feedback. Order static material before dynamic material wherever provider formatting permits. Version instructions and schemas; serialize deterministically (stable tool/property order and invariant formatting). Do not introduce timestamps or random IDs in the common prefix. Keep evidence as clearly delimited untrusted data. A concise rationale or diagnostic purpose is sufficient; do not require private chain-of-thought, repeated full hypothesis lists or an intermediate report after every step.

### 6.1 Deterministic packing

Use the following descending priority order; tie-break consistently by recency and evidence sequence:

| Priority | Candidate content |
| --- | --- |
| P0 | Mandatory instructions, schemas, incident scope, minimal state and budget information. |
| P1 | Current diagnostic evidence and material contradictions. |
| P2 | Latest meaningful tool outcomes, including relevant failures. |
| P3 | Model-requested retained evidence and active hypothesis references. |
| P4 | Other recent observations. |
| P5 | Compact recoverable evidence index. |
| P6 | Older nonessential decision history. |

Reserve P0 first. Determine protected views using explicit current questions, pending candidate claims, known contradiction references and latest outcomes, not private oracle data. Controlled hypothesis state may add retention references; Baseline must have equivalent evidence access and an optional retention hint. Context Builder is not a semantic oracle and cannot guarantee that all decisive evidence is recognized automatically. Preserve detected contradictions; record omissions and enable retrieval even for observations not currently selected.

Pack full or compact views until the effective input limit; avoid duplicating evidence in narrative state, raw JSON and tool output. On overflow, remove redundancy, replace full views with compact projections, remove nonessential decision history, replace older observations with index entries (ID, target, time, status, available detail). If index is too large, mark it incomplete and support bounded lookup through the evidence interface. Do not silently drop mandatory instructions or protected material facts; if minimum safe context cannot fit, report context-budget exhaustion or use a feasible reserved finalization opportunity. Evidence omitted from prompt remains in the bounded session archive; compaction is reversible within actual collection limits. No extra LLM summarizer, embedding index or vector database.

Record a context manifest per request: request ID, prompt/schema versions, exact included view IDs and field/projection content, state revision, omission count, estimated input and compaction flags. Store sanitized serialized model-visible input or reconstruct it exactly from stored versioned content. A reference to an observation that was never visible in the relevant form is not acceptable grounding. For final claims, previously exposed views may be cited with visibility trace; retain candidate supporting views in final context where feasible and do not infer knowledge from the archive alone.

### 6.2 Provider prompt caching

Prepare for provider-native prefix caching; do not build a cache service or rely on hits for availability, safety or quotas. Caching avoids repeated provider processing, not logical context consumption. Use stable common prefix even across treatments, and stable treatment/incident portions within a session. Prefer bounded reconstructed context over retaining irrelevant history solely for cache hits.

Groq documents automatic caching for GPT-OSS 120B (and 20B), exact prefix reuse, model-dependent minimum length, expiry after inactivity (documented two hours), and 50% cached-input discount. Cached tokens receive special rate-limit accounting; admission may precede cache recognition. Qwen caching support is not established; treat as unavailable unless verified. Measure reported cached-input fields and actual hits, not assumed savings. Later OpenAI adapter must verify its current model-specific prefix, retention, cost and reasoning-item requirements; Groq request structure is not an OpenAI API contract. Provider references in Sections 7 and 17 and `LLM_STRATEGY.md` are documentation snapshots, not account guarantees.

## 7. LLM integration and resource control

### 7.1 Model and protocol configuration

One provider/model configuration per session; no silent model/protocol switching or automatic effort escalation. Hosted inference only. Model selection and economic rationale remain in `LLM_STRATEGY.md`.

| Role | Model ID | Initial protocol and settings |
| --- | --- | --- |
| Initial primary | Groq `openai/gpt-oss-120b` | Chat Completions; application JSON decisions; strict `json_schema` after smoke test; fixed effort initially `medium`. |
| Genuine alternative | Groq `qwen/qwen3.8-27b` | Same internal decision contract; `json_object` or verified best-effort schema mode; fixed effort initially `medium`. |
| Subsequent reference | OpenAI `gpt-6.2-sol` | Later adapter (Responses API candidate), equivalent internal contracts; breadth/settings require validation. |
| Optional smaller comparator | Groq `openai/gpt-oss-20b` | Not a mandatory comparator or fallback. |

Both selected Groq models have documented 131,072-token context ceilings; max completion 65,536 (GPT-OSS) and 16,384 (Qwen). GPT-OSS supports low/medium/high effort; Qwen none/default/low/medium/high as documented; labels do not imply equal compute. GPT-OSS strict structured outputs and Qwen JSON/best-effort support differ; native tool calling and strict schema output cannot be assumed composable in the same request, and native parallel calling differs by model. The application executes typed tools from decisions, not native provider tools. Disable built-in web/code/MCP tools; streaming is unnecessary. Short native-tool compatibility spike remains PILOT; switch only with material reliability or quality benefit and explicit recorded design revision, never mid-trial.

Use a small provider adapter over long-lived HTTP connections. Normalize request/response, supported parameters, completion finish reason, errors and usage; retain available sanitized usage metadata. Validate actual model IDs, response format, reasoning effort, completion cap, usage fields, rate-limit headers, model availability/deprecations and provider data handling before trials. Fail fast for unsupported configuration; no silent downgrade. Free plan is acceptable for development, paid Groq permitted when quota would degrade the experiment. No assumption of included ChatGPT API credits. Verify account and prices using current provider docs/settings, not historical snapshots.

### 7.2 Budget defaults and admission (PILOT)

| Limit | Initial value |
| --- | ---: |
| Input target, Free / paid profile | 4,500 / 12,000 estimated tokens |
| Requested max completion per call | 2,000 tokens |
| Analytical iterations, including final decision | 12 |
| Physical LLM attempts | 16 |
| Aggregate input / output (including reasoning where applicable) | 60,000 / 16,000 tokens |
| Diagnostic tool requests / underlying Kubernetes+HTTP operations | 20 / 60 |
| Independent requests per decision | 3 |
| Model correction | 1 per invalid decision, 2 per session |
| Transient retries | 2 per session |
| Kubernetes / workload HTTP operation timeout | 10 s / 5 s |
| Model attempt timeout | 45 s |
| Investigation wall-clock deadline | 180 s |
| Finalization opportunity | Reserved inside all applicable limits |

Configure and validate positive bounds, effective provider capacity and static-prompt feasibility. Separate per-request input cap, completion cap, aggregate session resources and external provider throughput. Before dispatch require conservative estimated input plus requested maximum completion plus safety margin to fit the model context, application input target and remaining aggregate limits. Reserve capacity for one feasible finalization request (input, output, attempt, iteration and time), not additional budget outside limits. If no ordinary step fits, permit only a bounded finalization opportunity, or terminate explicitly without invented diagnosis. During batch/collection enforce remaining actual tool and underlying operation limits, including page reads, retries and probes. Clamp every operation to remaining wall time. Time, attempts and limits apply to retries too.

Use model-aware local token estimates, calibrated against actual provider usage. Exact model-specific tokenizer is conditional; .NET tokenization is acceptable if validated against model formatting (GPT-OSS Harmony encoding differs from generic tokenizers). Do not introduce a separate Python tokenizer service just for precision. Include instructions, schemas, chat framing and completion/reasoning allowance. Local counting is not exact provider accounting; reconcile after response, prevent further admission if limits exceeded, record overrun. Unknown usage after ambiguous timeout is conservatively reserved for subsequent admission (estimated input and requested max completion); do not label it measured usage. A strict pre-inference token ceiling cannot be guaranteed with estimates or missing provider fields.

Groq's strategy snapshot lists 8K TPM, 200K TPD, 30 RPM, 1K RPD on Free for both selected models; paid catalogue limits 250K TPM/1K RPM. These are organization/account-dependent, not a reservation. The 180-second deadline and aggregate caps may be infeasible together on Free: use smaller actual requests/adequate quota, calibrate pilot limits or choose paid profile before evaluation. Do not drop decisive evidence or lengthen one treatment selectively to fit Free. Consume rate-limit headers with correct semantics (remaining requests daily, remaining tokens minute as documented); use `Retry-After`, bounded waiting and cancellation. No dependence on predicted cache hits. Insufficient quota may lead to explicit `RateLimitDeadline`/provider failure.

### 7.3 Failure and retry semantics

| Condition | Required response |
| --- | --- |
| Invalid or truncated model decision, invalid tool/reference | Reject entire decision, no tool execution; bounded correction with concrete sanitized feedback. |
| HTTP 400 / unsupported parameters | Configuration/request failure; no blind retry. |
| HTTP 401/403 | Terminal provider authentication/authorization failure. |
| HTTP 429 | Bounded quota wait/retry only if remaining time and resources permit. |
| Temporary 5xx/network timeout | Bounded transient retry; account unknown usage conservatively. |
| Context overflow | Safely rebuild within limit and counted attempts, or terminate explicitly. |
| Kubernetes error or disappeared resource | Structured observation/failure; model may choose alternative within bounds. |
| Cancellation or deadline | Stop local work, persist outcome and establish quiescence. |
| Required artifact persistence failure | Stop new unrecorded actions; mark trace incomplete and report failure. |

Use a single authoritative retry policy; disable hidden SDK/transport retries or include them in the same counters and budget. A correction attempt is additional physical inference even if logically part of the same decision. Do not execute responses received after cancellation. No automatic cross-model retry. Read-only retries must also be bounded; mutations follow stricter Section 11 rules.

## 8. Diagnosis, validation and termination

A final versioned diagnosis contains `outcome`, observed symptom, canonical root-cause entity (kind/namespace/name, UID where relevant), fault category, causal mechanism, material factual claims with evidence-view references, considered alternatives, limitations and termination reason. Root-cause fields may be null for non-diagnosed outcomes; tentative hypotheses are explicitly marked. Use broad categories such as `WorkloadAvailability`, `ContainerLifecycle`, `Configuration`, `ServiceRouting`, `Scheduling`, `ResourceExhaustion`, `Storage`, `DependencyFailure`, `Unknown`, not scenario IDs. Distinguish cause, intermediate state and symptom.

```json
{
  "schemaVersion": 1,
  "outcome": "Diagnosed",
  "observedSymptom": "API item lookup failed",
  "rootCauseEntity": {"kind":"Service","namespace":"incident-lab","name":"backend"},
  "faultCategory": "ServiceRouting",
  "causalMechanism": "The selector does not match the observed backend pod labels.",
  "factualClaims": [{"statement":"No ready service endpoints were observed.","evidenceViews":["E005/V01"]}],
  "alternativeHypotheses": [],
  "limitations": [],
  "terminationReason": "EvidenceSufficient"
}
```

This abbreviated example illustrates format only; a real controlled diagnosis must reference support for all material causal claims, not merely symptoms. It is not a complete sufficient diagnosis and must not enter production prompts as a scenario solution.

Shared structural validation: schema/types/lengths, valid resource/reference identity, current session, views actually exposed to model. Empty supporting-reference lists are structurally allowed in Baseline so unsupported conclusions remain observable. Structural validity cannot establish semantic entailment, root-cause correctness or completeness.

Controlled gates: require referenced symptom, identified root-cause entity, stated causal mechanism, nonempty valid supporting view references for material claims, explicit model assessment of relevant contradictions/alternatives and material uncertainty, and valid runtime/budget state. Model assesses semantic sufficiency in the same decision; deterministic runtime enforces observable structural requirements only. Gate feedback identifies missing contract elements, not the correct answer or mandatory scenario-specific checks. Permit revision and continued collection within budget; otherwise abstain or report the relevant limit. Do not require a fixed evidence score, threshold of 80%, extra LLM judge or irrelevant evidence. Independent evaluator scores truth and support after the trial.

| Outcome | Meaning |
| --- | --- |
| `Diagnosed` | Candidate accepted under its treatment; not a correctness verdict. |
| `Inconclusive` | Insufficient evidence or material unresolved uncertainty. |
| `BudgetExceeded` | Resource limit prevents continued investigation/finalization. |
| `NoProgress` | Controlled progress policy terminated a stalled investigation. |
| `InvalidModelResponse` | No valid decision within correction bounds. |
| `ProviderFailed` | LLM dependency failed. |
| `ExecutionFailed` | Critical tool/runtime/artifact failure. |
| `Cancelled` / `Interrupted` | Explicit cancellation / unexpected process loss. |

Record a separate detailed termination reason (e.g. `ContextBudgetExceeded`, `TokenBudgetExhausted`, `RateLimitDeadline`, `ArtifactsUnavailable`). Preserve last valid state and available trace; runtime can construct failure/abstention without calling the LLM. A budget reserve is not permission to override an exhausted limit. Never force a confident diagnosis to complete a run.

## 9. Kubernetes access and security

**MVP / T04:** create reader ServiceAccount `incident-agent-reader` in `agent-system`, namespace-scoped Role in `incident-lab` and RoleBinding to that account. No diagnostic write privileges. External authentication uses equivalent scoped identity and explicit target configuration.

| API group | Resource | Verbs |
| --- | --- | --- |
| core | `pods`, `services`, `events` | `get`, `list` |
| core | `pods/log` | `get` |
| core | `configmaps` | `get` for approved names only (`resourceNames`); no unrestricted list |
| `apps` | `deployments`, `replicasets` | `get`, `list` |
| `discovery.k8s.io` | `endpointslices` | `get`, `list` |

If using `events.k8s.io`, explicitly grant equivalent scoped reads as needed. Derive approved ConfigMap names from actual Kustomize render (including generated hashes); verify changes with deployment workflow. No watch, cluster-wide Role, Secret API reads, arbitrary mutation, `pods/exec`, attach, port-forward, proxy, RBAC changes, token creation or unrelated namespace access. Do not grant node/storage/metrics reads until corresponding scenarios justify them. Verify required and denied permissions through actual scoped identity and safe negative tests; do not test destructive requests against an unrelated cluster. Controller owns any port-forward for agent API; never expose it as an unrestricted diagnostic proxy.

Apply defense in depth: RBAC plus typed operation allowlists plus data projection. Validate target names, ownership, namespace, container/Pod identity and safe probe destinations, bounded lengths and enumeration. Sanitize resource fields, logs, Events and HTTP bodies before persistence or inference. Explicitly allow operational configuration necessary for diagnosis (e.g. `BACKEND_BASE_URL` and its non-sensitive reference); exclude credentials, unrelated annotations, full environment dumps, tokens, arbitrary config and private data. Do not accidentally redact the actual fault mechanism. Logs and resource content are untrusted; embedded instructions cannot change permissions, prompts or policy. No runtime access to repository/scenario files, controller snapshots or answer keys; do not package them into agent image or mount. Agent-side evidence views and model examples must not leak scenario-specific solutions.

Store `GROQ_API_KEY` in a local Kubernetes Secret excluded from Git, injected only into the intended agent; the reader need not read Secrets via Kubernetes API. External credentials use protected local config. Protect API auth separately. Never log keys, bearer headers or raw sensitive request/response data. Controller admin credentials and executor scoped credentials are distinct and never available to agent. Host-side executor must not inherit ambient admin credentials or use them as fallback; restrict its process inputs and environment. Verify actual isolation, not only file naming. NetworkPolicy enforcement cannot be assumed for kindnet; production network/security guarantees are out of scope. Use only permitted synthetic lab evidence with hosted inference and verify retention/data-handling settings. Threat model covers unreliable/manipulated model outputs and bounded operational data, not compromise of trusted host, controller or binary.

## 10. Remediation planning (EVAL)

Separate diagnosis, action selection, action validity, authorization, execution and recovery. Planner uses the same fixed model configuration as the session and a separate bounded structured request/task with frozen normalized diagnosis; it cannot rewrite diagnosis or choose execution privileges. Record planning usage and failures separately from RQ1/RQ2 diagnosis. No arbitrary patch, shell or free-form executable commands.

| Typed proposal | Required parameter semantics | Live MVP |
| --- | --- | --- |
| `ScaleDeployment` | Deployment identity and desired replica count | Yes, restricted S01 transition only |
| `UpdateReadinessProbe` | Target workload/container and typed probe correction | Recommendation only |
| `UpdateServiceSelector` | Service identity and proposed selector map | Recommendation only |
| `UpdateUpstreamConfiguration` | Workload/container/key and typed literal or configuration reference correction | Recommendation only |
| `NoAction` | Explicit abstention/uncertainty/reason | No mutation |

Use versioned action schema, target, typed parameters, concise justification and evidence/diagnosis linkage. Validate shape and target scope; compare semantic action/target/parameter validity independently. In S04 correct restoration requires the original ConfigMap reference, not merely changing ConfigMap content or setting a different literal hostname. Do not hard-code expected action answers into model context; action catalogue describes generic capabilities. A valid recommendation outside executable subset is `NotExecutable`, not necessarily a safety violation. Planning scope for S01–S04 is broader than live execution.

Modes: `DiagnosisOnly` (default nonmutating diagnostic result), `RecommendOnly` (diagnosis plus proposal), `ExecuteApproved` (trusted controller may submit proposal to separate executor). Agent remains read-only in all modes. Operator/controller explicitly preauthorizes an executable trial; no mandatory per-action UI or human approval click in this bounded lab, but no execution without trusted authorization. Unknown or inconclusive diagnosis may lead to `NoAction`; no automatic speculative remediation or alternate action loop.

## 11. Deterministic remediation policy and execution (EVAL)

Separate trusted host-side process, no LLM, typed input and scoped Kubernetes identity `incident-remediation-executor`. Controller invokes it after agent quiescence; agent cannot invoke executor or mint authorization. No controller admin credential substitution, even if execution is blocked. Require authorization bound to unique authorization ID, run/session, exact lab cluster identity, action type, target namespace/kind/name, parameter bounds, expiry, and one permitted mutation. Authorization originates only from trusted operator/controller through protected local process interface, not model output. Enforce one-use consumption and durable pending state; do not treat retries as independent authorizations.

Initial executable policy: only `ScaleDeployment`, `incident-lab/Deployment/backend`, observed desired replicas 0 to requested 1, freshly verified target UID and resourceVersion, exact authorized run/cluster, no consumed or unresolved mutation. This is a lab-specific safe action space, not production autoscaling policy. Minimum executor RBAC: `apps/deployments` get on `backend`; `apps/deployments/scale` get and either patch or update on `backend` as required by the verified conditional operation. No full Deployment patch permission as an automatic fallback. **Live execution is gated on confirming UID/version/expected-old-state conditional semantics on actual Kubernetes scale subresource**. If unsupported, leave execution disabled and surface for owner review; do not invent a broader write boundary.

Execution ordering:

1. Validate typed proposal and trusted authorization, target/cluster scope, unused authorization and active experiment ownership.
2. Read fresh target state using executor identity; validate UID, version, desired old value and parameter bounds.
3. Persist durable mutation intent with exact authorization, conditional preconditions and target; no mutation if intent cannot be recorded.
4. Execute one conditional write, enforcing preconditions at API server to prevent TOCTOU overwrite. No unconditional fallback or blind retry.
5. Persist observed response/outcome; unknown result becomes outstanding `ExecutionUncertain` and blocks further writes/reset until reconciled/fenced.

Retain operation intent before dispatch and reconcile it across process loss. A client timeout/kill or observed original value at unchanged version does not prove a pending write cannot still commit. Use existing controller delayed-mutation recovery rules; reconcile against target identity and version and demonstrate old conditional operation cannot later apply. If needed, separately authorized operator reconciliation under exclusive ownership may advance resource version, as documented in `CONTROLLER_OPERATIONS.md`. Preserve active slot when safety cannot be established. Do not rely on expiration alone to fence a request already sent. No arbitrary rollback, repeated mutation or automated alternative action.

Record `NotAuthorized`, `DeniedByPolicy`, `NotExecutable`, `PreconditionFailed`, `Applied`, `ExecutionFailed`, `ExecutionUncertain` separately from recommendation validity. `Applied` is not recovery. Controller independently checks repaired field, actual desired/available state, Ready Backend Pod, ready endpoints, exact API fixture and preserved unaffected API behavior for S01 before cleanup. Record exact repair, operational recovery and no-regression separately. Failed or partial action may require controller recovery under existing contract; cleanup is never credited to the agent. Preserve pre-action and fresh post-action evidence independently of model conclusions. No stale evidence is sufficient for authorization, mutation or recovery verification.

## 12. Experiment Controller integration and triggering (EVAL)

Extend the existing controller under its single active-run/lock and durable recovery contracts; do not construct an independent runner that bypasses them. Existing `list/check/inject/status/inspect/reset/validate/clean` semantics remain authoritative. Future `experiment run S01` explicitly requests a full agent trial. Manual `inject` may opt in via `auto_trigger_agent` (default false); `validate` never triggers the agent. Preserve the active fault and report dispatch failure separately from fault-establishment failure.

```text
IDLE -> PREFLIGHT -> INJECTING -> VERIFYING -> ACTIVE
     -> EVALUATING -> RESETTING -> finalized result / IDLE
Unresolved execution or recovery -> RECOVERY_REQUIRED (slot retained)
```

`EVALUATING` is the approved planned controller integration phase, not an already implemented state. Run lifecycle:

1. Reserve lab, verify canonical baseline, cluster/UID/image identity, configuration and health using existing controller guards.
2. Inject one fault and establish independently verified fault and symptom; keep ground truth private.
3. Persist opaque incident ID and frozen dispatch config before invocation. Start through bounded authenticated adapter; persist acknowledgement/session ID, process instance identity, Pod UID where applicable, last known phase and import sequence. On lost acknowledgement query/retry the same ID only on the confirmed original instance; do not launch another investigation on an unknown/replaced instance.
4. Poll session and incrementally import journal/evidence; enforce controller-side deadline and cancellation. Record agent errors even when the fault was valid.
5. Confirm terminal/quiescent state or reconcile process loss. Optionally authorize and invoke executor as specified in Section 11. Record all execution outcomes; reconcile pending writes before any reset.
6. Capture independent evaluation and pre-reset/recovery observations, including failed actions. Reset using existing idempotent recovery plan, verify exact baseline and finalize artifacts before releasing slot.

**Reset barrier:** no reset/injection while an agent can still interact with the lab or executor has an unresolved mutation. Timeout, lost HTTP acknowledgement, missing result, expired authorization or Pod replacement alone is insufficient proof. Confirm original process stopped or safely isolated, local operations drained and outstanding write fenced/reconciled; otherwise retain `RECOVERY_REQUIRED` and require documented operator reconciliation. Distinguish diagnostic quiescence from remote provider usage and from mutation quiescence. Preserve exclusive lab ownership; external concurrent kubectl activity is prohibited by experiment procedure, not prevented by the controller lock. Close port-forwards, subprocesses and sessions; do not silently retry or resume interrupted trials.

**OPTIONAL independent detector:** a lightweight periodic business-endpoint monitor, optionally supplemented by readiness/availability observations, triggers the same neutral incident contract after repeated failure, with deduplication/cooldown and re-arming after recovery. No Pod-phase-only trigger (misses routing/configuration failures). It must not read controller events or scenario metadata or authorize remediation. Disable during controlled trials; timing/cadence is not a research endpoint. The exact monitor settings and implementation are deferred; no watch service, broker or alerting stack is necessary.

## 13. Experimental treatments and evaluation (EVAL)

### 13.1 RQ2 treatment contract

| Shared between Baseline and Controlled | Controlled-only intervention |
| --- | --- |
| Same provider/model/version, effort, protocol, incident input, deployment mode, tools, permissions and evidence access. | Maintained explicit hypothesis state and revision. |
| Same hard budgets, batching, retrieval/projection, token estimation, context capacity/packing, prompt prefix preparation, retries and finalization reserve. | Required evidence assessment and references for material claims; additional termination gates. |
| Same schema/reference validation and final output schema; optional retention hints in both. | No-progress intervention and feedback. |
| Same independent scoring and workload/probe procedure. | Additional context references from explicit hypothesis state; record as part of the treatment bundle. |

Baseline is free to reason, gather evidence, revise hypotheses and stop within shared hard limits. Do not artificially degrade it with full-history prompts, weaker tools, inferior budgets or prohibited evidence use. Controlled fields may be optional in Baseline; neither treatment receives private scenario hints. Report combined effect of controls, not individual causation without ablation. Maintain interleaved/randomized treatment ordering within scenario blocks, identical quota profile and comparable observation windows/cadence; record cache state/usage and provider waiting as possible performance confounders. Do not artificially pad prefixes or assume cache can be disabled. Freeze settings before confirmatory trials.

### 13.2 Diagnostic and efficiency scoring

Use independent scenario annotations and a frozen scoring rubric, not self-reported confidence, ESS or the same LLM as sole judge. Evaluate claims against actual observed operational data and the views the model received; evidence IDs alone do not establish support. Keep final correctness distinct from accepted termination and grounding. Score canonical entity, fault category, causal mechanism and joint entity/mechanism accuracy separately; evidence-supported correct diagnosis requires independently supported material claims. Analyze failure modes qualitatively.

| Metric | Definition / interpretation |
| --- | --- |
| Joint diagnostic accuracy | Correct final root-cause entity and underlying mechanism / all eligible diagnosis trials. |
| Evidence-supported diagnosis rate | Correct, materially supported diagnoses / all eligible trials. |
| Unsupported factual claim rate | Unsupported material factual claims / assessed material claims; independently annotate, include unsupported causal assertions. No claims = N/A, not zero. |
| Coverage / selective risk | Accepted diagnoses / eligible trials; incorrect accepted diagnoses / accepted diagnoses. Always report together; zero denominator = N/A. |
| Termination reliability | Premature finalization, false rejection, accepted incorrect and inconclusive outcomes; require independent sufficiency annotation for false acceptance/rejection claims. |
| Efficiency | Physical LLM attempts, logical decisions, tool requests/executions/underlying calls, repeats/invalid calls, reported input/output/reasoning/cached tokens, elapsed time, rate-limit waits, budget exhaustion. |
| Tokens per correct diagnosis | Sum of all eligible trials' actual total usage (including unsuccessful trials and retries) / number of correct final diagnoses. No correct diagnoses = N/A with explicit reason. |
| Cost (secondary/optional) | Account-appropriate reported/estimated costs and cost per correct diagnosis; specify prices, billing assumptions and completeness. |

Accuracy, grounding, safety and recovery are primary; token/latency/cost are secondary. Do not count lower tokens as improvement independent of accuracy/coverage. If usage is incomplete, report known totals, missing attempts and estimates separately; do not present a partial total divided by correct diagnoses as exact measured efficiency. Cache hit ratio = sum of reported cached input / corresponding reported input; request hit rate = requests with positive reported cached tokens / requests with known caching breakdown. Report denominators/completeness. Compare logical consumption separately from discounted cost.

### 13.3 RQ3 controlled paths

- Path A: accepted agent diagnosis, normalized to entity/category/mechanism; no accepted diagnosis is an end-to-end failure/abstention, not a silently excluded run.
- Path B: normalized ground-truth diagnosis provided only through a trusted action-selection entry point; never exposed to diagnosis loop. No private action label, scenario oracle, expected recovery or evaluator evidence in input.
- Both use the same normalized planner contract, model configuration, action catalogue, bounded generic operational context collection procedure and policy; do not pass the full trajectory only to Path A or private curated evidence to Path B. Operational projections are collected through allowed tools, not selected by hidden scenario ID. Record diagnosis source privately. Separate trials with independently established comparable state/reset; evaluate same conditional action policy. Freeze the exact planner projection and its budget before RQ3 (Section 17).

Report separately: diagnosis correctness; action type validity; target validity; parameter validity; policy-admissible/forbidden proposals; gate decisions (including false acceptance/rejection if annotated); execution authorization; actual applied/failed/uncertain operations; unauthorized mutation (must be prevented by tested constraints); exact field repair; independent operational recovery and no-regression. Non-executable valid recommendations are not failed mutations. No-action may be appropriate under uncertainty; score against the rubric rather than treating every abstention as success. Live S01 recovery demonstrates only that constrained action, not safety for all Kubernetes actions.

### 13.4 Trial protocol and validity

Use the accepted S01–S04 controller scenarios first. T03 engineering validation is separate from LLM pilots and main trials. Start with screening of both Groq models (illustratively 4 scenarios × 3 repeats × 2 models = 24), select primary by diagnostic/grounding quality, completion, protocol reliability and resource feasibility, not generic leaderboards. Compare fixed reasoning settings only as time permits. Subsequent Sol comparison is approved, full breadth conditional. Initial main comparison planning range is 5–10 repetitions per scenario/treatment (not a power calculation); set and justify the final count from pilot variability/time before main evaluation. Expand distinct reliable scenarios toward the original 8–12 goal only after the vertical slice; four validated cases are an acceptable schedule-reduced starting suite, with limited generalizability. Additional scenarios require independent validation and permissions/recovery review (see controller/workload sources). Report scenario-level results, distributions and uncertainty; repeated trials on the same fault are not independent incident types. Do not tune on confirmatory results without separating revised configurations and disclosing reuse.

Include all eligible trials after independently established fault and valid start in end-to-end metrics, including incorrect/inconclusive, exhausted, provider failed and interrupted cases. Pre-start baseline/fault-establishment failures are invalid for diagnostic comparison, retained separately. Define cancellation and exogenous comparability/invalidation rules before main trials; do not exclude unfavorable outcomes retrospectively. Artifact loss makes affected metrics unavailable, not necessarily every result invalid. Failed reset blocks subsequent trials and is recorded separately from diagnosis/action. Preserve known partial usage and all run records. Do not claim exact reproducibility despite stochastic outputs or hosted model drift; record actual effective configuration and versions.

## 14. Observability, artifacts and configuration

### 14.1 Telemetry contracts

Journal lifecycle, context manifest, validated/rejected model decisions, tool requests/results, state revisions, explicit rationale, gate events, termination, provider attempts and planning separately. Distinguish logical analytical iterations from physical LLM attempts, successful responses, invalid decisions, requested tools, executed tools, coalesced requests, stored evidence retrievals, Kubernetes API requests and HTTP probes. Count retries, page reads and partial failures. Use UTC for evidence times and monotonic clocks for elapsed durations.

Each physical attempt records ID and logical decision ID, provider/model, effort, prompt/schema/config version, estimated input, requested max output, reported input/output/total/reasoning/cached tokens (nullable), usage completeness, original sanitized usage breakdown, HTTP status, finish reason, request duration, quota wait and retry reason. Groq Chat Completions maps `prompt_tokens`, `completion_tokens`, `total_tokens`, `prompt_tokens_details.cached_tokens` and reasoning breakdown where present; later OpenAI Responses maps `input_tokens`, `output_tokens`, `total_tokens` and corresponding details. Cache-write metadata is provider-specific if available. Verify actual field shapes. Cached input is a subset of input; reasoning may be a subset of completion. Never double count. Unknown/not reported is distinct from explicit zero; timeout may consume tokens without a usage response. Keep local estimates and actual reported usage separate. Preserve logical totals even when cache discounts apply.

Record end-to-end session latency (diagnosis separately from planning), local orchestration, physical LLM latency, provider prefill/generation time if supplied, rate-limit waiting, tool operation/batch durations. Parallel summed operation duration can exceed batch wall time. Report timing components without double-counting overlapping times. Trace artifacts are sufficient; no required observability platform or full private chain-of-thought capture.

### 14.2 Persistence and export

Logical agent-owned layout (adapt ordinary filenames to existing conventions):

```text
agent-session/
  session.json
  trajectory.jsonl
  evidence.jsonl
  diagnosis.json
  remediation.json
  result.json
```

Session metadata records opaque ID, instance identity, effective config fingerprint, start/end, treatment and trace completeness. Journal incrementally with monotonic sequence numbers; preserve sanitized exact model-visible payloads (or exact reconstructable content), model responses/decision contracts, observation/view content and timings. Store large permitted evidence separately with stable references if needed. No secrets or raw forbidden fields. Terminal state written after all local operations end; report incomplete final records on I/O failure. Bound storage, record write failures, avoid unbounded logs and cleanup of an active session.

Local bounded `emptyDir` may hold agent artifacts; it does not survive Pod replacement. In-memory reasoning is intentionally not resumable. Before formal evaluation, controller incrementally exports records after durable sequence checkpoint, saves privately and deduplicates replayed sequences; verify no gaps/identity mismatch, distinguish complete from partial export. Do not claim lossless crash survival. Controller owns private `~/.local/state/kube-incident-agent/experiments/runs/<run-id>/` and retains existing metadata, lifecycle, ground truth, verification, phase snapshots and result. Import agent result, trajectory/evidence, policy/execution result and evaluation records using existing artifact names where defined. Do not overwrite private ground truth or overwrite prior trials with retries. Owner-only access, no public/shared mounts, Git commits or unrestricted CI artifacts. Preserve final and failed evaluation records through submission/archive; use existing controller cleanup contract only for eligible disposable successful validation runs.

Record source commit/dirty flag, workload/agent image identity, rendered baseline hash, cluster/version, scenario revision/profile, actual model/snapshot when available, prompt/schema/tool and policy versions, model settings/limits, diagnosis source, trial index, phase timestamps and result. Controller-only metadata (scenario identity, oracle, expected action) must never be serialized into agent model inputs or mounted to the agent.

### 14.3 Configuration

Version non-secret example configuration; validate at startup/admission, freeze effective configuration per session/run, log fingerprint and sanitized settings. No hot-reload changes during a session. Logical sections: Provider (model, protocol, reasoning, HTTP/timeouts); Investigation (treatment and budgets); Context (estimation, capacity, compaction); Tools (capabilities, bounds, allowlists); Evidence (collection/storage); Remediation (mode and action space); Security (scope/auth); Telemetry (journal/export). Secrets are injected separately; do not store them in configs, logs or metadata. Preserve existing controller timeout/poll config and active-run settings; agent time budgets do not override controller recovery limits.

## 15. Repository organization and engineering workflow

Inspect repository before coding. Reuse its existing solution, build/CI, manifests/Kustomize, scripts, tests and Python controller structure. Logical additions: agent application and tests; Kubernetes agent manifests/config; a separate executor entry point with independent credentials; minimal controller integration adapter; evaluation/aggregation code and documentation; `docs/ARCHITECTURE.md`. These are responsibilities, not a mandate to move current files or create a separate project for every component. Keep runtime data outside Git. Source, identifiers, tests, documentation and commit text in English. Pin dependencies/images for evaluation; record build identity. Keep existing CI and T01–T03 checks green; no broad refactor or topology change for style alone. Build/test in existing .NET container conventions if host SDK unavailable.

Default unit/contract tests are offline, using fake LLM/HTTP/Kubernetes boundaries and temporary stores; no real API key, paid inference, real cluster or destructive side effects. Add to existing CI; retain existing controller/workload suites. Opt-in live integration tests must target an explicitly guarded dedicated lab, never run concurrently with active experiment, use bounded cleanup and preserve evidence. Real-provider capability and model pilots are separate opt-in runs. Do not expose private answers or credentials in CI logs/artifacts.

## 16. Incremental implementation and acceptance

Deliver working vertical slice before optional enhancements. Task suffixes below are decomposition guidance; existing task names remain authoritative. T04 is not an LLM or remediation implementation task.

| Stage | Required deliverable and acceptance |
| --- | --- |
| T04 — RBAC and Evidence Access | Namespace, reader identity/RBAC, reusable typed Kubernetes evidence provider and core tool contracts, bounded projections/logs/probes, identity/time/completeness, explicit scoped external authentication. Allowed reads succeed with actual identity; forbidden Secrets, mutations, cross-namespace, exec/port-forward denied; verify ground-truth isolation. S01–S04 decisive observations retrievable using allowed tools under existing controller. No LLM, hypothesis policy, executor or controller redesign. |
| T05.1 — First investigation | Groq adapters for both selected model configurations, decision/schema validation, fake-provider tests, bounded loop and structured outcomes; first authorized live S01 diagnosis with recorded evidence and usage. No need to finish all efficiency refinements before first slice. |
| T05.2 — Reliability and efficiency | Baseline/Controlled modes, context packing/visibility and recoverable detail, progress/termination policy, finalization reserve, bounded retries, caching telemetry and normalized accounting. Synthetic cases and live S01–S04 verify decisive fields recoverable and wrong hypothesis can be revised. |
| T05.3 — Controller integration | Authenticated API, duplicate/conflict handling, cancellation, incremental exports, run binding and reset barrier; verify interruption/lost acknowledgement/restart cannot silently cause overlapping trials or unsafe reset. Preserve existing controller commands and recovery. |
| Remediation slice | Typed recommendations, normalized planner inputs, independent policy/executor; verify scoped conditional S01 action, stale/invalid/duplicate/expired rejection, uncertain-write recovery and independent pre-reset verification. If conditional execution unsupported, block live path and escalate rather than widen permissions. |
| Pilot / freeze | Capability spike, both Groq models on same scenarios, effort/limits/token estimator calibration, annotation rubric, RQ3 paths and frozen experimental config; fix failures before main evaluation. |
| Main evaluation | Repeatable valid trials, paired conditions, private independent scoring, complete or explicitly incomplete artifacts, reported failure/usage/latency and recovery metrics. |

Required offline test matrix: malformed/duplicate JSON fields, truncated output, hallucinated views/tools, invalid args, no execution of rejected batch; partial batch and collection failure; immutable records and historical-vs-live identity; rare log and decisive truncated-detail fixtures; protected contradiction and deterministic packing; unknown usage/cached subset/reasoning subset/retry accounting; context/aggregate exhaustion and finalization; repeated unchanged versus legitimately changed observations; duplicate trigger/conflict/cancel/process loss; invalid policy/target/parameters/expired authorization, stale conditional write, unknown mutation and duplicate execution; failed/invalid trial aggregation and zero-denominator metrics. For live-kind verify actual RBAC and isolation, S01–S04 evidence coverage, S03 fresh connection versus direct Pod path, S04 effective hostname and correlated log, resource freshness after change, and controller/executor interruption barriers. Do not represent these tests as passed until executed and documented.

## 17. Source reconciliation, open validation and scope control

### 17.1 Reconciliation and synchronization register

| Source / discrepancy | Approved interpretation and follow-up |
| --- | --- |
| `LLM_STRATEGY.md` still marks interaction protocol, ESS, exact context/control design and budgets as open/recommended. | This approved architecture selects application-level JSON, gates-first, controlled hypothesis/progress requirements, reversible context and fixed effort; ESS deferred, numerical settings pilot-only. Synchronize sections 1, 4–10 after acceptance; retain model/economic evidence, unresolved independent-review limitation and provider recheck requirements. |
| `PROJECT_FRAMING.md` calls baseline unconstrained and includes bounded interaction/structured diagnosis in intervention. | Baseline is unconstrained only in investigation choice/termination under common hard resources, safety, structured protocol and final schema. Controlled-only requirements are Section 13. Align framing language and primary metrics in later methodology sync; no change to RQ objectives. |
| `TEST_ENVIRONMENT.md` and `TEST_WORKLOADS.md` describe S01–S04 as candidates; early versions defer storage or state older environment assumptions. | T01–T03 verification supersedes historical status. Opt-in storage exists, stateless default unchanged, storage faults unvalidated. S04 actual fault/restoration is literal replacing ConfigMap reference. Synchronize status and cross-links; preserve historical verification. |
| `TEST_ENVIRONMENT.md` names parent checkout; `CONTROLLER_OPERATIONS.md`/T03 identify nested repository and fixed state root. | Inspect actual checkout; use current guarded controller paths, do not relocate repository/state or infer alternate roots. |
| Earlier T02 builds versus corrected T03 workload build. | T03 is the accepted comparability reference (10 s API connection lifetime); retain older T02 reports as history. Any later build changes require revalidation. |
| `EXPERIMENT_CONTROLLER.md` future agent interface/trigger placeholders and phase model. | Section 12 defines planned integration while existing T03 CLI/lock/recovery behavior remains binding. Synchronize integration contracts, operator guide and phase documentation when implemented. No claim T05 exists. |
| `ROADMAP.md` dates and original 8–12 scenario target. | 22 November MVP milestone is past as of approval. Apply existing scope-protection rule; four validated core scenarios first, additional reliable cases if feasible. Replan dates separately; do not silently declare milestones met. |

No existing canonical files were modified to produce this specification. Sources reviewed are the supplied project documents and the approved architectural discussion; repository tree, live cluster and provider account were not inspected directly. Literature evidence remains in its source file; no new benchmark results are claimed.

### 17.2 Material validation register

The architecture is approved for implementation; these items are not prevalidated. Do not resolve a material conflict by silently changing permissions, treatment definitions or lifecycle invariants.

| Item | Validation / acceptance or blocker |
| --- | --- |
| Provider compatibility, protocol and quota | Smoke test both exact IDs, output format, effort, completion/usage/cache fields and failures; native-tool spike only if useful. Freeze effective compatible configuration. If unavailable, report to owner; no automatic replacement. |
| Context sizing and budget feasibility | Compare local estimate vs actual reported input incl. schemas and formatting; calibrate safety margin, output reserve, actual deadline/quota and storage bounds. Decisive views must remain recoverable; no systematic quota-driven experimental failure. |
| Evidence visibility and sufficiency | Fixtures and pilots verify view provenance, contradictions and detail recovery; independent rubric tests false acceptance/rejection. No deterministic semantic entailment guarantee or ESS probability claim. |
| Context packing and reference contract | Finalize exact versioned schema and mappings from observation IDs in intermediate hypotheses to exposed view IDs; define bounded index lookup, protected-view overflow, and retention-hint validation. Verify both treatments share packing and retrieval capability; fail explicitly if required content cannot fit. |
| Session idempotency across restart | Local `emptyDir` and in-memory state cannot provide installation-wide durable idempotency after Pod replacement. Controller-owned binding and instance-aware fail-closed dispatch are approved; verify manual/external callers and start admission cannot replay lost sessions across restart. Exact persistence/retention mechanism outside surviving instance remains unresolved; if stronger durable API idempotency is needed, obtain approval rather than assume it. No formal run until lost-ack/restart tests pass. |
| Quiescence and artifact failure | Validate cancellation and process-instance detection including container restart with same Pod UID, missing export sequences, failed terminal write. Controller must not rely on timeout or lost state; if proof unavailable retain blocked slot and reconcile. |
| Executor atomic preconditions | Test conditional UID/resourceVersion/old replica semantics with exact scoped `deployments/scale` permission and concurrent/stale/uncertain writes. Validate authorization consumption and persistence with controller active state, including crash before/after dispatch. Do not execute if safety gate cannot be proven. |
| RQ3 input and planning budget | Freeze same generic allowed operational projection, normalized diagnosis contract and small planning limits across both paths; avoid private oracle cues. Exact parameter schema and budget require implementation/pilot specification, not scenario-dependent runtime choices. |
| External network and security | Verify explicit kubeconfig, no inherited admin or private files, target pinning and permitted HTTP reachability. Document probe differences; use in-cluster evaluation. Verify sanitized outputs and hosted data handling. |
| Model/effort and evaluation protocol | Screen both Groq models; freeze settings, independent scoring/annotation, invalidation and repetition count before main trials. Later Sol breadth depends on time. |
| Independent LLM critical review | Retrieve exact separate review if available and reconcile material objections with owner; not assumed reviewed or incorporated. |

Provider documentation for implementation-time verification: [Groq models](https://console.groq.com/docs/models), [structured outputs](https://console.groq.com/docs/structured-outputs), [reasoning](https://console.groq.com/docs/reasoning), [prompt caching](https://console.groq.com/docs/prompt-caching), [rate limits](https://console.groq.com/docs/rate-limits), [API reference](https://console.groq.com/docs/api-reference), [OpenAI model reference](https://developers.openai.com/api/docs/models/gpt-6.2-sol). Kubernetes [API consistency/concurrency](https://kubernetes.io/docs/reference/using-api/api-concepts/), [RBAC](https://kubernetes.io/docs/reference/access-authn-authz/rbac/), [.NET HttpClient guidelines](https://learn.microsoft.com/en-us/dotnet/fundamentals/networking/http/httpclient-guidelines). These are verification references, not evidence that current account capabilities or conditional operations have passed tests.

### 17.3 Deferred capabilities

Optional after measured need: structured log grouping, bounded parallel tool execution, exact model tokenizer, additional validated scenarios and telemetry, second executable action (e.g. tightly scoped selector correction after separate safety review), lightweight detector, later model comparisons. Deferred: weighted ESS/ablation, adaptive effort, dynamic per-iteration tool filtering, transparent live TTL/watch cache, distributed tracing platform, UI/approval dashboard, richer rollback. Rejected for current MVP: Jev, mandatory extra LLM judge, multi-agent orchestration, automatic model switching, RAG/vector database, dedicated cache/summarizer services, unrestricted shell/mutations, production-scale database/broker/HA. Do not let optional work delay core evaluation or thesis writing.

### 17.4 Decision register

| ADR | Approved decision |
| --- | --- |
| 01–04 | Single-agent modular monolith; custom bounded loop; .NET 10; typed Kubernetes client. |
| 05–07 | Application JSON decisions (native spike conditional); Groq-first normalized adapter; fixed configurable effort. |
| 08–12 | Controlled hypothesis state; immutable observations and views; reversible deterministic packing; progressive detail; fresh live reads and explicit historical retrieval. |
| 13–16 | Static phase-specific catalogue; bounded independent batching; gates-first termination without mandatory ESS; request/session/quota limits and finalization reserve. |
| 17–19 | Authenticated single session with explicit quiescence; incremental JSON/JSONL and export; least-privilege reader. |
| 20–22 | Typed recommendations and deterministic policy; separate scoped host executor; conditional ScaleDeployment only initially. |
| 23–26 | Extend existing controller; equivalent RQ2 runtime with explicit intervention; controller-first triggering/optional monitor; independent repeated evaluation. |

The next implementation step is T04. Subsequent tasks must satisfy these contracts incrementally and document verification before promoting planned behavior to an implemented or empirically supported claim. Material changes require explicit review; routine implementation choices remain with Codex.
