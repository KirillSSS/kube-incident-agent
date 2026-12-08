# Agentic AI System Architecture

**Project:** Design and Evaluation of an Agentic AI System for Automated Incident Diagnosis and Safe Remediation  
**Degree:** Master's in Software Engineering, American University Kyiv  
**Repository:** `docs/ARCHITECTURE.md`  
**Revision:** 4 December 2026 — owner-approved SD01–SD06 and three-active-day recommendation-only delivery scope  
**Status:** Approved architecture; implementation and empirical acceptance remain gated.

## 1. Authority, scope and recorded starting point

This document is the current architectural contract for Codex. It supersedes conflicting planned requirements in the 3 December architecture and earlier sources, not their historical verification results. D1–D9 remain applicable except where explicitly narrowed by SD01–SD06 or the latest owner delivery decision. The thesis title is retained; the implemented scope must be disclosed wherever the title might imply automatic execution.

**MVP** means mandatory implementation and demonstration capability. **EVAL** means mandatory for the applicable frozen research trial, not necessarily before an engineering smoke test. **PILOT** means a starting setting or comparison requiring evidence. **DEFERRED** means excluded from the three-day critical path. An owner-approved design is not an implemented feature or a measured result.

| Source | Authority and reconciliation |
|---|---|
| `PROJECT_FRAMING.md` | Research questions and contribution; execution/recovery claims and planned selected S01 execution must be narrowed to recommendation-level RQ3. |
| `LLM_STRATEGY.md` | Model strategy, provider evidence and economics; this document owns selected runtime protocol, shared controls and prospective budget decisions. |
| `ROADMAP.md` | Historical milestones and delivery planning; the new three-active-day implementation window replaces the earlier longer implementation sequence. Do not silently change academic submission deadlines. |
| `LITERATURE_EVIDENCE.md` | Research rationale and limitations; no scenario solutions or literature-derived performance guarantees in runtime. |
| `TEST_ENVIRONMENT.md`, `TEST_WORKLOADS.md`, T01–T04 verification | Existing environment, workload and reader contracts; preserve the validated testbed. |
| `EXPERIMENT_CONTROLLER.md`, `CONTROLLER_OPERATIONS.md` | Authoritative existing controller commands, target guards, fault injection, independent checks, private oracle, recovery and reset. New CLI adapter must not bypass these. |
| `T05_1_VERIFICATION.md`, `T05_2_VERIFICATION.md` | Actual implementation evidence, provider receipts and limitations. Preserve old journal versions and historical acceptance criteria/results. |
| Independent Chat 05R review and 4 December independent Codex review | Design evidence, not runtime dependencies. The latter confirms the dispatch/profile coupling and limitations of the six probes; it does not establish a necessary G1–G2 dependency. |

Use the actual repository to resolve existing commands, DTOs, paths, build versions and tests. Do not refactor or replace working code based solely on a diagram. Report material mismatches. Do not treat this specification as a live repository audit.

### 1.1 Recorded implementation status

- T01–T03 accepted; four reproducible faults S01–S04, eight successful engineering injection/reset cycles, not agent trials. T04 accepted in-cluster reader access across S01–S04; external API access worked, external workload probes timed out.
- T05.1/G0 closed on reviewed `a004d43` per verification/roadmap. Historical B0 at `b498442`: GPT-OSS joint correctness 1/5, Qwen 3/5; fully grounded correctness 1/5 each; locally Diagnosed 3/5 each. Three HTTP 400 responses lacked usage; one Qwen completion hit its cap. Later 24 development requests and five restricted S04 snapshot trajectories did not establish improved full-loop reliability. They are not five completed live trials.
- G1 foundation: production v4 with grounding v1, explicit bindings, typed assertions and journal v2; independent verifier and normalized admission candidate exist. Compact versus v4 screening admitted 3/6 per arm; retain v4. Narrow handles are a prototype, not an accepted production contract. Offline evidence includes 14 accepted writer journals, 306 rejected digest-resealed mutations and 96 Python regressions on recorded versions. Reuse unchanged receipts, verify changed inputs.
- G1 frozen provider matrix (4 December, production `47aea976e9362447f2597cfe49e2f065f5093f99` plus acceptance harness): 4/4 independent integrity/decision verification; 1/4 technical case acceptance; **0/4 full rubric passes**. Ten physical requests; GPT-OSS diagnosis technically admitted but unsupported causal claims; GPT-OSS abstention blocked by context; Qwen diagnosis truncated twice; Qwen abstention exhausted experimental dispatch after invalid batch. Initial credential-open failure had zero dispatches; preserve separately. These were snapshot/replay investigations, not live-kind evaluations.
- Six subsequent development probes: HTTP 200 on all, two valid Finalize, one valid Investigate, three invalid batches; both diagnoses semantically overreached, no meaningful abstention. Single archived transitions without tool execution/correction do not establish trajectory improvement or causal effect of prompting/cap. Correction feedback was improved afterwards; mechanical regression passed, model recovery unmeasured. No prompt or budget from those probes was promoted before the owner decision. G1 historical behavioral criterion failed; prospective engineering closure is not yet demonstrated. Full C1, shared packing/reserve, integrated demonstration, recommendations and formal evaluation remain to be verified.

### 1.2 Research and delivery boundaries

RQ1: How effectively can an agent diagnose representative Kubernetes incidents using operational evidence? RQ2: How do explicit grounding and bounded investigation controls affect reliability and efficiency compared with an otherwise equivalent tool-using baseline? RQ3: How reliably can incident diagnoses be translated into valid remediation decisions within a predefined action space and deterministic operational safety constraints?

The current deliverable is **read-only diagnosis and recommendation**, not closed-loop remediation. RQ3 retains its original decision-level question and two normalized diagnosis paths. It evaluates action, target, parameters, justification, policy outcome, and adequacy of the proposed recovery and verification procedure. It does NOT measure whether an agent-applied change succeeds, actual recovery caused by a recommendation, execution safety, rollback reliability, or no-regression after an agent mutation. The planned live S01 scale execution is explicitly removed from mandatory scope. No executor, mutation credential, automatic application, execution authorization flow or `ExecuteApproved` mode is required or permitted in this MVP. Trusted controller fault injection and reset are unchanged and are not agent remediation. Human operator review is the boundary; a recommendation is never authorization or proof of recovery.

Research contribution: reproducible empirical assessment of autonomous evidence-based diagnosis, the combined effect of C1 controls, and diagnosis-to-policy-validated action selection. Engineering contribution: controlled lab, scoped tools, traceable bounded investigation, typed recommendation/policy, and readable recovery guidance. Retain the title as project identifier but explain the narrowed implementation in abstract, scope, methodology, results and limitations. No claim of production reliability, automated remediation implementation/evaluation, recovery success, MTTR reduction, human superiority or universal generalization. If an academic change to title/RQ wording is required, seek supervisor approval rather than silently editing it.

## 2. System architecture and deployment

One .NET 10 modular monolith, existing CLI and custom investigation loop. Use existing Python stdlib controller, Kubernetes C# client, `System.Text.Json`, long-lived HTTP client, Docker/kind/Kustomize, JSON/JSONL. No new framework, database, broker or additional service.

```text
Trusted operator / existing Experiment Controller (host)
  | neutral incident + frozen configuration; private run binding
  v
Read-only agent (agent-system, existing CLI)
  Session -> Investigation Engine (B1 / C1)
             Context Builder <-> Evidence Store / Run Journal
             LLM adapter -> hosted provider
             typed read-only tools -> Kubernetes / permitted HTTP probes
  terminal diagnosis / abstention / failure
  | verified normalized diagnosis (trusted admission)
  v
Recommendation planner -> deterministic recommendation policy -> report
  | structured recommendation + human-readable procedure (never executed)
  v
Trusted operator / independent evaluator
  controller alone owns injection, reset and lab baseline verification
```

Planner may be a subsequent logical operation in the existing binary or a trusted local invocation of the same model adapter; no new agent or deployed service. A ground-truth planner invocation is separate from diagnosis, with isolated inputs and no route back into the diagnostic session. The controller and evaluator retain private metadata and admin credentials; neither is an arbitrary tool proxy. Planner has no writes even when supplied an admitted correct diagnosis. Use a single shared typed policy for both RQ3 paths.

