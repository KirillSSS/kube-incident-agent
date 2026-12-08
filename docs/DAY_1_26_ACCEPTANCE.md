# Day 1.26 final engineering acceptance

**Accepted with documented limitations on Day 1.26.1.** The frozen candidate passed the complete B1 matrix in the designated lab. Release scope is supervised advisory operation. S09 remains outside the remediation catalogue, and the semantic judgments are unblinded engineering corroborations. No material defect blocks merging the scoped candidate after owner review.

**Day 1.26 checkpoint.** The host candidate passed targeted offline acceptance. All ten live assignments were unstarted at the original checkpoint, pending explicit credential reuse. Day 1.26.1 received that authorization and resumed the sealed roster. A model metadata request authenticated with the existing host key and returned HTTP 200 for `gpt-6.2-sol`, with zero inference POSTs. Account balance and billing were outside the available project-key checks. The first reserved S01 POST serves as the paid inference check within the assigned slot. The original source and offline ledgers stay sealed.

## Candidate, rollback and lab state

The starting branch was `feature/agent-reliability-foundation` at clean commit `037adb80132868bb3485d340099a5eb8880237ca`. That revision contains both Day 1.24b host changes and the Day 1.24c verifier correction. The Day 1.26 source changes affect report rendering, CLI progress and the loopback Console. The Reader binary, supervisor, request schema, Planner prompts, preparation and gate are shared with the prior checkpoint. Accepted advisories still require fresh state and separate authorization. Rejected v4 intents may produce an allowlisted display summary while the verdict, refusal reason and private machine receipt stay unchanged. Unsupported actions, NoAction and provider failures retain their existing contract.

| Component | Frozen identity or limits |
| --- | --- |
| Reader image | `kube-incident-investigator:day122`, config `sha256:b342599bd8f0903b77250146a34e5d83da261ed308772c335d0c29799514f03d`, deployed manifest `sha256:0d01493ce48ae1e653ed4fc5287b78e2a35be42aeefb42f3302de664093989ae` |
| Reader assembly | `49ada4bbf0f1444770c732db46a4dd5a71bf2d20e18c02d09be9b0a7e115a336` |
| Diagnostic | OpenAI `gpt-6.2-sol` Medium, B1, `development-sol-medium-20k`, prompt v11, protocol v1, evidence journal v2, view budget v1, five POSTs, 20,000 estimated request input, 6,900 request completion, 60,000 input and 34,500 aggregate completion, 180-second practical deadline and 45-second per attempt limit |
| Planner | OpenAI `gpt-6.2-sol` Medium, `--final-candidate`, prompt `day124b`, Policy Gate v4 `acquisition-v1`, one POST per eligible slot, 24,000 wire bytes, 12,064 estimated input, 3,000 completion and 45 seconds |
| Day 1.26 host manifest | `c3a8f69e3377d4240a5c929517b5891b96a1beb439c56a534fd4c2ec49917741` |
| Day 1.26 candidate and roster freeze | `1b6cbe9c4e9a5981c00c0e03fbd3f4044205cdc8558e47c67f2bbe2a02c45c8d` |

The zero-inference preflight verified the dedicated `kind-kube-incident-agent` target, workload baseline, image and assembly identity, mounts, process privileges and authenticated scoped reads and denials. The sealed zero-inference S09 pilot is valid for this same Reader Pod instance. The Controller was reachable and `IDLE` with no active run or recovery obligation. The candidate uses the existing rollout. The original Day 1.26 preflight used no fault injection. The continuation used only controller-owned injection and recovery.

For rollback, preserve the current checkout and create a separate worktree from `2378ccfedf9ad62d5c3d1053085940a5d38e5c73`. Verify `~/.local/state/kube-incident-agent/day124b-final/freeze.sha256` from its directory, then apply its `candidate.patch` to that base within the new worktree and verify its `host-source.sha256` from the worktree root. Keep the same pinned Reader image. To reproduce Day 1.24c, use its separately sealed patch against the same base. To reproduce the Day 1.26 code freeze, use `037adb8` plus the private `day126/presentation.patch` and verify the host source manifest. None of these rollback paths require changing the Reader rollout. [Day 1.24 record](DAY_1_24_RELEASE.md) · [Defense replay](DEFENSE_RUNBOOK.md)

## Prespecified assignment and actual execution

The [sanitized assignment ledger](research/day126-execution.csv) freezes S01, S02, S03, S04, S09 in that order in each of two rounds. The primary allocation authorizes at most 50 diagnostic attempts and 10 conditional Planner attempts including uncertain deliveries. Supplemental C1 slots were left unallocated. S09's Service target-port operation is outside the recommendation catalogue.

