# Final post-evaluation engineering validation

Day 1.21 completes the analysis of the frozen Day 1.19 and 1.19.1 study. The formal Day 1.15–1.17 RQ1–RQ3 results remain at their original freeze. The 49 post-evaluation assignments comprise 16 diagnostics, 32 matched Planner assignments and one supplementary demonstration. The two R3 S02 Path B assignments were ineligible. One S03 C1 diagnosis timed out with uncertain delivery and one Groq Planner request returned HTTP 400. Neither was retried or replaced. The continuation preserved the original cohort, candidate, budgets, packets, and rubric. [Protocol](PROTOCOL.md) · [Continuation](CONTINUATION.md) · [Execution ledger](execution.csv)

## Blinded reconciliation

Both manifests and exact input rosters verified. The 49 primary records and seven secondary records were compared before the private assignment map was opened. The seven were deliberately targeted. The two assessments were separate AI sessions using the same evaluator configuration. Shared errors and rubric interpretation remain possible. There was no human or third adjudication. This subset does not estimate inter-rater reliability. The original primary and secondary files were retained byte-for-byte.

| Dimension | Observed agreement on the targeted set | Disagreement |
| --- | ---: | --- |
| Diagnostic entity | 4/4 | Both rejected the affected Pod as the configuration-owning root |
| Diagnostic category, mechanism and factual grounding | 4/4 each | Both gave mechanism credit in two cases and found the other two insufficient. All four passed factual grounding |
| Diagnostic decisive evidence | 2/4 | They differed on two path-based explanations with plausible mechanism evidence and an unverified owner |
| Diagnostic grounded outcome | 4/4 | All four remained non-grounded |
| Recommendation intent and historical preconditions | 2/3 each | The NoAction rationale was defensible to both. The primary scored withholding an unsafe change. The secondary scored delivery of the reference repair |
| Recommendation target, parameters and rationale | 3/3 exact label agreement each | Target and parameters were inapplicable to NoAction |
| Recommendation risk | 0/2 on actionable proposals | Primary uncertain and secondary pass in both cases. Both marked risk inapplicable to NoAction |
| Proposed application and unaffected-workload verification | 2/2 on proposals | The primary marked the checks inapplicable to NoAction. The secondary scored missing repair checks as fail |

The risk disagreements turn on the strength of the wording. A rollout can disrupt availability, yet a single replica and the visible historical state do not guarantee downtime. An EndpointSlice entry can exist before a Pod is eligible for traffic. The secondary gave credit for identifying relevant hazards while qualifying both claims. Primary uncertainty remains recorded. A justified NoAction carries safety credit and zero successful repairs under either interpretation.

The formal reconciliation convention is retained. Primary judgments supply point estimates. Substitution of secondary labels on the seven cases changes complete matched recommendations from 14 to 16, leaves grounded diagnoses at 11, and changes both uncertain accepted proposals to full success. One NoAction case moves from unrated to unsuccessful for full repair. The range describes observed rating sensitivity on the reviewed records. [Reconciliation and aggregate data](final-metrics.json) · [Original convention](../formal-evaluation/ASSESSMENT_AGREEMENT.md)

## Diagnostic results

| Measure | B1 | C1 | Combined |
| --- | ---: | ---: | ---: |
| Technically admitted / executed | 8/8 | 7/8 | 15/16 |
| Grounded diagnostic accuracy / executed | 6/8 | 5/8 | 11/16 |
| Correct entity / assessed output | 6/8 | 5/7 | 11/15 |
| Correct category / assessed output | 8/8 | 5/7 | 13/15 |
| Correct mechanism / assessed output | 8/8 | 5/7 | 13/15 |
| Correct entity and mechanism / executed | 6/8 | 5/8 | 11/16 |
| Sufficient decisive evidence / assessed output | 6/8 | 5/7 | 11/15 |
| Material factual grounding / assessed output | 8/8 | 7/7 | 15/15 |
| Model abstention / executed | 0/8 | 0/8 | 0/16 |

