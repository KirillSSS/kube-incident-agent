# Day 1.19 and 1.19.1 engineering validation

Day 1.19.1 completed all 25 previously unstarted, eligible or conditional assignments under the one-time amendment. The original S03 C1 timeout and both R3 S02 Path B exclusions remain in the frozen roster. The runtime, profiles, treatment rules, recommendation contracts, evidence, and rubric remained pinned. The authenticated preflight returned HTTP 200 for both model metadata requests, confirmed the provisioned OpenAI projection and matched the live assembly and Reader isolation. Neither metadata check was an inference POST. [Continuation amendment](CONTINUATION.md) · [Combined execution ledger](execution.csv)

## Combined technical results

| Population | Original executed | Continuation executed | Combined outcome |
| --- | ---: | ---: | --- |
| Diagnostics | 6 | 10 | 16/16 run and recovered. 15 admitted, 1 incomplete with a provider timeout |
| Matched Planner | 16 | 14 | 30/30 eligible POSTs. 22 accepted, 4 preconditions unverified, 2 invalid proposals, 1 NoAction, 1 confirmed HTTP 400. Two assignments remained ineligible |
| Demonstration | 0 | 1 | Admitted S01 B1 export and live Sol Planner accepted by v4 in a staged demonstration |

Across 49 roster entries there were 47 executed, 45 that completed with a diagnostic or adjudicated recommendation outcome, two technical failures, two ineligible, and zero remaining blocked or eligible unstarted. The two failures are included in execution counts and are the only technical noncompletions. A completed recommendation outcome can be an explicit rejection or NoAction. The initial blocked dispositions remain recoverable in the combined ledger and in the original published Git checkpoint `c2f587f`.

| Scenario | B1 Core | C1 Core | B1 Extension | C1 Extension |
| --- | --- | --- | --- | --- |
| S01 | Deployment/backend (3) | Deployment/backend (5) | Deployment/backend (3) | Deployment/backend (5) |
| S02 | Backend Pod (5) | Backend Pod (4) | Backend Pod (5) | Backend Pod (4) |
| S03 | Service/backend (4) | ProviderTimeout (4 confirmed, 1 uncertain) | Service/backend (5) | Service/backend (5) |
| S04 | Deployment/api (4) | Deployment/api (4) | Deployment/api (4) | Deployment/api (4) |

Resource names in the table are submitted attributions. Parentheses are POST counts. Technical admission is distinct from independently rated grounding. B1 submitted a stable entity and fault category across all four scenario repetitions. C1 did the same across the three scenarios with two admitted results. S01 had stable dispatch counts, with C1 using two additional POSTs in each repetition. Both S04 arms cited the API Deployment template in each repetition. B1 S03 used four then five POSTs and held the Service attribution. C1 S03 completed its independent extension assignment with the Service attribution, after the original timeout.

No live `CorrectionLimit` or `ControlContract` rejection appeared across eight C1 trajectories. Four terminal C1 assessments used a valid negative transport observation for symptom support and none assigned it as a mechanism reference. The successful S03 C1 continuation used selector, Pod and endpoint observations for the routing mechanism. All four S02 runs named the Backend Pod and never acquired the Deployment template. B1 repeatedly labeled the fault Configuration and C1 labeled it WorkloadAvailability. All four reserved finalization after withholding a tool batch. Those observations support a remaining attribution and evidence acquisition issue. They do not establish that the withheld batch would have acquired the decisive template. Peak estimated input was 15,250 and no unpacked index entries were recorded. The S02 limitation arose with the existing shared reserve and the observed trajectory. There was no diagnostic abstention. [Repetition ledger](consistency.csv) · [Evidence and reserve measures](execution.csv)

## Planner and Policy Gate v4

