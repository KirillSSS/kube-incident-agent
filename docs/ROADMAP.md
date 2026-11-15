# Master's Thesis Roadmap

## 1. Project Timeline

- **Planning period:** 26 October–20 December 2026 (eight weeks).
- **Capacity:** One developer, working mainly on weekday evenings and substantially longer during weekends.
- **Planning target:** A final thesis candidate and reproducible prototype/evaluation package by 20 December 2026. This is a project planning target, not an official university submission deadline.
- **Mandatory milestone:** A demonstrable, repeatable working MVP by the end of Week 4, **22 November 2026**.
- **Capacity buffer:** Keep approximately 20–25% of available capacity unallocated for debugging, failed experiments, research-driven changes, and critical reruns.

## 2. Eight-Week Roadmap

### Week 1 — Research Consolidation and Experimental Requirements

**Dates:** 26 October–1 November 2026

- **Focus:** Stabilize the research and experimental requirements sufficiently to begin implementation without prematurely freezing deferred decisions.
- **Key Activities:**
  - Consolidate the critical literature findings on terminology, research gap, fair baseline, stochastic-agent evaluation, and diagnosis-to-action validity.
  - Review the preliminary RQ1–RQ3 framing; keep RQ2 neutral about whether controls help or overconstrain investigation, and treat RQ3 novelty as provisional.
  - Define preliminary variables, outputs, ground truth, core metrics, system requirements, and minimum scenario requirements.
  - Select only architecture and tooling decisions required to start implementation.
  - In parallel, convert literature notes into `Background and Related Work` material.
- **Deliverable:** `Research and Experimental Requirements v1`, preliminary RQs, and confirmed MVP boundaries.
- **Exit Criteria:** The project can state what will be compared, what will be measured, and which artifacts the prototype must record.
- **Risk / Fallback:** If novelty or RQ3 remains unresolved, keep it provisional and preserve adaptable instrumentation rather than delaying implementation.

### Week 2 — Architecture and Executable Foundation

**Dates:** 2–8 November 2026

- **Focus:** Turn the research requirements into a minimal architecture and an executable technical foundation.
- **Key Activities:**
  - Define `Architecture v1`: single-agent loop, controlled tools, investigation state, evidence records, diagnosis/remediation schemas, policy gate, and experiment logger.
  - Establish a reproducible local Kubernetes testbed with a basic microservice workload.
  - Implement initial read-only diagnostic tools for resource state, events, and logs; add metrics only where selected incidents require them.
  - Complete a tool-orchestration spike for one reproducible incident and persist the run as a structured artifact.
  - In parallel, document architecture rationale and begin `Research Methodology`.
- **Deliverable:** Running testbed, working agent/tool spike, and `Architecture v1` specification.
- **Exit Criteria:** One injected incident can be reproduced, investigated through controlled tools, and recorded as a structured run.

### Week 3 — End-to-End Diagnostic Vertical Slice

**Dates:** 9–15 November 2026

- **Focus:** Complete the first end-to-end workflow before the MVP deadline.
- **Key Activities:**
  - Implement iterative investigation, structured investigation state, and evidence-linked structured diagnosis.
  - Implement otherwise equivalent baseline and bounded/evidence-grounded configurations using the same model, tools, scenarios, permissions, and output contract.
  - Add a small remediation catalogue, deterministic `Policy Gate`, and at least one whitelisted low-risk action.
  - Add recovery verification, complete trajectory logging, and automated incident run/reset support.
  - Prepare several reproducible incidents without exposing hidden ground truth to the agent.
- **Deliverable:** `End-to-End Prototype v0.1`: incident → investigation → diagnosis → remediation decision → policy check → selected execution → verification → log.
- **Exit Criteria:** Several distinct incidents complete the full workflow without manual intervention in the investigation process.
- **Risk / Fallback:** If observability setup delays the vertical slice, use Kubernetes state, events, logs, and only essential metrics; do not add distributed tracing.