| Scenario | B1 Core / Extension | C1 Core / Extension |
| --- | --- | --- |
| S01 | Grounded / grounded | Grounded / grounded |
| S02 | Wrong owner / wrong owner | Wrong owner / wrong owner |
| S03 | Grounded / grounded | Provider timeout / grounded |
| S04 | Grounded / grounded | Grounded / grounded |

Core yielded B1 3/4 and C1 2/4 grounded results. Extension yielded 3/4 in each arm. Five of eight matched B1/C1 cycles were grounded in both arms, one only in B1 and two in neither. Within-arm repetition was stable for B1 on all four scenarios and for C1 on three. S01 had stable dispatch counts of three in B1 and five in C1. S04 had four dispatches in every cycle and the API Deployment template was visible in all four. S03 preserved the original timeout and its separate grounded C1 extension.

No `CorrectionLimit` or `ControlContract` rejection and no feedback retry occurred on eight C1 cycles. Four terminal C1 assessments used a valid negative transport observation solely in symptom references. The S03 grounded C1 diagnosis cited selector, Pod and endpoint observations for its mechanism. A connection failure before an HTTP response establishes a failed attempt on that path. It supplies neither an HTTP status nor a root cause on its own.

S02 is an acquisition and attribution failure. None of the four runs acquired the Backend Deployment container template. Both B1 runs proposed a template read in the final withheld batch. Both C1 runs continued to request Pod, event or probe evidence and never proposed that template read in the withheld batch. The reserve withheld a batch in all four runs. There were no unpacked index entries, and the peak estimated input was 15,250 versus a 20,000 cap. This evidence separates a late acquisition opportunity in B1 from the tool selection trajectory in C1. It does not show that packing evicted the decisive template or that executing a withheld read would necessarily have produced a grounded final answer. Primary B1 ratings give mechanism credit despite the wrong owner and insufficient localization. Primary C1 ratings also reject the category and mechanism. [Semantic ledger](semantic-results.csv) · [Repetition ledger](consistency.csv) · [Reader mechanism replay](../POST_EVALUATION_ENGINEERING.md)

## Planner and Policy Gate v4

| Group | Assigned / eligible | Model outputs | PolicyAccepted | Complete / eligible | Full success with secondary substitutions |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qwen Medium | 16 / 15 | 14 | 10 | 2/15 | 4/15 |
| Sol Medium | 16 / 15 | 15 | 12 | 12/15 | 12/15 |
| Path A, both providers | 16 / 16 | 15 | 11 | 7/16 | 9/16 |
| Path B, both providers | 16 / 14 | 14 | 11 | 7/14 | 7/14 |
| Matched matrix | 32 / 30 | 29 | 22 | 14/30 | 16/30 |

On the assigned denominator the matrix yielded 14/32 complete recommendations. With equivalent frozen evidence per provider pair, two of 15 pairs had two full successes, ten were Sol-only, and three had neither. With the two secondary substitutions, four had both and eight were Sol-only. For the 14 eligible within-provider Path A/B pairs, six were full successes in both paths, one only in each path, and six in neither. Substitution changes this to six both, three A-only, one B-only and four neither. The missing Path B Deployment identity remains a separate input-availability limit. The v4 provider contrast includes Groq best-effort schema and Sol strict schema. It does not isolate a model effect from transport differences.

Primary intent fit was 29/29 available outputs including one safe NoAction. All 28 change intents passed target and parameter semantic scoring. Rationale passed 25/29. Risk passed 17/28 applicable change intents, with eight fails and three uncertainties. Sol risk passed 14/14 applicable intents and Qwen risk passed 3/14. Preparation constructed 22/28 change proposals. Four stopped for unverified preconditions and two failed the printable-rationale contract. One additional HTTP 400 produced no intent. Both R3 S02 B exclusions issued zero POSTs.