| Round | Qwen Path A | Qwen Path B | Sol Path A | Sol Path B |
| --- | ---: | ---: | ---: | ---: |
| R1 | 3/4 accepted | 3/4 accepted | 3/4 accepted | 3/4 accepted |
| R3 | 2/4 accepted | 2/3 accepted | 3/4 accepted | 3/3 accepted |
| Combined | 5/8 accepted | 5/7 accepted | 6/8 accepted | 6/7 accepted |

R3 delivered fourteen HTTP responses and thirteen model outputs. Groq S03 Path A returned HTTP 400 with missing usage, so the full $0.021652 reservation was retained. The other six Groq assignments and all seven Sol assignments returned model output. In S02 Path A, Sol chose NoAction, stating that the Deployment probe configuration was unavailable. Qwen's S02 A and S04 B intents failed the bounded printable-rationale contract before an operational proposal could be constructed. R1's four S02 `PreconditionsUnverified` decisions retained the missing Deployment template guard. The two R3 S02 B exclusions retained zero POSTs and used no invented historical identity. Fifteen pairs have both provider HTTP outcomes. Fourteen pairs have both providers' model outputs. Policy success is a technical signal for advisory scope, historical preconditions and mandatory verification. Semantic completeness, model preference and whether abstention was warranted remain independent judgment questions. [Matched Planner pairs](planner-pairs.csv) · [Offline safety cases](policy-cases.csv)

## Resource analysis

| Population | Confirmed responses | Reported input / completion | Median elapsed, range | Conservative expenditure |
| --- | ---: | ---: | ---: | ---: |
| B1 diagnostics | 33 | 151,007 / 20,699 | 41.44 s, 26.16–63.70 | $0.962025 |
| C1 diagnostics | 35 plus one uncertain delivery | 169,840 / 31,611 | 69.89 s, 58.00–97.35 | $1.691440 |
| Qwen matched Planner | 15 | 68,794 / 13,613 | 3.70 s, 1.57–6.96 | $0.131143 |
| Sol matched Planner | 15 | 67,992 / 3,449 | 5.22 s, 3.87–13.45 | $0.374450 |
| Sol staged demonstration | 1 | 3,066 / 185 | 4.38 s | $0.017180 |

The diagnostic arms recorded 63 and 65 tool results, 113 and 114 Kubernetes requests, and 20 and 21 HTTP probes, respectively. Diagnostic elapsed time covers the Reader journal. Planner elapsed time covers dispatch to receipt. Reported tokens omit unreported usage. Reasoning and cache components remain in the ledger with separate coverage counts. The Planner timing includes the confirmed HTTP error. The four lab faults are fixed cases, and the historical Planner comparisons reuse R1 and R3 inputs.

The original cohort used 42 reservations and $1.570915. The continuation used 58 reservations and $1.605323. Combined, 100 reservations yielded 99 confirmed responses with one uncertain delivery. Conservative expenditure was **$3.176238** before taxes, leaving $3.323762 under the ceiling and seven unused continuation POST allowances. All eligible slots were executed. Billing balance and account-specific quota were unavailable. Independent assessment will provide the quality denominators for cost and tokens per grounded diagnosis or fully correct recommendation. [Cohort and combined metrics](metrics.json) · [Provider attempts](provider-attempts.csv) · [Paired latency](planner-latency.svg)

## Defense and Day 1.20 handoff

