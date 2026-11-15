# Project Framing

## 1. Project Identity

- **Working Title:** *Design and Evaluation of an Agentic AI System for Automated Incident Diagnosis and Safe Remediation*
- **Degree / field:** Master's degree in Software Engineering, American University Kyiv
- **Primary domain:** Agentic AI for Kubernetes incident diagnosis and constrained remediation
- **Current project status:** Preliminary framing; literature review, architecture, and experimental protocol are not yet finalized

## 2. Research Problem

LLM-based agents can interact with operational tools and reason over telemetry, but reliable movement from heterogeneous operational evidence to a correct diagnosis, and from diagnosis to a valid operational action, remains an engineering challenge. In Kubernetes environments, this creates two connected problems: controlling how an agent acquires and uses evidence, and constraining how it converts a diagnosis into action.

The thesis will investigate whether an agentic system can conduct evidence-grounded investigation of representative Kubernetes incidents and produce valid remediation decisions within explicitly defined operational constraints. It will focus on engineering mechanisms around the model: tool interfaces, investigation state, evidence provenance, bounded interaction, deterministic policy enforcement, reproducibility, and post-action verification.

This is relevant to Software Engineering and DevOps because incident troubleshooting requires integration of multiple operational data sources and careful control of actions in a live system. Agentic AI is relevant because it can iteratively select tools, gather evidence, revise hypotheses, and plan actions. The thesis will not assume that this approach is novel, universally safe, or superior to human engineers; those claims are outside the current evidence and scope.

## 3. Research Objective

The primary objective is to design and empirically evaluate an evidence-grounded agentic approach to Kubernetes incident diagnosis and remediation decision-making within a predefined action space and deterministic operational safety constraints.

Supporting objectives are to build a reproducible experimental platform, compare a controlled investigation workflow with an otherwise equivalent unconstrained tool-using baseline, and distinguish diagnosis failures from diagnosis-to-action failures.

## 4. Preliminary Research Questions

The questions are **preliminary** and must be validated after the initial literature review.

### RQ1 — Diagnostic Effectiveness

**How effectively can an agentic AI system diagnose representative Kubernetes incidents using operational evidence collected from a controlled environment?**

Evidence required: repeated runs on reproducible incidents with known ground truth, structured final diagnoses, recorded investigation trajectories, and comparison of the predicted root cause, affected entity, fault category, and supporting evidence with scenario annotations.

### RQ2 — Investigation Controls

**How do explicit evidence-grounding and bounded investigation controls affect diagnostic reliability and investigation efficiency compared with an otherwise equivalent unconstrained tool-using baseline?**

Evidence required: controlled A/B experiments using the same model, tools, scenarios, and access, with the experimental condition adding explicit investigation state, evidence requirements, bounded tool interaction, and structured diagnosis.

### RQ3 — Remediation Decisions

**How reliably can an agentic AI system translate incident diagnoses into valid remediation decisions within a predefined action space and deterministic operational safety constraints?**

Evidence required: scenario-level definitions of valid action-target combinations, invalid or forbidden actions, and recovery criteria; experiments using both agent-produced diagnoses and ground-truth diagnoses; and selected live execution where permitted.

Agent failure modes will be analysed across all three questions as a qualitative, cross-cutting result rather than as a separate research question.

## 5. Expected Contribution

### Research Contribution

An empirical evaluation of evidence-grounded and bounded agentic troubleshooting for Kubernetes incidents, with particular attention to investigation reliability and the transition from diagnosis to constrained remediation. Intended outputs include a controlled comparison of investigation approaches, analysis of agent trajectories and failures, and separate evaluation of diagnosis and remediation selection. Any claim of novelty remains subject to the literature review.

### Engineering Contribution

A reproducible experimental platform combining a local Kubernetes test environment, validated incident scenarios, diagnostic tool access, agent orchestration, structured investigation and evidence traces, a remediation action model, deterministic policy enforcement, post-action verification, and experiment logging.

### Practical DevOps Value

Evidence about which parts of Kubernetes troubleshooting can be delegated reliably, where explicit grounding and controls improve behaviour, and where deterministic or human boundaries remain necessary. The thesis will not claim production MTTR reduction or superiority over DevOps engineers without an appropriate production or human-subject study.