### Week 4 — Working MVP

**Dates:** 16–22 November 2026

- **Focus:** Produce a demonstrable, repeatable MVP that is sufficient for meaningful experimentation.
- **Key Activities:**
  - Resolve critical reliability problems in the agent/tool loop and repeatable environment setup.
  - Expand toward approximately 8–12 validated scenarios, prioritizing a smaller reliable set over weak or unstable coverage.
  - Verify treatment equivalence and complete experiment logging, scenario reset, hidden ground truth, and leakage checks.
  - Smoke-test diagnosis, evidence support, remediation validity, policy decisions, and recovery metrics.
  - In parallel, complete the main `Research Methodology` content and document the implemented system.
- **Deliverable:** **`MVP v1.0` and repeatable experiment harness by 22 November 2026.**
- **Exit Criteria:** From a clean environment, an incident can be reproduced; both investigation conditions can run; structured diagnosis, remediation, policy, verification, and result artifacts are produced; and the run can be repeated.
- **Risk / Fallback:** If the target scenario count is not fully validated, retain a smaller strong suite. The core end-to-end workflow, fair baseline, ground truth, logging, and repeatability must not be deferred.

### Week 5 — Evaluation-Ready System

**Dates:** 23–29 November 2026

- **Focus:** Freeze the core system and shift effort from feature development to experimental validity.
- **Key Activities:**
  - Finalize the validated incident suite and ground-truth annotations.
  - Use pilot runs to finalize metric definitions, repetitions, aggregation, and analysis procedures.
  - Implement the ground-truth-diagnosis-to-remediation path needed to separate diagnosis error from action-selection error.
  - Run the pilot experiment and fix only blockers, reliability defects, or data-quality problems.
  - In parallel, finish `Research Methodology` and most of `Prototype Design and Implementation`.
- **Deliverable:** `Evaluation Protocol v1.0` and frozen `Evaluation Build`.
- **Exit Criteria:** A complete pilot dataset flows from scenario injection to analysis-ready results without changing the procedure between conditions.
- **Risk / Fallback:** Apply a feature freeze after Week 5; accept new work only when it is necessary to answer a research question.

### Week 6 — Main Experimental Evaluation

**Dates:** 30 November–6 December 2026

- **Focus:** Produce the main experimental dataset for RQ1–RQ3.
- **Key Activities:**
  - Execute planned repeated runs for every selected scenario and investigation condition.
  - Run separate remediation trials using agent-produced and ground-truth diagnoses.
  - Track failed, incomplete, repeated, and invalid trajectories and document invalidation reasons.
  - Collect quantitative metrics and complete trajectories, including diagnosis, evidence support, efficiency, action validity, policy, and recovery outcomes.
  - In parallel, classify recurring failure modes and prepare the `Experimental Results` structure.
- **Deliverable:** Complete or near-complete `Experimental Dataset`.
- **Exit Criteria:** Sufficient valid observations exist for the planned comparisons, and missing or invalid runs can be explained or rerun.

### Week 7 — Results, Discussion, and Thesis Integration

**Dates:** 7–13 December 2026

- **Focus:** Convert experimental data into defensible thesis findings.
- **Key Activities:**
  - Complete quantitative analysis for RQ1–RQ3 and qualitative analysis of trajectories and failure modes.
  - Separate observed results from interpretation and avoid broad novelty or safety claims unsupported by the evidence.
  - Write `Experimental Results` and the main `Discussion`, including limitations and threats to validity.
  - Align the Introduction, RQs, contribution, and terminology with what the implemented system and evidence actually demonstrate.
- **Deliverable:** **Substantially Complete Thesis Draft**, including Results and the main Discussion.
- **Exit Criteria:** Each research question has an evidence-backed preliminary answer, and all major figures, tables, and results are present in the thesis draft.

### Week 8 — Thesis Completion and Contingency

**Dates:** 14–20 December 2026

