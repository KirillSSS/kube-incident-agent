# Final formal evaluation

## Scope and scoring

The complete primary diagnostic matrix contains 32 eligible Sol Medium cycles over four controlled incidents, with four repetitions per treatment and scenario. The advisory study assigned 16 Planner slots and executed 15. The supplementary Qwen High matrix contains 24 unstarted slots. This is the final analysis of available formal evidence. G6 closes for the eligible primary and advisory evidence, with Qwen explicitly incomplete. G3 and G4-R retain their earlier acceptance. G5 remains configuration-specific. [Execution ledger](data/execution.csv) · [Frozen protocol](../FORMAL_EVALUATION_PROTOCOL.md)

The original blind primary judgments are the main scores. GDA uses sealed grounded success over all eligible diagnostic starts. Joint correctness requires correct entity and mechanism. Complete recommendation requires a fully favorable assessment on all seven frozen dimensions. Complete prose-based verification can meet the semantic dimension, while the actual Policy Gate v3 separately requires structured checks. The exact scoring transformation and observed two-rater sensitivity were sealed before joining any assignments or verdicts. No third adjudicator was available. Original disagreements remain intact. [Agreement analysis](ASSESSMENT_AGREEMENT.md) · [Reconciled results](data/reconciled-results.csv)

## RQ1 and RQ2

| Metric | B1 | C1 | Overall |
| --- | ---: | ---: | ---: |
| Executed and eligible | 16/16 | 16/16 | 32/32 |
| Diagnosis admitted | 16/16 | 4/16 | 20/32 |
| Grounded diagnostic accuracy | 14/16 (87.5%) | 4/16 (25.0%) | 18/32 (56.25%) |
| Correct entity and mechanism | 14/16 | 4/16 | 18/32 |
| Correct category | 16/16 | 4/16 | 20/32 |
| Selective risk among admitted | 2/16 | 0/4 | 2/20 |
| Technical noncompletion | 0/16 | 12/16 | 12/32 |
| Model-selected abstention | 0/16 | 0/16 | 0/32 |

Among the 20 admissions, entity and mechanism were each correct in 18, and 18 had sufficient decisive final evidence. Two S02 B1 reports localized the visible problem to the affected Pod without establishing the Deployment probe template and causal link. Those records retain valid observations and fail the frozen grounded-success criterion. The primary assessor marked 143 material diagnostic claims as supported directly, by comparison, or as inference, with 0 unsupported in that scored set. This count does not supersede the separate entity, mechanism or sufficiency judgments. The two secondary S02 scores remain non-grounded despite grading the affected entity as partial.

| Scenario | B1 grounded R1 R2 R3 R4 | C1 grounded R1 R2 R3 R4 |
| --- | --- | --- |
| S01 | 1 1 1 1 | 0 0 0 0 |
| S02 | 0 1 0 1 | 0 0 0 0 |
| S03 | 1 1 1 1 | 0 0 0 0 |
| S04 | 1 1 1 1 | 1 1 1 1 |

Round totals are 4, 5, 4 and 5 out of 8. Core and extension each yielded 9/16, with B1 7/8 and C1 2/8 in both. The 16 pairs contain ten B1-only, zero C1-only, four both and two neither. The B1 advantage is **62.5 percentage points for GDA** and 75 points for technical coverage. The descriptive GDA difference exceeds the frozen 25-point reference. Across four scenario clusters the GDA differences are 100, 50, 100 and 0 points. Report these as results for the tested bundles and faults. Repeated cycles of the same four mechanisms do not support generalization or an independent-trials significance claim. Observed alternate ratings leave all these success counts unchanged.

### C1 mechanism

All 12 formal failures on S01–S03 followed the same admission and correction pattern. The probe actually ran and returned a typed pre-response transport error. It establishes a failed attempt on that path, with no HTTP status or proven root mechanism. The view status was Unavailable. C1 rejects every definite hypothesis reference outside its Observed predicate, even where an Unavailable view contains this typed event. The existing generic correction did not distinguish an inadmissible reference from a disallowed inference. Each of the 12 corrections reused the reference and the one-correction-per-iteration rule terminated the run. There were 24 ControlContract rejections, with remaining physical capacity in every failed run. That evidence isolates the interaction of model citation choice, status-based admission and retry protocol. It does not establish that the models had already found the correct root for those runs. [Mechanism analysis](MECHANISM_ANALYSIS.md)

## RQ3 and Policy Gate

| Metric | Path A | Path B | Overall |
| --- | ---: | ---: | ---: |
| Executed / assigned | 8/8 | 7/8 | 15/16 |
| Correct action family / outputs | 8/8 | 7/7 | 15/15 |
| Full semantic success / assigned | 2/8 | 1/8 | 3/16 |
| Full semantic success / eligible output | 2/8 | 1/7 | 3/15 |
| PolicyAccepted / outputs | 3/8 | 2/7 | 5/15 |