## 6. Scope and Boundaries

### In Scope

- A controlled, Kubernetes-based microservice environment.
- Investigation after an incident already exists.
- Kubernetes resource state, events, logs, metrics, and application or service health.
- Iterative, tool-driven investigation with structured evidence collection.
- Diagnosis, fault categorization, and root-cause entity localization.
- Remediation recommendation and constrained action selection.
- A small, predefined remediation action catalogue.
- Deterministic validation of actions against explicit policies.
- Execution of selected low-risk, whitelisted actions.
- Verification of recovery and complete trajectory or audit logging.
- Reproducible scenario-based experiments and cross-cutting failure analysis.

### Out of Scope

- Incident or anomaly detection and alerting research.
- Full incident management, coordination, or communications.
- Public-cloud integration, multi-cluster troubleshooting, or production deployment.
- Arbitrary shell execution or unrestricted infrastructure modification.
- Unrestricted autonomous remediation or a general-purpose DevOps assistant.
- Model training or fine-tuning.
- Human-versus-agent performance comparisons.
- Claims of production MTTR reduction.
- Production-grade security hardening.
- Multi-agent architecture unless later required by a validated research question.
- Kafka or other infrastructure added only for implementation breadth.

## 7. MVP Definition

The MVP is the smallest end-to-end prototype that can generate defensible evidence for RQ1–RQ3. A smaller set of well-validated incidents is preferable to a larger but weakly controlled set.

### Required MVP Capabilities

- Reproducible local Kubernetes environment.
- Approximately 8–12 validated incident scenarios, subject to practical validation.
- Controlled, read-only diagnostic tools.
- Iterative agent investigation with structured investigation state.
- Evidence-linked, structured diagnosis.
- An unconstrained tool-using baseline configuration and an evidence-grounded, bounded configuration.
- Structured remediation plan.
- Small predefined remediation action catalogue.
- Deterministic policy gate.
- Execution of selected low-risk actions.
- Recovery verification.
- Experiment logging and repeatable runs.

### Optional Extensions

- Distributed traces.
- Human approval interface.
- Richer remediation actions or rollback support.
- RAG or runbook grounding.
- Additional models or cross-model comparison.
- Multi-agent design.
- Kafka-based failure scenarios.
- External incident datasets.
- Simple user interface.

Optional extensions must not delay the evaluation harness or become implicit thesis requirements.

## 8. Evaluation Principle

The prototype will be evaluated through repeated runs against controlled incident scenarios with known ground truth. RQ2 requires a controlled comparison in which the model, tools, scenarios, and permissions remain constant. RQ3 requires two paths—agent diagnosis to action and ground-truth diagnosis to action—to separate diagnostic error from remediation-selection error. Failed trajectories will also be examined qualitatively.

| Research Question | Evidence / Experiment | Candidate Metrics |
|---|---|---|
| **RQ1** | Repeated runs on injected scenarios with known root cause and structured diagnosis | Root-cause correctness; root-cause entity localization; fault-type correctness; evidence-supported diagnosis rate |
| **RQ2** | Same model, tools, and scenarios; bounded/evidence-grounded configuration versus unconstrained baseline | Diagnostic success; unsupported factual claim rate; total tool calls; token usage; investigation steps |
| **RQ3** | Agent-diagnosis-to-action and ground-truth-diagnosis-to-action trials; selected live execution | Remediation action validity; remediation target validity; policy violations; recovery success |

The strongest current candidate metrics are root-cause correctness, entity localization, remediation action validity, remediation target validity, recovery success, unsupported factual claim rate, and total tool calls. Token usage, wall-clock time, investigation steps, and model/API cost are secondary because they are sensitive to the provider and implementation.

Evidence coverage may be useful only if each scenario has a defensible ground-truth evidence set. Subjective measures such as “usefulness,” generic “recommendation quality,” unnecessary-tool-call judgments, and self-reported model confidence should not be primary metrics. Exact operational definitions, repetitions, aggregation, and statistical treatment require literature validation.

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