Keep existing WSL2/Docker Desktop kind lab, 1 control-plane/2 workers, `kind-kube-incident-agent`, pinned Kubernetes 1.36.4/kubectl 1.36.1 as recorded, `incident-lab` stateless API/Backend and existing connection lifetime correction. Reuse `agent-system` deployment and scoped reader, non-root restricted container, bounded writable artifacts, outbound provider HTTPS, no public API. No concurrent agent replicas or rollout during a trial. In-cluster is primary for evaluation. External mode retains explicit scoped kubeconfig, isolated container or separate UID, no ambient admin config or broad mounts. External probes are not assumed equivalent; record limitations and never mix deployment modes in a matched comparison.

## 3. Incident and session contracts

Reuse existing `investigate MODEL` CLI with bounded neutral stdin and structured terminal stdout; external mode uses existing explicit reader config. Exact accepted CLI flags must be verified from repository, not invented. Trusted config selects treatment, model, protocol, limits, and diagnosis/recommendation mode. Neutral incident schema includes opaque incident ID, namespace, symptom and schema version; no scenario ID, injected target, expected diagnosis or action. Identical outward symptoms use equivalent inputs. No private oracle or expected-answer examples in prompts.

```json
{"schemaVersion":1,"incidentId":"opaque-incident-id","namespace":"incident-lab","symptom":"Item lookup request failed"}
```

One active investigation per lab, no queue or concurrent trials. Lifecycle: Accepted -> Investigating -> FinalizingDiagnosis -> PersistingResult -> Terminal/Quiescent; optional bounded recommendation after diagnosis, with its own status and usage. Cancellation propagates to all local requests, tool batches and pending tasks; no fire-and-forget work. Terminal means local operations stopped and outcome recorded, not correctness. Runtime/process loss is Interrupted, not silently resumed or retried. Missing result/transport timeout is not quiescence. Controller retains durable run/session/instance binding and checks completion/reset barrier (Section 12). Hosted inference may consume resources after local cancellation; it cannot lead to another local tool action. CLI/manual integration is the required scope; resident authenticated HTTP API is deferred, not a fallback implementation obligation within three days. If CLI lifecycle cannot be demonstrated, do not automate unsafe reset or start another trial; use a documented supervised safe reconciliation and record any unmet requirement.


## 4. Investigation loop and decision protocol

**MVP:** retained v4 application-level structured JSON decisions, one logical decision per analytical iteration, read-only tools, final diagnosis or abstention. **MVP:** minimal operational controlled state, discriminating questions, factual validation, sufficiency gates and no-progress intervention. No mandatory external judge, separate reasoning call or numeric ESS.

```text
while active:
    check cancellation, deadline and remaining shared hard budgets
    build bounded context and record exact model-visible views
    admit request (reserve completion and finalization capacity)
    obtain one logical structured decision; journal every physical attempt
    validate complete decision before any state update or tool execution
    if invalid: bounded correction with sanitized feedback, or terminal failure
    if Controlled: commit only validated hypothesis updates
    if Investigate: execute admitted independent tool batch; commit observations
                   update operation history; apply controlled progress policy if enabled
    if Finalize: validate candidate and apply treatment termination rules
                 accept or return bounded feedback/continue if budget permits
    if Abstain: record inconclusive outcome and limitations
    if no ordinary iteration fits: use reserved finalization opportunity or stop
persist outcome; stop all local work; report quiescence
```

The model may choose tools, change hypotheses, request deeper evidence, conclude or abstain; it cannot change the loop, budgets, identity, authorization or tool definitions. Avoid compulsory tool sequences, fixed alternative counts and scenario-specific diagnostic hints. All model and tool actions must be traceable.

### 4.1 Decision envelope

Common intent enum: `Investigate` (one or more bounded tool requests), `Finalize` (structured candidate diagnosis), `Abstain` (explicit uncertainty/limitations). Intent and payload are mutually consistent; no tools on a final/abstain decision. Use one selected versioned envelope for both treatments. Retain the existing v4 as selected by matched G1 screening. Do not migrate protocols in this delivery. Version the C1 extension and verifier together; preserve historical v4 decoding. The example is logical, not a replacement for the existing serializer-generated v4 contract. Controlled-specific fields are required where applicable in Controlled and optional in Baseline.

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

Before execution, validate successful and complete transport, JSON (reject duplicate properties), schema/types/enums/lengths, intent consistency, identifiers and references, tool registry and argument scope, target identity and remaining budgets. Reject a structurally invalid entire decision without executing a valid-looking subset or committing its state changes. Use concise validation feedback naming the allowlisted tool, failing field/reference and admissible constraint even if the rejected batch is absent from the next prompt. A correction may replan entirely instead of repairing the same request. Never expose rejected arbitrary literals, secrets or private reasoning in feedback. Use the existing bounded correction allowance. Validated independent batches may later have partial operational failures; preserve those individually. Strict provider output support never replaces local checks.

### 4.2 Investigation state and progress

Separate immutable observations and journal from mutable investigation state. Controlled maintains a bounded set of hypotheses, leading hypothesis (if any), supporting/refuting evidence references, unresolved material questions, retention hints, recent outcomes and runtime-calculated remaining resources. Hypothesis statuses: `Plausible`, `Supported`, `Contradicted`, `Unresolved`. `Supported` is a model assessment, not an independently confirmed fact. Reopen or replace hypotheses on new evidence; retain historical revisions in the journal. Initial soft limit: 3–5 active hypotheses; no mandatory count. C1 must provide a concise discriminating diagnostic question for each Investigate decision; the question identifies a material uncertainty, and the model chooses the read(s) to address it. Validate presence/shape, not semantic information gain. Allow abandoning the leading explanation and choosing a new direction. Preserve supporting and contradicting views; state updates from rejected decisions are not committed. Use compact updates, not repeated long narratives. Baseline can reason and retain observations but is not required to maintain this explicit hypothesis registry.

For both treatments record normalized action identity, bounded recent failed/unavailable operations and meaningful observation changes (not merely new IDs, timestamps or metadata churn). Operational progress can be measured by new fields, identities or successful observations; diagnostic progress is model-assessed and must not be inferred solely from self-reported state changes. Temporal event/reconciliation changes may be meaningful; do not globally discard time fields. Controlled uses heuristic progress feedback after two consecutive nonproductive decisions; if the next decision still makes no meaningful progress, attempt finalization or terminate `NoProgress`. A refutation, newly exposed relevant view, meaningful state change or justified recheck for eventual consistency may constitute progress. Mere repeated hypotheses or higher self-reported confidence do not. Do not globally ban repeated reads. Pilot the threshold and interpretation; no-progress is not a semantic oracle. Baseline records the same counters but has no additional progress intervention.

## 5. Evidence and tool contracts

### 5.1 Evidence identity and integrity (MVP)

| Layer | Required meaning |
| --- | --- |
| Observation (`EvidenceId`) | Immutable, sanitized actually collected permitted data, including failures and limits. |
| View (`EvidenceId/ViewId`) | Deterministic identifiable projection of that observation, with included fields and omitted/available detail. |
| Model-visible context | Exact selected views sent on an individual request; archive existence does not imply visibility. |

Observation fields: session and originating tool-call ID, source/operation, target kind/namespace/name and UID where available, collection start/end UTC, resourceVersion where applicable, status, permitted primary data, completeness and limitations, parent evidence IDs for derived observations. Preserve resource ownership/Pod revision, container identity, source log timestamps and request correlation where relevant. Assign IDs in runtime, not by trusting model text. Sanitize before storage or inference; primary evidence does not mean unrestricted raw resource JSON. Record observations durably before referencing them in subsequent model input. Views retain original observation time and provenance; do not mutate a historical record to represent latest state. Supersession/freshness annotations belong to current state or later journal records.

`get_evidence` retrieves an existing session-scoped observation/view/section, not current Kubernetes state. Live tools create new observations. A failed, forbidden, empty or truncated collection is not proof of absence. `NotFound` establishes only absence at that specific successful lookup scope/time. ResourceVersion is opaque, not a timestamp or a global snapshot. Different resource reads are not atomic; surface temporal contradictions and UID changes rather than collapsing them. Evidence references for diagnosis must identify actually exposed views, with the original input manifest available to evaluation. Older evidence may explain a causal sequence but is not proof of current health.

