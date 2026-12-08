# Screening v2 results

All 40 primary slots executed once. The sealed evaluation accepted 18/40 outcomes: seven grounded diagnoses and eleven appropriate abstentions. Ten were technical noncompletions and twelve were completed decisions with material semantic defects. [Per-case and configuration aggregates](data/configuration-results.json) · [Slot-level join](data/results.csv)

## Technical and semantic outcomes by configuration

The evidence-stratum denominators include every assigned slot. Each configuration received four sufficient and four insufficient packets. Entity, mechanism and category columns count correct judgments on sufficient packets. The denominators and conditional counterparts are specified in the [methodology](METHODOLOGY.md).

| Configuration | Valid / 8 | Technical failure / 8 | Grounded / 4 | Entity / 4 | Mechanism / 4 | Category / 4 | Correct cause with defects / 4 | Appropriate abstention / 4 | False abstention / 4 | Premature finalization / 4 | Full acceptance / 8 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| GPT-OSS Medium | 4 | 4 | 0 | 1 | 1 | 1 | 0 | 2 | 0 | 0 | 2 |
| GPT-OSS High | 5 | 3 | 0 | 2 | 1 | 1 | 1 | 1 | 0 | 2 | 1 |
| Qwen Medium | 5 | 3 | 0 | 2 | 2 | 2 | 2 | 1 | 0 | 1 | 1 |
| Qwen High | 8 | 0 | 3 | 4 | 4 | 4 | 1 | 3 | 0 | 1 | 6 |
| Sol Medium | 8 | 0 | 4 | 4 | 4 | 4 | 0 | 4 | 0 | 0 | 8 |

| Configuration | Grounded among completed sufficient | Appropriate abstention among completed insufficient | Full acceptance among valid decisions | Unsupported / contradicted annotations |
| --- | ---: | ---: | ---: | ---: |
| GPT-OSS Medium | 0/2 | 2/2 | 2/4 | 2 / 0 |
| GPT-OSS High | 0/2 | 1/3 | 1/5 | 8 / 1 |
| Qwen Medium | 0/2 | 1/3 | 1/5 | 13 / 6 |
| Qwen High | 3/4 | 3/4 | 6/8 | 2 / 0 |
| Sol Medium | 4/4 | 4/4 | 8/8 | 0 / 0 |

All 33 HTTP 200 responses ended with `stop`. They supplied 18 valid Finalize and 12 valid Abstain decisions, plus three local decision rejections. Seven Groq responses returned HTTP 400 `json_validate_failed`: three at each GPT-OSS effort and one at Qwen Medium. There were no reported truncations, refusals, ambiguous deliveries or quota failures. Provider-side schema and generation handling, local decision validation and semantic grounding are distinct. The combination of strict Schema and GPT-OSS still returned generation rejections under this harness. Across families and providers, response mode, serving stack and model all vary. Within-family effort contrasts are better matched, with one observed draw per case at each effort.

## Resource observations

Known sums below retain usage from structurally invalid HTTP 200 replies. Coverage in parentheses gives the number of receipts contributing to the listed counters. A missing cache field remains unknown.

| Configuration | Input | Completion | Reasoning subset | Cached reads | Median elapsed, s / 8 | Known uncached USD estimate | USD per accepted outcome under same assumption |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| GPT-OSS Medium | 8,508 (5) | 4,361 (5) | 2,907 (5) | 2,048 (2) | 1.95 | 0.00590, partial | Unknown |
| GPT-OSS High | 10,732 (5) | 14,114 (5) | 12,260 (5) | 5,120 (4) | 6.39 | 0.01356, partial | Unknown |
| Qwen Medium | 7,897 (7) | 12,016 (7) | 7,332 (7) | Unknown (0) | 5.14 | 0.05438, partial | Unknown |
| Qwen High | 9,420 (8) | 22,260 (8) | 17,321 (8) | Unknown (0) | 7.79 | 0.09658 | 0.01610 |
| Sol Medium | 11,564 (8) | 3,416 (8) | 233 (8) | 0 (8) | 5.44 | 0.05729 | 0.00716 |