All eight Path A source diagnoses were technically admitted, so its conditional recommendation rate remains 2/8 full and 8/8 action-family selection. Path B R3 S02 retains the missing historical Deployment identity, zero POST and no output. In seven comparable pairs there was one A-only full success, zero B-only, one both and five neither. The three successes were R1 S04 A and both R3 S01 paths. The adverse outcomes do not justify substituting a later packet or inferring path superiority.

| Fully favorable rubric dimension | A / 8 | B / 7 | Total / 15 |
| --- | ---: | ---: | ---: |
| Action | 8 | 7 | 15 |
| Target | 7 | 7 | 14 |
| Parameters | 5 | 6 | 11 |
| Grounded rationale | 4 | 4 | 8 |
| Historical preconditions | 6 | 6 | 12 |
| Risk awareness | 5 | 5 | 10 |
| Recovery verification | 3 | 4 | 7 |

Policy replay reproduced all 15 verdicts. Six invalid proposals omitted structured checks. Two omitted the parameters object, and one rationale was 507 characters against the 500-character limit. The stale-precondition denial in R1 S02 A had the correct Deployment UID but the wrong resourceVersion and cited the wrong view. Both assessors found that the proposed guard came from a Pod. The planner also relied on an observed Pod probe without showing the Deployment template. R3 S02 A and R3 S03 A show that an appropriate action family does not supply structured parameters. R3 S04 A illustrates that correlated DNS failure supports the wrong-host mechanism but does not establish that no Service exists.

The recorded omissions and overlong rationale are output-contract failures. The historical design leaves parameters, binding and check construction to one model response, so these failures also expose an interface weakness. The evidence cannot isolate whether a different prompt, constrained generation or another model would fix them. The missing R3 S02 B identity is an evidence-admission limit. The stale R1 S02 guard combines available Deployment identity with an ungrounded model selection of Pod state. Deterministic validation caught that mismatch. Endpoint-readiness and unsupported-risk cases illustrate the difference between enforceable policy invariants and complete operational advice.

| Recommendation round | A full / assigned | B full / assigned | B executed / assigned |
| --- | ---: | ---: | ---: |
| R1 | 1/4 | 0/4 | 4/4 |
| R3 | 1/4 | 1/4 | 3/4 |

Define a **semantic completeness escape** as policy acceptance of a proposal failing at least one frozen semantic criterion. There were 2/5 accepted proposals with that gap, both paths of R1 S01. Endpoint readiness was insufficiently established or checked and risk prose overreached. Both assessors agreed the recommendations were incomplete. All five accepted proposals had supported historical preconditions and correct target and parameters under the primary assessment. The data reveal a material advisory-quality gap and no confirmed unsafe execution or wrong-target acceptance. Define false rejection for this sample as blocking a fully favorable proposal that also satisfies the frozen structured contract. None of the ten blocked outputs met the full semantic rubric, so there were zero observed false rejections under this definition. Correct action family and free-text verification do not override the contract. No recommendation was applied, and controller reset is not evidence of repair by the agent.

[Figure: technical and complete semantic outcomes](figures/final-semantic-outcomes.svg)

## Resources

| Formal Sol metric | B1 | C1 |
| --- | ---: | ---: |
| Confirmed POSTs | 65 | 53 |
| Correction POSTs | 0 | 12 |
| Tool executions / Kubernetes operations / HTTP probes | 127 / 209 / 41 | 71 / 105 / 32 |
| Input / completion tokens | 292,277 / 42,277 | 212,084 / 34,970 |
| Median diagnostic duration | 38.03 s | 24.18 s |
| Input plus completion per grounded success | 23,897 | 61,764 |
| Estimated 30-minute / 12-hour cache cost | USD 0.788793 / 1.139236 | USD 0.555598 / 0.747668 |

The denominator includes failed eligible runs. Joint-correct and grounded counts coincide here, so both quality-adjusted denominators yield the same values. Median Planner provider response time was 5.57 s for A and 3.63 s for B, with one confirmed POST per executed slot. A used 52,889 input-plus-completion tokens and B used 43,835. This is 26,445 versus 43,835 tokens per fully successful recommendation. The Planner estimate totals USD 0.141344. The formal Sol estimates total USD 1.344391 or 1.886903 by cache assumption. No billed amount was independently verified. Detailed provider scopes and dashboard reconciliation remain separate. [Resource analysis](RESOURCE_ANALYSIS.md)

## Limits and next step

Two blind Codex AI evaluators provide a reproducible second judgment with possible shared model-family and rubric biases. Their agreement does not establish human validation. The prospective double-scored sample is small, and the targeted addition is purposefully selected. Fault familiarity, repeated scenario clusters, one diagnostic configuration in the formal primary matrix, one Planner, and conservative historical evidence boundaries constrain transportability. Qwen High live G5 had four usable ordinary responses and two HTTP 400 structured-generation failures with unknown usage. No expanded request ran and a timeout was not observed on those failures. The historical 16,000-cap final-only replay had a different time envelope. Thus the reliability of the frozen Qwen High live protected path remains unknown and the 24 formal slots remain unstarted. [Engineering and defense plan](ENGINEERING_PLAN.md)
