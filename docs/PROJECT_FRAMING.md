# Project Framing

## 1. Project Identity

- **Working Title:** *Design and Evaluation of an Agentic AI System for Automated Incident Diagnosis and Safe Remediation*
- **Degree / field:** Master's degree in Software Engineering, American University Kyiv
- **Primary domain:** Agentic AI for Kubernetes incident diagnosis and constrained remediation
- **Current project status:** Research framing aligned with the [approved 4 December 2026 architecture](ARCHITECTURE.md). The formal experimental configuration and rubric remain subject to G5 freeze.

## 2. Research Problem

LLM-based agents can interact with operational tools and reason over telemetry, but reliable movement from heterogeneous operational evidence to a correct diagnosis, and from diagnosis to a valid operational action, remains an engineering challenge. In Kubernetes environments, this creates two connected problems: controlling how an agent acquires and uses evidence, and constraining how it converts a diagnosis into action.

The thesis will investigate whether an agentic system can conduct evidence-grounded investigation of representative Kubernetes incidents and produce valid remediation decisions within explicitly defined operational constraints. It will focus on engineering mechanisms around the model: tool interfaces, investigation state, evidence provenance, bounded interaction, deterministic policy enforcement, reproducibility, and assessment of proposed verification steps.

This is relevant to Software Engineering and DevOps because incident troubleshooting requires integration of multiple operational data sources and careful control of actions in a live system. Agentic AI is relevant because it can iteratively select tools, gather evidence, revise hypotheses, and plan actions. The thesis will not assume that this approach is novel, universally safe, or superior to human engineers; those claims are outside the current evidence and scope.

## 3. Research Objective

The primary objective is to design and empirically evaluate an evidence-grounded agentic approach to Kubernetes incident diagnosis and remediation decision-making within a predefined action space and deterministic operational safety constraints.

Supporting objectives are to build a reproducible experimental platform, compare explicit investigation controls with an otherwise equivalent tool-using baseline under shared safety and resource limits, and distinguish diagnosis failures from diagnosis-to-action failures.

## 4. Preliminary Research Questions

The questions are **preliminary** and must be validated after the initial literature review.

### RQ1 — Diagnostic Effectiveness

**How effectively can an agentic AI system diagnose representative Kubernetes incidents using operational evidence collected from a controlled environment?**

Evidence required: repeated runs on reproducible incidents with known ground truth, structured final diagnoses, recorded investigation trajectories, and comparison of the predicted root cause, affected entity, fault category, and supporting evidence with scenario annotations.

### RQ2 — Investigation Controls

**How do explicit evidence-grounding and bounded investigation controls affect diagnostic reliability and investigation efficiency compared with an otherwise equivalent tool-using baseline operating under the same safety and resource limits?**

Evidence required: live B1/C1 comparisons under identical model settings, tools, access, scenarios, protocol, packing, hard limits, factual validation and structured diagnosis contract. B1 chooses reads and stopping freely within shared constraints. C1 adds explicit hypothesis revision, discriminating questions, evidence assessment and sufficiency gates, and no-progress intervention. The comparison measures the combined effect of those controls.

### RQ3 — Remediation Decisions

**How reliably can an agentic AI system translate incident diagnoses into valid remediation decisions within a predefined action space and deterministic operational safety constraints?**

Evidence required: scenario-level definitions of valid action-target combinations, invalid or forbidden actions, and recovery criteria. Both normalized diagnosis paths use the same planner contract and operational context. Evaluation scores the action, target, parameters, justification, policy outcome and proposed recovery and verification steps.

Agent failure modes will be analysed across all three questions as a qualitative, cross-cutting result rather than as a separate research question.

## 5. Expected Contribution

### Research Contribution

An empirical evaluation of evidence-grounded and bounded agentic troubleshooting for Kubernetes incidents, with particular attention to investigation reliability and the transition from diagnosis to constrained remediation. Intended outputs include a controlled comparison of investigation approaches, analysis of agent trajectories and failures, and separate evaluation of diagnosis and remediation selection. Any claim of novelty remains subject to the literature review.