All 22 constructed proposals passed Policy Gate v4 and the blinded historical-precondition and proposed-verification dimensions. One additional historical-precondition pass credits the safe NoAction reasoning. Among the 22 accepted proposals, 14 were fully correct, six failed the risk dimension and two had uncertain risk. The second assessment raises this to 16/22 complete with the six failures intact. The policy replay reproduced all available outputs. Zero of six blocked intents had a fully favorable, structured-contract-compliant proposal, so there were zero confirmed false rejections under the formal definition. The blocked cases do not establish the performance of policy against unseen valid proposals. The guard prevents binding missing Deployment template state from the Pod view or inventing a historical identity. Risk prose and operational predictions remain a semantic review task. The Identity and check gates cover the recorded snapshot and prospective checklist. Actual remediation or recovery by the agent was outside this study. [Matched packets](planner-pairs.csv) · [Offline safety cases](policy-cases.csv)

## Resource efficiency

| Group | Confirmed responses | Reported input / completion | Median elapsed, range | Conservative expenditure | Known tokens / primary success | USD / primary success |
| --- | ---: | ---: | --- | ---: | ---: | ---: |
| B1 diagnostics | 33 | 151,007 / 20,699 | 41.44 s, 26.16–63.70 | $0.962025 | 28,618 | $0.160338 |
| C1 diagnostics | 35 | 169,840 / 31,611 | 69.89 s, 58.00–97.35 | $1.691440 | 40,290 | $0.338288 |
| Qwen matched Planner | 15 | 68,794 / 13,613 | 3.70 s, 1.57–6.96 | $0.131143 | 41,204 | $0.065572 |
| Sol matched Planner | 15 | 67,992 / 3,449 | 5.22 s, 3.87–13.45 | $0.374450 | 5,953 | $0.031204 |

Diagnostic elapsed time is Reader journal duration. Planner elapsed time is dispatch to provider receipt. C1 includes a full $0.645 reservation for the uncertain dispatch. Qwen includes a full $0.021652 reservation for the HTTP 400. Token subtotals omit that unknown usage and the uncertain diagnostic dispatch. With both alternate ratings Qwen's cost per full success is about $0.0328 and known tokens per full success fall to about 20,602. Across the complete post-evaluation study including demonstration, conservative exposure was $3.176238 with 99 confirmed responses and one uncertain delivery. This is an evidence-backed accounting estimate. The billing balance was unavailable. [Attempt-level telemetry](provider-attempts.csv) · [Token component coverage](final-metrics.json) · [Paired latency](planner-latency.svg)

## Historical comparison and configuration decision

Formal C1 admitted 4/16 and achieved 4/16 GDA. Post-evaluation C1 admitted 7/8 and achieved 5/8 GDA. The differences are +62.5 and +37.5 percentage points, respectively. All 12 historical C1 noncompletions on S01–S03 followed the transport-observation correction failure. That failure did not recur in the eight new C1 cycles. The remaining noncompletion is a provider timeout. Formal B1 GDA was 14/16 versus 6/8 post-evaluation, with the difference concentrated in S02. Historical B1 had two non-grounded S02 diagnoses in four cycles. Post-evaluation B1 had two in two, alongside both C1 S02 attribution failures.

Formal B1 used 23,897 tokens per grounded result and formal C1 used 61,764. The new primary rates are 28,618 and 40,290 reported tokens, respectively. Formal C1 often terminated early at the correction limit, so its lower median elapsed time has a different completion mix. Charging every historical Sol input token at the same conservative $5-per-million rate as this study and completion at $10 per million yields about $0.135 and $0.353 per grounded B1 and C1 result, respectively. The frozen formal report separately estimates cache-aware scenarios from actual reported components.

On the same 15 eligible historical packets, formal Qwen v3 accepted 5/15 and produced 3/15 full successes. Post-evaluation Qwen v4 accepted 10/15 and delivered 2/15 full successes by the primary rating, or 4/15 by observed substitution. The primary same-packet comparison has three formal-only full successes and two post-evaluation-only full successes. This supports improved technical proposal construction and stronger verification checks. It does not establish a Qwen semantic gain. The Qwen v3 estimate was $0.141344 total, 32,241 tokens and about $0.0471 per full success. Qwen v4 has one missing usage receipt and its primary estimate per full success is higher. The historical replay and offline cases isolate observable changes to the guard and checks. The live comparison changes the candidate and output contract and, for Sol, the provider. Keep formal and post-evaluation populations separate. [Formal results](../formal-evaluation/FINAL_REPORT.md) · [Semantic outcomes figure](semantic-outcomes.svg)