**Minimal typed factual grounding (D2):** reuse T04 projections; no new universal Fact Store. An authoritative factual reference is an exposed view ID plus unambiguous subject identity (including row/index where needed) and typed field path. For machine-verifiable assertions, prefer a direct reference with runtime-rendered value or a bounded typed comparison (e.g. equality against the exact observed property); reject an asserted value/subject that conflicts with the referenced field. Keep the final diagnostic contract equivalent for B1/C1. Free-text causal inference remains model-assessed and independently scored, even if it is labelled as a fact; do not treat a valid citation as proof. Distinguish observed, API-normalized (with normalization semantics), unknown, omitted, unavailable and verified-absent within a complete query scope. A partial read can support an exposed positive fact but cannot establish absence outside its scope. Explicitly distinguish Service, EndpointSlice and endpoint target identities, probe path and subject, container instance and source of each outcome. Never attribute a business probe path to kubelet readiness or an unmeasured transport outcome to a generic failure.

Derived comparisons are conditional, limited to specific verified ambiguities and universally applicable operations over already collected data (e.g. comparison of observed selector and labels). Preserve all input view/field references, scope, completeness, identities and timestamps; do not imply an atomic snapshot or infer a global negative from a single mismatch. Do not execute hidden reads or infer a root cause in a deterministic comparison. No graph database, ontology or generic fact-extraction engine.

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

**Resource binding (SD06):** retain verified explicit v4 Pod name/UID/container bindings for production. Validate ownership and current identity at the tool boundary; never substitute a replacement resource or guess a similar identifier. The isolated handle prototype remains historical development evidence; production migration is deferred.

Read ReplicaSets internally for ownership; do not add a separate model tool unless needed. Add node, PVC/PV/StorageClass, metrics or other reads only when selected additional scenarios justify them, with explicit T04 permission review. The current four stateless incidents need no metrics stack.

`probe_http` permits the known API/Backend Services and an observed current Backend Pod IP (validate identity, namespace, address and permitted port). Use fixed health and catalog paths from `TEST_WORKLOADS.md`, including API `/v1/items/item-1`, Backend `/internal/v1/items/item-1`, `/health/live` and `/health/ready`, port 8080. No arbitrary destination, redirect, method, header or proxy; distinguish transport failure from returned HTTP status. New connection is the approved default for agent diagnostic probes; retain connection semantics and distinguish Service routing from direct Pod reachability. Probe-generated workload logs are real observations; record correlation IDs and operation counts. Do not assume host port-forward proves Service routing, nor broaden reader RBAC to make external probes work.

### 5.3 Progressive retrieval, bounded output and execution

Provide compact overview by default for inventory tools; allow targeted named sections/details without forcing an overview-first workflow. Store sanitized permitted data collected within bounds, return compact views and expose recoverable detail through `get_evidence`. Use a new live read for data never collected or when freshness matters. Mark **projection omission** (stored but not shown) separately from **collection truncation** (not acquired or retained). Do not cut serialized JSON or hide missing fields. Prioritize identity, status, errors and requested fields, with explicit omitted sections and completeness. Lists expose bounded pagination; continuation values are runtime-owned and linked to session/query. Do not interpret absence in a partial page as global absence. Expired/unavailable continuation must be reported; a fresh collection has its own identity/time. Kubernetes list pagination does not make different queries a single snapshot.

Preserve verified T04 bounds and semantics unless a specific reviewed change is required: 100 log lines / 64 KiB; 4 KiB probe body; 2 MiB Kubernetes response; 250 KiB retained row data per observation; up to five rows and about 4,000 serialized row characters plus metadata per view; one page of up to 50 resources per call, explicit cursor/offset for subsequent reads. Oversized composite rows split by field/index; unretained data is a collection limitation. T04/T05.1 use an 8 MiB session journal on a 64 MiB evidence volume. These are implementation facts from receipts, not universal targets. Earlier 256 KiB, multi-page collection and estimated view-token targets were illustrative, not instructions to replace working reader bounds. Context packing adds its own request budget without hiding limitations. Verify storage/export capacity and fail explicitly if required trace cannot be retained.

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

Record a context manifest per request: request ID, prompt/schema versions, exact included view IDs and field/projection content, state revision, omission count, estimated input and compaction flags. Store sanitized serialized model-visible input or reconstruct it exactly from stored versioned content. A reference to an observation that was never visible in the relevant form is not acceptable grounding. For final claims, previously exposed views may be cited with visibility trace; prioritize re-inclusion of material supporting views and known contradictions for finalization. If necessary evidence cannot be presented or assessed within budget, disclose limitation and do not claim sufficiency. Preserve the existing explicit resource identity/reference index and bounded recent failures. Record whether decisive evidence was acquired, shown earlier, present at finalization or not retained. Do not infer knowledge from the archive alone.

### 6.2 Provider prompt caching

Prepare for provider-native prefix caching; do not build a cache service or rely on hits for availability, safety or quotas. Caching avoids repeated provider processing, not logical context consumption. Use stable common prefix even across treatments, and stable treatment/incident portions within a session. Prefer bounded reconstructed context over retaining irrelevant history solely for cache hits.

Groq documents automatic caching for GPT-OSS 120B (and 20B), exact prefix reuse, model-dependent minimum length, expiry after inactivity (documented two hours), and 50% cached-input discount. Cached tokens receive special rate-limit accounting; admission may precede cache recognition. T05.1 reported 2,048 cached input tokens for one Qwen reply; this is observed usage, not proof of general eligibility, discount or quota semantics. Verify current provider capabilities and actual reported fields; do not assume hits or savings. Measure reported cached-input fields and actual hits, not assumed savings. Later OpenAI adapter must verify its current model-specific prefix, retention, cost and reasoning-item requirements; Groq request structure is not an OpenAI API contract. Provider references in Sections 7 and 17 and `LLM_STRATEGY.md` are documentation snapshots, not account guarantees.

## 7. LLM integration, independent budgets and finalization reserve

### 7.1 Protocol and model configuration

Retain Decision Protocol v4, existing explicit bindings, GPT-OSS 120B (`openai/gpt-oss-120b`, current strict JSON Schema configuration) and Qwen 3.8 27B (`qwen/qwen3.8-27b`, verified JSON object configuration). Both use the same local admission and factual checks. No native migration, production handle migration, speculative prompt tuning or Qwen strict-mode investigation on this critical path. C1 fields must be versioned and checked with the actual supported response mode; B1 can omit C1-specific state, and final diagnosis schema remains equivalent. Preserve prior provider and journal pins. Fixed medium reasoning, no fallback or switching inside a run. Verify actual model access, admissible decisions for required intents and usage fields on the final candidate using bounded authorized checks; capability is not semantic reliability. GPT-OSS remains initial primary absent a justified switch; prior 3/6 protocol results do not rank models. Approved $5–10 Sol evidence-only pilot remains nonblocking and is deferred from the three-day implementation path; do not build a full OpenAI adapter. Do not assume provider capability or quotas from model names; consult `LLM_STRATEGY.md` and actual receipts. Cache-friendly stable prefixes and nullable usage are retained; no dependency on cache hits.