### Engineering Contribution

A reproducible experimental platform combining a local Kubernetes test environment, validated incident scenarios, diagnostic tool access, agent orchestration, structured investigation and evidence traces, a typed recommendation catalogue, deterministic policy enforcement, readable operator guidance, and experiment logging.

### Practical DevOps Value

Evidence about which parts of Kubernetes troubleshooting can be delegated reliably, where explicit grounding and controls improve behaviour, and where deterministic or human boundaries remain necessary. The thesis will not claim production MTTR reduction or superiority over DevOps engineers without an appropriate production or human-subject study.

## 6. Scope and Boundaries

### In Scope

- A controlled, Kubernetes-based microservice environment.
- Investigation after an incident already exists.
- Kubernetes resource state, events, logs and application or service health. Additional metrics are conditional on scenario needs.
- Iterative, tool-driven investigation with structured evidence collection.
- Diagnosis, fault categorization, and root-cause entity localization.
- Remediation recommendation and constrained action selection.
- A small, predefined remediation action catalogue.
- Deterministic validation of actions against explicit policies.
- Proposed recovery and verification procedures for human review, with complete trajectory and policy records.
- Guarded controller injection and reset for reproducible experiments.
- Reproducible scenario-based experiments and cross-cutting failure analysis.

### Out of Scope

- Incident or anomaly detection and alerting research.
- Full incident management, coordination, or communications.
- Public-cloud integration, multi-cluster troubleshooting, or production deployment.
- Arbitrary shell execution or unrestricted infrastructure modification.
- Agent-executed changes, mutation credentials, execution authorization and closed-loop recovery evaluation.
- General-purpose DevOps assistance.
- Model training or fine-tuning.
- Human-versus-agent performance comparisons.
- Claims of production MTTR reduction.
- Production-grade security hardening.
- Multi-agent orchestration and RAG.
- Kafka or other infrastructure added only for implementation breadth.

## 7. MVP Definition

The MVP is the smallest end-to-end prototype that can generate defensible evidence for RQ1–RQ3. A smaller set of well-validated incidents is preferable to a larger but weakly controlled set.

### Required Scope for the MVP and Formal Evaluation

- Reproducible local Kubernetes environment.
- Four validated core incident scenarios (S01–S04). A distinct held-out mechanism is conditional on validation and freeze.
- Controlled, read-only diagnostic tools.
- Iterative agent investigation with shared scoped evidence access, reversible packing, hard limits and a finalization reserve.
- Evidence-linked, structured diagnosis.
- A competent B1 baseline and C1 controlled configuration sharing the same investigation infrastructure.
- Typed remediation proposals from both normalized diagnosis paths.
- Small predefined remediation action catalogue.
- Deterministic policy gate.
- G4-R recommendation readiness, including a readable report and proposed recovery and verification steps.
- Controller lifecycle, durable export, reset barrier and repeatable runs. See Architecture §§16–17 for stage acceptance.

### Optional Extensions

- Distributed traces.
- Human approval interface.
- Richer remediation actions or rollback support.
- Additional models or cross-model comparison.
- Kafka-based failure scenarios.
- External incident datasets.
- Simple user interface.

Architecture §17.3 governs conditions and deferrals. Multi-agent orchestration and RAG are outside the current scope.

## 8. Evaluation Principle

The prototype will be evaluated through repeated runs against controlled incident scenarios with known ground truth. RQ2 compares B1 and C1 on live kind. Historical B0 is exploratory. RQ3 uses normalized agent and ground-truth diagnosis paths with equal planner inputs apart from diagnosis source/content. The private oracle remains isolated from diagnosis, and a missing accepted agent diagnosis counts as end-to-end noncompletion. Failed trajectories will also be examined qualitatively.