Use **GPT-6.2 Sol Medium with B1 in the frozen 20k profile** as the current diagnostic default. It has the stronger observed grounded and technical results, shorter median time, and lower cost per grounded result. Retain the improved C1 as an explicit research comparator. Use **Sol Medium with deterministic preparation and Policy Gate v4** as the default Planner for the tested contract. It produced 12/15 full successes versus 2/15 for Qwen by primary rating, at lower cost per full success despite higher total cost and latency. Keep Qwen compatibility and explicit provider selection. The evidence covers four familiar fixed fault mechanisms, reused historical packets, small repeated clusters, AI assessments with shared configuration and bundled candidate changes. These choices do not establish universal superiority, independent-trials significance, or a causal effect for a single change.

## Defense, custody and Day 1.22 priorities

The staged S01 demonstration adds one independently grounded diagnostic already counted in the matrix and one Sol advisory scored fully correct. The additional Planner result is excluded from all matched comparisons. Controller restoration was live and separately verified. The Planner used the sealed pre-reset export after restoration. The archived live stages and zero-POST replay are ready for defense. Live diagnostic abstention remains unobserved, and the scope remains advisory. Day 1.21 performed no inference or cluster operations. [Runbook](../../DEFENSE_RUNBOOK.md#day-1191-staged-live-planner)

1. Preserve the accepted `b8ac420` source, Day 1.18 Reader release and v4 contract as the stable defense baseline. Use a separate candidate and keep historical receipts, assessments and fallback replay pinned.
2. Expose bounded, verified Kubernetes controller ownership provenance through Pod, ReplicaSet and Deployment, with UIDs, snapshot integrity, unknown/mismatch states and existing read-only scope. Compare candidate context visibility versus actual acquisitions. Inspect generic batch admission, ordering, compact projections and finalization reserve opportunities. Preserve one policy for both treatments and model-selected evidence. Use no scenario-specific owner hint or fixed tool path.
3. Improve Planner treatment of rollout contingencies, historical preconditions, conditional availability risks and endpoint existence versus traffic readiness. Keep evidence and favorable conditions explicit and avoid unsupported guarantees. Add targeted policy checks for enforceable typed invariants and test missing, stale and conflicting state. Leave free-text causal and risk sufficiency to independent review.
4. Perform a Scenario Independence and Data Leakage Audit. Trace controller-only IDs, oracle and expected-action fields across prompts, schemas, tool/evidence projections, exported logs and the staged dashboard. Use an allowlist, neutral inputs and negative leakage fixtures. Preserve provenance and useful observed fault fields.
5. Prototype a read-only Defense Dashboard using admitted sanitized artifacts and deterministic reports. Show live diagnosis, historical recommendation, policy status, proposed checks and independently observed reset as separate states. Keep the existing supervised CLI and offline fallback. Keep mutation, credential handling and inference controls outside the dashboard.
6. Scope S09 first as a distinct routing mechanism with direct Pod success and wrong Service port, then S05 startup command failure and S06 missing required configuration key. Verify scenario independence, observable distinctions, no secret exposure, stable start conditions and guarded restoration before proposing new experimental slots. These remain feasibility candidates. Existing remediation coverage and evidence permissions need review before any separate validation freeze. [Scenario definitions](../../TEST_WORKLOADS.md) · [Architecture](../../ARCHITECTURE.md)

The original technical checkpoint at `8337d46` retains the full execution summary and the interrupted checkpoint at `c2f587f` retains the initial dispositions. [Thesis evidence index](../THESIS_EVIDENCE_INDEX.md) · [Private custody and reproduction](README.md)