- **Insufficiently distinct research contribution:** Evidence-grounded workflows may already be well studied. Mitigation: complete the literature review before freezing the architecture or novelty claim.
- **Engineering effort displacing research:** Kubernetes and observability setup could consume the schedule. Mitigation: use a local, reproducible environment, reuse established components, and prioritize the experiment harness.
- **Weak or subjective evaluation:** Free-form judgments would undermine validity. Mitigation: define scenario ground truth, structured outputs, operational metrics, and explicit recovery criteria.
- **Confounded remediation results:** Incorrect actions may originate from incorrect diagnoses. Mitigation: evaluate remediation using both agent-produced and ground-truth diagnoses.
- **LLM stochasticity and low reproducibility:** Single runs may be misleading. Mitigation: repeat experiments, control configuration where possible, and retain full trajectories.
- **Scenario or answer leakage:** Fault names or injection artifacts could expose the ground truth. Mitigation: isolate hidden scenario metadata from agent-visible evidence and audit accessible artifacts.
- **Scope creep:** Multi-agent systems, RAG, cloud deployment, UI work, and expanded telemetry could threaten delivery. Mitigation: keep them optional until the MVP and evaluation path work.
- **Overstated safety claims:** Constraint compliance does not establish universal operational safety. Mitigation: report only behaviour within the defined action space and policies.

## 13. Decision Status

### Decisions Established for Now

- Kubernetes is the primary controlled experimental environment.
- The system starts after an incident exists; detection and full incident response are excluded.
- The research chain is diagnosis, investigation controls, and constrained remediation decisions.
- Three preliminary RQs guide the next stage; failure modes are cross-cutting analysis.
- RQ2 compares bounded, evidence-grounded investigation with an otherwise equivalent unconstrained tool-using baseline.
- Remediation uses a predefined action space and deterministic policy enforcement.
- Evaluation is scenario-based, repeated, and grounded in known injected faults.
- The MVP is local-first and includes diagnosis, a small remediation path, verification, and full experiment logging.

### Decisions Deferred Until Literature Review

- Final title and validated terminology, especially diagnosis, RCA, mitigation, remediation, recovery, and safety.
- Final research gap, novelty claim, RQ wording, and contribution statement.
- Final baseline definition and which investigation controls constitute the experimental treatment.
- Agent architecture and framework, including whether any multi-agent design is justified.
- Final telemetry set and whether distributed traces are necessary.
- Metric operational definitions, repetition count, aggregation, and statistical analysis.
- Choice or adaptation of existing benchmarks, workloads, and incident taxonomies.

### Decisions Deferred Until Prototype Experimentation

- Exact validated incident set within the approximate MVP range.
- Exact remediation catalogue and which actions can be executed safely in the test environment.
- Practical limits on tool calls, investigation length, context, and runtime.
- Whether evidence-coverage scoring is feasible with reliable annotations.
- Whether optional features add enough research value to justify their cost.

## 14. Open Questions

- Does the literature support the proposed gap around evidence-grounded investigation controls and diagnosis-to-action reliability?
- Which terminology most accurately describes the investigated tasks and the constrained operational outcome?
- What is the minimal fair baseline for isolating the effect of investigation controls?
- Which workload and incident taxonomy provide representative but feasible scenarios?
- What action catalogue and policy model make RQ3 measurable without implying general safety?
- What repetition and analysis protocol is defensible for stochastic agent behaviour?
- Which telemetry sources are essential, and is trace data necessary for the selected incidents?
- How should partial diagnoses, multiple valid causes, and multiple valid remediation actions be scored?

## 15. Immediate Next Stage

Create and execute a focused Literature Research Plan covering the dependencies above. Use the resulting evidence to validate or revise the terminology, research gap, title, RQs, contribution, scope, baseline, metrics, and evaluation logic before selecting the agent framework or freezing the prototype architecture.

## Document Status

- **Status:** Preliminary / Living Document
- **Source:** Project Framing & Thesis Plan discussion
- **Purpose:** Canonical project framing source
- Academic claims in this document still require support from verified literature.
- Revise this document after the initial literature research stage if evidence changes the Research Questions, scope, contribution, terminology, or evaluation approach.
