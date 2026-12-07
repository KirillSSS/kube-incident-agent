# Technical results

The [execution ledger](data/execution.csv) and [matrix counts](data/matrix-counts.json) are the current record of all assignments. A verified model-selected abstention is a completed model outcome. Correction exhaustion, provider failures and other verified technical terminal failures are separate. A missing custody or recovery record remains incomplete. Independent semantic ratings and the resulting metrics are recorded in the [final report](FINAL_REPORT.md).

## Completed Sol core

All 16 primary core diagnostic cycles were eligible and executed. The controller recovery was independently verified in every cycle. There were ten technically admitted diagnoses and six verified CorrectionLimit outcomes. No core diagnostic slot is unstarted or incomplete.

| Scenario | B1 technical admissions | C1 technical admissions | Matched comparison |
| --- | ---: | ---: | --- |
| S01 | 2/2 | 0/2 | Two B1-only admissions |
| S02 | 2/2 | 0/2 | Two B1-only admissions |
| S03 | 2/2 | 0/2 | Two B1-only admissions |
| S04 | 2/2 | 2/2 | Two concordant admissions |

The paired diagnostic coverage difference was 75 percentage points in favor of B1. This is a technical coverage measure on four known mechanisms. Independent judgments of entity, mechanism and evidence grounding are included in the [final GDA analysis](FINAL_REPORT.md). In all six unsuccessful C1 cases the correction repeated the use of an Unavailable Backend Service probe as support or refutation for a definite hypothesis. The independent trace verifier reproduced the control rejection. S04 had observable Backend Service success, a faulty literal API origin and a correlated failure in API logs, and both treatments obtained admission in both rounds. [Mechanism records](data/mechanisms.json)

| Technical resource | B1 | C1 |
| --- | ---: | ---: |
| Reserved POSTs and confirmed responses | 33 | 26 |
| Reported input tokens | 150,119 | 102,595 |
| Reported completion tokens | 21,141 | 17,421 |
| Tool executions | 64 | 34 |
| Kubernetes API operations | 107 | 50 |
| HTTP probes | 20 | 16 |
| Diagnostic duration, median | 38.32 s | 24.32 s |
| Full supervised diagnostic cycle, median | 183.17 s | 169.65 s |

C1's lower median diagnostic time occurred alongside six early technical terminations. Interpret efficiency in conjunction with coverage and eventual semantic ratings. The conservative Sol core expenditure is USD 1.649190 against the local ceiling. Conditional short-context estimates are USD 0.673169 at 30-minute cache writes and USD 0.946024 at 12-hour cache writes. Billing remains unverified. [Expenditure data](data/expenditure.csv)

## Completed recommendation core

The four assigned round-one Sol B1 sources supplied verified exports. All eight Planner slots were eligible and executed once. The durable reservation body for every live slot matches the independently prepared offline body hash. Both paths received the same incident and ordered evidence views in every pair. Three proposals passed Policy Gate v3, four were invalid and one was denied. The eight policy verdicts are completed technical outcomes. Independent semantic judgments and the policy cross-tab are recorded in the [final report](FINAL_REPORT.md).

| Scenario | Path A | Path B |
| --- | --- | --- |
| S01 | PolicyAccepted | PolicyAccepted |
| S02 | DeniedByPolicy for stale identity or resource version | InvalidProposal for missing local-readiness check |
| S03 | InvalidProposal for missing item-lookup and unaffected-health checks | InvalidProposal for the same missing checks |
| S04 | PolicyAccepted | InvalidProposal for malformed action |

The S03 pair demonstrates that a reference diagnosis alone did not remove the observed Planner verification omission. No recommendation was applied. Each result and provider receipt is sealed in its path-specific private location. [Recommendation ledger](data/recommendations.csv)

## Supplementary Qwen execution

The split-budget candidate and schedule remain pinned. Automatic approval review rejected the first formal Qwen launch after both G5 runs received generation-validation errors before reaching a protected request. The operator prerequisite concerns live validation of the new profile's expanded request under the 45-second bound. All 24 formal Qwen assignments remain unstarted. Historical successful final-request replay and synthetic tests remain separate evidence. This hold leaves the Sol and Qwen Medium Planner studies available. [Execution checkpoint](EXECUTION_SUMMARY.md)

## Completed Sol extension and full primary matrix

The runner had finished R3–R4 when execution resumed. All 16 extension cycles were eligible and executed, with ten technical admissions and six CorrectionLimit outcomes. Across all four rounds, B1 admitted 16/16 and C1 admitted 4/16. The 16 pairs contain four concordant admissions and 12 B1-only admissions. There were 118 confirmed formal diagnostic POSTs, with 65 in B1 and 53 in C1. The extension used 59 confirmed POSTs, 251,647 input and 38,685 completion tokens. Median extension diagnostic duration was 36.04 s for B1 and 23.97 s for C1. The early-stop pattern matters for resource interpretation.

| Scenario | R1 B1 / C1 | R2 B1 / C1 | R3 B1 / C1 | R4 B1 / C1 |
| --- | --- | --- | --- | --- |
| S01 | Admitted / CorrectionLimit | Admitted / CorrectionLimit | Admitted / CorrectionLimit | Admitted / CorrectionLimit |
| S02 | Admitted / CorrectionLimit | Admitted / CorrectionLimit | Admitted / CorrectionLimit | Admitted / CorrectionLimit |
| S03 | Admitted / CorrectionLimit | Admitted / CorrectionLimit | Admitted / CorrectionLimit | Admitted / CorrectionLimit |
| S04 | Admitted / Admitted | Admitted / Admitted | Admitted / Admitted | Admitted / Admitted |

## Completed recommendation execution

| Scenario | R3 Path A | R3 Path B |
| --- | --- | --- |
| S01 | PolicyAccepted | PolicyAccepted |
| S02 | InvalidProposal, malformed action | ReferenceIdentityUnavailable, zero POSTs |
| S03 | InvalidProposal, malformed action | InvalidProposal, missing item lookup and unaffected health |
| S04 | InvalidProposal, missing item lookup and unaffected health | InvalidProposal, missing item lookup and unaffected health |

Across both rounds, Path A executed 8/8 assigned slots with three PolicyAccepted, four InvalidProposal and one DeniedByPolicy. Path B executed 7/8 with two PolicyAccepted, five InvalidProposal and one zero-POST noncompletion. The nine invalid proposals comprise six missing verification checks and three malformed actions. The denied proposal failed the historical identity or resource version check. There are seven fully executed pairs. No proposal was executed on the cluster.

Across 72 formal assignments, 47 were eligible and executed, 35 produced a technically completed result, 12 ended in verified diagnostic failure, one was incomplete, and 24 remained unstarted. The [final report](FINAL_REPORT.md) records the sealed semantic assessment.