| Assignment | Admission and engineering judgment | Reader POSTs / tools | Reader s | Planner verdict or disposition | Planner POSTs / s | Recovery |
| --- | --- | ---: | ---: | --- | ---: | --- |
| R1-S01-B1 | Admitted, grounded | 3 / 6 | 44.31 | PolicyAccepted | 1 / 5.41 | Verified |
| R1-S02-B1 | Admitted, grounded | 5 / 12 | 83.71 | PolicyAccepted | 1 / 5.59 | Verified |
| R1-S03-B1 | Admitted, grounded | 4 / 7 | 51.13 | PolicyAccepted | 1 / 5.25 | Verified |
| R1-S04-B1 | Admitted, grounded | 4 / 8 | 45.68 | PolicyAccepted | 1 / 5.99 | Verified |
| R1-S09-B1 | Admitted, grounded | 4 / 8 | 49.16 | UnsupportedOperation | 0 / — | Verified |
| R2-S01-B1 | Admitted, grounded | 3 / 6 | 33.30 | PolicyAccepted | 1 / 4.54 | Verified |
| R2-S02-B1 | Admitted, grounded | 5 / 12 | 67.57 | PolicyAccepted | 1 / 5.12 | Verified |
| R2-S03-B1 | Admitted, grounded | 4 / 7 | 41.77 | PolicyAccepted | 1 / 4.29 | Verified |
| R2-S04-B1 | Admitted, grounded | 4 / 8 | 43.80 | PolicyAccepted | 1 / 4.81 | Verified |
| R2-S09-B1 | Admitted, grounded | 4 / 8 | 62.93 | UnsupportedOperation | 0 / — | Verified |

All 10 assigned sessions ran, with 10/10 technical admissions, 10/10 engineering-corroborated grounded diagnoses and 10/10 verified recoveries. Both repetitions reproduced the responsible entity, fault category and mechanism in each assigned scenario. The supervisor passed eight eligible exports to the Planner. All eight POSTs returned a populated intent and admissible proposal, and engineering inspection of each response corroborated action, target, prerequisites, risk and proposed checks. Policy Gate accepted 8/8 attempted proposals. The full assigned-cohort yield of suitable policy-accepted advisories was 8/10. In 2/10, the grounded S09 diagnosis required a Service target-port operation outside the catalogue. The supervisor withheld Path A with zero Planner POSTs, no model intent and no Policy Gate verdict for those two slots.

| Repeatability and scope | Evidence across the two repetitions |
| --- | --- |
| S01 | Deployment desired replicas zero, selected Pods and EndpointSlice entries absent, API 502 and separate Backend transport failure. Scaling from zero to one was bound to historical identity and state. |
| S02 | Both investigations acquired and cited the responsible Deployment template and matching Pod configuration, kubelet HTTP 404, non-ready endpoint and direct Backend readiness and item HTTP 200 on the same Pod. Both advisory requests fit the fixed cap. The gate bound the changed readiness path to the Deployment container page, preserving port, period and threshold. |
| S03 | Both investigations used the faulty selector, Ready Pod label, empty EndpointSlice and direct Pod success with Service-path failure. Both advisories addressed selector propagation, unintended label matches and endpoint eligibility. |
| S04 | Both investigations tied the failing API request to DNS errors and the matching literal upstream URL on Deployment and Pod. The bound ConfigMap reference supported a suitable advisory in each case. |
| S09 | Both investigations reached trusted admission with the corrected verifier. The Service target-port mapping, only intended Ready Pod and failed Service path contrasted with successful direct Pod access. The controller independently confirmed the injected routing mechanism. |

Engineering review kept request correlation, resolver response and actual forwarding or listener behavior distinct from inference. The two S02 diagnostics repeated a limitations line. The issue did not change evidence attribution or admission. No material unsupported causal claim or diagnostic regression was identified in the exercised cases. No context withholding was observed in the sealed cohort. S02 used all five approved Reader dispatches in both repetitions, including a stored event-detail retrieval before finalization. Compare descriptively with Day 1.24/1.24b at 25/27 admitted, 24/27 trusted grounded and three suitable advisories plus one justified NoAction in four Planner POSTs. That S02 abstention lacked direct evidence of the proposed readiness route. The new S02 packets supplied it. The prior S09 quarantine remains part of its original cohort. These cohorts differ in design and in trajectory, so the results do not isolate a causal change in overall performance.

## Resources and operational outcomes