- **Focus:** Complete a coherent thesis and use remaining capacity only for critical evidence or document gaps.
- **Key Activities:**
  - Complete `Discussion`, `Conclusions`, limitations, and future work.
  - Verify consistency among RQs, methodology, results, contribution, and conclusions.
  - Check citations, terminology, figures, tables, reproducibility claims, and the wording of constrained-remediation claims.
  - Perform final technical verification of the key experiment artifacts and reproducibility package.
  - Use contingency capacity only for critical reruns or missing thesis evidence.
- **Deliverable:** **Final Thesis Candidate and reproducible prototype/evaluation package.**
- **Exit Criteria:** The thesis is ready for supervisor review with no missing core section or unfinished key experiment.

## 3. Parallel Work

- Convert verified literature notes into `Background and Related Work` during Weeks 1–3.
- Record architecture and implementation rationale as decisions are made during Weeks 2–5.
- Write `Research Methodology` while the testbed, scenarios, metrics, and evaluation harness are being finalized during Weeks 2–5.
- Prepare `Experimental Results` structure during Week 6 while experiments are running.
- Keep documentation work parallel to implementation and evaluation; do not postpone thesis writing until experiments are complete.

## 4. Scope Control

### Must Complete

- Reproducible local Kubernetes testbed and validated incidents with hidden ground truth.
- Controlled diagnostic tools and a single-agent investigation workflow.
- Fair baseline and bounded/evidence-grounded treatment with structured diagnosis and evidence.
- Predefined remediation action space, deterministic policy gate, selected low-risk execution, and recovery verification.
- Complete experiment logging, repeatable evaluation, Results, and Discussion.

### Can Be Reduced If Behind Schedule

- Number of incidents, executable remediation actions, and nonessential telemetry sources.
- Repetitions beyond a defensible minimum and sophistication of the failure-mode taxonomy.
- Breadth of secondary efficiency and cost analysis.

### Optional

- Distributed tracing, RAG/runbooks, UI, multi-agent design, extra models, Kafka scenarios, richer rollback, and approval workflows.

## 5. Major Milestones

| Week | Date | Milestone |
|---|---|---|
| 1 | 1 November 2026 | **Research Foundation Complete** |
| 2 | 8 November 2026 | **Architecture Ready** |
| 2–3 | 15 November 2026 | **Experimental Environment Ready** |
| 4 | 22 November 2026 | **MVP Ready** |
| 5 | 29 November 2026 | **Evaluation-Ready System** |
| 6 | 6 December 2026 | **Experiments Complete** |
| 7 | 13 December 2026 | **Thesis Substantially Complete** |
| 8 | 20 December 2026 | **Final Thesis Ready** |

## 6. Critical Path and Dependencies

`Research Evidence → Experimental and Design Decisions → Architecture and Testbed → MVP → Evaluation Protocol → Experiments → Results → Thesis Conclusions`

- Research evidence must stabilize the RQs, fair baseline, key metrics, and minimum design requirements sufficiently for implementation.
- The MVP must generate structured evidence, diagnosis, remediation, policy, verification, and run artifacts needed by the evaluation.
- The evaluation harness and scenarios must be reproducible before the main experiment begins.
- Main experiments must finish before final Results, Discussion, and Conclusions can be completed.
- Architecture perfection, UI, richer observability, and advanced remediation must not enter the critical path.

## 7. Schedule Protection Rules

- **Primary schedule risk:** Kubernetes, observability, or agent infrastructure work displacing evaluation and thesis writing.
- **Latest acceptable MVP point:** End of Week 4, **22 November 2026**. If the end-to-end workflow is not working, Week 5 becomes a recovery and scope-reduction week, not a feature-development week.
- **Cut first if behind:** Distributed traces → UI → extra models → RAG → multi-agent design → richer remediation → additional scenarios.
- **Do not cut:** Fair baseline equivalence, hidden ground truth, experiment logging, repeatability, core evaluation, or thesis Results and Discussion.
