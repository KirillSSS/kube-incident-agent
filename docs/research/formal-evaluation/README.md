# Formal evaluation evidence

The [prospective protocol](../FORMAL_EVALUATION_PROTOCOL.md) and [assignment ledger](data/assignments.csv) define the design and planned ceilings. The [execution checkpoint](EXECUTION_SUMMARY.md) and [execution ledger](data/execution.csv) identify each slot's disposition. Historical and G5 development data have separate phase values. Only eligible formal slots enter RQ1–RQ3 estimates.

| Material | Purpose |
| --- | --- |
| [Diagnostic results](data/diagnostics.csv), [JSON](data/diagnostics.json) | Verified terminal classifications, resource use and private journal digests |
| [Provider attempts](data/provider-attempts.csv) | Per-attempt caps, estimates, confirmed or uncertain delivery, timings and nullable usage |
| [Expenditure](data/expenditure.csv) | Local reservations, conditional list-price estimates and explicitly blank verified billing |
| [Mechanism records](data/mechanisms.json) | Tool admission, observed markers, final exposure, citations, controls and context decisions |
| [Development token figure](figures/development-token-consumption.svg) | Known token subtotals by verified development trajectory |
| [Formal disposition figure](figures/formal-slot-dispositions.svg) | Assigned, completed, failed, incomplete and unstarted slots by block |
| [Cross-run consistency](data/cross-run-consistency.csv) | Verified repeated terminal, entity and resource observations by scenario and treatment |
| [Historical Planner results](data/historical-planner.csv) | Preserved Day 1.12–1.14 development outcomes and resource measurements |
| [Offline policy cases](data/policy-fixtures.csv) | Expected and observed deterministic policy verdicts |
| [Independent assessor handoff](ASSESSOR_HANDOFF.md) | Final sealed snapshot and copy-ready prompt |
| [Assessment guide](SEMANTIC_EVALUATION_GUIDE.md) | Independent scoring, second review and custody |
| [Historical development chronology](../RESEARCH_TIMELINE.md) | From provider and packing failures to the supervised advisory MVP |

Raw journals, exact model-visible payloads, private case references, provider receipts, controller observations and blinded assignment keys are maintained in the existing owner-only `~/.local/state/kube-incident-agent/` tree. Use the checkpoint to find the execution directory and its manifests.

From the repository root, run `python3 -B docs/research/formal-evaluation/tools/summarize.py` to verify receipts and update the sanitized tables and `python3 -B docs/research/formal-evaluation/tools/plot_consumption.py` to generate the figure. The policy-case script prints the offline results CSV. These commands require no provider inference.


## Final assessment and engineering work

- [Final RQ1–RQ3 results](FINAL_REPORT.md)
- [Agreement and disagreements](ASSESSMENT_AGREEMENT.md)
- [Reconciled results](data/reconciled-results.csv) and [reproducible metrics](data/final-metrics.json)
- [Post-evaluation engineering and defense plan](ENGINEERING_PLAN.md)