| Research Question | Evidence / Experiment | Candidate Metrics |
|---|---|---|
| **RQ1** | Repeated runs on injected scenarios with known root cause and structured diagnosis | Root-cause correctness; root-cause entity localization; fault-type correctness; evidence-supported diagnosis rate |
| **RQ2** | B1 versus C1 with a shared runtime and independently frozen scoring | Grounded Diagnostic Accuracy (GDA, primary); joint accuracy, coverage and selective risk; unsupported claim rate; tools, tokens and time |
| **RQ3** | Agent-diagnosis-to-recommendation and ground-truth-diagnosis-to-recommendation trials | Action, target and parameter validity, justification, policy outcome, and adequacy of the proposed recovery and verification procedure |

GDA is the proportion of all eligible trials with correct root-cause entity and mechanism and independent support in exposed evidence for every material claim. Independent evaluation distinguishes correctness, grounding, local acceptance and abstention. Report coverage with selective risk and retain eligible failures in end-to-end results. Efficiency metrics, including tokens and time, are secondary and interpreted with accuracy and coverage. Architecture §13 supplies the denominators and missing-data rules.

RQ3 measures recommendation quality and policy behaviour. Agent-applied recovery, execution safety, rollback reliability and production MTTR are outside the evaluation. The working title is retained. Explain the recommendation-only scope in the thesis and seek supervisor review if the formal title or questions require changes.

Generalization is bounded by the validated mechanisms, local kind environment and frozen configurations. Flexible tool selection supports testing beyond scenario recipes. Broader generalization requires additional independent evidence. Freeze scoring, repetitions and the practical effect criterion before main trials.

## 9. Research Dependencies

- **Incident troubleshooting and RCA terminology:** Establish distinctions among incident diagnosis, RCA, fault localization, mitigation, remediation, recovery, and permanent repair. This affects the title, workflow boundary, RQs, and claims.
- **Traditional AIOps and automated RCA:** Understand pre-LLM methods, telemetry sources, task definitions, and evaluation practices. This affects conceptual baselines, incident taxonomy, telemetry selection, and metric definitions.
- **LLM-based RCA and agentic SRE/AIOps:** Identify evaluated architectures, supported design mechanisms, benchmarks, and known failure modes. This affects the actual research gap, baseline, architecture, and contribution claims.
- **Evidence grounding, context, and agent trajectories:** Determine how observations, hypotheses, conclusions, provenance, and investigation state are represented and assessed. This affects RQ2, instrumentation, and context strategy.
- **Automated remediation and recovery:** Understand action spaces, action-target compatibility, preconditions, postconditions, rollback, and closed-loop verification. This affects RQ3 and the action catalogue.
- **Operational safety and bounded autonomy:** Examine deterministic guardrails, least privilege, allowlists, approval boundaries, and policy enforcement. This affects permissions and what may defensibly be called safety-constrained.
- **Evaluation of stochastic agentic systems:** Establish appropriate repetitions, success definitions, comparison methods, randomness controls, leakage prevention, reproducibility, and failure analysis. This affects the complete experimental protocol.

## 10. Preliminary Thesis Structure

1. **Introduction** — Defines the operational problem, research gap, objective, questions, scope, and intended contribution.
2. **Background and Related Work** — Builds the evidence-based path from troubleshooting and AIOps/RCA to agentic SRE, grounding, remediation, safety, and the remaining gap.
3. **Research Methodology and Experimental Design** — Specifies variables, baseline, scenarios, ground truth, metrics, repetitions, procedures, and validity controls.
4. **Prototype Design and Implementation** — Presents requirements and design choices derived from the literature and methodology, including tools, evidence handling, workflow, remediation interface, and policy enforcement.
5. **Experimental Results** — Reports observations and quantitative results organized by RQ1–RQ3.
6. **Discussion** — Interprets results, failure modes, trade-offs, DevOps implications, limitations, threats to validity, and generalizability.
7. **Conclusions** — Answers the research questions and summarizes contribution, limitations, and future work.

## 11. Constraints

