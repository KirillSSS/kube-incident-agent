# Thesis analysis notes

## Engineering findings

The supervised MVP demonstrated evidence acquisition, a grounded live diagnosis and advisory recommendation under deterministic policy for S01 and S03. The host controller verified the fault before the investigation and restored the baseline after export and confirmed diagnostic exit. Controller recovery is an experimental control. Agent-driven remediation and live execution safety are outside the evaluated workflow. [G3 and G4-R evidence](../../T05_2_VERIFICATION.md#day-114-integrated-live-acceptance)

The research chronology distinguishes context failures from finalization failures. The historical 12k reserve withheld valid evidence batches. The 16k profile restored acquisition of decisive S03 observations in some sessions. Qwen's terminal generations then encountered smaller completion caps even after useful evidence reached the final context. A controlled final-request replay showed successful finalization at 16,000 tokens in one S03 input. The opt-in split budget tests that capacity in the unchanged B1/C1 investigation loop with separate physical and token limits. [Chronology](../RESEARCH_TIMELINE.md) · [Qwen capacity evidence](../QWEN_FINALIZATION_CAPACITY.md)

## RQ1 and RQ2 calculations

Calculate GDA as independently rated correct and fully grounded diagnoses divided by eligible trials. Calculate joint accuracy using correct entity and mechanism. Report category separately. Coverage uses technical admissions over eligible trials. Selective risk uses incorrect admitted diagnoses over admitted diagnoses. Grounding risk includes admitted diagnoses that were incorrect or incompletely supported. Count supported and unsupported material claims independently of citation count. Use the rating on the actual model-selected abstention to determine justification and retain technical noncompletion as its own measure.

For eligible records with missing ratings, report known successes and the lower and upper success proportions obtained by treating the missing eligible ratings as zero or one success. For a paired difference, count both concordant cells and both directions of discordance on jointly adjudicated pairs. Record the matched assignments excluded from that observed difference and report the extrema across missing eligible outcomes. Report per-scenario and per-round tables before pooled summaries. The descriptive practical-effect scale is 25 percentage points for Sol. Keep both models and both blocks distinct, with the four fixed scenarios as clusters.

For efficiency, add reported consumption across eligible successes and failures. Missing usage permits a known lower subtotal and a separate accounting reservation. Divide by the number of independently assessed correct or grounded diagnoses only when the denominator and usage interpretation are supported. A zero denominator yields N/A.

## RQ3 calculations

Score proposal correctness and each rubric dimension on matched fault-window evidence. Report true technical policy outcome, independently judged semantic correctness, and end-to-end availability separately. Use the assigned comparable diagnosis-source denominator for end-to-end completion and an admitted-diagnosis denominator for conditional recommendation quality. Count independently adjudicated incorrect approvals and false rejections separately from missing inputs and Planner transport failure. Keep the synthetic policy variant test results out of live Planner denominators.

## Limitations

The four faults exercise controlled, familiar mechanisms. Repetition quantifies variability on those mechanisms and cannot establish generalization to arbitrary clusters. Sol and Qwen differ in provider, model, wire mode, effort and output limits. Pooling would confound those differences with treatment. Semantically unsupported claims, unjustified abstentions and wrong recommendations require independent adjudication. An available technical receipt supports diagnosis coverage, execution and accounting measurements even when its semantic score is pending.

## Results available for thesis writing

The full Sol design yielded a 75 percentage-point technical coverage gap. Four scenarios were repeated four times per treatment. S04 had four paired admissions, while S01–S03 each had four B1-only admissions. The deterministic control mechanism repeated across the latter scenarios. The sealed ratings show 14/16 versus 4/16 grounded successes for B1 and C1. The technical coverage gap and GDA gap are reported separately. A reference diagnosis did not prevent several downstream verification and proposal-shape failures. Seven matched recommendation pairs were executed, and the original eighth pair retained its missing reference identity on Path B. Supplementary Qwen contributes development and historical capacity evidence only. [Final results](FINAL_REPORT.md) · [Mechanisms](MECHANISM_ANALYSIS.md)