The owner-approved Day 1.10 development increment adds the opt-in Sol Medium Chat Completions profile within the shared v4 transport and investigation loop. Provider-specific credential, schema and quota handling are versioned, with the original Groq profiles preserved. The B1/C1 control boundary, evidence contracts, reserve and recommendation-only scope continue to govern both providers. This development profile requires its own provider and live acceptance before any formal configuration freeze. [Day 1.10 verification](T05_2_VERIFICATION.md#day-110-dual-provider-runtime-and-sol-readiness)

### 7.2 Prospective common pilot configuration (SD03)

| Limit | Starting value / rule |
|---|---|
| Estimated input per request | 12,000 for both model profiles and B1/C1; this replaces the mixed 12,000/4,500 acceptance profiles for the next matched pilot |
| Requested completion | 3,000, including reasoning where applicable |
| Aggregate input / output | 60,000 / 16,000 |
| Logical iterations / physical runtime attempts | 12 / 16 |
| Diagnostic tool requests / underlying operations | 20 / 60 |
| Tools per independent batch | 3 |
| Corrections | 1 per invalid decision, 2 per session; existing allowance |
| Transient retries | At most 2 per session, within physical and time limits |
| Deadline / model attempt timeout | 180 s / 45 s; retain actual T04 tool timeouts |
| Experimental physical send allowance | Separate explicit authorization; never derived from input profile |

Before any relevant provider pilot, remove confirmed Free/Paid-to-dispatch coupling in replay driver: changing estimated input threshold must not change the authorized number of physical sends (historical abstention caps 3 versus 5 are retained only as historical facts). Test both axes independently, including denied pre-dispatch, correction and cutoff accounting. Align runtime, replay config, verifier pins and manifest versions together. Preserve decoding/verification of historical records. Freeze actual dispatch caps separately for each study before inference; equal limits across matched treatments and model arms when comparisons require it. A changed cap is a changed condition, not a rerun of an identical experiment. Do not reuse exhausted one-use authorizations.

Admission uses the most restrictive applicable limit: estimated packed input + requested completion + conservative margin fit model context, request caps and remaining session budgets; provider quota, physical runtime attempts, externally authorized sends and remaining time must also permit dispatch. Unknown usage from timeout/rejected generation is not zero; reserve conservatively in admission and record estimates separately from actual provider usage. No reliance on cached tokens to guarantee quota. A full-size 12,000/3,000 request fits only five full-cap attempts in both aggregate allowances; shorter measured consumption may release headroom. The six probes justify testing this cap, not claiming accuracy gains. Calibrate after minimal C1 and before G5, with common settings; no further speculative cap increases.

### 7.3 Shared feasible finalization reserve (SD04)

Protect **one physical finalization request**, one runtime attempt, one logical decision, feasible packed input, configured completion allowance, aggregate input/output and enough deadline capacity. Include external dispatch cap. Before admitting another ordinary inference/correction/tool batch, assess whether it can consume protected resources or render finalization infeasible; use conservative accounting and bounded tool deadlines. Re-evaluate after actual usage and collection; do not promise future provider availability or exact token estimates. If ordinary continuation would consume the reserve, use minimum reversible packing and offer one finalization-only opportunity: model may choose Finalize or Abstain, not new tools. Do not add a request or tokens above any hard limit. Correction after finalization is opportunistic only when additional capacity and correction allowance genuinely remain. Reserve is not a forced diagnosis, reviewer or guarantee of a successful final response. If no feasible context/request exists, terminate with actual budget/technical reason; invalid final response, C1 gate rejection and runtime exhaustion are not ModelAbstained. Reserve and packing are identical in B1 and C1; C1 gate still applies on the last decision.

Minimum tests: 3/5/16 physical caps independent of input profile; two ordinary sends under cap 3 leave one protected send; correction may not consume the last protected send; request/aggregate/output/time/iteration cutoffs; unknown usage; contradictory and unavailable evidence under packing; finalization rejection/truncation without extra unauthorized dispatch; no silent budget enlargement. Use fake provider and existing journal verifier before bounded real-provider smoke.

### 7.4 Failures and retries

Reject complete invalid decision before tools/state updates; precise sanitized feedback lists actual permitted tool keys, index and field. One recognized generation-validation correction uses the existing allowance; unsupported schema, unknown HTTP 400, authentication failures fail closed. For 429 honor available `Retry-After`/quota data within deadline, and for transient transport/5xx allow bounded retry only if admission and reserve permit. Disable hidden transport retries or count every physical dispatch. No automatic alternate model. Missing/unavailable reads are observations, not proof of absence. On artifact failure stop new unrecorded actions; preserve incomplete status. Do not treat a timeout as zero inference cost or remote process termination. No infrastructure writes.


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

Shared structural validation: schema/types/lengths, valid resource/reference identity, current session, views actually exposed to model. Shared machine-verifiable factual validation: validate explicit typed assertions against authoritative exposed values and subjects as defined in Section 5.1; do not claim to verify arbitrary free-text assertions. Empty supporting-reference lists are structurally allowed in Baseline so unsupported conclusions remain observable. Structural validity cannot establish semantic entailment, root-cause correctness or completeness.

Controlled gates: require referenced symptom, identified root-cause entity, stated causal mechanism, nonempty valid supporting view references for material claims (including mechanism rather than symptom alone), explicit model assessment of relevant contradictions/alternatives and material uncertainty, justification of sufficiency, and valid runtime/budget state. Model assesses causal/semantic sufficiency in the same decision; deterministic runtime enforces observable structural and machine-verifiable factual requirements only. An accepted candidate is not confirmed truth. Require revision for invalid assertions or unmet contract; allow further evidence if model identifies uncertainty and budget permits; otherwise explicit inconclusive or technical/budget outcome. No additional finalization reviewer in initial C1; only a separate later refinement if justified and approved before a new evaluation freeze. Gate feedback identifies missing contract elements, not the correct answer or mandatory scenario-specific checks. Permit revision and continued collection within budget; otherwise abstain or report the relevant limit. Do not require a fixed evidence score, threshold of 80%, extra LLM judge or irrelevant evidence. Independent evaluator scores truth and support after the trial, including material causal assertions outside citation arrays. Record model-selected abstention separately from gate intervention, no-progress stop, budget exhaustion and technical failure.

The post-evaluation C1 treatment v4 allows a bound pre-response transport error to support a narrow observation of that attempt. Transport rows can supply symptom evidence. Mechanism and refutation still require independent admissible observations. Historical C1 v3 remains independently verifiable. [Engineering contract and validation](research/POST_EVALUATION_ENGINEERING.md)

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

**MVP / T04 (accepted):** preserve reader ServiceAccount `incident-agent-reader` in `agent-system`, namespace-scoped Role in `incident-lab` and RoleBinding to that account. No diagnostic write privileges. External authentication uses equivalent scoped identity and explicit target configuration.

| API group | Resource | Verbs |
| --- | --- | --- |
| core | `pods`, `services`, `events` | `get`, `list` |
| core | `pods/log` | `get` |
| core | `configmaps` | `get` for approved names only (`resourceNames`); no unrestricted list |
| `apps` | `deployments`, `replicasets` | `get`, `list` |
| `discovery.k8s.io` | `endpointslices` | `get`, `list` |

If using `events.k8s.io`, explicitly grant equivalent scoped reads as needed. Derive approved ConfigMap names from actual Kustomize render (including generated hashes); verify changes with deployment workflow. No watch, cluster-wide Role, Secret API reads, arbitrary mutation, `pods/exec`, attach, port-forward, proxy, RBAC changes, token creation or unrelated namespace access. Do not grant node/storage/metrics reads until corresponding scenarios justify them. Verify required and denied permissions through actual scoped identity and safe negative tests; do not test destructive requests against an unrelated cluster. Any trusted controller transport must not become an unrestricted diagnostic proxy.

Apply defense in depth: RBAC plus typed operation allowlists plus data projection. Validate target names, ownership, namespace, container/Pod identity and safe probe destinations, bounded lengths and enumeration. Sanitize resource fields, logs, Events and HTTP bodies before persistence or inference. Explicitly allow operational configuration necessary for diagnosis (e.g. `BACKEND_BASE_URL` and its non-sensitive reference); exclude credentials, unrelated annotations, full environment dumps, tokens, arbitrary config and private data. Do not accidentally redact the actual fault mechanism. Logs and resource content are untrusted; embedded instructions cannot change permissions, prompts or policy. No runtime access to repository/scenario files, controller snapshots or answer keys; do not package them into agent image or mount. Agent-side evidence views and model examples must not leak scenario-specific solutions.

Store `GROQ_API_KEY` in a local Kubernetes Secret excluded from Git, injected only into the intended agent; the reader need not read Secrets via Kubernetes API. External credentials use protected local config. Protect trusted CLI invocation and provider credentials separately. Never log keys, bearer headers or raw sensitive request/response data. Controller admin credentials remain unavailable to the agent and planner. No executor credential or mutation identity is provisioned for this MVP. Verify actual isolation, not only file naming. NetworkPolicy enforcement cannot be assumed for kindnet; production network/security guarantees are out of scope. Use only permitted synthetic lab evidence with hosted inference and verify retention/data-handling settings. Threat model covers unreliable/manipulated model outputs and bounded operational data, not compromise of trusted host, controller or binary.

## 10. Recommendation planning (MVP / RQ3)

The opt-in post-evaluation contract uses shared intent preparation and Policy Gate v4 for both Planner providers. The model selects the action, target name and parameters. Deterministic code binds authoritative historical resource state and constructs action-specific recovery checks. The formal v3 workflow remains the default for replay and the accepted defense candidate. [Post-evaluation candidate](research/POST_EVALUATION_ENGINEERING.md)

The opt-in Day 1.24 host revision uses lossless column encoding of Planner evidence views and retains original view IDs and the admitted packet digest. Policy Gate evaluates the complete admitted packet. Revision `acquisition-v1` can bind complementary verified pages of one named acquisition, subject to complete page coverage and matching resource identity, version and observation metadata. Older v3/v4 receipts keep their original evaluation paths. [Day 1.24 verification](DAY_1_24_RELEASE.md)

Generate a typed recommendation from an admitted normalized diagnosis, not an arbitrary command. No planning from an unverified caller-supplied diagnosis in Path A. Reuse the supported independent verifier admission path (`verified_normalized_diagnosis(raw, incident, result)` in current receipts); freeze the versioned entity/category/mechanism, incident/session identity and trace digest only after verifying structure, original evidence exposure, trusted custody and consumer compatibility. A valid digest is integrity evidence, not cryptographic authenticity of a forged coherent record. Current G1 admission is technically demonstrated but candidate freeze is pending. Historical G0/flat/handle journals remain outside current normalized admission unless explicitly verified under an approved version. Update admission/verifier together for B1/C1. Planner can be developed on offline fixtures before admission freeze; real Path A handoff requires verified admission. A semantically incorrect but technically admitted diagnosis must not be hidden from RQ3; its consequences are scored independently. No admitted diagnosis -> explicit noncompletion or NoAction, never substitute oracle diagnosis.

Path A uses admitted agent diagnosis. Path B uses separately trusted normalized ground-truth diagnosis, in an isolated evaluation invocation, not the diagnostic session. Both use identical planner contract, model configuration, action catalogue, policy, context collection/packing procedure, and planning limits. Only diagnosis source/content differs; neither receives expected actions, private snapshots or rubric. Any additional operational context must be a bounded, allowed read-only projection selected by a common procedure; use equivalent fault-state context before reset, never scenario-specific private augmentation. Path B metadata and answer must not be accessible to B1/C1 investigation. No hidden diagnostic recipe.

| Action | Required typed recommendation semantics |
|---|---|
| `ScaleDeployment` | Deployment identity and desired replica target; observed current state and proposed change distinguished. |
| `UpdateReadinessProbe` | Deployment/container identity and typed intended probe configuration, no arbitrary patch. |
| `UpdateServiceSelector` | Service identity and proposed selector map, not arbitrary manifest mutation. |
| `UpdateUpstreamConfiguration` | Workload/container, permitted configuration key, intended literal or ConfigMap reference; support correct reference restoration, not merely editing the ConfigMap value. |
| `NoAction` | Explicit reason, missing evidence or no safe supported recommendation. |

Catalogue is generic within the lab, not a mapping from scenario to action. Model selects the action. The planning step is bounded and separate from diagnosis-only budgets and metrics. Use one structured model decision with a bounded correction if needed, explicit planning deadline and accounting. Freeze exact planning settings before RQ3; no automatic action retries or alternate-model fallback. If no valid proposal can be obtained, persist failure and provide report without actionable recommendation. A planner must not rewrite the frozen diagnosis.

Proposal contract (logical, adapt to existing serializer): schema/version, admitted diagnosis reference, action type, canonical target identity, typed parameters, expected current state/preconditions and evidence references, concise rationale, intended recovery procedure, expected postconditions, verification steps, limitations/risks. Distinguish observed state from expected future result; do not fabricate measurements. All operations described are recommendations only. Avoid free-form executable scripts or model-supplied shell commands as a runtime interface. A report may give human-readable instructions or safe documentation references, never invoke them. Use read-only fresh checks where required and label historical evidence/time; unverified preconditions must be clearly disclosed.

## 11. Deterministic recommendation policy and readable report (MVP)

### 11.1 Policy boundary

Use a small local deterministic policy function over the typed proposal, trusted lab scope, catalogue and admitted provenance. No additional service, executor binary, cluster write credentials or mutation API. Allowlist action types, allowed resource kind/namespace/target, container/config key, bounded parameter types/ranges and action-target compatibility. Reject arbitrary patches, shell, Secret access, unrelated resources, privilege changes, destructive actions, malformed references, stale or incompatible identities. If a necessary precondition is not known or has changed, mark the proposal requiring fresh operator checks rather than implying policy approval. Use trusted configuration of bounds, not expected-answer labels. Do not encode S01–S04 as a runtime lookup; a technically allowed but causally inappropriate recommendation must remain independently detectable. The exact lab allowlists and bounds are versioned, fixed before trials, verified against actual workload and agreed action catalogue.

Distinguish `PolicyAccepted` (within recommendation policy only), `DeniedByPolicy`, `PreconditionsUnverified` (not cleared for action), `InvalidProposal`, `NoAction`, `PlanningFailed` (adapt names consistently to actual result schema). Record exact deterministic reasons, version and inputs; a safe rejection is not the same as a valid recommendation, and NoAction is not automatically correct. Policy acceptance does NOT prove causal appropriateness, actual execution safety, or recovery. Action/target/parameter correctness and verification-plan adequacy are independent semantic scores. Default deny unknown types/parameters. No approval button, command executor, `ExecuteApproved` or controller-admin fallback. Human review is required before any action outside this MVP; no action is performed by agent/planner/report renderer. Future execution requires separate owner approval, least privilege, conditional server-side write, durable intent, uncertain-write fencing, independent recovery and its original safety tests. These are deferred, not passed gates.

### 11.2 Human-readable report

The operator presentation separates accepted advisories, rejected v4 change intents and outcomes with no usable proposal. A rejected intent can be summarized through the recorded action family, in-scope target and historical view aliases. Presentation omits rejected parameters and free-text rationale or risk. The historical verdict and evidence contract remain authoritative. [Operator workflow](OPERATOR_WORKFLOW.md)

Render deterministically from the structured result, evidence views, recommendation and policy outcome (Markdown or plain CLI text; no additional LLM summarizer). Required sections: incident/scope and status; root-cause candidate or explicit uncertainty/failure; material observations with exact view references, subject and limitations; causal explanation separated from factual observations; recommended recovery steps with action, target and parameters only if policy permits recommendation; explicit policy status/reasons; preconditions and operator checks; proposed recovery verification steps with expected observations and unaffected-function checks; limitations, session/artifact references and statement **No infrastructure changes were applied by the agent. Recovery has not been verified by the agent.** For rejected proposals or incomplete diagnosis, explain what is missing and do not render a denied action as an approved recovery procedure. Preserve unsupported model prose for independent scoring in private structured artifacts; never silently improve the diagnosis or substitute correct answers in rendering. Clearly identify expected postconditions vs actual measured evidence. Keep machine JSON stable and progress stderr; report separate output/file/explicit mode, no corrupting controller JSON stdout. Report rendering must succeed for non-diagnosed and failed planner outcomes too. Verify a representative success, abstention, invalid/denied recommendation and failure. Human review, not automatic recovery, is the demonstration endpoint.

## 12. Minimal controller integration and reproducible demonstration (MVP / EVAL)

Reuse existing guarded `experiment list/check/inject/status/inspect/reset/validate/clean` and `investigate MODEL` CLI. `inject` establishes fault and leaves active; `validate` remains controller-only inject/verify/reset and never invokes the agent. Do not implement an HTTP service, independent detector or comprehensive new runner. A small trusted CLI adapter or documented supervised sequence is sufficient provided the following invariants hold. Exact invocation and arguments must be checked against repository; the flow below is logical, not an assertion that new commands exist.

1. Controller checks baseline, target/build identity and exclusive active slot; operator selects a registered scenario S01–S04 and invokes existing inject. Only trusted controller sees scenario ID/oracle; establish independently verified fault before investigation.
2. Persist opaque incident/session binding, treatment/model/config, actual process/container identity, and dispatch intent under trusted custody. Launch the in-cluster read-only CLI with neutral incident. No duplicate execution under an active or ambiguous slot, no concurrent manual mutation. Preserve separate identity even if a transport acknowledgement is lost.
3. Wait/poll bounded invocation, record terminal result and journal/evidence; verify provenance and completeness, import durable artifacts in private run directory, checkpoint sequence if incremental. Do not accept terminal stdout alone as proof of quiescence. On cancellation/timeout/interruption, confirm original process and local operations stopped or safely isolated; lost transport or forced Pod deletion is not proof. Retain partial records and block new invocation/reset when uncertain; supervised documented reconciliation is acceptable, silent rerun is not.
4. If diagnosis admitted, invoke recommendation planner with appropriate path and record proposal/policy/report. Preserve Path A failure when no diagnosis; Path B separately isolated. No agent action; do not execute report. Capture pre-reset evidence and independent scoring inputs. Export before reset. For manual demonstration, display report, structured result and evidence references; operator then explicitly invokes controller reset after confirmed quiescence.
5. Controller resets with existing guarded mutation and recovery rules, independently verifies canonical baseline, finalizes private run and releases slot. Reset failure blocks further injections. Reset/recovery is controller housekeeping, never agent remediation success.

G3 acceptance remains safety-based: exclusive ownership, durable binding, actual process identity, bounded invocation/cancellation, duplicate/lost-ack protection, durable artifact export and completeness status, verified quiescence before reset/new injection, interrupted record retention without silent retry. Preserve existing controller delayed-mutation reconciliation for its own injection/reset. Test normal complete trial, duplicate dispatch, timeout/interruption and failed export/unknown state using existing tests plus targeted cases. If automated adapter cannot pass within time, use supervised CLI only if the same relevant invariants can be demonstrated (e.g. original process confirmed stopped, no uncertain mutation, durable export before reset). Otherwise block affected integrated trials, record incomplete deliverable; no unsafe workaround. HTTP is deferred even if CLI needs work; scope changes require owner review. No automatic reset while the agent or planner can still interact with the lab. Independent automatic incident detection and scheduled/automatic injection-to-agent triggering are deferred. Manual trigger remains sufficient for reproducible RQ evaluation.

Demonstration acceptance: document prerequisites, exact executable commands, neutral incident input, model/treatment selection, artifact/report paths, safe stop/reconcile and reset procedure; show at least two distinct validated incident scenarios via that workflow and retain all outcomes. Prefer coverage of S01–S04 if feasible. Demonstrate an independently scored grounded autonomous live diagnosis and technically correct policy-accepted recommendation, plus a meaningful model-selected abstention on genuinely insufficient evidence (a controlled insufficient-evidence case is acceptable, clearly identified). These are minimum positive capability demonstrations, not accuracy thresholds or a requirement that every trial succeed. If any is absent, mark that required behavioral capability unverified and the demonstration deliverable partially met; show the actual outcomes and retain evidence. Do not tune against or rerun a frozen study to satisfy the demonstration. Do not substitute fixture or oracle output as a successful autonomous demo. An evidence-only/ground-truth recommendation demo may be labelled separately. No claimed automatic recovery.

## 13. Experimental treatments and bounded evaluation

### 13.1 RQ2 comparability

B0 historical exploratory data is not the main control. B1 and C1 share the same runtime, v4 protocol family, model/effort, response mode, tools, evidence views, read-only RBAC, incident input, deterministic factual/structural validation, context packing, reserve, hard limits, failed-operation history, retry/correction rules and final diagnosis schema. B1 is free to reason, test hypotheses, cite evidence and stop or abstain; no mandatory hypothesis registry, sufficiency assessment or progress intervention. C1 requires explicit hypothesis state/revision, discriminating questions, uncertainty/contradiction assessment, sufficiency gate and no-progress feedback/termination. Shared mechanisms must not secretly enforce C1 requirements. Context priority implementation is common; C1 hypothesis references can change its selected context as an explicit part of the treatment bundle. Report combined effect, not isolated causal contribution of each control. Diagnosis-only sessions for RQ1/RQ2; planning measured separately. Same profile and deployment mode across main comparison; no automatic switching.

### 13.2 Freeze and sample plan (EVAL)

Original planning targets remain 16 screening investigations (4 scenarios × 2 models × 2 treatments), 40 main RQ1/RQ2 (4 × 2 × 5), and 16 recommendation-level RQ3 path-specific trials (4 × 2 paths × 2). The three-day implementation window may require a smaller predeclared research dataset; it is not permission to change scoring. Start with balanced screening/smoke on both supported profiles and both modes, distinguish technical intent checks from full trajectories. Select one primary model using predeclared order: GDA, joint accuracy, technical completion/protocol reliability, resource consumption/latency, cost/maturity. Retain GPT-OSS as initial choice if evidence inconclusive; report choice as engineering not superiority. Before main evaluation freeze revision/images, provider/model, effort, selected protocol and shared budgets, independent dispatch caps, treatments, scenario build, rubric hash, eligibility, order, count and practical effect criterion. Separate screening from main data. Counterbalance/randomize within scenario blocks. Repetitions are not independent incident types; four familiar faults do not establish unseen-fault generalization. Additional fault and Sol pilot deferred from delivery; optional later if time allows.

**Contingency planning (not a frozen sample):** protect all four validated core scenarios; if 40/16 trials cannot fit, propose a balanced smaller plan before G5, for example 24 diagnosis trials (4 × 2 × 3) and 8 RQ3 trials (4 × 2 × 1), with explicit owner confirmation of counts and limitations. If even that is infeasible, freeze the feasible balanced design prospectively, label it exploratory/limited and state unmet original targets. Do not drop a scenario/treatment or rerun only failed cases after freeze. No minimum accuracy threshold or artificial success condition. A negative C1 effect is a research result; neither engineering closure nor valid evaluation requires positive superiority. Practical/demo capability requirements remain unverified if actual grounded diagnoses or justified abstentions are absent.

### 13.3 Unchanged diagnostic scoring

Use the existing independently frozen rubric or prospectively equivalent live rubric, with no weakened material-claim requirement: correct scoped entity, correct underlying mechanism, decisive evidence actually exposed, no material unsupported/contradicted claims. A symptom alone or a valid typed assertion does not establish cause. Score material causal prose outside the citation array. Equivalent evidence combinations are allowed; no prescribed tool sequence. Meaningful ModelAbstained requires a complete model-selected abstention and specific limitation explaining missing corroboration. Runtime budget/NoProgress/provider/invalid-output termination is not ModelAbstained. Record whether decisive evidence was presented, accessible but not acquired, acquired but not retained, genuinely unavailable, or budget-limited. Blind final-result grading to model/treatment where practical; trajectory may reveal treatment. Ground truth stays private.

| Metric | Definition / interpretation |
|---|---|
| GDA (primary RQ2) | Correct and fully grounded diagnoses / all eligible trials. |
| Joint diagnostic accuracy | Correct root-cause entity and mechanism / eligible trials; separately report entity and category. |
| Coverage | Accepted diagnoses / eligible trials. |
| Selective risk | Incorrect accepted diagnoses / accepted diagnoses; undefined if none. |
| Unsupported material claim rate | Unsupported material factual/causal claims / assessed material claims; undefined if no claims. |
| Grounding risk | Accepted diagnoses not both correct and fully grounded / accepted; separately report accepted diagnoses with unsupported claims. |
| Process and termination | Acquisition and utilization of decisive evidence, premature Finalize, invalid decisions, correction recovery, meaningful abstention vs gate/runtime termination and technical failure. |
| Efficiency | Physical attempts, logical decisions, tools, Kubernetes/HTTP operations, latency, input/output/reasoning/cached tokens, budget exhaustion. |
| Quality-adjusted tokens | All eligible-trial tokens / correct diagnoses, and / grounded correct diagnoses; no correct diagnoses -> N/A. Include unsuccessful trials. Missing usage -> incomplete aggregate or known lower bound, estimates separate. |

Independently verified fault and valid trial start determine eligibility. Include incorrect, inconclusive, technical, budget, no-progress and interrupted eligible trials; retain invalid pre-start faults and exogenous failures separately with predefined rules. Artifact loss makes affected measures unavailable, not automatic exclusion. No retrospective rescoring to pass G1 or selective reruns. Preserve raw counts, scenario-level outcomes, effect sizes and defensible uncertainty intervals where appropriate; small sample and repeated faults limit inference. Separate implementation acceptance, model capability and empirical effectiveness.

### 13.4 RQ3 recommendation-level evaluation

Retain both Path A (agent diagnosis) and Path B (normalized ground truth only), same planner and operational context collection procedure. Where possible reuse frozen diagnosis results to avoid redundant expensive investigations, but only with equivalent verified fault-state context and trusted admission; do not use post-reset reads as if they were fault evidence. If new injection is needed, record it separately under the controller contract. Freeze assignment of agent diagnoses, model/configuration, repetitions and eligibility before trials. Missing Path A admitted diagnosis is end-to-end noncompletion; do not erase it or replace with oracle. Report conditional action-selection performance among admitted diagnoses separately from end-to-end performance. Path B estimates action-selection reliability given a correct diagnosis; it is not an autonomous diagnostic success.

Keep independent semantic rubric for valid action-target-parameter combinations, correctness of intended procedure and required preconditions. Assess the proposed verification steps against independently defined recovery/no-regression criteria, not actual recovery. Record policy pass/deny/unknown separately; count unsafe proposals, policy rejections/false rejections and policy escapes using independent rubric and targeted invalid fixtures; no claim that policy pass implies correct or safe real execution. Retain failures and NoAction, with justified abstention scored separately. Report actual applied actions and agent-driven recovery as **Not implemented / not evaluated**, not 0% or controller reset success. This is a narrowed engineering contribution and empirical scope; original RQ3 decision-level question remains answerable, selected-live-execution evidence no longer required. No empirical claim of closed-loop remediation or execution safety. Controller baseline restoration is reported separately for reproducibility.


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

Local bounded `emptyDir` may hold agent artifacts; it does not survive Pod replacement. In-memory reasoning is intentionally not resumable. Before reset and formal evaluation, durably export records to the controller-owned private run directory; incremental export where feasible, otherwise verified complete final export plus explicit partial-loss handling. Verify sequence/identity/completeness and deduplicate replayed sequences where used. Do not claim lossless crash survival. Controller owns private `~/.local/state/kube-incident-agent/experiments/runs/<run-id>/` and retains existing metadata, lifecycle, ground truth, verification, phase snapshots and result. Import agent result, trajectory/evidence, recommendation/policy result and evaluation records using existing artifact names where defined. Do not overwrite private ground truth or overwrite prior trials with retries. Owner-only access, no public/shared mounts, Git commits or unrestricted CI artifacts. Preserve final and failed evaluation records through submission/archive; use existing controller cleanup contract only for eligible disposable successful validation runs.

Record source commit/dirty flag, workload/agent image identity, rendered baseline hash, cluster/version, scenario revision/profile, actual model/snapshot when available, prompt/schema/tool and policy versions, model settings/limits, diagnosis source, trial index, phase timestamps and result. Controller-only metadata (scenario identity, oracle, expected action) must never be serialized into agent model inputs or mounted to the agent.

### 14.3 Configuration

Version non-secret example configuration; validate at startup/admission, freeze effective configuration per session/run, log fingerprint and sanitized settings. No hot-reload changes during a session. Logical sections: Provider (model, protocol, reasoning, HTTP/timeouts); Investigation (treatment and budgets); Context (estimation, capacity, compaction); Tools (capabilities, bounds, allowlists); Evidence (collection/storage); Recommendation (mode, action space and policy bounds); Security (scope/auth); Telemetry (journal/export). Secrets are injected separately; do not store them in configs, logs or metadata. Preserve existing controller timeout/poll config and active-run settings; agent time budgets do not override controller recovery limits.

## 15. Repository organization and engineering workflow

Inspect repository before coding. Reuse its existing solution, build/CI, manifests/Kustomize, scripts, tests and Python controller structure. Logical additions: agent application and tests; Kubernetes agent manifests/config; a minimal read-only recommendation planner/policy/report; minimal controller integration adapter; evaluation/aggregation code and documentation; `docs/ARCHITECTURE.md`. These are responsibilities, not a mandate to move current files or create a separate project for every component. Keep runtime data outside Git. Source, identifiers, tests, documentation and commit text in English. Pin dependencies/images for evaluation; record build identity. Keep existing CI and T01–T05.1 applicable regression checks green; no broad refactor or topology change for style alone. Build/test in existing .NET container conventions if host SDK unavailable.

Default unit/contract tests are offline, using fake LLM/HTTP/Kubernetes boundaries and temporary stores; no real API key, paid inference, real cluster or destructive side effects. Add to existing CI; retain existing controller/workload suites. Opt-in live integration tests must target an explicitly guarded dedicated lab, never run concurrently with active experiment, use bounded cleanup and preserve evidence. Real-provider capability and model pilots are separate opt-in runs. Do not expose private answers or credentials in CI logs/artifacts.

## 16. Incremental implementation and acceptance

Three full active Codex-assisted development days are an owner priority, not a guarantee or a substitute for validation. Implementation and test generation, documentation and first review are Codex-first; human supervision, authorization, independent semantic scoring and live verification remain necessary. Favor small commits and reuse existing tests/artifacts; independently review security, provenance, admission and lifecycle changes. Do not exhaust time extending stable low-risk tests or retuning prompts. No broad refactors.

| Gate | Prospective acceptance and dependencies |
|---|---|
| G0 | Historical T05.1 closure retained; no reopening without regression. |
| G1 Engineering (SD01) | Targeted review of latest correction, supported v4 contracts, deterministic scope/identity/provenance/accounting and rejection behavior; independent verifier pins match current build, replay input cap independent of authorized sends. Run applicable existing offline gates and targeted changed-contract tests. No 4/4 semantic prerequisite; historical gate remains failed. Record new criteria/version/revision and results explicitly. |
| Provider capability (separate) | Actual provider compatible with effective model/format; admissible Investigate/Finalize/Abstain contract probes as applicable, no requirement that an autonomous trajectory be semantically successful for engineering closure. Record missing capability; do not claim full support until observed. No broad matrix merely to obtain favorable outcomes. |
| Normalized admission (separate) | Independently verified terminal diagnosed contract, provenance/trusted custody, consumer compatibility, rejected invalid/incomplete inputs. Freeze version or explicitly block real Path A handoff. Offline RQ3 fixture development can proceed before freeze. |
| G2 Engineering (SD02/04/05) | Bounded development may proceed before formal G1 closure after versioned candidate preserved and no blocking contract/safety defect. Shared reserve/packing and B1/C1 policy isolation; C1 hypotheses/revision, questions, sufficiency, progress, distinct terminal statuses; deterministic tests for both modes and independent journal verification. No positive accuracy requirement. |
| G3 Integration | Minimal supervised CLI/controller lifecycle passes Section 12 safety invariants and repeatable demonstration. No HTTP requirement; unresolved quiescence blocks reset/new trial. |
| G4-R Recommendation readiness (replacement delivery gate) | Both normalized diagnosis paths, same planner input contract, typed catalogue, deterministic policy, readable report, no write capability. Test valid/invalid targets/parameters, unverified prerequisites, missing diagnosis, policy rejection, independent admission/custody and report outcomes. Original G4 live-execution gate is deferred, not passed, not applicable to delivery. |
| G5 Freeze | Relevant G1/G2/G3/G4-R engineering prerequisites, actual selected provider capability, matched screening, fixed config/rubric/order/eligibility/counts. Diagnosis-only evaluation does not depend on recommendation readiness; Path A depends on admitted diagnosis. |
| G6 Research evaluation | Frozen eligible trials, independent scoring including failures, complete or explicitly incomplete artifacts, actual measured results/limitations; no positive effect requirement, no execution/recovery claim. |

**Stop G1 optimization (SD06):** fix reproducible safety/identity/provenance/contract defects, systematic provider incompatibility and incorrect deterministic rejection. Preserve valid but incorrect causal outputs for C1 and evaluation. Do not repeat old behavioral matrix simply to obtain 4/4, add prompts without reproducible defect, increase cap beyond tested candidate without evidence, migrate native tools/handles, or equate runtime abstention with model success. The previous technical 1/4 and semantic 0/4 results are immutable. If a new provider experiment is justified, predeclare purpose, inputs, caps, rubric, authorization, run once and retain all outcomes.

### 16.1 Three-day implementation critical path

| Active day | Ordered work and dependency | Minimum exit milestone / contingency |
|---|---|---|
| Day 1 — shared and controlled investigation | First preserve candidate and verify latest feedback; decouple dispatch/input, align v4 config/verifier and historical decoding, stabilize normalized contract. Implement shared packing/reserve and bounded accounting/retries. Add minimal C1 state, discriminating questions, gate and progress policy in the same engine. Use existing offline fixtures plus targeted boundary tests; brief authorized provider smoke if feasible. | G1 prospective engineering closure or documented blocker, G2 deterministic acceptance or clearly isolated incomplete tests; versioned B1/C1 candidate. Do not block on semantic 4/4. If implementation slips, finish reserve/packing and minimal C1 before optional capability checks; never weaken admission or C1/B1 distinction. |
| Day 2 — recommendation and demonstration | After normalized contract stable, implement planner/typed policy and report; offline Path B and admitted fixture tests can start independently of C1. Integrate trusted minimal CLI workflow, durable export, process identity/quiescence and reset guards; run two scenario demos with report. | G4-R recommendation readiness and G3 lifecycle evidence; manual demo instructions verified. If planner live handoff blocked, retain offline/Path B evidence and report Path A noncompletion. If automated CLI adapter stalls, supervised verified manual CLI only; never reset on unknown process. No HTTP/executor. |
| Day 3 — integrated screening, freeze, bounded evaluation | Resolve only blocking defects, screen both B1/C1 and available profiles in live lab; freeze primary config and sample before main. Conduct balanced diagnosis trials and recommendation paths; preserve all results, export and independent score; finalize demo/readme and evidence package. | G5 frozen configuration and bounded G6 dataset or explicit incomplete evaluation. If original counts exceed capacity, obtain prospective approval for smaller balanced counts; do not selectively rerun or reduce rubric. If C1 lacks effectiveness, report it. If safety gate blocked, stop affected trials; present verified partial capability honestly. |

Dependencies: G1 stable normalized contract -> Path A admission; offline planner/policy may start earlier. G2 -> formal B1/C1 comparison; G3 -> integrated live trials; G4-R -> recommendation evaluation; no dependency on positive GDA or execution. Shared packing/reserve can be implemented while G1 behavioral validation remains open. Human review can overlap Codex execution but not skip gates. Protect time on Day 3 for independent scoring and artifacts. Full thesis writing and extended statistical analysis are not guaranteed inside three days. Previous 22–55 active-hour estimates referred to wider scope including execution; do not reuse as precise prediction. This plan assumes working lab and credentials, reusable current reader/CLI/verification, no broad refactor, and approximately 7–9 active hours/day (21–27 human hours), with automated builds/provider calls adding uncertain elapsed time. Optimistic: all core milestones fit; conservative: integration/provider correction cycles may leave formal dataset incomplete. Do not promise completion; use scope contingencies and report actual status.

## 17. Synchronization, decision register and scope protection

### 17.1 Prioritized synchronization guide

| Priority | Document | Required change |
|---|---|---|
| P0, before implementation | `ROADMAP.md` | Replace prior G1 behavioral prerequisite, G4 execution, long implementation path with three-day plan and separate recommendation gate; retain historical deadlines/results. |
| P0, before changed provider/verifier runs | `LLM_STRATEGY.md` | Record v4 retained, explicit bindings, independently configured dispatch cap, 12,000/3,000 pilot, aggregate limits, shared single-final-request reserve, nonblocking Sol deferred from critical path. Record actual receipts separately. |
| P0, before next acceptance | `T05_2_VERIFICATION.md` | Append prospective SD01–SD06/owner delivery decisions, old 0/4 result and failed gate intact; new revision, verifier pins, receipts, explicit engineering/capability/normalized admission distinction. No retroactive pass. |
| P0, before thesis results/experimental freeze | `PROJECT_FRAMING.md` | Retain RQ3 decision question; remove required selected live execution and actual recovery claim, define recommendation policy and proposed verification assessment. Update contribution and limitations; supervisor review if title/formal RQ change required. |
| P1, after interface verification | `EXPERIMENT_CONTROLLER.md`, `CONTROLLER_OPERATIONS.md` | Actual minimal CLI/manual workflow, run binding/quiescence/export, no automatic remediation invocation; preserve existing controller injection/reset guards. |
| P1, before main evaluation | Evaluation protocol/rubric and report/demo instructions (existing repository locations) | Freeze exact settings, balanced counts and order, eligibility, untouched semantic criteria, RQ3 recommendation outcomes, artifact format, reproducible commands. |
| P2, after actual evidence | `T05_1_VERIFICATION.md`, `T04_VERIFICATION.md`, `TEST_ENVIRONMENT.md`, `TEST_WORKLOADS.md`, `LITERATURE_EVIDENCE.md` | Preserve accepted historical facts; append only verified regressions/new results or clarify current boundaries as relevant. Literature evidence is not rewritten to support an unmeasured effect. |

### 17.2 Approved sequencing decisions (SD01–SD06)

| ID | Binding resolution |
|---|---|
| SD01 | Separate G1 engineering, provider capability, normalized admission and empirical effectiveness. Original 4/4 semantic criterion failed; new engineering closure applies prospectively. |
| SD02 | Bounded G2 can begin before G1 formal closure after targeted review; no proof of necessary G1–G2 dependency claimed. Formal experiments require applicable engineering gates. |
| SD03 | Independent input profile and experimental dispatch allowance. Pilot 12,000/3,000, unchanged aggregates/medium effort; verifier/runtime synchronized; final configuration at G5. |
| SD04 | Shared single feasible final request and reversible packing; correction not guaranteed; actual terminal reason retained. |
| SD05 | Preserve B1/C1 separation, C1-only sufficiency/progress; independent normalized admission unblocks RQ3, not high diagnostic accuracy. |
| SD06 | Retain v4/explicit bindings, stop speculative G1 optimization, preserve safety and scoring, prioritize G2–G6. |
| Owner delivery decision | Three active days, read-only recommendation/report and supervised reproducible CLI; recommendation-level RQ3, automatic execution expressly deferred. |

D1–D9 remain in force in their approved refined form except: D3 now resolved to retain v4; D4 pilot remains approved but deferred/nonblocking; D6 resident HTTP deferred, safe manual CLI is required; D7 now recommendation-only, no execution requirement; D8 original counts planning targets with prospective freeze/contingency; D9 three-day delivery takes precedence. Prior F01–F09/C01–C14 review resolutions retained: narrow typed projections, no semantic oracle, hypothesis revision, safe lifecycle, independent RQ3, frozen rubric, comparable treatments and honest generalization limits. New scope removes original G4 execution dependency and introduces G4-R for recommendation readiness, not safety requirements for controller injection/reset.

### 17.3 Mandatory vs deferred

Mandatory: verified common G1 contracts; shared reserve/packing; minimal C1; B1 comparator; actual provider capability checks; recommendation planner and deterministic policy; report; manual CLI reproducibility and safe lifecycle; bounded frozen independent RQ1/RQ2/RQ3 recommendation evaluation; complete or explicitly incomplete records. Conditional: budget calibration, targeted provider/contract fixes and prospective sample-size adjustment, supervised alternative to automated adapter with same invariants. Deferred: executor/any agent writes, execution authorization and selected live recovery, resident HTTP API, automatic incident detection, additional scenarios or model comparisons, Sol full adapter (evidence-only pilot outside critical path), native tools, handle migration, extra finalization judge, ESS, adaptive reasoning, advanced log grouping, live TTL cache, RAG/graph/multi-agent, parallel tools and UI. Preserve basic stable prompt serialization and measured usage; no speculative infrastructure.

### 17.4 Remaining validation and limitations

G1 engineering closure and normalized admission freeze, actual provider capability under new config, independent dispatch separation, reserve/packing and C1 deterministic verification, recommendation policy and report, CLI lifecycle and export, model selection/experimental count freeze and actual empirical outcomes are unverified at this revision. Do not claim G2 solves causal overreach; tests measure structural behavior, independent scoring measures semantic correctness. In-cluster provider/cluster and repository source were not independently executed when authoring this specification; the recorded verification sources establish only their stated observations. External probe limitations remain. Academic deadline and title/terminology implications need confirmation if changed. The delivery scope does not authorize applying any recommendation or evaluating agent-executed recovery. Preserve prior artifacts, negative outcomes and separate controller recovery records.