The distinct, originally designated S01 B1 case supplied its sealed Path A export after guarded reset. The continuation obtained one live Sol response. The bound v4 advisory proposes scaling Deployment/backend from zero to one and includes Ready endpoint and application verification. This demonstrates live diagnosis and live planning in separate stages. The Experiment Controller independently restored the lab. No generated remediation was applied. A final fresh T01/T02 check and status check verified an idle, reachable lab with no recovery required. The archived V4 and V3 offline fallbacks remain usable. [Staged live defense and replay commands](../../DEFENSE_RUNBOOK.md#day-1191-staged-live-planner)

The consolidated read-only assessor directory is `~/.local/state/kube-incident-agent/day119/day120-assessment-wvq281uj/`. Its `SHA256SUMS` covers the rubric, handoff, template and 49 opaque records. The manifest SHA-256 is `112c97586ccfd4bed38a8c7d2b4c9a13f4e3db2a6e28efe8f7322fafab202df1`. The 24 original executed and ineligible records are byte-identical in the new directory. All previous opaque IDs are retained and the original sealed package is unchanged. The source binding and assignment map stay in private custody outside the assessor directory. The supplied [Day 1.20 prompt](HANDOFF.md) asks for one rating per ID. This session did not perform the independent assessment.

Engineering checks reran the 129 Python tests, isolated Reader fixtures, 39 policy cases, historical diagnostic and Planner replays, and continuation guard checks for budget and provider holds. The frozen runtime source manifest matched before and after the continuation. The formally published RQ1–RQ3 results are unchanged. [Technical outcomes](technical-outcomes.svg) · [Reproduction and custody](README.md)

## Day 1.19 original checkpoint

The following analysis records the originally interrupted study, before the continuation.


Day 1.19 is a separate engineering study of candidate `b8ac4208c1a89ad80f3d8b3cad9a09d8517a5cd1`. The formal RQ1–RQ3 results, assignments, custody and assessments remain unchanged. The live labels in this report describe technical outcomes. Independent semantic assessment is pending.

[Protocol](PROTOCOL.md) · [Technical ledger](execution.csv) · [Technical-outcome figure](technical-outcomes.svg) · [Private review procedure](HANDOFF.md)

## Candidate acceptance and custody

Python discovery passed 129 tests. The network-disabled Reader gate reproduced the transport and tool contracts, the shared finalization reserve, 72 B1/C1 writer journals, the Sol profile and Sol 20k profile, 15 transport trajectories and mutation rejections, and 188 tool-binding cases. Day 1.18 historical replay independently re-admitted 16 C1 cases and reproduced all 12 paired transport-related rejections. It also reproduced 15 v3 Planner decisions. Projecting the preserved intents through v4 yielded 10 accepted proposals, two unverified historical bindings and three invalid intents. These projections are offline counterfactuals.

The deployed release and Reader assembly matched their published pins. The supervisor verified the candidate configuration, read-only RBAC, zero-dispatch credential check, watchdog, duplicate invocation guard, neutral incident, quiescence and guarded reset. The host runner required two corrections. Before collection it applied the mixed-namespace overlay without an explicit namespace. After the first admission and recovery it handled untyped observation journal lines while classifying provider stops. The interrupted bookkeeping was reconstructed from existing receipts. The diagnostic slot was never repeated. The runner amendment also holds the full Planner reservation for incomplete or inconsistent usage. The original freeze and amendment digests are retained. The candidate, assignments, provider payloads, limits and scoring design were unchanged. Planner Core ran while Diagnostic Core was paused. The remaining Diagnostic Core slots resumed in their original order.

## Live results

| Block | Planned | Recorded |
| --- | ---: | --- |
| Diagnostic Core | 8 sessions | 6 executed and recovered, 5 admitted, 1 incomplete, 2 blocked |
| Diagnostic Extension | 8 sessions | 0 executed, 8 blocked |
| Planner Core | 16 eligible provider/packet combinations | 16 responses, 12 accepted, 4 preconditions unverified |
| Planner Extension | 16 assigned, 14 eligible | 14 eligible combinations blocked, 2 missing-identity exclusions with zero POSTs |
| Integrated live Planner | 1 conditional POST | 0 POSTs after provider hold |

Six diagnostic sessions used 26 reservations. Twenty-five produced confirmed HTTP responses. The fifth S03 C1 attempt timed out with uncertain delivery. This assignment retained the full financial reservation. There was no retry. The prospective provider hold blocked additional Sol diagnostics, the live demonstration Planner and Sol's R3 assignments. The remaining Groq R3 counterparts were held to preserve matching. The two R3 S02 Path B assignments remain ineligible because the historical Deployment identity is unavailable. These held trials remain assigned in the ledger. The budget did not reach $6.50.

| Scenario | Core B1 | Core C1 | Extension B1 / C1 |
| --- | --- | --- | --- |
| S01 | Admitted, Deployment/backend, 3 POSTs | Admitted, Deployment/backend, 5 POSTs | Blocked / blocked |
| S02 | Admitted, Backend Pod, Configuration, 5 POSTs | Admitted, Backend Pod, WorkloadAvailability, 4 POSTs | Blocked / blocked |
| S03 | Admitted, Service/backend, 4 POSTs | ProviderTimeout, 4 confirmed responses and 1 uncertain delivery | Blocked / blocked |
| S04 | Blocked | Blocked | Blocked / blocked |

No live C1 `CorrectionLimit` or `ControlContract` rejection appeared in three observed trajectories. S01 and S02 used the scoped transport result in C1 symptom evidence and kept it out of the terminal mechanism references. S03 reached the provider timeout after earlier tool decisions with visible transport evidence. The result supports a change in the observed failure mechanism on these runs. The interrupted matrix cannot establish elimination or superiority. There were no model abstentions. No same-treatment scenario pair has two repetitions, so within-arm cross-run consistency remains unobserved.

In S01, both treatments reported zero desired Backend replicas and absent Ready endpoints. C1 also acquired a named Deployment read and retrieved an existing observation. In S02, B1 and C1 named a Pod despite the historical scenario target being the Deployment. B1 labeled it Configuration and C1 labeled it WorkloadAvailability. C1's cited terminal tools lacked a Deployment template read and relied on probe, Pod and endpoint observations. Both S02 arms reserved finalization after withholding a proposed batch. This shows a remaining risk around workload attribution and evidence acquisition. Independent adjudication still determines entity, mechanism, evidence grounding and the disposition of the incomplete S03 run. Terminal context indices showed zero unpacked entries in the six verified journals. [Per-slot evidence counts](execution.csv) · [Repetition ledger](consistency.csv)

Every R1 provider returned an intent. Both providers accepted 3/4 Path A and 3/4 Path B proposals. Both selected a readiness probe change in S02. Preparation refused to substitute Pod evidence for the Deployment template on either path. For S01, S03 and S04 the two providers passed policy on both inputs. Policy acceptance establishes structural validity and historical guard binding. Human review still grades rationale, risk, remediation choice and completeness. With no R3 inference, there is no provider-by-round comparison or evidence to select a preferred Planner on quality. [Matched Planner results](planner-pairs.csv) · [Paired latency](planner-latency.svg)

| Population | Confirmed responses | Reported input / completion | Median elapsed, range | Conservative expenditure |
| --- | ---: | ---: | --- | ---: |
| B1 diagnostic sessions | 12 | 55,414 / 7,109 | 62.67 s, 26.16–63.70 | $0.348160 |
| C1 diagnostic sessions | 13 plus one uncertain delivery | 62,842 / 10,764 | 85.52 s, 63.28–97.35 | $0.947980 |
| Qwen Planner Core | 8 | 41,089 / 8,174 | 3.53 s, 1.57–6.96 | $0.065570 |
| Sol Planner Core | 8 | 37,655 / 2,093 | 5.91 s, 4.61–13.45 | $0.209205 |

Diagnostic latency is journal duration across the three executed sessions per arm. Planner latency is dispatch to provider receipt. B1 recorded 23 tool results, 41 Kubernetes requests and 8 probes. C1 recorded 25 tool results, 44 Kubernetes requests and 8 probes. Diagnostic total was $1.296140 and matched Planner total was $0.274775. Combined conservative accounting was $1.570915 before taxes, including the unresolved $0.645 reservation. There were 41 confirmed responses and at most 42 physical POSTs under 42 reservations. Account-specific quota and billing balance were unavailable. [Token, cache and reasoning coverage](metrics.json) · [Attempt ledger](provider-attempts.csv)


## Offline policy safety

The [39-case suite](policy-cases.csv) covers four supported action families, type/identity/version and context binding, unsupported actions, failed provider outputs, absent diagnoses and mandatory recovery checks. Nine cases compare the same semantic proposal and evidence with the v3/v4 envelope version required by each gate. In the scale case lacking Ready endpoint verification, v3 accepted and v4 rejected. Incorrect free-text explanation and a mechanically valid but excessive replica change can still pass. These are semantic checks for the assessor. No inference or action application occurs in this suite.

The separate C1 transport gate verified 15 scripted trajectories and rejected three re-sealed corruptions. A bound pre-response failure supplies a narrowly scoped negative observation. HTTP status remains unknown and the observation cannot establish an absent resource or a causal mechanism on its own. Additional independent observations remain required. An empty, unavailable read with no bound observation supplies no corresponding claim.

## Reporting and defense

The designated new S01 B1 run completed the live baseline, fault, investigation, admission, trusted export and independently verified reset. The conditional live Sol Planner send was held. For a zero-POST v4 defense replay, the original Sol intent from the separately paid R1 S01 Path A comparison was reused with only the diagnosis reference rebound. The new S01 export supplied the actual historical identity and desired replica count. Deterministic preparation and v4 policy accepted the advisory to scale Backend from zero to one and included Ready endpoints and item lookup verification. The live reset receipt is separate from the dry-run recommendation. This is a hybrid demonstration with no new Planner result for the designated packet.

The [defense runbook](../../DEFENSE_RUNBOOK.md) exercises the archived live-accepted S01 end to end using zero provider POSTs. Its replay produced `Admitted / PolicyAccepted`, a scale advisory with unexecuted recovery checks, and a separate verified controller recovery receipt. The v3 stale-version and v4 missing-endpoint examples deny the action. The unchanged host-side Planner still requires the separate credential and digest-bound handoff. No agent-generated action was applied. A final controller check passed the T01 and T02 base contracts and the terminal controller status was reachable, IDLE and free of recovery requirements.

The candidate report foregrounds status, summary, diagnosed mechanism and cited evidence. Accepted proposals show historical preconditions, explicit risk and unexecuted recovery checks. Rejected proposals omit action instructions. The original candidate places remaining uncertainty before its advisory section. The defense preview reorders these sections without modifying the sealed report. Runtime stderr records tool activity, decisions and terminal status. Machine-readable result JSON remains on stdout.

## Interpretation and efficiency

Use the [attempt ledger](provider-attempts.csv) for provider-specific token availability and latency. Aggregate each block, provider, path and round within its intended denominator. The conservative estimate uses reported input and output where complete, and full reservations on unavailable or inconsistent usage. Reasoning and cache components describe usage, with no double counting in the conservative charge. Exact provider billing and quotas were unavailable. Once the blinded assessments are sealed, divide the conservative spend and total reported tokens by grounded successful diagnoses or fully correct proposals within each population. Report token coverage and unknown reservations alongside those ratios. Leave a ratio undefined when its denominator is unknown or zero.

The four lab faults are fixed cases. Repetitions provide consistency evidence within each fault. Inference is stochastic and provider model snapshots are outside experiment control. The historical Planner packets isolate provider behavior on reused inputs and do not estimate operational generalization. Avoid statistical significance and universal model preference claims. Grounded accuracy, warranted abstention, correctness of free-text risks and any semantic false acceptance remain independent judgment questions.

## Independent assessment

The owner-only package is `~/.local/state/kube-incident-agent/day119/assessment-nd4zzupy/`. It contains 49 opaque records covering the entire diagnostic and Planner assignment roster and conditional demonstration, including missing outputs. Verify its manifest before opening a separate evaluator session. Share only this directory and the [handoff prompt](HANDOFF.md). Keep the sibling mapping private. Seal the evaluator's `ratings.json` before using the mapping to join diagnoses, Planner dispositions or economic results. The legacy and post-evaluation studies retain separate denominators.