- The project is implemented and evaluated by one developer.
- Work is primarily performed during weekday evenings with substantial weekend effort.
- The available duration is limited, with a substantial result and working MVP expected around mid-December 2026.
- Experimental infrastructure should be local-first to control cost, reproducibility, and setup scope.
- The result must meet Master's-level Software Engineering expectations: a substantial working artifact, explicit design rationale, reproducible evaluation, and defensible analysis.
- Architecture and tooling must remain proportional to the research questions; infrastructure breadth is not an independent objective.

## 12. Major Risks

- **Insufficiently distinct research contribution:** Evidence-grounded workflows may already be well studied. Mitigation: verify the literature before finalizing the novelty claim.
- **Engineering effort displacing research:** Kubernetes and observability setup could consume the schedule. Mitigation: use a local, reproducible environment, reuse established components, and prioritize the experiment harness.
- **Weak or subjective evaluation:** Free-form judgments would undermine validity. Mitigation: define scenario ground truth, structured outputs, operational metrics, and explicit recovery criteria.
- **Confounded remediation results:** Incorrect actions may originate from incorrect diagnoses. Mitigation: evaluate remediation using both agent-produced and ground-truth diagnoses.
- **LLM stochasticity and low reproducibility:** Single runs may be misleading. Mitigation: repeat experiments, control configuration where possible, and retain full trajectories.
- **Scenario or answer leakage:** Fault names or injection artifacts could expose the ground truth. Mitigation: isolate hidden scenario metadata from agent-visible evidence and audit accessible artifacts.
- **Scope creep:** Multi-agent systems, RAG, cloud deployment, UI work, and expanded telemetry could threaten delivery. Mitigation: apply the exclusions and deferrals in Architecture §17.3.
- **Overstated safety claims:** Constraint compliance does not establish universal operational safety. Mitigation: report only behaviour within the defined action space and policies.

## 13. Decision Status

### Decisions Established for Now

- Kubernetes is the primary controlled experimental environment.
- The system starts after an incident exists; detection and full incident response are excluded.
- The research chain is diagnosis, investigation controls, and constrained remediation decisions.
- RQ1–RQ3 guide the evaluation; failure modes are cross-cutting analysis.
- RQ2 compares B1 and C1 under equivalent shared constraints, with explicit controls added in C1.
- Remediation uses a predefined action space and deterministic policy enforcement.
- Evaluation is scenario-based, repeated, and grounded in known injected faults.
- The local-first delivery plan covers read-only diagnosis, recommendations for human review, and experiment logging.

### Decisions Deferred Until Literature Review

- Final title and validated terminology, especially diagnosis, RCA, mitigation, remediation, recovery, and safety.
- Final research gap, novelty claim, RQ wording, and contribution statement.
- Final telemetry set and whether distributed traces are necessary.

### Decisions Deferred Until Prototype Experimentation

- Whether an additional independently validated mechanism is feasible beyond S01–S04.
- Calibration of shared runtime budgets and the G5 freeze of model, effort, protocol, rubric and trial procedure.
- Whether evidence-coverage scoring is feasible with reliable annotations.
- Whether optional features add enough research value to justify their cost.

## 14. Open Questions

- Does the literature support the proposed gap around evidence-grounded investigation controls and diagnosis-to-action reliability?
- Which terminology most accurately describes the investigated tasks and the constrained operational outcome?
- What repetition and analysis protocol is defensible for stochastic agent behaviour?
- How should partial diagnoses, multiple valid causes, and multiple valid remediation actions be scored?

## 15. Immediate Next Stage

The [roadmap](ROADMAP.md) records G0 closure and schedules the three-day implementation path. Use the approved architecture for implementation acceptance and the frozen evaluation protocol for empirical claims. Continue literature verification and thesis writing alongside engineering.

## Document Status

- **Status:** Canonical research framing, synchronized with the 4 December 2026 architecture
- **Source:** Project Framing & Thesis Plan discussion
- **Purpose:** Canonical project framing source
- Academic claims in this document still require support from verified literature.
- Revise this document after the initial literature research stage if evidence changes the Research Questions, scope, contribution, terminology, or evaluation approach.