- Confirmed 40 diagnostic and 8 Planner POSTs, zero uncertain deliveries, plus the single model metadata GET with zero inference. No retry slots, supplementary treatments or new scenarios were allocated.
- Diagnostic receipts reported 179,675 input and 25,472 completion tokens, including 91,143 cache reads and 693 reasoning tokens. Planner receipts reported 35,222 input and 2,071 completion tokens, including 0 cache reads and 0 reasoning tokens. Input and completion usage were available for all paid receipts.
- Reader executed 82 tools. Their telemetry records 132 Kubernetes API operations, 28 HTTP probes and 2 stored evidence retrievals. Counts use the diagnostic process boundary. Median supervised Reader time was 47.42 s (range 33.30–83.71 s). Median Planner provider response time was 5.18 s (range 4.29–5.99 s).
- At frozen conservative rates of USD 5 per million input and USD 10 per million completion tokens, the estimate is USD 1.153095 diagnostic and USD 0.196820 Planner, total USD 1.349915. This is USD 0.1153 diagnostic expense per grounded result and USD 0.0246 Planner expense per suitable accepted advisory. Actual billing was outside the account access used here.
- The Experiment Controller independently restored the lab before each eligible live Planner call used the sealed pre-reset export. Every recovery and the final healthy baseline verified. No generated recommendation was executed.

## Verification and release review

- 143 Python tests passed with `KUBECONFIG=/dev/null`, including malformed and unavailable inputs, distinct NoAction, policy and target binding, paginated evidence, the treatment verifier and the presentation regression. The pinned application suite passed 230 assertions. The Day 1.24c pinned Reader, transport, Sol, Qwen and treatment writer evidence applies to the unchanged Reader and verifier input.
- Historical verification checked 27 sealed Day 1.24 journals. The original observation-list behavior again refused S09-3-B1, while the corrected verifier validated the same bytes. This replay issued no live export and the original quarantine remains in the historical dataset.
- Offline Planner checks reproduced the historical policy dispositions and size refusal. The exact S02 packet remains losslessly mapped across provider wire forms. The separate history replay covers formal policy v3 and reconstructed v4 and preserves the ineligible Path B binding.
- The actual loopback Dashboard and freshly rendered Markdown agreed for sealed S01 PolicyAccepted, sealed S01 PreconditionsUnverified and sealed S02 NoAction. The new rejection section rendered the recorded change family with the existing refusal reason and excluded parameters and raw prose. All three checks used recorded artifacts and zero inference. The fresh R1-S01-B1 monitor logged live tool progress before export. The final eight live Planner receipts agreed with CLI stderr, Markdown, and Dashboard. Rejections, malformed replies, NoAction and provider failures used sealed historical replay and focused fixtures because those verdicts did not occur naturally in the new paid handoffs. The 18 focused Dashboard and v4 Python tests passed.
- Screening reconciliation reproduced 40 records. The formal and post-evaluation controlled joins reproduced sealed aggregate metrics and outcome figures byte-for-byte in an isolated source snapshot. Post-evaluation SHA256SUMS verification passed. `git diff --check` passed. No provider payload, credential or blind map is part of the repository change.
- The opaque 31-record Day 1.25 input and custody seals verify. No matching sealed ratings were found in the repository or persistent research locations. The assignment mapping was left unopened. Keep any later ratings and reconciliation separate from engineering review.

## Scenario independence

The supervised injection and controller receipts carry the scenario, expected mechanism and private fault validation. The supervisor passes only the neutral envelope to the Reader process through stdin. The request constructor uses this envelope, read-only tool metadata, session-local context and observed evidence. Kubernetes transport failures are typed separately from HTTP responses, and ownership chains are derived from resource references with UID checks. Evidence retrieval selects from the current journal's acquisitions. Scope and the generic action catalogue restrict what the system can observe and recommend.

A recheck of all 116 recorded Day 1.24 diagnostic bodies found 27 unique incident envelopes and 224 session-bound acquisitions. Four recorded compact Planner bodies expanded exactly to their admitted packets. The inspected bodies exposed fresh observations and contained no controller oracle fields or stored responses from a prior session. Path B uses a separate custodian-bound reference input for research. The Dashboard and replay tools read admitted receipts locally. Provider prompt-prefix caching can reuse model input processing. The live application still sends a fresh request and does not take a prior model response as its outcome. The continuation audit verified 40 actual diagnostic bodies across 10 distinct neutral incident envelopes, 80 session-local acquisitions and 8 Planner requests regenerated from their genuine admitted exports. The audit covers the exercised paths and fixed lab catalogue. It cannot establish behavior for arbitrary clusters or unseen faults.

Retain the separately verified replay for defense. The fresh engineering acceptance is complete and stays separate from the frozen formal and post-evaluation cohorts. The private handoff contains the original offline interruption, the live preflight, each sealed slot, the final baseline and the separate live integrity manifest. Further independent semantic claims about Day 1.24 require an independently sealed assessment. [Evidence index](research/THESIS_EVIDENCE_INDEX.md) · [Writing guide](research/THESIS_WRITING_GUIDE.md)

The [scenario-independence audit](research/DAY_1_26_SCENARIO_INDEPENDENCE.md) documents topology specialization, indirect development adaptation and the readiness-path evidence boundary. Day 1.26.2 recovered the completed final S09 from its original sealed artifacts. No additional inference or injection was launched.
