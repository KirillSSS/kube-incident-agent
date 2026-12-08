# Thesis writing guide

## Objective and contribution

Design and empirically evaluate an evidence-grounded Kubernetes incident investigator and an advisory remediation workflow under deterministic safety and resource constraints. The prototype contributes a reproducible kind lab, a bounded investigation loop, a typed evidence and admission boundary, an independently assessable decision pipeline, and a read-only operator interface. The Experiment Controller injects and restores faults using its own authority. The agent observes the application and proposes changes for human review.

Draw the architecture as two trust domains. The C# Reader receives a fresh incident UUID, namespace and neutral symptom. Model-selected read-only tools produce typed, paged observations. The journal binds observations, visible context and final claims to the session. The host independently verifies the export and supervises the handoff. The Python Planner emits an intent. Deterministic preparation reconstructs historical target identity and preconditions from admitted evidence, adds mandatory checks, and submits the proposal to Policy Gate v4. Markdown and the loopback Dashboard present recorded outcomes. Keep the controller, oracle, scoring and Path B reference custody in a separate host lane. [Architecture §§2–11](../ARCHITECTURE.md) · [Operator workflow](../OPERATOR_WORKFLOW.md)

## Research questions

Use the exact wording from [Project Framing §4](../PROJECT_FRAMING.md#4-preliminary-research-questions), where the questions are marked preliminary.

1. **RQ1 — Diagnostic Effectiveness.** How effectively can an agentic AI system diagnose representative Kubernetes incidents using operational evidence collected from a controlled environment?
2. **RQ2 — Investigation Controls.** How do explicit evidence-grounding and bounded investigation controls affect diagnostic reliability and investigation efficiency compared with an otherwise equivalent tool-using baseline operating under the same safety and resource limits?
3. **RQ3 — Remediation Decisions.** How reliably can an agentic AI system translate incident diagnoses into valid remediation decisions within a predefined action space and deterministic operational safety constraints?

## Methods and headline results

| Population and scoring | Diagnostic result | Advisory result |
| --- | --- | --- |
| Screening v2, bounded evidence packets and blind primary AI ratings | Sol Medium accepted 8/8 (4 grounded, 4 justified abstentions). Qwen High accepted 6/8. All configurations together accepted 18/40. | Screening supplies feasibility evidence for model selection. |
| Frozen formal Sol Medium investigation and Qwen v3 Planner, original independent blind ratings | 20/32 admitted and 18/32 grounded. B1 14/16 grounded and C1 4/16. | Path A 2/8 and Path B 1/7 complete among outputs. 3/16 assigned complete, 5/15 policy accepted, 2/5 accepted with a semantic completeness gap. |
| Frozen post-evaluation Sol Medium diagnosis and matched Sol/Qwen v4 Planner, independent blind primary ratings | 15/16 admitted and 11/16 grounded. B1 6/8 grounded and C1 5/8. One C1 delivery uncertain. | 14/30 eligible complete (14/32 assigned), 22/29 outputs accepted. Sol 12/15 and Qwen 2/15 complete, with two alternate Qwen ratings raising Qwen to 4/15. |
| Day 1.24 and 1.24b, unblinded engineering corroboration | 25/27 admitted and 24/27 trusted grounded. Core B1 12/12, C1 10/12 grounded. S09 2/3 trusted grounded. One S09 host false refusal and one core C1 abstention. | Four Sol Path A POSTs, three suitable accepted advisories and one defensible NoAction. Independent assessment of these records remains pending. |
| Day 1.26.1 final B1 engineering acceptance | 10/10 executed, technically admitted, grounded by engineering review and recovered. Two repeats of five development-known mechanisms. | 8/8 eligible handoffs produced suitable PolicyAccepted advisories, or 8/10 assigned sessions. Both S09 actions were outside the catalogue. |

The formal Sol matrix includes four live repetitions per treatment and scenario, counterbalanced within the frozen blocks. The supplementary formal Qwen High matrix has 24 unstarted slots. Formal Path B had one ineligible historical binding. The post-evaluation Planner reuses matched historical packets and includes two ineligible Path B provider assignments, one provider-generation failure and a separate staged demonstration. Use the actual executed and eligible denominators in each source. [Formal freeze](formal-evaluation/CONFIGURATION_FREEZE.md) · [Formal report](formal-evaluation/FINAL_REPORT.md) · [Post-evaluation report](post-evaluation/REPORT.md) · [Day 1.24 ledger](day124-execution.csv)

Core faults are Deployment scale zero (S01), incorrect Deployment readiness path (S02), Service selector mismatch (S03), and invalid API upstream configuration (S04). S09 adds a Service target-port mismatch, with healthy direct Backend access and failure through the Service path. S09 was development-known and has no supported advisory action. [Scenario contracts](../TEST_WORKLOADS.md)

## Interpret the results by mechanism

- **RQ1.** Distinguish technical admission, correct entity, category and mechanism, sufficiency, and grounded success over all eligible runs. S02 exposes the difference between diagnosing a Pod symptom and locating the responsible Deployment template. Request-correlated HTTP and logs can support causal attribution when application and Kubernetes state agree.
- **RQ2.** Compare the B1/C1 bundles under the formal freeze. C1 adds explicit hypothesis and sufficiency controls to shared tools, factual validation and budgets. Twelve formal C1 runs stopped after a transport-evidence reference and failed correction. The later typed distinction between an observed failed delivery and an available HTTP response addressed that recurring failure mode. C1 still showed budgeted acquisition limitations in S02. Lower latency in the formal C1 arm includes early failures and cannot stand alone as an efficiency result.
- **RQ3.** Path A uses a verified agent diagnosis. Path B uses a separate custodian-bound reference diagnosis against matched operational context where available. Action-family fit, deterministic preparation, policy acceptance and full semantic quality have different denominators. V4 strengthens historical binding and makes recovery checks explicit, while planning prose can still overstate risk or causal certainty. The matched Sol/Qwen comparison includes different serving and response-schema modes. Policy evidence validates historical preconditions and proposed checks; a human must inspect fresh state and authorize any change. Controller restoration was performed separately.
- **Engineering evolution.** Preserve early GPT-OSS and Qwen structured-generation and finalization failures, the C1 correction failure, S02 owner attribution, the Planner request-cap failure, S01 complementary-page preconditions and the S09 false refusal. The corresponding changes were typed transport evidence, verified ownership, bounded projections, lossless wire compaction, same-acquisition preparation and an immutable snapshot of previously visible page membership. Their replays validate specific mechanisms. Different cohorts and trajectories limit causal claims about an individual change.

## Tables, figures and reproducibility

| Thesis exhibit | Source and suggested caption focus |
| --- | --- |
| Cohort flow and missing outcomes | [Formal dispositions](formal-evaluation/figures/formal-slot-dispositions.svg), [post-evaluation technical outcomes](post-evaluation/technical-outcomes.svg), and each execution ledger. Include assigned, eligible, executed, admitted and assessed counts. |
| RQ1/RQ2 outcomes by scenario and treatment | Formal report scenario table and [formal outcome figure](formal-evaluation/figures/final-semantic-outcomes.svg). Display paired outcomes clustered by incident mechanism. Keep post-evaluation results in a separate panel. |
| RQ3 handoff funnel | Formal rubric dimensions and [post-evaluation semantic outcomes](post-evaluation/semantic-outcomes.svg). Use assigned, output, accepted and fully correct denominators. Include the missing Path B binding and policy/semantic disagreements. |
| Resource profile | [Formal resource analysis](formal-evaluation/RESOURCE_ANALYSIS.md), [post-evaluation attempt ledger](post-evaluation/provider-attempts.csv) and [matched Planner latency](post-evaluation/planner-latency.svg). Include costs under the stated tariff and cache assumptions and report unknown usage. |
| Architecture and annotated investigation | Draw the two trust domains, then select the sealed S01 progress, zero desired replicas, endpoint/transport observations, grounded diagnosis, accepted scale advisory and separate recovery. Pair with S02 NoAction or the S01 historical rejection. [Defense runbook](../DEFENSE_RUNBOOK.md) |

Use the [canonical index](THESIS_EVIDENCE_INDEX.md) and its custody commands. Reproduce in a separate checkout when a tool writes sanitized tables or figures. Verify and reconcile only the existing sealed formal and post-evaluation assessments. Use the Day 1.24 engineering ledger and review package as distinct artifacts. Keep raw journals, private assignment maps, requests and credentials out of publishing and source control. Show the recorded defense in replay mode if live access is unavailable.

## Threats to validity and claim boundaries

The same fixed application and a small set of repeated lab mechanisms constrain external validity and effective sample size. Later development used prior failures, so neither repeated scenarios nor S09 provide an unseen-incident benchmark. Candidate, protocol, assessed populations and serving stacks change across engineering cohorts. Provider stochasticity, missing usage, service behavior and possible shared biases between blind AI raters constrain reproducibility and interpretation. Keep primary and sensitivity ratings distinct, and preserve technically admitted but weakly grounded outputs. No measurements establish arbitrary cluster generalization, superiority to human responders, production MTTR, autonomous execution, actual remediation safety or novelty without a literature comparison.

Future work includes an independently held-out incident suite, additional human adjudication, broader verified action coverage, and a separately designed execution-authorization and live-state verification study. Planner deployment or productionization needs independent validation of its own.

The [final scenario-independence audit](DAY_1_26_SCENARIO_INDEPENDENCE.md) documents the model-visible application conventions, supervisor eligibility, fixed remediation values and the readiness-path gate limitation. Cite those constraints when interpreting the final cohort.