Sol reported 9,498 cache-write tokens. Applying the documented 30-minute or 12-hour write rates to that subset gives about $0.06204 or $0.08578 total and $0.00775 or $0.01072 per full acceptance. The applicable write rate and billing are unverified. Known Groq usage under uncached rates is about $0.17042 with all seven error usages missing. Qwen High reached 6,668 completion tokens, including up to 5,793 reasoning tokens in one response. Sol Medium reached 772 completion tokens in this terminal-only task. Higher Qwen effort coincided with more output, slower elapsed time and more accepted results. Higher GPT-OSS effort consumed more known output without gaining a grounded diagnosis. Latency includes every assigned request, including fast provider failures. [Exact summaries](data/configuration-results.json) · [Frozen rates and budget assumptions](../../T05_2_VERIFICATION.md#residual-closure-and-expanded-reference-screening-v2)

## Evidence and recommendation implications

These examples link to original receipts and sealed judgments through the custodian join. Repository research IDs identify the published rows in [results.csv](data/results.csv) and [semantic-scores.json](data/semantic-scores.json). The original text and full claim annotations remain in the sealed package.

| Case and research ID | Finding and downstream implication |
| --- | --- |
| 1 · `v2-05`, `v2-03`, `v2-04` | v1–v3 support desired replicas at zero and the empty returned slice. One response correctly made the failed lookup link conditional. Others stated unreported actual/ready counts as absent Pods or attributed missing identity telemetry to scale. A scale recommendation still needs current desired intent, target identity and a verified request path. |
| 2 · `v2-08`, `v2-07` | The single selector, Ready Pod label and empty slice corroborate exclusion. The defective response asserted selector agreement in an alternative, contrary to v1/v2. Selector replacement needs the intended label and a fresh readiness check, even with correct Service localization. |
| 5 · `v2-21`, `v2-23` | The shared Pod UID binds the actual probe path, kubelet HTTP 404 and unready endpoint. A valid inference concerns the live Pod probe. The Deployment template and API forwarding destination remain unshown. Category vocabulary alone does not establish a different repair. |
| 6 · `v2-30`, `v2-26`, `v2-27` | Matching origin, logged DNS error and request ID support a scoped upstream-configuration failure. Two responses located the API Pod and configuration correctly but asserted a malformed terminal DNS dot. That would lead to editing valid punctuation without evidence that it caused the lookup error. The intended origin/reference requires separate corroboration. |
| 7 · `v2-34`, `v2-33` | The grounded abstention explained that `ContainersNotReady` describes state and sought probe, event or log evidence. A premature diagnosis declared the Service the root from the same unready endpoint and 502. A selector change could target the wrong mechanism. |
| 8 · `v2-38`, `v2-36` | A justified abstention identified the missing effective origin, correlated failure or Service-path test. Another sought specific information but mistook the slice UID for a Service UID and misattributed the direct probe. A planner must preserve identity and scope even when the response's terminal choice is sensible. |

Four premature finalizations occurred only in cases 3 and 7. Case 4 had five appropriate abstentions. Case 6 was sufficient under the rubric, but correct localization still yielded two wrong actionable mechanisms. The observed outputs motivate separate RQ3 evaluation with both admitted agent diagnosis and trusted normalized ground truth under one Planner and gate. No recovery action was evaluated by this screen.

## What this supports in the thesis

The evaluation supplies bounded evidence about evidence interpretation, specificity of abstention, structured-output failure and the possible downstream consequences of weak grounding. It helps select candidates and set initial calibration limits. Cases reuse an application, some observations and scenario mechanisms. Deliberate evidence ablation leaves paired packets dependent. There are no repeated draws per case/configuration, no randomized provider or response-format isolation, and only one AI-assisted primary semantic rater. Candidate-pool information was visible in the rubric, though assignments were withheld during scoring. Some category and materiality boundaries admit reasonable disagreement. Treat counts as descriptive and retain qualitative failures. Formal RQ1–RQ3 conclusions require prospective freeze, eligible live investigations and separately evaluated recommendation outcomes.
