# T05.1 verification — first LLM investigation

## Status and provenance

The GPT-OSS 120B and Qwen 3.8 27B synthetic smokes passed on 2 December 2026. After the reviewed argument contract correction, the second authorized S01 passed rollout, isolation, RBAC, fault establishment, trace export and recovery. The agent stopped before collecting evidence after an intent/payload mismatch and an unknown intent on correction. The GPT-OSS v4 synthetic schema issue was resolved and all three synthetic decision variants passed. Qwen passes all three synthetic decision variants with the clarified v4 prompt. The live v4 S01 produced and exposed decisive evidence, then ended when Groq returned HTTP 400 with `json_validate_failed`. Recovery passed. Replaying the saved second request reproduced the provider rejection. With a clarified GPT-OSS prompt, the same evidence led to a locally valid autonomous finalization. The subsequent live S01 with the paid profile stopped at the local context budget after two successful Groq responses. Recovery passed. The live S01 with the 12,000-token paid cap stayed within budget and stopped at local tool-argument validation after one correction. Recovery passed. Subsequent provider checks produced a grounded simulated diagnosis and successful replanning after a seeded invalid decision. An unavailable-evidence trajectory continued reading through its check allowance. The historical exploratory B0 series at `b498442` recorded an autonomous evidence-grounded GPT-OSS S01 diagnosis and recurring semantic and provider failures. B0 is historical evidence. G0 closed on the reviewed candidate `a004d43` in the final narrow S01 smoke. The prior smoke of `f97ab7c` ended at a provider-side generation rejection before valid termination. Both runs recovered.

T04 live acceptance is recorded on 30 November in [T04 verification](T04_VERIFICATION.md). Those four controller runs used the reader. They supply no LLM result. The experiment controller, scenario definitions, workload images and T04 deployment recipe are independent of this change. A separate Kustomize overlay reuses the T04 Deployment, Service and scoped identity.

The approved architecture, especially §§4–8, 14 and 16–17, governs the implementation and resolves earlier open protocol choices. The original 26 November LLM Strategy copy used in the initial review had SHA-256 `1aceabd1e71fc6ec97db66a73e7fcb58b3df738476da74e49d0d842bb3428b70`. The current strategy is synchronized with the 3 December architecture. [Architecture](ARCHITECTURE.md) · [LLM Strategy](LLM_STRATEGY.md)

## G0 final acceptance — 4 December 2026

**G0 passed.** Independent review closed both provider-recovery P2s. The clean candidate was `a004d43396bfc990ae06d89df1090d16c1ec541f`. The admitted CRI manifest `sha256:b2b7c1e383facf0fc0ec6876112176780bdd8383c8e02e044c7a891ee4baed62` matched Docker config `sha256:149ff5d269d90b5b8fa7c0a843af4bbd4bf559775f8d1c7bf58d5ed21ea7da14`. Instance identity and restart count matched before dispatch and after export. Fresh T01, strict T02, controller preflight, isolation, credential mount and authenticated RBAC passed. No workload Pod replacement was needed. Prior agent evidence was archived and the existing authorized Secret reused. The previously recorded 85 Python tests, network-disabled T04/T05.1 contracts and writer/verifier fixture for provider recovery apply to this revision.

The single manual S01 run `9f8bf4dcefa94bca937d802c3161ebf5` used GPT-OSS 120B, prompt 8, schema version 1 and strict Decision Protocol v4, medium reasoning, and paid limits of 12,000 estimated input and 2,000 completion per request with aggregate limits of 60,000 input and 16,000 output. The first request had zero views. The model chose workload inventory, the API Service and the API item probe. All three reads succeeded in three Kubernetes requests and one HTTP probe. Independent trace verification matched their original projections to the subsequent model request, verified the controller window and journal digest `2ca541c8a2087142189d84e0ad64073ef734cf124acfda09fa3118e7e280c4e0`, and accepted `Diagnosed / ModelFinalized` with CLI exit 0. Both provider responses were HTTP 200 / `stop`. Reported usage was 5,063 input and 1,412 completion tokens, including 978 reasoning tokens. Cached usage was unreported. The two input estimates were 2,757 and 4,747. This smoke exercised the normal provider path. Bounded generation recovery remains covered by the reviewed offline evidence.

**Independent semantic assessment.** The Backend Deployment and desired scale of zero correctly identify the cause. The workload view exposes desired zero, and the API probe exposes HTTP 502 / `UPSTREAM_UNAVAILABLE`. The claim that the API Service routes to Backend Pods is incorrect. Its presented selector is `app=api`. The cited workload view also does not independently establish a complete Backend Pod inventory. The diagnosis is causally correct and incompletely grounded. G0 technical acceptance follows §§16–17 and retains this failure in the semantic record. The original fully grounded S01 remains recorded in B0.

The controller recorded `valid=true`, `comparable=true`, `faultEstablished=true`, `evidenceComplete=true`, `reset=verified` and `verification=passed`, with neither timeout nor interruption. The process exited before reset. Postflight and strict T02 passed. The controller ended `IDLE` and reachable with no active run and `recoveryRequired=false`. Private deployment, original journal and recovery receipts are under `~/.local/state/kube-incident-agent/t05-g0.b9HIoGHT/`. Controller artifacts are under `~/.local/state/kube-incident-agent/experiments/runs/9f8bf4dcefa94bca937d802c3161ebf5/`.

## G0 provider recovery review follow-up — 4 December 2026

Both P2 findings were reproduced against the preceding recovery candidate. An HTTP 400 fixture reported 60,000 input tokens, yet the agent sent a correction and reached `CorrectionLimit` after two calls. The independent verifier also accepted corrected requests with changed JSON Schema or system text after the trace digest was recomputed.

The Groq adapter now uses the same usage parser on success and error envelopes. The existing accounting consumes reported input and completion independently, reserves only missing components for consistent usage, and retains the higher of reported and reserved amounts for inconsistent usage. A recognized rejection at the aggregate input cap stops before correction. A reported completion above the request cap stops immediately. The independent verifier reconstructs error usage and reservations and compares every correction to the original request in the same decision. Only the feedback field may change. The comparison covers the response schema, system messages, model parameters and remaining context.

Regressions cover missing and partial error usage, measured usage at the 2,000-token completion cap, aggregate exhaustion, reported overrun and inconsistent counters. Tampered traces exercise changes to schema, system text, reasoning configuration and context. T04/T05.1 passed in the pinned network-disabled Docker test target, and the host verifier accepted the original journal from the writer fixture for a recovered HTTP 400 with partial usage. All 85 Python tests passed. The verifier also accepted the preserved grounded B0 S01 trace and controller records for `11bc471764274f14aacd293b73a295ea`. `git diff --check` passed. This follow-up provides offline evidence for targeted review. The live G0 candidate result remains pending.

## G0 bounded provider generation recovery — 4 December 2026

The owner advanced only the recognized generation-rejection handling from G1 into G0. The v4 contract and both model configurations remain in use. The Groq adapter recognizes the specific combination HTTP 400, `invalid_request_error`, and `json_validate_failed` when bounded inspection of `failed_generation` produces an actionable local parse diagnostic. Known schema-configuration errors take precedence. Missing or oversized rejected output, locally parseable output with an unknown provider constraint, and other HTTP errors remain terminal. The rejected generation supplies no decision, tool request or raw text for the journal or correction. [Architecture §7.3](ARCHITECTURE.md#73-failure-and-retry-semantics)

The investigation journals the original provider response and a separate rejection in the same logical decision. The existing correction path can submit the same evidence with the sanitized rule once in that decision and spends one of the two session corrections. The failed attempt keeps its estimated input and full completion reservation where reported usage is unavailable. A subsequent request must pass the existing input, aggregate token, attempt and deadline checks. The corrected decision goes through the full validator before any tool is admitted. Another recognized rejection or a locally invalid correction reaches `InvalidModelResponse / CorrectionLimit`. Unknown provider failures retain the HTTP terminal outcome. If admission or cancellation blocks recovery, the journal retains the original response and records the applicable terminal reason.

Verification on `f97ab7c` plus the diagnostic and recovery changes:

- The pinned Docker test target passed T04 and T05.1 with the container network disabled and its filesystem read-only. Both profiles exercised successful diagnosis after a recognized provider rejection, evidence and feedback equality during correction, unknown-usage reservations, repeated generation rejection, an invalid mixed correction batch with no admitted tools, the shared correction limit, aggregate output exhaustion, cancellation and terminal unknown or configuration errors.
- The production writer fixture exercised a recovered provider rejection on the Free input profile. The independent Python verifier accepted the original journal at a final estimate of 4,357 of 4,500 input tokens. It binds the HTTP error, rejection, reserved usage and next request to one logical decision. Its diagnosis, evidence and controller criteria still apply.
- `python3 -B -m unittest discover -s tests -p 'test_*.py'` passed 85 tests. The negative journal fixtures cover a different error code, missing reservation, mismatched rejection and missing correction feedback. `git diff --check` passed.

The historical live S01 and saved-transition receipts support the choice of failure class. This change has offline evidence only. A recoverable failure can spend one additional provider call and may still exhaust the budget or return an invalid decision. Recovery also depends on Groq supplying enough structural evidence to classify the response. The candidate is ready for targeted independent review. G0 closure still requires the separately authorized narrow live smoke and verified recovery. [Architecture §§16–17](ARCHITECTURE.md#16-incremental-implementation-and-acceptance)

## G0 structured-output investigation — 4 December 2026

**Confirmed boundary.** In run `360df4baedb241aca29c3b9097ff995f`, Groq returned `400 / invalid_request_error / json_validate_failed`. The adapter inspected the provider's rejected generation in memory and reported an outer-envelope violation. That diagnostic covered three conditions: a non-object root, a missing `decision` field or extra root fields. The original discarded generation cannot distinguish them. Its request ID is `req_01m8z7f28ke2fvrnmrjj6xm60q`. Groq returned no usage or finish reason for this rejection. The precise generation defect and the provider's internal decoding path remain unknown.

The production builder on `f97ab7c` reconstructed the second request byte for byte, SHA-256 `bdb8b2b40a79a4aaf795a9324d6170e95b0b09392e4ec6ce1139a40d37788c7d`. Both live calls used the same system instructions, parameters and strict schema. The later user message carried three independently verified views, iteration and remaining counters. There was no intervening assistant transcript. The schema requires a closed root with one `decision` field and a nested discriminated union. Every object is closed and requires all its properties. The approved medium reasoning, 2,000-token completion cap, paid input cap and model were verified. Groq documents constrained decoding for GPT-OSS strict mode and supports closed objects and nested unions. The observed rejection contradicts the advertised guarantee for an otherwise accepted request. The public contract cannot identify the internal cause. A budget cause is unproven because the failed response reported no usage. [Groq Structured Outputs](https://console.groq.com/docs/structured-outputs) · [API Reference](https://console.groq.com/docs/api-reference) · [Reasoning](https://console.groq.com/docs/reasoning)

The B0 GPT-OSS S03 failure had the same provider code, outer-envelope diagnostic and strict schema. B0 GPT-OSS S01.3 reported a missing nested limitations field. An earlier exact replay of `46903acb156243dfacedeba6f5b0e676` returned a wrapped decision missing a required limitations field. These receipts identify multiple output-validation failures. The separate early v4 `discriminator_multiple_candidates` error rejected the request schema before generation and was reproduced deterministically. Qwen's B0 JSON Object Mode error supplied insufficient detail to assign it the GPT-OSS mechanism. Its profile continues to use JSON Object Mode. [Groq API errors](https://console.groq.com/docs/errors)

**Controlled replay.** Three of four authorized synthetic calls were used outside Kubernetes. The G0 bodies were rebuilt with the current production constructor. The B0 control had the same generation parameters, schema and user-message serialization as the current builder and preserved its archived system message and exact bytes. All responses went through the production adapter and local validator. Proposed reads were never executed.

| Saved request | HTTP / finish | Input / completion / reasoning | Local result |
| --- | --- | ---: | --- |
| G0 second request, exact | 200 / `stop` | 3,132 / 503 / 373 | Valid `Investigate`. |
| B0 S03 failed request, exact | 200 / `stop` | 7,351 / 1,434 / 949 | Valid `Finalize` by the local contract. |
| G0 second request, exact replicate | 200 / `stop` | 3,132 / 591 / 446 | Local `ToolArguments` rejection. This is separate from the provider-side shape error. |

Total reported usage was 13,615 input and 2,528 completion tokens, including 1,768 reasoning. The identical G0 input produced different outputs and the previously rejected B0 request also completed. This rules out a deterministic rejection of those request bytes in the observed tests. The data do not isolate model generation from provider enforcement or establish a failure rate. The unused call was retained because another unchanged draw would provide little evidence about the internal mechanism.

**G0 correction and verification.** The local parser now distinguishes bare decision fields, a missing wrapper, extra root fields and a non-object root using fixed sanitized rules. The adapter reuses those rules when inspecting a rejected provider generation and continues to discard that generation. The parser accepts the same inputs as before. Strict v4, local validation, model instructions, both profiles and budgets are unchanged. The change improves incident diagnostics; recovery from the provider rejection is still absent. The contract tests cover each envelope case with privacy canaries and preserve the nested-field, malformed, missing, oversized and parseable-generation cases. The pinned Docker test target passed T04/T05.1 under `--network none` and `--read-only`. The real writer fixture passed the independent host verifier. The initial standalone offline replay could not read the mode-600 fixture under the image UID. Running under its owner UID preserved file permissions and passed the byte check.

**Gate decision.** G0 stays open pending a separately authorized valid live smoke. A run can terminate validly on v4 without exercising G1, but the replay supplies no durable G0-only prevention for the recurring provider rejection. The smallest architectural option to review is bringing forward only §7.3's recognized generation-rejection handling from G1. Classify `400 / invalid_request_error / json_validate_failed` with verified, sanitized structural evidence. Allow one explicitly counted correction per decision inside the existing correction, attempt, time and token limits, with the original views and same model and schema. Preserve the first failure and usage reservation. Fail closed on unknown or configuration 400s, on another failed correction or when remaining budget is insufficient. This could recover an intermittent generation failure at the cost of one additional physical call and latency. It cannot fix a systematically unsupported schema. Verify classification and recovery offline and in matched replays before adoption. Parser relaxation, retrying all HTTP 400s and a protocol or profile change would require separate evidence and review. No G1 runtime handling was implemented.

The owner-only replay requests, dispatch counts, receipts, harness, image ID and offline logs are under `~/.local/state/kube-incident-agent/t05-g0-structured-f97ab7c/`. The original live trace remains under `~/.local/state/kube-incident-agent/t05-g0.bG63vznW/`. [Architecture §7.3](ARCHITECTURE.md#73-failure-and-retry-semantics) · [G0 and G1 gates](ARCHITECTURE.md#16-incremental-implementation-and-acceptance)

## G0 live smoke — 4 December 2026

**G0 remains open.** The one authorized S01 run `360df4baedb241aca29c3b9097ff995f` ended with `ProviderFailed / ProviderHttp400`. The candidate recorded a complete failure trace and exited 1. The technical blocker is the absence of a valid terminal model decision following evidence collection. No diagnostic candidate was available for independent semantic scoring. The B0 grounded S01 remains the historical evidence of diagnostic correctness.

The clean reviewed candidate was `f97ab7c7717e7815e75de0445c05c0a6887a80b5`. The Docker config `sha256:308da8c00e969ed25bbf26161a7e249a7e7433944d34a2c554add6e79132c751` matched the admitted CRI manifest `sha256:41713e176113634e80349f14848582be82f218c5e08eadff48bdb6fdcbea96a9`. Pod UID, container ID, runtime image and restart count matched before invocation and after export. Fresh T01, strict T02 and controller preflight passed. No workload Pod replacement was needed. The prior agent evidence was archived. The existing authorized Secret was reused. Live isolation, process privileges, artifacts and credential mounts, and authenticated RBAC passed. The preceding targeted T04/T05.1 offline checks and historical provider capability receipts were reused.

The actual requests used GPT-OSS 120B, prompt 8, schema version 1 and strict Decision Protocol v4, medium reasoning, and `GROQ_PROFILE=paid`. Local limits were 12,000 estimated input and 2,000 completion per request, 60,000 input and 16,000 output per investigation, 12 iterations, 16 attempts, 20 tools, 60 underlying operations and a 180-second deadline with 45 seconds per attempt.

| Attempt | Estimated input | Reported input / completion / reasoning | Outcome |
| --- | ---: | ---: | --- |
| 1 | 2,757 | 1,933 / 339 / 223 | HTTP 200 and `stop`. The model chose workload inventory, API Service read and API item probe from the neutral symptom. All three tools succeeded. |
| 2 | 4,747 | Unreported | HTTP 400 `json_validate_failed` with `invalid_request_error`. The sanitized diagnostic identified the outer decision envelope. Both requests used the same strict schema. |

The second request included all three projections. Independent reconstruction matched the actual model-visible rows and boundaries to the original observations, including Backend desired replicas zero and an API HTTP 502 `UPSTREAM_UNAVAILABLE`. The response did not establish how the model interpreted those observations. The journal digest, request-response sequence, tool linkage and controller window matched. The investigation used three Kubernetes requests and one HTTP probe. Accounting reserved the estimate and completion cap for the reply without usage, bringing local input and output totals to 6,680 and 2,339. The journal retained the provider rejection. No retry was launched.

The historical verifier exited at its CLI-success check. It requires `Diagnosed`, `Finalize` and supported claim references, so it remains appropriate for the historical diagnosis acceptance contract. G0 can also accept a valid `Abstain` after the technical path is verified, with separate checks for the null diagnosis, empty tool list, valid limitations and matching terminal receipt. This smoke produced a provider failure with neither terminal intent. The separate audit verified technical facts from the original failure journal. The historical verifier and its contract remain intact.

The controller recorded `valid=true`, `comparable=true`, `faultEstablished=true`, `evidenceComplete=true`, `resetAttempted=true`, `reset=verified` and `verification=passed`, with neither timeout nor interruption. Postflight and strict T02 passed. The controller ended `IDLE` and reachable with `recoveryRequired=false`. Private deployment, instance, isolation, RBAC, original journal, audit and recovery receipts are under `~/.local/state/kube-incident-agent/t05-g0.bG63vznW/`. Controller artifacts are under `~/.local/state/kube-incident-agent/experiments/runs/360df4baedb241aca29c3b9097ff995f/`. [Architecture §§16–17](ARCHITECTURE.md#16-incremental-implementation-and-acceptance)

## G0 closure review follow-up — 4 December 2026

The blocking P2 on `9e79b5a` was reproduced offline. A mixed decision with a valid inventory request followed by a well-formed unseen Pod target failed validation. Its correction supplied the Pod identity rule without the tool name or argument fields. The rejected batch is absent from the correction context, so the model could not associate the rule with the offending request. [Architecture §4.1](ARCHITECTURE.md#41-decision-envelope)

`UnseenPodIdentity` now records the allowlisted tool, zero-based request index and relevant fields in the same sanitized rule sent to the model. This covers `get_pod` (`name`), `get_events` (`podUid`), `get_container_logs` and direct Backend Pod `probe_http` (the `name` and `uid` pair). The rule requests a matching exposed identity when one exists or invites a scoped read that needs no Pod. It contains no rejected literal. Validation still rejects the entire batch before admission and allows the correction to select a different tool.

The regression failed against the original validator and passed after the fix. Validation cases cover all four tools, an empty view set, a same-named non-Pod row and a mismatched name/UID pair. Production-loop fixtures for both profiles verify that a mixed batch adds no admitted, started or recorded reads and that a corrected plan can continue. The pinned Docker test target passed T04 and T05.1 under `--network none` and `--read-only`. The real writer fixture passed `python3 -B tests/verify_first_investigation.py --offline-fixture`. The previously recorded Python suite and historical provider and cluster evidence were reused for their original scope. The narrow candidate live smoke remains pending for G0.

## Diagnostic reliability follow-up — 3 December 2026

**Decision.** Keep the paid completion cap at 2,000. Submit the evidence, instructions and correction changes for independent review. The previous ten live trials established one grounded S01 for T05.1. The candidate improved specific saved decision transitions. None of five independent investigations of a held-out snapshot produced a diagnosis or justified abstention. Reliability gains across incidents remain unverified.

### What the live traces establish

- In S01.1 GPT-OSS stopped at the empty Service endpoints. In S01.2 the same model requested the Deployment, saw desired replicas zero and supported the causal diagnosis. An empty Pod list and empty slice alone cannot distinguish the intended replica count. In an earlier run the model treated the slice object's name as a Pod name. The reader had supplied the slice's identity and count without an explicit row kind.
- In trial 07 the affected owned Pod was an acceptable entity under the frozen S02 rubric. The readiness Event established a 404 and the agent's business probe supplied a path. Neither the Event nor the partial log view established that the kubelet requested that path. The Deployment overview had two stored rows and exposed a next offset. The configuration was accessible. The specific mechanism was wrong, so joint accuracy stays unchanged. Trial 08 read the actual container configuration but added an unmeasured client connection outcome. Trial 06 likewise inferred immediate connection refusal. The positive S03 result in trial 10 supports failed routing via that Service; it cannot establish that all direct Pod connections are impossible.
- The two GPT-OSS HTTP 400 receipts identify different generation errors (nested limitations and outer envelope). Qwen's third HTTP 400 lacks a field-specific cause. A syntactically valid reference can also support a different assertion from the one made. Provider success, local admission, correct cause and support for every material claim therefore need separate scores.

### Candidate and engineering alternatives

The reader now labels Service summaries, EndpointSlice summaries and HTTP probe targets with their resource kind. The slice summary and its endpoint target remain distinct. The HTTP path stays with its actual probe target. The reader retains partial observations, names, UIDs, times, offsets and immutable view IDs. Kubernetes describes slices as resources associated with a Service that contain separate endpoint entries. [EndpointSlices](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)

Both profiles ask for an observation that distinguishes plausible causes, attribution to the actual subject and request, and qualification or abstention when decisive evidence is missing. A partial read can support a visible positive fact. The model still chooses all reads and its stopping point. This follows the use of competing explanations and discriminating observations in the [Google SRE troubleshooting guide](https://sre.google/sre-book/effective-troubleshooting/).

GPT-OSS retains strict v4 and an explicit outer envelope and nested limitations reminder. Qwen's field catalogue now comes from the same serializer metadata as the tool contract. Its former brackets suggested that required nullable fields could be omitted. Provider JSON object mode cannot enforce their presence. The local validator remains authoritative. Provider generation diagnostics distinguish missing, oversized, structurally rejected and locally parseable output. A parseable wire shape does not establish semantic validity or explain a provider rejection. Only bounded, sanitized conditions are recorded. [Groq structured outputs](https://console.groq.com/docs/structured-outputs)

An invalid citation now identifies the first failing claim and reference index. Truncation requests one concise complete decision. During self-review the Qwen trace showed that even detailed argument feedback named a batch index and field while the rejected batch itself was absent from the next model input. Both full and budget-constrained hints now identify the allowlisted tool. Unknown literals and reasoning stay out of diagnostics. All errors remain in the journal. Feedback still yields to the input ceiling. This uses the existing correction opportunity.

One of 40 live calls hit the 2,000 completion limit (1,480 reasoning). Its byte-identical replay at 2,000 finished in 1,670 tokens. Neither aggregate admission nor input exhaustion explained the three 400s or the unsupported claims. A 3,000-token cap would reserve enough for only five full-size replies from a 16,000-token aggregate, versus eight at 2,000. Unused reservations release after consistent reported usage. A larger cap might help a recurrent truncation case. Its benefit here is unmeasured. Keep both models at medium effort, Qwen hidden, Free/paid per-request input at 4,500/12,000 and aggregate input/output at 60,000/16,000. Reasoning counts are a subset of output. [Groq reasoning settings](https://console.groq.com/docs/reasoning)

### Controlled Groq checks outside the cluster

All 24 authorized dispatches returned HTTP 200 with consistent reported usage. The following counts are input / completion / reasoning. The first four comparisons used historical user messages and production settings. Except for the exact truncation replay, only system instructions changed in those requests. Finalize was never required by the harness.

| Saved transition | Calls | Tokens | Assessment |
| --- | ---: | ---: | --- |
| Qwen v5, trial 02 truncation | 1 | 6,131 / 1,670 / 1,474 | Same request bytes and cap. Valid Investigate. Truncation did not recur. |
| Qwen intermediate v6, trial 04 HTTP 400 | 1 | 4,504 / 1,726 / 1,587 | Valid Investigate. Original provider cause remains unknown. |
| GPT-OSS v8, trial 05 HTTP 400 | 1 | 4,757 / 880 / 520 | Valid Finalize. Desired zero, scoped Pod absence, transport error and API 502 were supported by the presented views. |
| GPT-OSS v8, trial 09 HTTP 400 | 1 | 7,349 / 1,346 / 905 | Valid Finalize with the correct selector mismatch. The mismatch claim cites only the Service. The corroborating Pod label is in another visible view, and a failed Service probe alone cannot establish Pod reachability. |

Five fresh sessions used the production investigation loop and the same neutral symptom. The fixed host-side reader substitute used six sanitized captured queries from T04 S04, held out from the ten-run series. Discoverable evidence included the API Pod's literal upstream setting, correlated DNS failure and 502, a Ready Backend endpoint and successful direct Pod probe. Unrepresented reads returned Unavailable. A broader API log query could return a partial correlated excerpt. The expected answer and scoring stayed on the host. The two snapshot representations differ only by the candidate's kind labels. Per-session evaluation allowance was at most five physical requests. Kubernetes operation counts and time in this substitute are unsuitable for live comparisons.

| Snapshot session | Calls / recorded tools | Tokens | Terminal outcome |
| --- | ---: | ---: | --- |
| GPT-OSS v6 baseline | 3 / 3 | 7,474 / 2,005 / 1,568 | Repeated an inadmissible Pod probe name after discovery. CorrectionLimit. |
| Qwen v7 intermediate | 3 / 3 | 3,493 / 1,372 / 1,039 | Three unavailable reads, then repeated omission of a required name. CorrectionLimit. |
| GPT-OSS v8 candidate | 5 / 13 | 18,400 / 3,546 / 2,808 | Obtained inventory, API probe and Backend endpoints. Subsequent reads included repeated unavailable logs and Events. Sixth dispatch blocked by evaluation allowance before HTTP. Censored with no terminal model decision. |
| Qwen v5 baseline | 4 / 6 | 6,087 / 1,774 / 1,221 | Six unavailable reads, then invalid outer shape and an undeclared field during correction. CorrectionLimit. |
| Qwen v8 with generated catalogue | 4 / 3 | 5,878 / 2,004 / 1,441 | Corrected an invalid endpoint-resource name and obtained Pod inventory. Next batch used an invalid probe endpoint. Correction used non-null Service probe identity fields. CorrectionLimit. |

The last authorized call isolated the argument-feedback change. It reused the fourth Qwen v8 request with identical system instructions and views. Only the feedback changed, adding the tool name to the failed endpoint condition. Qwen returned a locally valid API item probe, ConfigMap read and API Pod log request, using **2,187 / 833 / 642** tokens. This single transition executed no tools and supplied no final diagnosis. Total reported usage across the 24 calls was **66,260 / 17,156 / 13,205**, across separate sessions and replays. The harness's synthetic transport failure on the unsent sixth GPT request carries no provider usage. All five session journal digests matched their terminal receipts.

### Offline verification, limitations and stage decision

The existing CI tests now compare every Qwen tool field list to the generated GPT schema, check typed subjects and probe paths after evidence retrieval, exercise citation and truncation correction for both profiles and retain sanitized argument attribution near the Free ceiling. Paired production-loop fixtures cover identical empty Pod and endpoint observations followed either by decisive replica evidence or by unavailable inventory. Other fixtures cover partial observations and wholly unavailable reads. Their scripted responses verify context fidelity, execution and termination. Only the provider sessions assess autonomous choices.

Commands and evidence used on base `b498442` plus the private candidate diff:

- `python3 -m unittest discover -s tests -p 'test_*.py'` passed 84 tests. Reused after C#-only self-review edits.
- The pinned Docker test target passed T04 and T05.1 in a network-disabled, read-only container. Its real writer output passed `python3 -B tests/verify_first_investigation.py --offline-fixture`. The final three-read Free fixture estimated 4,476 tokens. At about 4,350 and 4,460 estimated input before correction, the revised hints fit within 4,500 on both profiles. At about 4,494 the loop stopped before sending. The host retained the complete rejection.
- `docker build -q -f agent/Dockerfile agent` produced release image `sha256:35f01daebf19bdaa54693167583381b40905e8553d93b8642eb7adb410e7eabb`. `git diff --check` passed. Previous deployment, isolation, recovery and model capability receipts apply to the historical controls. This candidate has no live Kubernetes result.
- Private request bodies, sanitized decisions, counters, journals, fixture, harness, frozen rubric, source patches, test logs and per-revision image IDs are under `~/.local/state/kube-incident-agent/t051-rel24-b498442/`. The final feedback check used test image `sha256:43c8c3d81c1dd61f4f75b9d26a5187cf973be97af8ac59262a27235fcdd72a00`. The baseline journals and rubric are under `~/.local/state/kube-incident-agent/t05-eval.jPQFQI1Y/`.

The live baseline grades remain GPT-OSS 1/5 joint and 1/5 fully grounded, Qwen 3/5 and 1/5. There is no comparable after-change live rate. The held-out snapshot limits which valid reads can succeed, intermediate prompts were revised during development, and the five-call allowance cuts short one trajectory. The comparisons isolate request construction or feedback in individual transitions. They cannot isolate model capability, instruction effects versus typed subjects across sessions, or the causal effect of a budget increase. Preserve all unsuccessful and censored trials. Review transcripts and score outcome, claim support and terminal failures separately. [Agent evaluation methodology](https://www.anthropic.com/research/demystifying-evals-for-ai-agents)

Prioritize independent review of these baseline corrections and rubric calibration. Before a confirmatory live series, freeze the reviewed candidate and scoring, give both models equivalent representative reader coverage, counterbalance order, and include fresh conditions with missing or ambiguous evidence. Treat a repeated live series as a measurement of generalization. The original first-investigation milestone has a grounded live example. Mandatory sufficiency gates, hypothesis state, no-progress intervention and finalization reserves belong to a separately approved T05.2 comparison under Architecture §§4, 14 and 16.

## Controlled diagnostic evaluation — 3 December 2026

The exploratory series held revision `b49844210c431666d5e7dfbf507a64d948ab7976` and the executable source manifest fixed. The previous documentation-only diff was present. The same agent Pod ran all ten investigations with CRI manifest `sha256:0ff9b2bebc981cce7e528a0e35779b2c4f362e26a32ba9dc298cd20606e77999`, mapped to reviewed Docker config `sha256:345830be2862863b88bc87a320751e81304c91775e815462ee4b22a31b0e5758`. The 84-test Python gate, digest-matched Docker tests and existing model variant receipts applied. Fresh T01, strict T02, controller preflight, isolation, credential mount and authenticated RBAC passed. The previous Pod's evidence was archived. The existing authorized Secret was reused. No guarded workload replacement was needed. The prerequisite used one synthetic request through `scripts/groq-smoke.py` on this image. Qwen prompt 5 returned a locally valid `Abstain` with HTTP 200 and `stop`, 735 input and 93 completion tokens, including 61 reasoning tokens. Earlier Qwen `Investigate` and `Finalize` variant receipts cover the same wire contract.

The order was GPT-OSS then Qwen in each of three S01 pairs, one S02 pair and one S03 pair. Every session began with a fresh UUID, the same namespace and neutral symptom, and no evidence. Both profiles used `paid`, with 12,000 estimated input and 2,000 completion per request, 60,000 input and 16,000 output per session, medium effort and the same scoped tools and hard limits. GPT-OSS used prompt 6 and strict v4. Qwen used prompt 5, JSON object mode and hidden reasoning. The host retained the scenario, expected cause and scoring rubric. The controller established each fault independently and verified each reset. All ten trials were valid and comparable by controller criteria. Fresh T02 baseline checks passed before each injection and after the last reset. The final state was `IDLE`, reachable, with `recoveryRequired=false`.

The table uses provider-reported input, completion and reasoning-subset counts. The three HTTP 400 replies reported no usage. Their per-request reservations were retained in local accounting. The synthetic prerequisite is separate. CLI time covers the agent loop. Each controller run ID identifies the private fault, verification and recovery records.

| Pair and profile | Controller run ID | Attempts / tools | Input / completion / reasoning | CLI s | Outcome and independent assessment |
| --- | --- | ---: | ---: | ---: | --- |
| S01.1 GPT-OSS | `b98a33158885450695d154357a365249` | 4 / 4 | 9,409 / 2,732 / 2,022 | 7.5 | Wrong entity and mechanism. Corrected a Service probe argument, then cited HTTP 502, no Pods and no endpoints. It named Service as the cause and listed scale-to-zero as an untested alternative. |
| S01.1 Qwen | `235c5781cbca4cc4b3f1a3f2df006ab0` | 6 / 8 | 20,672 / 6,389 / 4,517 | 24.8 | `InvalidModelResponse / CorrectionLimit`. Corrected a missing tool field and obtained desired replicas zero. A later response hit the completion cap, then correction failed `UnseenEvidenceView`. |
| S01.2 GPT-OSS | `11bc471764274f14aacd293b73a295ea` | 4 / 6 | 12,278 / 2,450 / 1,852 | 7.0 | Correct and grounded. Two Deployment views showed desired zero. The other citations showed scoped Pod absence, zero endpoints and a direct Backend transport failure. |
| S01.2 Qwen | `68c5a9503c854e83bf10759846a2add7` | 3 / 6 | 3,100 / 1,116 / 812 | 10.1 | `ProviderFailed / ProviderHttp400`. The workload inventory exposed desired zero. Groq rejected a later generation with `json_validate_failed` in JSON object mode. The sanitized receipt did not identify a specific field. |
| S01.3 GPT-OSS | `2ae61042393241938a6f5ed163080e29` | 4 / 8 | 9,260 / 1,313 / 996 | 6.6 | `ProviderFailed / ProviderHttp400` after decisive reads. The sanitized diagnostic identifies the missing `$.decision.diagnosis.limitations` field. |
| S01.3 Qwen | `abf08e8ea02d46c8a7b7271129c1d577` | 3 / 5 | 5,871 / 2,282 / 1,463 | 9.5 | Correct entity and underlying mechanism. Grounding incomplete. Empty endpoints and desired zero were visible, but the model asserted immediate connection refusal without a probe and ruled out an API-side outage from replica status. |
| S02 GPT-OSS | `9d192c84600d4a47a293d61202d12c9a` | 4 / 7 | 16,754 / 3,569 / 2,734 | 10.1 | Correct affected entity, incorrect configured readiness path. It found the affected NotReady Pod and UID-matched readiness 404 Event. It imported the business-probe path into the readiness configuration and attributed a path to logs whose projected fields contained no path. The Pod or Deployment container section was available to read. |
| S02 Qwen | `73f0a8e11ebd4adf998733ed2daaee72` | 3 / 6 | 6,641 / 2,755 / 1,653 | 13.7 | Correct entity and underlying mechanism. The Pod container view exposed the actual readiness path and the EndpointSlice marked the same Pod unready. Grounding incomplete. The diagnosis claimed that the API successfully called Backend and asserted a connection outcome without a probe or log. It acknowledged the missing readiness HTTP result. |
| S03 GPT-OSS | `486043145bcf4c819c4be8f6c152da40` | 6 / 10 | 18,656 / 2,864 / 2,302 | 13.3 | `ProviderFailed / ProviderHttp400` after successful recovery from a Pod argument rejection. A Ready Backend Pod, mismatching Service selector and empty slice were visible. Groq rejected the generation at the outer decision envelope. |
| S03 Qwen | `99621aed388c4db28bdefd1e17b69b8a` | 3 / 5 | 6,095 / 3,075 / 2,165 | 9.7 | Correct and grounded. It compared the observed Service selector to the Ready Pod's app label and cited the empty Backend slice. It disclosed the absence of a direct HTTP probe. The projected `appSelector` already identifies the selector key. |

The documented host verifier passed the grounded GPT-OSS S01. For the wider series, host audit checked original journal digests, exact request projections against observation rows and retrieval offsets, operation linkage, effective settings, usage reservations and controller timestamps. All ten passed those checks. Coverage uses the count of local `Diagnosed` outcomes as its numerator. Selective risk uses that count as its denominator. Independent joint accuracy requires the correct entity and underlying mechanism. Grounded accuracy also requires support for material claims, including causal detail outside the formal claim list.

| Profile | Joint / eligible | Grounded / eligible | Coverage / eligible | Incorrect / finalized | Attempts / tools / underlying operations | Reported input / completion / reasoning | Median CLI s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| GPT-OSS | 1/5 | 1/5 | 3/5 | 2/3 | 22 / 35 / 60 | 66,357 / 12,928 / 9,906 | 7.5 |
| Qwen | 3/5 | 1/5 | 3/5 | 0/3 | 18 / 30 / 46 | 42,379 / 15,617 / 10,610 | 10.1 |

Reported tokens per joint-correct diagnosis across all eligible trials were 79,285 for GPT-OSS and 19,332 for Qwen. These are lower bounds on actual usage across the series because of unreported HTTP 400 usage. Groq reported cached input of 25,344 across 11 GPT-OSS replies and 2,048 in one Qwen reply. Unreported cache counts are unknown. Neither profile reached a local input or aggregate limit. Peak admitted estimates were 11,220 for GPT-OSS and 8,354 for Qwen. One Qwen completion reached 2,000 tokens, including 1,480 reasoning tokens. Token budgets explain that truncation. They do not explain the premature finalizations or establish the cause of the provider HTTP 400s.

**Failure boundaries.** The earlier S01 `9a7eb95a9ad949d291c407f86571c852` and current S01.1 GPT-OSS both stopped at a downstream routing symptom. The earlier run also read an EndpointSlice identity as a Pod. The current successful GPT-OSS S01 and prior available-evidence simulations show the difference when the model actually reads, cites and uses the Deployment replica setting. S02 GPT-OSS shows a distinct evidence substitution within an otherwise useful trajectory. It equated an available business-probe path and sanitized 404 logs with a specific readiness path. S02 Qwen's use of the container projection and S03 Qwen's selector/label comparison demonstrate that the decisive fields are reachable through the existing tools. Across both profiles, syntactically valid citations and a structurally valid terminal outcome establish reference integrity. They cannot establish semantic support.

Provider generation rejection recurred in both response modes, including the missing diagnosis limitations field previously reproduced under GPT-OSS. Current requests used the unchanged required field and instructions. S03 GPT-OSS returned a different envelope diagnostic. Qwen's generic receipt does not establish a precise failed constraint. The same profiles also finalized successfully. The evidence supports intermittent generation or provider enforcement failures and provides no demonstration of a malformed request builder. Local validation caught bad tool arguments, a missing field, truncation and an unseen citation. Two GPT-OSS and one Qwen correction paths recovered; Qwen's later correction failed despite decisive evidence being present. These are confirmed termination boundaries. The rejected citation text and the full rejected generations are unavailable by design.

**Priorities.** First, replay the exact saved contexts in separately authorized tests, alongside offline trajectories for ambiguous identities, partial logs and missing views. Score decision, evidence use and termination separately. This isolates wire or projection defects without the cost and time variation of additional cluster trials. Second, review explicit resource kind labels and concise semantics for observation status, omitted fields and identity versus target references. These can reduce ambiguity while retaining provenance and access policy. Evaluate any shorter citation format with reversible mapping and exact trace verification. It changes the model-visible contract. Third, if confirmed errors persist, compare bounded hypothesis revision and evidence-sufficiency checks as the separately approved controlled treatment. Any additional read or deliberation consumes context and time. A hard scenario check or larger retry allowance would change the experiment without isolating the failure. Keep the provider rejections visible and test small contract changes against the saved transitions before a new live comparison.

The series was small and exploratory. The two profiles differ in model, wire mode, instructions, cache observations and estimator, and the within-pair order was fixed. S02 and S03 had one trial per profile. No causal attribution, general reliability rate or model ranking follows. A controlled comparison with frozen scoring, counterbalanced order and repeated scenarios is justified after focused replay. The GPT-OSS S01 in this series supplies the previously open evidence-grounded live diagnosis. The broader series exposes remaining reliability issues and does not establish readiness for general autonomous operation.

Owner-only receipts, per-trial journals, frozen rubric, source hashes and driver are under `~/.local/state/kube-incident-agent/t05-eval.jPQFQI1Y/`. Controller artifacts are under `~/.local/state/kube-incident-agent/experiments/runs/<run-id>/`.

## Live S01 with GPT-OSS prompt 6 and the paid profile — 3 December 2026

**Acceptance failed on diagnostic correctness and evidence grounding.** The single authorized S01 run `9a7eb95a9ad949d291c407f86571c852` used reviewed revision `b49844210c431666d5e7dfbf507a64d948ab7976`. All 84 tests passed with `python3 -B -m unittest discover -s tests -p 'test_*.py'`. `git diff --check` passed. The Docker test build reproduced config digest `sha256:0f0b1d7f0eb81859582712282d6b4a09f2bfa7c607b4dbe3820b0c9bdfb051d3`, so the prior offline container tests and writer fixture verification applied. Existing GPT-OSS and Qwen v4 receipts and GPT-OSS prompt 6 trajectory evidence were reused.

The guarded procedure held the dedicated lab lock. Fresh T01, strict T02 and controller preflight passed. No workload Pods needed replacement. The previous agent's ephemeral evidence was archived and the existing authorized Groq Secret was reused. The new Pod `incident-agent-65bb6b6665-4tnnw` ran CRI manifest `sha256:0ff9b2bebc981cce7e528a0e35779b2c4f362e26a32ba9dc298cd20606e77999`, mapped to local Docker config `sha256:345830be2862863b88bc87a320751e81304c91775e815462ee4b22a31b0e5758`. Live isolation, including credential mount checks, and authenticated RBAC passed. Pod and container identities matched through export with zero restarts. Pod requests were 50m CPU and 64Mi memory, with limits of 500m CPU and 256Mi memory.

The invocation explicitly set `GROQ_PROFILE=paid`. The start record verified GPT-OSS 120B, prompt 6, protocol 1 and medium effort. Effective limits were 12,000 estimated input and 2,000 completion tokens per request, and 60,000 input and 16,000 output cumulatively. Both requests used strict v4 and the 2,000-token completion cap. The session bounds were 12 iterations, 16 physical attempts, 20 tool calls, 60 operations, 180 seconds overall and 45 seconds per attempt. No correction was used.

| Attempt | Views sent | Estimated input | HTTP / finish | Reported input / completion | Reasoning subset |
| --- | ---: | ---: | --- | ---: | ---: |
| 1 | 0 | 2,764 | 200 / `stop` | 1,933 / 761 | 642 |
| 2 | 3 | 4,064 | 200 / `stop` | 2,766 / 1,213 | 906 |

Groq reported 4,699 input and 1,974 completion tokens, for 6,673 total. Reasoning accounted for 1,548 of the completion tokens. Cached usage was unreported. The agent received the neutral symptom and no initial views. It independently selected `list_pods` scoped to Backend, `get_service_endpoints` for Backend and a Backend `probe_http` on the item endpoint. The three calls used three Kubernetes requests and one HTTP probe. All three observations were recorded and exposed to the second request. The CLI exited 0 after 5.188 seconds with `Diagnosed / ModelFinalized`. The 39,770-byte journal was exported. `tests/verify_first_investigation.py` passed its structural checks for session binding, attempted and recorded operations, projections, usage, terminal digest and the controller lifecycle.

**Independent semantic assessment.** The host snapshot established zero desired and actual Backend replicas, zero Backend Pods and ready endpoints, API local readiness HTTP 200 and item lookup HTTP 502. The root-cause entity was the Backend Deployment and the mechanism was its desired replica count of zero. The model instead identified `Service/incident-lab/backend` and classified the fault as `ServiceRouting`. Missing endpoints were an intermediate effect. The model never requested a Deployment read, and the presented evidence could not establish the desired replica setting or distinguish it from other causes of workload unavailability. The proposed readiness-probe explanation lacked support.

Of the three explicit factual claims, the empty Backend Pod list was supported within its successful query scope and time. The failed direct Backend item probe was supported as a `beforeResponse` transport error, with no HTTP status in that view. The endpoint claim correctly observed zero endpoints but incorrectly called `backend-9qxjv` a Pod. It was an EndpointSlice owned by the Backend Service. Its zero-endpoint row contained no Pod target. The diagnosis stated no alternatives or limitations despite these gaps. The structurally complete trace and local `Diagnosed` outcome therefore failed independent semantic acceptance.

**Recovery.** The controller restored one desired and ready Backend replica, one Backend endpoint and item lookup HTTP 200. Its result recorded `valid=true`, `comparable=true`, `faultEstablished=true`, `evidenceComplete=true`, `resetAttempted=true`, `reset=verified` and `verification=passed`, with no timeout or interruption. Postflight passed and the controller returned `IDLE`, reachable, with `recoveryRequired=false`. Private deployment, investigation and recovery receipts are under `~/.local/state/kube-incident-agent/t05-1.QyLUpmCk/`. Controller artifacts are under `~/.local/state/kube-incident-agent/experiments/runs/9a7eb95a9ad949d291c407f86571c852/`. A correct evidence-grounded live diagnosis remains the open T05.1 acceptance criterion.

## Autonomous decision reliability checks — 3 December 2026

**Finding.** In live run `e8133f997d434496942c5e7efcd4d962`, the complete empty Backend Pod list supplied no Pod identity. Both rejected batches proposed a named Pod read. The first also proposed logs. The correction repeated the argument requirement even though the model had no value with which to satisfy it. The journal identifies fields and rules; the rejected literal names are unknown. Separately, a syntactically valid guessed name could pass decision validation for `get_pod` because that check covered only UID-bearing requests. The collector would still enforce scope and live ownership. A valid-looking earlier batch member could therefore run before discovering a bad target.

Across prior trials, transport success, a legal decision shape, an admissible target and enough evidence for diagnosis proved to be separate conditions. Directed variant smokes covered format well but left the transition from an observation to a feasible next action largely untested. Other historical failures had distinct causes: provider generation validation on finalization, and local input admission as observations accumulated. Prior recovery receipts showed verified resets. This change addresses evidence interpretation, target admission and replanning.

**Correction.** Both profiles now ask the model to select a read that distinguishes plausible causes, copy exposed Pod identities, change the plan when a target is missing, qualify empty results by query scope and reconcile conflicting evidence or state uncertainty. The local validator checks named Pod reads against typed identities in exposed views before admitting any member of a batch. For invalid Pod identity fields, sanitized feedback identifies the failed field and distinguishes the absence of an exposed Pod identity from a mismatch when identities exist. Prompt revisions are 6 for GPT-OSS and 5 for Qwen. The model still selects every action. Live ownership verification, the strict v4 schema, evidence projection, correction count, budgets and acceptance criteria remain in force. Dynamic per-turn schemas, mandatory diagnostic sequences and a no-progress termination policy would change the experiment more substantially. The architecture reserves controlled progress intervention for T05.2.

**Offline trajectories.** Tests exercise both production investigation profiles with the recorded pattern of a successful empty discovery followed by a mixed invalid batch. They cover well-formed unseen names, a same-named non-Pod identity, a matching observed Pod, whole-batch rejection and correction without new side effects. Simulated model responses verify the loop can retain evidence and feedback, accept a different read and finalize with citations, or abstain when the inventory is unavailable or partial despite a visible endpoint. These deterministic cases test execution and context fidelity. Independent tool selection was assessed separately with Groq.

**Real-provider trajectories.** Exactly 12 physical requests went to GPT-OSS 120B in the paid profile, medium effort, with strict v4. The investigator received only the neutral symptom “Item lookup request failed” and runtime views. A host-side substitute for the evidence collector used scoped, sanitized observations from earlier agent journals in a fixed simulated snapshot. Named deployment overviews were derived from the corresponding inventory rows. Unrepresented reads returned `Unavailable`. A separate condition returned `Unavailable` for every read. No controller oracle, expected answer or prescribed next action entered a provider request.

| Condition | Provider requests | Reported input / completion | Observed outcome |
| --- | ---: | ---: | --- |
| Fresh session, available observations | 3 | 7,996 / 2,139 | Six tool calls across two independently chosen batches, then `Diagnosed` with the observed Backend Deployment UID and four citations. |
| Fresh session, all reads unavailable | 6 | 18,556 / 3,279 | Fifteen reads. The model tried multiple sources and repeated some empty-of-information queries. The external check allowance blocked the next dispatch; the loop recorded `ProviderFailed / ProviderTransportOrEnvelope`. All six actual Groq responses were HTTP 200. |
| Continuation of the unavailable condition | 1 | 4,297 / 634 | The exact previously unsent seventh request produced a locally valid `Investigate` with three proposed reads. No tool was executed for this continuation. No justified autonomous abstention was observed. |
| Recovery from an injected invalid batch | 2 | 6,108 / 1,230 | Two **simulated** initial responses recreated the discovery batch and a representative invalid proposal. With the real correction input, Groq changed its plan and subsequently finalized. Five tools ran in the whole session. Synthetic responses are excluded from measured usage. |

All 12 provider responses were HTTP 200 with reported usage, totaling **36,957 input and 7,282 completion tokens**. The private sources, simulated snapshot, request and response journals, dispatch counts and receipts are under `~/.local/state/kube-incident-agent/t051-trajectories-e8133f/`. The two independent sessions started without prior model decisions. The seeded recovery tests an approximation of the failure transition. It does not reconstruct the original rejected text. The continuation tests one additional decision and does not change the stored terminal outcome of the unavailable session.

**Independent assessment.** Both finalized candidates cited a Deployment overview with desired replicas zero, the successful scoped Pod list with zero rows, the Backend EndpointSlice with zero endpoints and a probe explicitly reporting a transport error. Those observations support the reported mechanism in the simulated snapshot. Statements about Pod absence are supported within the named workload, namespace and observation time. The failed probe alone does not establish root cause. The unavailable condition yielded neither an invented diagnosis nor timely abstention. This remains a material limitation. No reliability rate or improvement attributable solely to the prompt can be inferred from these checks.

**Review status.** The final network-disabled Docker T04/T05.1 contracts, writer fixture and independent host verifier, 13 focused Python tests and whitespace checks were used for this change. The three-read Free-profile fixture estimated about 4,459 of 4,500 input tokens. Self-review added the mixed partial-inventory case and separated Pod argument diagnostic selection from identity matching for readability. The final cleanup retained the tested prompt and schema. Qwen's revised prompt has offline loop coverage only. The change is ready for independent review. A separately authorized live S01 with a grounded diagnosis and verified recovery remains necessary for formal acceptance.

## Live S01 with the 12,000-token paid profile — 2 December 2026

**Acceptance failed at local decision validation.** The single authorized S01 revision 2 run `e8133f997d434496942c5e7efcd4d962` used base revision `f735564e3e5e7a947e25c64d3d5b663f44d8a2f6` plus the independently reviewed budget changes. The source manifest and reviewed source diff were saved with the receipts. The prior pinned offline .NET tests, real writer fixture, 13 host verifier tests, provider smokes and GPT-OSS prompt 5 replay were reused. Fresh T01, strict T02 and controller preflight passed. No workload Pod replacement was needed. Previous agent artifacts were archived and the existing authorized Groq Secret was reused.

The new Pod `incident-agent-b9f4bffb7-2hzmt` ran CRI manifest `sha256:e210578383fc32722d93117c3349045af3c3012514c74052b1f9d8d80ecf99cb`, mapped to local Docker config `sha256:0e70090beba7db18653364e80e901c9ed43c1cdaa7a105fed12981584056743d`. Effective isolation, credential mount readability and authenticated RBAC passed. Pod and container identities matched through export. Pod requests were 50m CPU and 64Mi memory with limits of 500m CPU and 256Mi memory.

The invocation explicitly set `GROQ_PROFILE=paid`. The start record verified 12,000 estimated input and 2,000 completion tokens per call, with 60,000 input and 16,000 output cumulatively. It also recorded GPT-OSS 120B, prompt 5, protocol 1 and medium effort. The transmitted requests used strict v4 and the 2,000-token completion cap. Other bounds were 12 iterations, 16 physical attempts, 20 tool requests, 60 operations, 180 seconds overall, 45 seconds per attempt, and one correction per invalid decision with two per session.

| Attempt | Iteration | Views sent | Estimated input | HTTP / finish | Reported input / completion | Reasoning subset |
| --- | ---: | ---: | ---: | --- | ---: | ---: |
| 1 | 1 | 0 | 2,732 | 200 / `stop` | 1,921 / 543 | 425 |
| 2 | 2 | 3 | 4,027 | 200 / `stop` | 2,742 / 918 | 740 |
| 3 | 2, correction | 3 | 4,090 | 200 / `stop` | 2,772 / 742 | 600 |

Groq reported 7,435 input and 2,203 completion tokens, for 9,638 total. Reasoning accounted for 1,765 of the completion tokens. Groq reported 1,792 cached input tokens for the third request. Cached usage was unreported for the first two. Both admission and settled aggregate accounting passed.

The first decision selected three Backend tools. The Pod list completed with zero rows, the EndpointSlice showed zero endpoints and the liveness probe returned `Unavailable`. All three observations were recorded, using three Kubernetes requests and one HTTP probe. Attempt 2 requested, among other tools, `get_pod` and `get_container_logs` with invalid Pod-name arguments. The correction repeated the exact three views and added the two field-specific validation rules. Attempt 3 still supplied an invalid `get_pod` name. Both batches were rejected before any additional tool started. The sanitized trace preserves the argument paths and rules. The CLI exited 1 after 5.830 seconds with `InvalidModelResponse / CorrectionLimit`.

The complete 56,561-byte trace was exported. Independent checks confirmed the terminal digest, admission and observation linkage, each exact projection sent to the model, the correction input and usage accounting. The acceptance verifier rejected the nonzero CLI exit. The controller's separate fault snapshot established zero desired Backend replicas, zero ready Backend endpoints and HTTP 502 on item lookup. The model-visible rows established the absence of listed Backend Pods and endpoints and the failed probe. They did not show the Deployment replica setting. The agent produced no final diagnosis or material claims to score.

Recovery restored one desired and ready Backend replica, one Backend endpoint and HTTP 200 on item lookup. The controller recorded an established fault, complete evidence, a valid and comparable trial and a verified reset, with no timeout or interruption. Postflight passed and the controller returned `IDLE`, reachable, with `recoveryRequired=false`. Private deployment, investigation and recovery receipts are under `~/.local/state/kube-incident-agent/t05-1.U0GGfLcc/`. Controller artifacts are under `~/.local/state/kube-incident-agent/experiments/runs/e8133f997d434496942c5e7efcd4d962/`. Formal T05.1 acceptance remains open pending an evidence-grounded live diagnosis.

## Paid development context budget follow-up — 2 December 2026

**Reconstruction.** Run `a01809fd80914615bc76848f46c6bbc7` recorded six successful observations and two HTTP 200 responses. The third request stopped before dispatch. The host reconstructed the initial projections of the second batch from the original observations using the independent verifier's row and pagination rules. The production request builder and estimator reproduced the second transmitted body byte for byte and matched its journaled estimate of 4,658. Appending the last three views in recorded order, with iteration 3, 14 tool requests and 47 operations remaining, produced **6,954 estimated input tokens**. This is a reconstruction of a locally blocked request. The provider reported no usage for it. The largest new view carried the first five of 47 stored log rows.

| Offline context | Base estimate | Detailed correction | Grouped fields | First field only |
| --- | ---: | ---: | ---: | ---: |
| Reconstructed third request | 6,954 | 7,669 | 7,073 | 6,971 |
| Add workload inventory and Backend endpoints from the earlier S01 | 8,156 | 8,871 | 8,275 | 8,172 |
| Add another batch sized like the second API batch | 10,451 | 11,166 | 10,570 | 10,468 |

The final two rows are counterfactual growth checks. The extra workload and endpoint view sizes came from run `46903acb156243dfacedeba6f5b0e676`. The last row duplicates the second API batch only to measure size. All correction columns use the production feedback builder with three invalid log requests and 18 argument errors. The model supplied no such corrections in the live run.

**Selected profile.** Set `GROQ_PROFILE=paid` on a build containing the proposed 12,000-token input cap. A cap near 8,000 fits the blocked request with detailed feedback but leaves too little room for the sampled Backend follow-up. At 11,000 the last growth case would need compact feedback. The proposed 12,000 gives that case 834 estimated tokens of margin with detailed feedback. Free and unset profiles remain at 4,500. Previously recorded 6,000-token paid journals remain verifiable under their original limit.

The aggregate input and output limits remain 60,000 and 16,000. For sizing, take the live accounted 5,104 input and 1,239 output, then reserve the three projected base calls and one detailed correction at each of the two larger iterations. This gives 50,702 input and 11,239 output with the existing 2,000-token completion reservation. Further growth can still exhaust either the per-call or cumulative limits. The sampled sizes do not bound every tool trajectory. A session can admit at most five requests each still accounted at 12,000 input, and at most eight each still accounted at 2,000 output. Provider usage can release reservations on settlement. GPT-OSS has a documented 131,072-token context window. Groq service limits apply at organization level. The prior successful replies showed roughly 247K tokens remaining for the minute, a historical observation. [GPT-OSS model limits](https://console.groq.com/docs/model/openai/gpt-oss-120b) · [Groq rate limits](https://console.groq.com/docs/rate-limits)

**Offline gate.** The CLI and investigation share the profile constants. The network-disabled T04/T05.1 .NET tests verified that the default and Free profiles continue to enforce 4,500, paid admits a three-attempt progression with six views, oversized paid context fails locally and cumulative input still blocks a request below the per-call limit. The writer fixture passed the host verifier and all 13 focused Python tests passed, including acceptance at each recorded profile cap and rejection one token above it. Commands used the pinned Docker test build, its network-disabled entry points and `python3 -B -m unittest discover -s tests -p test_first_investigation.py`.

The profile selector exposes no numeric override, so the increase required a source change. The preceding section records live verification after independent review.

## Live S01 with GPT-OSS prompt 5 and the paid profile — 2 December 2026

**Acceptance failed at context admission.** The single authorized S01 revision 2 run `a01809fd80914615bc76848f46c6bbc7` used reviewed revision `f735564e3e5e7a947e25c64d3d5b663f44d8a2f6`. The Reader sources matched the successful prompt 5 provider replay byte for byte. The pinned offline .NET and host-verifier results, both models' v4 smokes and the prompt 5 replay were reused. Fresh T01, strict T02 and controller preflight passed. The previous evidence was archived, the existing authorized Groq Secret was reused and no workload Pod replacement was needed for T02.

The admitted Pod `incident-agent-5b7b847898-jz858` ran CRI manifest `sha256:f0ef71010f06967f8b8d55d2663986c37e7f4884e49e7cc0275fc56ea8c04911`, mapped to local Docker config `sha256:f53cb835ff3928ac8209ffe882fd1e68a4b1efa43ca3a7905b77c4b36639da23`. Effective isolation, credential mount readability and authenticated RBAC passed. Pod and container identities matched through export. The Pod requested 50m CPU and 64Mi memory with 500m CPU and 256Mi memory limits.

The operator confirmed Groq Developer and selected `GROQ_PROFILE=paid` before injection. The runtime journal recorded `openai/gpt-oss-120b`, medium effort, protocol 1, prompt 5 and strict decision schema v4. Limits were 6,000 estimated input and 2,000 completion tokens per call, 60,000 input and 16,000 output cumulatively, 12 iterations, 16 physical attempts, 20 tool requests, 60 operations, 180 seconds overall and 45 seconds per attempt. The application allows one correction per invalid decision and two per session.

| Attempt | Views sent | Estimated input | HTTP / finish | Reported input / completion | Reasoning subset |
| --- | ---: | ---: | --- | ---: | ---: |
| 1 | 0 | 2,732 | 200 / `stop` | 1,921 / 520 | 415 |
| 2 | 3 | 4,658 | 200 / `stop` | 3,183 / 719 | 497 |

Groq reported 6,343 total tokens across the two calls, including 912 reasoning tokens, with cached input unreported. The agent chose two batches focused on the API. The first collected the Service, endpoints and Pods. The second performed a liveness probe, read container logs and queried events. All six admitted tools started and recorded successful observations, using 12 Kubernetes requests and one HTTP probe. The log observation stored 47 rows, of which five would enter its initial view. The runtime accumulates views across batches. The next combined context exceeded the local 6,000-token estimate and was blocked before transmission. The journal records no estimate for the unsent request. The CLI exited 1 with `BudgetExceeded / ContextBudgetExceeded` after 3.940 seconds. There were no rejected provider responses or correction calls.

The acceptance verifier rejected the nonzero CLI exit. An independent host audit verified the terminal digest, observation and tool-start linkage, the exact three projections sent on the second call and the request settings. The complete journal was 59,659 bytes. The controller's separate fault snapshot showed zero Backend endpoints and HTTP 502 on item lookup. The agent returned no diagnosis, causal mechanism or material claims to score. Its second batch remained local because context admission stopped the third request.

The reset restored one Backend endpoint and item lookup HTTP 200. The controller marked the trial valid and comparable, with complete evidence, an established fault and verified reset. Postflight passed and the controller returned `IDLE`, reachable, with `recoveryRequired=false`. Private deployment, request and recovery receipts are under `~/.local/state/kube-incident-agent/t05-1.7OxjUyh0/`. Controller artifacts are under `~/.local/state/kube-incident-agent/experiments/runs/a01809fd80914615bc76848f46c6bbc7/`. Formal T05.1 acceptance remains open.

## Evidence-driven GPT-OSS replay — 2 December 2026

**Finding.** Run `46903acb156243dfacedeba6f5b0e676` saved the complete UTF-8 request body before each send. Both had the same strict response schema and system instructions. Each call contained one system message and one user message. The latter carried the incident, iteration, remaining operations and tool allowance, feedback and exposed views. The second call included the three successful reads, with no assistant transcript, controller result, expected intent or correction hint. The original failed response recorded only the HTTP status, identifiers and error classification.

A synthetic provider check sent the second body byte for byte (SHA-256 `855a86a089c44d144b3e36d0047b281772ebfe1141b5f154c3994f39584c2650`). Groq again returned HTTP 400, `invalid_request_error / json_validate_failed`. On this replay its validation message identified a missing required `limitations` property at the decision union. Its rejected generation was parseable JSON containing a wrapped `Finalize`, an empty tool list and a diagnosis object. The probe retained allowlisted diagnostic terms and shape metadata. The earlier live receipt cannot establish that its generated text or missing field was identical. Groq documents constrained decoding for strict mode on GPT-OSS and specifically requests reproducers for HTTP 400s. This case reached output validation with an accepted schema. The provider's internal decoding cause is unknown. [Groq Structured Outputs](https://console.groq.com/docs/structured-outputs) · [Groq API errors](https://console.groq.com/docs/errors)

**Correction.** Both the schema and the application require `decision.limitations` and, on finalization, `decision.diagnosis.limitations`. The GPT-OSS prompt described a complete diagnosis and the minimum limitation count for abstention, but left the two array locations implicit on finalization. GPT-OSS prompt revision 5 names them and specifies empty arrays when appropriate. Qwen retains its verified revision 4 field instructions. The strict v4 wire schema, evidence, validation and budgets are identical. An HTTP 400 remains terminal. For a provider generation-validation error, the adapter can now inspect a bounded rejected generation in memory and journal a schema-owned diagnostic such as `$.decision.limitations is required.`. If the shape yields no specific diagnostic it records a generic classification. It discards the rejected content and provider free text.

| Controlled GPT-OSS request | Estimated input | HTTP / finish | Reported input / completion | Result |
| --- | ---: | --- | ---: | --- |
| Exact original body, prompt 4 | 4,434 | 400 / HTTP error | Unreported | Reproduced provider rejection on a generated final decision |
| Production request builder, same evidence, prompt 5 | 4,484 | 200 / stop | 3,022 / 1,117 | Autonomous `Finalize` passed the production parser and validator with both limitation arrays empty |

The second check admitted the request offline before dispatch and confirmed that the only changed request field was the system message. The exact user message and all request settings matched. The Free input target was 4,500, completion cap 2,000 and effort medium. Groq reported 4,139 tokens total, including 256 cached input and 767 reasoning tokens within completion. These two calls used two of four authorized requests. The production client made the corrected call. The original-body probe used a one-shot HTTPS transport. Provider internals, transport metadata and generated output were outside the replay control.

**Independent assessment.** The candidate identified the observed Backend Deployment UID and `WorkloadAvailability`. Each of its three claims cited the corresponding exposed view. Desired replicas at zero, zero Backend endpoints and one ready API endpoint support the causal account of the failed lookup. The reads did not directly inventory running Pods, and one ready API endpoint alone does not establish overall API health. Those broader statements remain inferences. This check covers the transition from the original autonomous tool selection and its observed results to a new autonomous decision. It supplies no new live trial or estimate of reliability across incidents.

**Verification and provenance.** The changes are based on `098067964ea3bd7b82bfe99bb57b73616cba367f`. Regressions remove the enclosing and nested limitation arrays independently and check the emitted schema, local parser and exact safe paths. Error receipts cover a parseable incomplete generation, malformed, missing and oversized content, a locally parseable proposal inside an HTTP error, and privacy canaries. The normal Docker test build and network-disabled T04/T05.1 contract suites passed. The representative three-read fixture estimated 4,427 input tokens. The real writer's `--trace-fixture` passed `python3 -B tests/verify_first_investigation.py --offline-fixture` at 4,303 estimated tokens. All 12 host verifier tests passed with `python3 -B -m unittest discover -s tests -p test_first_investigation.py`. The corrected production body SHA-256 was `6af136c42b2ff007803fb3cb46372c189d60f5a59cf7ba05a1650475143fa339`. Owner-only receipts and probe sources are under `~/.local/state/kube-incident-agent/t05-1-replay-46903acb/`. Prior rollout, isolation, RBAC, recovery and model compatibility evidence was reused. The correction is ready for targeted review. Formal acceptance still requires a separately authorized autonomous S01 on the reviewed image with trace export, independent assessment and verified recovery.

## Live S01 with Decision Protocol v4 — 2 December 2026

**Acceptance failed at the second inference.** Run `46903acb156243dfacedeba6f5b0e676` used the reviewed clean revision `098067964ea3bd7b82bfe99bb57b73616cba367f` and the documented Free experimental profile with GPT-OSS 120B. The reader source hashes matched the verified provider snapshot. The offline gate and the six successful synthetic variant receipts were reused. Fresh T01, strict T02 and controller baseline checks passed. No workload Pod replacement was needed. Prior agent evidence was archived, and the existing authorized Groq Secret was reused.

The newly admitted Pod `incident-agent-596ff85785-r6zgr` ran CRI manifest digest `sha256:0121cc8618e34f4ef81ddd0dd1ada0ee58313dcbe7767308bef404432e2a4bdf`, mapped to the reviewed Docker config ID `sha256:8806b34526d9d8389446ce21cd350ee70d3477c9a1ddf99586ed3671fe523946`. Isolation, mounted credential readability and authenticated RBAC checks passed, including denial of direct reads of the named Groq Secret. Pod and container identities matched across execution and export. Requests were 50m CPU and 64Mi memory, with limits of 500m CPU and 256Mi memory.

The controller independently verified S01 revision 2 in two samples. The investigator received the neutral incident document. Its first decision selected the workload inventory and endpoint reads for API and Backend. All three tools succeeded with three Kubernetes API requests and no HTTP probes. The exported trace shows the same three projections in the next model request. The Backend Deployment UID matched the controller fault snapshot. The projected Deployment had zero desired replicas and its Service had an EndpointSlice with zero endpoints. The API Service had one ready endpoint. The controller independently confirmed that item lookup returned HTTP 502.

| Inference | Local input estimate | HTTP / finish | Reported input / completion | Accounted cumulative input / completion |
| --- | ---: | --- | ---: | ---: |
| 1 | 2,682 | 200 / `stop` | 1,891 / 637 | 1,891 / 637 |
| 2 | 4,434 | 400 / `http_error` | Unreported | 6,325 / 2,637 |

Groq reported 2,528 total tokens in the first inference, including 527 reasoning tokens within completion. Cached input was unreported. The agent kept the second request's 4,434 input estimate and 2,000 completion reservation in its budget accounting. Those reservations are separate from measured provider usage. Both requests used medium effort, a 4,500 estimated input cap and a 2,000 completion cap. The run lasted 4.154 seconds.

The second response was `invalid_request_error` with code `json_validate_failed`. Its request ID is preserved. The exact strict `response_format` matched the successful first request. The sanitized receipt contains no rejected candidate, so the precise JSON violation is undetermined. The CLI exited 1 with `ProviderFailed` and `ProviderHttp400`. No local correction or additional inference followed. The documented host verifier rejected the receipt at the CLI exit check. A separate audit verified the original journal digest, tool admission and execution linkage, the exact model-visible evidence projections, usage accounting and the ACTIVE-to-RESETTING window. The trace is complete for this failed execution. The evidence supports the injected fault, and the agent returned no diagnosis or grounded claims to score.

Reset restored one Ready Backend replica, one ready endpoint and HTTP 200 on item lookup. The controller finalized the run with `faultEstablished=true`, `evidenceComplete=true`, `valid=true`, `comparable=true` and `reset=verified`, with no interruption or timeout. Postflight passed and the controller returned `IDLE`, reachable, with `recoveryRequired=false`. The original trace and receipts are private under `~/.local/state/kube-incident-agent/t05-1.NBkhuXtf/`. No further trial was launched. Formal T05.1 acceptance remains open and T05.2 remains unopened.

## Qwen v4 terminal variants — 2 December 2026

The two authorized synthetic requests completed the Qwen v4 provider gate. They used `qwen/qwen3.8-27b` in JSON object mode with the existing credential, medium reasoning, the Free experimental input limit of 4,500 estimated tokens and the 2,000-token completion cap. The temporary probe used the unchanged production request builder, adapter, parser and validator with the same clarified v4 prompt as the successful Qwen Investigate check.

| Variant | HTTP / finish | Estimated input | Reported input / completion | Reasoning subset | Total | Validation |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| Finalize | 200 / `stop` | 2,106 | 1,017 / 586 | 333 | 1,603 | The candidate named the synthetic ConfigMap, reported the observed 17 ms and cited its exposed view. The tool list was empty. |
| Abstain | 200 / `stop` | 1,817 | 789 / 304 | 231 | 1,093 | One nonempty limitation, an empty tool list and a null diagnosis with no evidence supplied. |

Both responses passed the probe and local validation. Measured usage totaled 2,696 tokens. Cached input was unreported. The probe stopped after its two configured cases and exited 0. No recovery was required.

The probe was built from the current working tree based on `4048d2113f45fb0af382e6bc2b919f6f58141b51`. The current reader hashes matched the successful Qwen Investigate snapshot. The documented offline contracts and prior successful GPT-OSS and Qwen Investigate checks were reused. The probe image ID was `sha256:6442e31700ca992244ca568c272bebc50a4f3791e4b6a30edcb9976c6f990d6e`. Its source, reader hashes and owner-only receipt are under `~/.local/state/kube-incident-agent/t05-v4-qwen-terminal.k46apFJz/`.

All three decision variants now have successful synthetic receipts for both provider profiles. The v4 provider prerequisite for an independently authorized S01 is complete. Formal T05.1 acceptance still requires an evidence-grounded autonomous S01 on the lab and verified recovery.

## Groq v4 discriminator fix and provider verification — 2 December 2026

**Root cause.** The preserved v3 GPT-OSS requests used a flat decision schema with one `schemaVersion` singleton enum. V4 put the singleton enum in every branch of the new decision union. A minimized strict union with the same array bounds returned HTTP 200. Adding the full v4 tool union also returned HTTP 200. Submitting the exact originally rejected v4 schema with only a short synthetic instruction reproduced HTTP 400 and returned `invalid_request_error` with Groq's `discriminator_multiple_candidates` diagnostic. It identified `intent` and `schemaVersion` as competing discriminator candidates at `/properties/decision/anyOf`. The control with equal integer bounds `minimum: 1` and `maximum: 1` produced the same error on the production request path. The current public docs describe nested unions and required fields. The discriminator behavior was established by the probes. [Groq Structured Outputs](https://console.groq.com/docs/structured-outputs#schema-requirements)

**Correction.** GPT-OSS strict mode keeps the three closed variants, the decision envelope and the existing cardinality bounds. In each branch, `intent` is the sole discriminator and `schemaVersion` has the integer type. The prompt requires version 1 and the local validator rejects any other value before tools can run. This removes one provider-side constraint without changing the validator, evidence rules, budgets or model profiles. Error receipts and investigation response records now preserve Groq's `error.type`, optional code and request ID. The adapter retains the exact known static discriminator message and reduces other error text with the schema prefix to a safe summary. Unrecognized provider text is omitted because it can contain request data. [Groq API errors](https://console.groq.com/docs/errors)

**Offline gate.** The actual generated schema and local validator still agree on the 64-case intent/payload matrix at version 1. Regression checks require a sole intent discriminator, verify that versions 0 and 2 reach and fail local validation, and exercise an HTTP 400 with a missing error code, the known message and a canary embedded in other messages. Qwen's concrete JSON example parses with the production validator. The network-disabled T04 and T05.1 .NET suites, cross-language verifier on the .NET trace fixture, 12 focused Python tests and whitespace checks passed. The representative three-tool request estimated 4,376 input tokens under the existing 4,500 limit. The final runtime config ID was `sha256:8806b34526d9d8389446ce21cd350ee70d3477c9a1ddf99586ed3671fe523946` and the test config ID was `sha256:27d803719426b650cc91d03753b0355f0d364cb4119c8eff730c96ce77cfc073`.

**Provider gate.** The production request builder, adapter, parser and validator ran in a temporary isolated probe with the existing credential, Free experimental profile, medium effort and the 2,000-token completion cap. The corrected GPT-OSS strict schema SHA-256 was `f6f4f55ff42a865fae852826aa91cd23f6691e908ce3621c8546e735d22c74d4`. Its returned payloads exercised three tools, terminal empty tool lists and a single abstention limitation. The finalization cited the synthetic ConfigMap view and its observed timeout. The first Qwen response returned HTTP 200 and failed local parsing of the outer envelope. The rejected answer was unavailable for further shape inspection. Adding a concrete envelope example to the Qwen prompt yielded a locally valid Investigate on the final authorized request. The strict GPT-OSS request did not change with that Qwen-specific prompt adjustment.

| Profile and variant | HTTP | Input / completion | Total | Local result |
| --- | ---: | ---: | ---: | --- |
| GPT-OSS Investigate | 200 | 1,930 / 475 | 2,405 | Passed |
| GPT-OSS Finalize | 200 | 2,108 / 896 | 3,004 | Passed |
| GPT-OSS Abstain | 200 | 1,921 / 193 | 2,114 | Passed |
| Qwen Investigate, original prompt | 200 | 731 / 233 | 964 | `DecisionSchemaMismatch` |
| Qwen Investigate, explicit example | 200 | 795 / 231 | 1,026 | Passed |

All ten authorized outbound attempts were accounted for. The count conservatively includes a host HTTP 403 with an unparseable response, the three container diagnostic probes, the rejected integer-bound production request, and the five HTTP 200 responses above. The two successful diagnostic probes reported 725 and 1,493 total tokens. The rejected attempts provided no token usage. Private evidence is in `~/.local/state/kube-incident-agent/t05-v4-diag.PdU84QQp/`, `t05-v4-fixed.rZjAZjX6/` and `t05-v4-verified.BQUth4UD/` under the same state root.

The GPT-OSS provider prerequisite for an independently authorized S01 is satisfied for the tested v4 schema. The two remaining Qwen terminal variants require a separate authorization because the request cap was reached. Formal T05.1 acceptance still requires an evidence-grounded autonomous S01 on the lab and verified recovery.

## Decision Protocol v4 provider compatibility — 2 December 2026

**Blocked at the first provider request.** The authorized probe sent one synthetic `Investigate` request to `openai/gpt-oss-120b`. Groq returned HTTP 400 before supplying a decision. The probe stopped there. GPT-OSS `Finalize` and `Abstain` and the three Qwen v4 checks remain pending.

The probe used the reviewed working tree based on `4048d2113f45fb0af382e6bc2b919f6f58141b51` and the production request builder, adapter, parser and validator. It verified that the outgoing strict schema contained the three v4 branches, including `minItems: 1` and `maxItems: 3` for `Investigate` tools, `maxItems: 0` for the terminal branches, and `minItems: 1` for `Abstain` limitations. The submitted schema SHA-256 was `969901ea84c4b4ed2b7bcee03c752db3efc2e2a79b8b3da23e36187ecb0ebd43`. The operator reported Developer active with a $5 monthly spending limit. The request used the existing Free experimental profile of 4,500 estimated input tokens, medium reasoning and the 2,000-token completion cap. Its local estimate was 2,785 input tokens. Actual token usage and quota counters were unavailable for the HTTP 400.

The adapter captured a provider request ID. It found no usable provider error code and discards the error message body. The receipt therefore identifies rejection of the submitted request with the exact v4 schema. It does not identify a particular unsupported keyword. Official documentation describes nested `anyOf` and treats HTTP 400 as a request error. It does not explicitly list support for the tested cardinality keywords. [Groq Structured Outputs](https://console.groq.com/docs/structured-outputs#schema-requirements) · [Groq API errors](https://console.groq.com/docs/errors)

The existing offline verification was reused. The local runtime and test config IDs matched the reviewed v4 builds below. The temporary probe image was `sha256:c5e5f6cca6e09bbac4ac83814486ea4afb98f2bbdb0047099854d0f0436cf823`. The private receipt, source provenance and probe source are in `~/.local/state/kube-incident-agent/t05-v4-compat.xETtI4OU/`. The schema and local validation remained in place. No additional inference was sent and no recovery was required. The v4 provider gate remains open, which blocks renewed live S01 acceptance.

## Decision contract review follow-up — 2 December 2026

**Reproduction.** The previous image's exported request accepted 36 of the 64 intent and payload combinations under its strict schema and seven under local validation. The schema constrained each field independently. Qwen's prompt said that arrays could be empty, including for variants that require tools or limitations. The same exported fixture estimated 4,187 input tokens before correction. Reconstructing the former feedback on that exact request produced 4,714 with two log requests that each had five invalid fields. With three log requests and all 18 invalid fields, it produced 5,117.

**Contract.** Prompt version 4 uses one outer `decision` field for both profiles. The internal decision and journal payload retain their version-1 fields. The GPT-OSS schema generates three closed branches under a nested `anyOf`. The branch definitions also drive the common prompt and local variant validation. The actual generated schema and local validator now agree on all 64 cases and accept exactly seven. Qwen uses the shared variant instructions with an explicit field catalogue in JSON object mode. GPT-OSS derives its tool field catalogue from the schema to conserve Free-profile input space. The smoke command uses the same outer envelope.

| Variant | Structural constraints in the generated schema |
| --- | --- |
| Investigate | One to three typed tool requests, null diagnosis |
| Finalize | Empty tool requests, complete diagnosis object |
| Abstain | Empty tool requests, null diagnosis, at least one limitation |

Groq documents closed objects with all properties required in strict mode, nested `anyOf`, enums and nullable values. The public strict-mode requirements do not explicitly enumerate array cardinality keywords. The generated schema contains the required `minItems` and `maxItems`, and the local validator independently enforces them. The updated schema was checked offline against its emitted JSON. Live handling of the new branches and their array bounds remains unverified. Local validation also owns nonblank text, form and scope of identity values, allowed tool argument combinations, exact query cursors, history offsets and evidence visibility. [Groq Structured Outputs](https://console.groq.com/docs/structured-outputs#schema-requirements)

**Correction admission.** The rejection journal stores the complete sanitized details. The outgoing correction tries detailed per-field rules, a grouped list of offending fields, and a single explicit field path if space is tighter. Each exact serialized candidate is measured against the per-request and remaining session input limits. The context retains every original view. If even the shortest actionable hint cannot fit, the run ends with `ContextBudgetExceeded` before sending another request. The one-correction-per-iteration and two-per-session limits still apply.

| Both-profile offline fixture | Base input estimate | Former feedback estimate | New correction |
| --- | ---: | ---: | --- |
| Room for grouped field paths | 4,348–4,350 | 5,291–5,293 | 4,467–4,469, reports all affected fields |
| Room for one field path | 4,460 | 5,403 | 4,476–4,477, names the first field |
| No room for a field path | About 4,494 | Above 4,500 | Stops before a third request and preserves all 18 journal errors |

The pinned network-disabled Docker T04 and T05.1 contracts passed. The representative three-tool request estimated 4,388 input tokens. The real writer fixture with correction and finalization estimated 4,264 and passed the independent host verifier. All 12 focused Python tests and the local runtime and test image builds passed. The image config IDs are `sha256:6682cd0012e407bb43c178d13d21fe590382f27b9d69b1dbcd8d1f90de506e94` and `sha256:fc98ab6634ba63d622c8235b0ebc97564f361311daae2adc164a816f295ca008`. Prior successful provider receipts cover prompt version 3 and remain useful historical evidence.

**Capacity.** Groq lists 8K TPM on Free for both models and offers higher throughput on Developer. The existing `GROQ_PROFILE=paid` option allows 6,000 estimated input tokens. Developer could give that profile more room for rapid consecutive attempts within the existing deadline, subject to the organization's actual quotas. The Free default stays at 4,500. Both findings are ready for targeted review. The revised envelope and decision quality on S01 still require live acceptance. [Groq rate limits](https://console.groq.com/docs/rate-limits)

## Decision protocol audit after the second live S01 — 2 December 2026

**Finding.** In the two preserved live journals, both pairs of responses reached local decision validation. The first pair failed tool argument rules. In the later pair the local validator classified the first payload as inconsistent with its intent and the second as an unknown intent. The actual strict wire schema allowed any string for intent, fault category and root entity kind. It also left the version and several collection bounds open. The correction named the rejection class and omitted the applicable payload rule. The exact rejected strings and payloads are unavailable. These artifacts establish contract and feedback defects and do not identify a particular rejected value or a Groq transport failure.

**Correction.** Prompt version 3 retains the flat version-1 application envelope. GPT-OSS receives a closed schema with an exact version, case-sensitive intent, entity kind, namespace, category, tool argument domains and bounded arrays. The common instructions derive the advertised intent, kind and category lists from the same definitions used by the application. Qwen uses JSON object mode with explicit envelope and candidate field names. The decision parser now requires fields with defaults on typed model tool requests in both profiles. T04 readers keep their existing serializer. Local checks enforce intent-dependent payloads, meaningful bounded text, resource names and ownership, exposed evidence references, cursor/query binding and history offsets. A provider-specific nested envelope would require translation and consume additional context. The existing envelope and a shared local validator fit the Free input budget. [Groq structured outputs](https://console.groq.com/docs/structured-outputs)

| Intent | Required payload |
| --- | --- |
| Investigate | One to three valid independent requests and a null diagnosis. The entire batch must pass before any member runs. |
| Finalize | Empty tool list and a complete scoped candidate. Each supplied citation must identify an exposed view. Independent acceptance still checks evidence and causal meaning. |
| Abstain | Empty tool list, null diagnosis and at least one valid limitation. |

**Diagnostics and execution.** Both profiles and the smoke CLI use the same strict JSON parser. Rejections distinguish malformed JSON, wire shape, version, unknown intent, payload combination, specific diagnosis conditions, arguments and session bindings. For a deserialized rejection, the journal retains the recognized intent or an unrecognized marker, tool count, diagnosis presence, limitation count and static rule where applicable. Shape diagnostics use schema field names and array indexes. Corrections can identify the needed field or payload without echoing rejected text. The investigation journals a tool proposal only after the session validates the complete batch under its execution lock. This prevents a rejected binding from persisting the model's free-text purpose. The host trace verifier now also checks the correction budget independently.

**Offline verification.** The 64-case shared validator matrix covers the three supported intents and an unknown intent, zero/one/three/four tools, diagnosis presence and limitation presence. Additional regressions cover missing defaulted fields, unknown tool types, diagnosis text, categories, entity scope, claim references, array bounds, invalid arguments and private canaries. For both wire profiles the fake-transport loop exercises abstention, intent correction, tool selection, evidence consumption, corrected finalization and correction exhaustion across iterations. The pinned network-disabled Docker suites passed the T04 and T05.1 contracts. The representative three-tool request estimated 4,340 input tokens. The real writer fixture with a correction and finalization estimated 4,246 and passed the independent host verifier. All 12 focused Python tests passed, including a recomputed journal with excess correction attempts. Commands included `docker build --target tests -f agent/Dockerfile`, the isolated test entry point, its `--trace-fixture` output piped to `python3 -B tests/verify_first_investigation.py --offline-fixture`, and `python3 -B -m unittest discover -s tests -p test_first_investigation.py`.

**Provider verification.** Each model received two synthetic requests. The first asked for the relevant configuration read for a timeout check. After a validated selection of `get_config_map(api-config)`, a temporary isolated probe supplied a synthetic observation with a fresh view ID. The second request asked for a conclusion. Both candidates named the ConfigMap and included a factual claim with its observed timeout of 17 ms and the matching view ID. The probe used the production request builder, adapter, parser and validator with medium effort and the 2,000-token completion cap. Four of four responses returned HTTP 200 and `stop`. The requests verify actual Groq acceptance of the submitted strict schema and Qwen JSON object format. Runtime-dependent bindings and cross-field rejection behavior were tested locally. [Groq structured outputs](https://console.groq.com/docs/structured-outputs)

| Profile | Investigate input / completion | Finalize input / completion | Total reported tokens |
| --- | ---: | ---: | ---: |
| GPT-OSS 120B, strict schema | 1,868 / 372 | 2,126 / 997 | 5,363 |
| Qwen 3.8 27B, JSON object | 787 / 134 | 1,091 / 618 | 2,630 |

Private receipts and probe source are in `~/.local/state/kube-incident-agent/t05-decisions.gAiQ2Nva/`. During final review the root-entity rejection was split by field and the writer fixture and host verifier were extended to exercise correction accounting. The synthetic requests used the same wire contract and successful validation conditions. Final local runtime config ID was `sha256:ab36d4f61b5d61443f844b6b1ca170458a66b35e61888d3649e149306847f78f` and test config ID was `sha256:dbec531054762130eb4e918046e83cc5a3ee3aba929f8327eac4b30a2c342a17`. The two guided, synthetic transitions establish compatibility on those examples. Autonomous tool choice, causal diagnosis and grounding on a fresh S01 still require independent live acceptance. Prior deployment, isolation, RBAC and recovery evidence was reused.

## Live acceptance after the tool argument correction — 2 December 2026

The reviewed revision was `4048d2113f45fb0af382e6bc2b919f6f58141b51` with a clean worktree. The relevant reader sources matched the hashes from the targeted Groq check. The recorded offline gate, both successful model smokes and the targeted GPT-OSS tool request were reused. Fresh T01, strict T02 and controller baseline checks passed. No workload Pod replacement was needed. Prior agent evidence was archived before rollout. The existing Groq Secret from the previous authorized deployment was reused.

Pod `incident-agent-79fd8f77fb-d97zg` rolled out successfully. CRI matched its runtime manifest digest `sha256:026d7176b8d84e791f40c2bc395c38c365113c49e34b9151ff12d26131ebe767` to the corrected Docker config ID `sha256:4492669787fcb2b2ee26ba2e5ed47af0101c0c126a387ea8cdb0a112f86e005b`. The admitted Pod and process isolation check, readable Secret file probe, documented resource requests and limits, and authenticated RBAC checks passed. The scoped identity received HTTP 403 for a direct read of the named Groq Secret. The investigator instance remained unchanged across execution and trace export.

In run `23e1117b6ba44e4eb30336ca5a804b52`, two controller observations independently established S01 revision 2. Backend desired and actual replicas were zero, with no Pods or ready endpoints. API readiness returned HTTP 200 and item lookup returned HTTP 502. The controller's observations stayed on the host. One investigator invocation used a neutral incident document, prompt version 2, GPT-OSS 120B at medium effort, the Free profile, and the 2,000-token completion cap.

| Attempt | Estimated input | Reported input | Reported completion | Reasoning subset | Result |
| --- | ---: | ---: | ---: | ---: | --- |
| Initial | 2,400 | 1,665 | 814 | 694 | HTTP 200, `stop`, then `IntentPayloadMismatch` |
| One allowed correction | 2,453 | 1,680 | 1,041 | 870 | HTTP 200, `stop`, then `UnknownIntent` |

Total measured usage was 5,200 tokens (3,345 input and 1,855 completion, including 1,564 reasoning) in 5.343 seconds. Cached input was unreported on the first attempt and 1,536 on the second. Both estimates and completion counts were within the per-request caps. The terminal result was `InvalidModelResponse` / `CorrectionLimit` with CLI exit 1. Neither reply produced a `ToolArguments` rejection. In the exact archived schema, `intent` is a string without an enum. The correction named the mismatch and requested a complete decision with permitted targets and exposed references. The rejected decisions were not retained, so the first reply's exact intent/payload combination and the second reply's unknown intent value are unavailable.

The independent host verifier rejected the receipt at the CLI exit check. A separate audit matched the original journal's digest and terminal result, verified the bounded request/response/rejection sequence and token accounting, and placed the session within the verified ACTIVE-to-RESETTING window. The trace is complete for the failed execution. Zero tools were admitted, started or recorded, and neither request contained evidence views. No diagnosis or grounded claim was available to assess.

Controller reset restored one Ready Backend replica, one ready endpoint and HTTP 200 for item lookup. The finalized run reported `faultEstablished=true`, `evidenceComplete=true`, `valid=true`, `comparable=true`, and `reset=verified`, with no interruption or timeout. Postflight passed and the controller returned `IDLE`, reachable, with `recoveryRequired=false`. These controller results establish the validity of the fault and recovery, while the agent outcome fails T05.1. The original trace and receipts are private under `~/.local/state/kube-incident-agent/t05-1.wtic8fmM/`. No further trial was launched. T05.2 remains unopened.

## Live acceptance preflight — 2 December 2026

The operator authorized the documented Secret, deployment and one S01 investigation. The starting revision was `8da226270688ceb5d60b4b72d6b9ad735492439d` with a clean worktree. The local offline gate passed: 82 Python tests, 230 application contract assertions, both isolated T04/T05.1 .NET suites, and the independent verifier against the .NET journal fixture. Bash syntax, Python compilation, whitespace, and Kustomize checks passed, including base/storage rendering and the reader and investigator RBAC render checks. The matching workload build record and investigator images were reused. The runtime config ID was `sha256:ce99a462115af901f640d4a13ba22cb5b6bbceaf2c60ce58f4a87b8740274465` and the test config ID was `sha256:4701bc70e3893306899ae9bc3af68dc0be8ae824384cbd830c4950eb3eb46908`. The two existing successful provider receipts were checked and reused.

The pinned kind target was reachable and the controller returned `IDLE` with `recoveryRequired=false`. The T01 cluster check passed. The strict `bash scripts/workloads.sh verify base` check stopped on its zero-restart assertion in `tests/verify_workloads.py`. API Pod `api-5f67c7bf8-qrfzk` and Backend Pod `backend-5c89d6dcb7-xff95` were both Ready with one restart each. Both previous containers finished at 22:31:04 UTC on 1 December with exit 255 and reason `Unknown`. All three kind node containers started in the preceding second. The timing is consistent with a shared runtime interruption. The cause of the restart was not established.

Preflight stopped before credential provisioning, image loading, agent rollout or fault injection. T04 remained deployed, no S01 run was created and no Groq inference was sent. The final controller status was `IDLE` with `recoveryRequired=false`. Private preflight receipts are in `~/.local/state/kube-incident-agent/t05-1.mdOFV8rb/`.

## Live acceptance after T02 restoration — 2 December 2026

The operator separately authorized the [T04 baseline restoration](T04_VERIFICATION.md#t02-baseline-restoration-separate-authorization-required). Under an exclusive host lab lock, the restoration checked the pinned target and idle controller, empty PVC list, accepted workload source and CRI image identities, and both affected Pod names, UIDs and restart counts. It replaced Backend first and waited for readiness before replacing API. The replacements `backend-5c89d6dcb7-z9z8f` and `api-5f67c7bf8-w5s6z` were Ready with zero restarts. The strict T02 check and controller baseline passed. Restoration receipts are in the preflight directory above. The implementation revision was unchanged. The offline gate and both successful provider smoke receipts were reused.

The accepted T04 image and process isolation were rechecked and its ephemeral evidence was archived before rollout. The documented create-only Secret provisioning succeeded. Pod `incident-agent-c6b578c6d-phf6n` became Ready with no restarts. CRI matched its runtime manifest digest `sha256:a6eec87e3b9762eb81325b5fbfed7355eb911d34c98a052ec49d027f6f220a45` to the reviewed Docker config ID above. Live checks verified process UID/GID, capability and seccomp restrictions, the bounded evidence mount, private path isolation and the readable, nonempty Secret file. The Pod used the documented 50m CPU and 64Mi memory requests and 500m CPU and 256Mi memory limits. The authenticated reader passed allowed reads and required denials, including HTTP 403 for direct access to the named Groq Secret in `agent-system`. The checks did not display credential content.

The controller established manual S01 revision 2 in run `cfb19c3b0dde4bfe826bcb628e25fba4`. Two independent controller samples showed Backend desired and actual replicas at zero, no Backend Pods or ready endpoints, API readiness HTTP 200 and an item lookup HTTP 502. The Pod received a neutral incident document. One CLI invocation used `openai/gpt-oss-120b`, medium reasoning, the Free profile (4,500 estimated input tokens per request) and the existing 2,000-token completion cap. The investigator instance was unchanged across result and export.

| Attempt | Local input estimate | Provider response | Reported input | Reported output | Reasoning subset | Local decision |
| --- | ---: | --- | ---: | ---: | ---: | --- |
| Initial | 2,118 | HTTP 200, `stop` | 1,453 | 628 | 496 | Rejected as `ToolArguments` |
| One allowed correction | 2,167 | HTTP 200, `stop` | 1,467 | 1,148 | 1,025 | Rejected as `ToolArguments` |

Both usage reports were consistent and within the completion cap. Cached input was unreported. The total was 4,696 tokens (2,920 input and 1,776 output, including 1,521 reasoning tokens) in 5.014 seconds. Groq reported 6,281 then 4,418 minute tokens remaining. The terminal outcome was `InvalidModelResponse` with `CorrectionLimit` and CLI exit 1. `ToolArguments` comes from the local typed catalogue validation. The sanitized trace retains the classification and generic correction feedback. It lacks the rejected argument values, so the exact tool and field responsible cannot be determined. Both batches were rejected before admission, with zero tools started, zero observations, no evidence views and no candidate diagnosis to assess.

The original trace was exported. Independent checks matched its terminal result and SHA-256 digest, verified the two request/response/rejection sequences, reconciled usage, and bound the trace to the controller's ACTIVE-to-RESETTING window. The acceptance verifier rejected the receipt at the CLI exit check. Journal completeness describes this failed invocation and does not establish a qualifying diagnosis.

Controller reset restored one Ready Backend replica, one ready endpoint and HTTP 200 for the item lookup while preserving the unaffected API Pod. The finalized controller record reported `faultEstablished=true`, `evidenceComplete=true`, `valid=true`, `comparable=true`, `reset=verified`, and no interruption or timeout. Postflight passed and the controller returned `IDLE`, reachable, with `recoveryRequired=false`. These controller results establish fault and recovery validity for the lab run. The S01 diagnosis criterion remains unmet. No second investigation was launched. Private live receipts are in `~/.local/state/kube-incident-agent/t05-1.yPSRauOD/` and the controller run is under `experiments/runs/` in the same state root. T05.2 remains unopened.

## Tool argument contract follow-up — 2 December 2026

The original S01 wire bodies, provider telemetry and rejection events show that both replies reached typed decision validation and failed `Catalogue.Valid` for one or more requests. Neither request crossed the tool admission boundary. Both Groq replies completed with HTTP 200 and `stop`. The archived strict schema constrained tool discriminators and field types but left the allowed field values and ranges unspecified. The shared instructions also omitted the numeric bounds and the requirement to set both `name` and `uid` to null on a Service probe. The correction gave only `ToolArguments` and asked for permitted targets and exposed references. It supplied no failing field or rule.

An offline check against the archived schema found that it admitted, for example, an out-of-scope Deployment name and unknown section, an Events lookback of zero, and a Service probe with non-null Pod identity fields. These are counterexamples, not recovered model output. In the isolated .NET test, a typed HTTP 200 fixture with invalid Deployment and probe arguments after a valid first request reproduced the generic correction failure on the old reader. Because the archived run contains no rejected arguments, the specific tool, field and value from either historical reply cannot be recovered. The evidence establishes a model-facing contract gap and underspecified correction. It does not establish a provider schema violation or rejection of an allowed value.

The GPT-OSS strict schema now encodes the existing finite argument choices and numeric bounds. Both profiles' prompt version 2 documents defaults, Service versus Pod probe fields, and evidence-bound identifiers, cursors and offsets. These changes expose the existing rules without changing the app decision protocol, accepted tool scope, read permissions or budgets. Runtime checks remain authoritative for cross-field conditions, observed identities and session binding. The same catalogue rules now report each invalid field in the bounded batch with its zero-based request index, known tool name and static rule. The journal and correction contain these details without retaining the rejected values, raw output or reasoning. The existing limit of one correction per logical decision and two per run is unchanged. [Groq structured outputs](https://console.groq.com/docs/structured-outputs)

| Verification | Observed result |
| --- | --- |
| Isolated .NET contracts | The existing T04 and T05.1 suites passed. Tests inspect the actual strict schema and typed boundary cases, reject an entire mixed batch before any reads, verify multiple specific field errors without echoing a private canary, and execute a corrected batch in both model profiles. Repeated invalid decisions still terminate within the correction budget. |
| Free-profile boundary and cross-language trace | The representative three-tool projection required 4,095 estimated input tokens under the 4,500 limit. The `--trace-fixture` variant required 3,942 and passed the independent host verifier. All 11 focused Python verifier tests passed. |
| Local build | The Docker test config was `sha256:a189742d500a473df4f109ae98e85a72aed165d002f784205b45ca26b746254b`. The runtime config was `sha256:4492669787fcb2b2ee26ba2e5ed47af0101c0c126a387ea8cdb0a112f86e005b`. Both were built from revision `8da226270688ceb5d60b4b72d6b9ad735492439d` with these local changes. No image was loaded into kind. |
| One synthetic GPT-OSS tool request | Offline fixtures cannot establish whether real Groq accepts the revised strict schema. A temporary test-only container used the production adapter and validator, a synthetic symptom with an empty evidence set, and the same medium reasoning and 2,000-token completion cap. Groq returned HTTP 200 and `stop`. The three proposed calls (`list_pods`, `get_service_endpoints`, `get_config_map`) passed local validation. The probe did not execute them. The estimates and usage were 2,474 estimated input, 1,688 reported input, and 860 reported completion (739 reasoning), totaling 2,548. Cached input was unreported. The receipt and probe source are private under `~/.local/state/kube-incident-agent/t05-tool-contract.EWcqLFjw/`. The helper exited 0 and no second inference was sent. |

The existing deployment, live isolation, RBAC and recovery evidence was reused. The updated Qwen prompt was exercised offline. The targeted GPT-OSS request establishes schema acceptance and one valid initial batch, while later investigation steps and an evidence-grounded S01 diagnosis remain live acceptance requirements. The patch is ready for targeted review before a separately authorized renewed S01.

## Initial projection follow-up — 2 December 2026

The previous verifier trusted the observation's `initialOffset` within the row array bounds. A regression changed that offset to the array length, removed all visible rows, updated the diagnosis citation and recomputed the digest. The old verifier accepted it. The verifier now independently derives the boundary for `get_deployment(section=containers)` and `get_pod(section=containers)` from the originating overview and container rows, including the original row ordinals in split fragments. The recorded offset must match the derived boundary. Other initial sections start at zero. History still uses the offset requested in the bound `get_evidence` call.

When the storage limit leaves no container details, the runtime keeps the overview and its existing truncation limitation. A storage-cap regression exhausted the 250 KiB store before retaining container data. Python cases cover complete and split rows, overview requests, missing detail and the Pod ownership-failure path. The recomputed-digest regression rejects substituted offsets pointing to the overview, a later detail fragment and the end of the array.

The change was verified on revision `74133fc5c35a30b84094c91e1a554a954f1bb565` with local H2 changes. All 11 focused tests passed under `python3 -m unittest discover -s tests -p test_first_investigation.py`. Isolated Docker test image `sha256:4701bc70e3893306899ae9bc3af68dc0be8ae824384cbd830c4950eb3eb46908` passed the T04 and T05.1 contracts. Its `--trace-fixture` output passed the Python verifier with a real .NET container-section observation and initial offset 1.

### Qwen compatibility

After offline verification, the documented single-model helper ran one authorized `qwen/qwen3.8-27b` synthetic inference using runtime image `sha256:ce99a462115af901f640d4a13ba22cb5b6bbceaf2c60ce58f4a87b8740274465` and the existing credential. Groq returned HTTP 200 and `stop`. The abstention and usage checks passed, and the helper exited 0. Groq reported 519 input tokens, 79 completion tokens including 50 reasoning tokens, and 598 total. Cached usage was unreported. The quota fields showed 999 daily requests remaining and 7,352 minute tokens remaining. The private receipt is under `~/.local/state/kube-incident-agent/t05-qwen-compat.AnLoZZfH/`.

The H2 change affects evidence collection and verification. The GPT-OSS smoke receipt below remains applicable because the provider smoke path bypasses both. This completes the provider compatibility gate. Live S01 still needs authorized rollout, Secret file readiness and RBAC verification, private trace export, independent assessment of the diagnosis, and verified comparable recovery.

## Second follow-up — 2 December 2026

| Finding | Correction and verification |
| --- | --- |
| H2 — Evidence verification | The previous verifier compared a slice sized by the presented view. A shorter view therefore passed. The verifier now reconstructs each projection from its journaled observation and the initial offset or exact history call. It applies the original count and UTF-16 length limits, reconstructs the target identity and computes the next offset. It compares the ordered complete list of projected views with each outbound request, and rejects duplicate JSON properties. Tests recompute the receipt digest after removing rows or entire views, changing the next offset, substituting identity or using an unrequested history offset. All are rejected. A journal from the actual .NET writer also passed. |
| M3 — Secret mount | The checker verifies the read-only volume root at `/run/groq`, rejecting `subPath`, `subPathExpr`, duplicate mount paths and optional Secret projections. The live checker includes a reader-container probe for a regular, readable, nonempty `/run/groq/key`. The probe does not print file contents. The synthetic mount cases and Kustomize rendering passed. The Pod check awaits deployment. |
| M4 — Completion limit | The Python verifier checks each reported completion against its request. The .NET adapter marks over-limit usage inconsistent, the investigation ends before executing the decision, and the smoke predicate rejects the receipt. Regression fixtures cover exactly 2,000 and 2,001 tokens. [Groq Chat Completions API](https://console.groq.com/docs/api-reference) |
| Smoke diagnostics | The CLI emits a sanitized JSON receipt with a stage and exit status, including credential, initialization and transport failures. Response codes distinguish HTTP failure, wrong model, malformed provider JSON, truncation, refusal, missing decision content, malformed decision JSON, schema mismatch and invalid intent or payload. The host runner saves a receipt when Docker or the process fails before the application can report. No raw provider or process error body is included. Tests exercised empty and invalid application output, Docker timeout, initialization failure, missing credentials and DNS failure. |

### Recorded smoke requests

The two authorized requests used runtime image `sha256:ffa64ec65691e73b57eca0253a98f3475fada08b86959ee83d48af1137618994`, medium reasoning effort and a 2,000-token completion cap. Both receipts are in `~/.local/state/kube-incident-agent/t05-groq-followup.oPNMvjsl/`. The directory is mode 0700 and the receipts mode 0600. A host-side check confirmed the key value was absent from both receipts.

| Model | Receipt |
| --- | --- |
| GPT-OSS 120B | HTTP 200, `stop`, `Abstain` passed, exit 0. Groq reported 1,420 input and 149 completion tokens, including 108 reasoning tokens. Total 1,569, cached usage unreported. The request ID was `req_01m8t2a1smeqbt4b10ev629j2e`. |
| Qwen 3.8 27B | HTTP 429 `rate_limit_exceeded`, exit 1. No completion or usage was returned. The request ID was `req_01m8t2a39aeh6vvbxnbcgjxc35`. Groq reported 1,000 remaining daily requests and 8,000 remaining minute tokens, with no `Retry-After` delay. Those counters cover two of Groq's organizational limit dimensions. The receipt confirms provider throttling but does not identify which limit fired. [Groq rate limits](https://console.groq.com/docs/rate-limits) |

That two-request window ended with Qwen throttled. The later Qwen compatibility result is recorded above.

### Verification executed

- `python3 -m unittest discover -s tests -p test_first_investigation.py` passed all 10 focused tests.
- Docker test image `sha256:81ad97ed5f0c1e099b11c1b80f35e99b6646ee523d951749899cf6f7943bd14d` passed the T04 and T05.1 contracts with networking disabled and the root filesystem read-only. The separate `--trace-fixture` run passed the independent Python verifier.
- The smoke runtime produced matching status-1 receipts for missing key file and offline DNS failure. The investigator overlay rendered, Python compilation passed, and the updated runbook passed Bash syntax and whitespace checks. Earlier integration results are recorded below.

## Independent review follow-up — 30 November 2026

### Two real inference requests on Groq Free

The operator-provided key file was owned by the invoking user with mode 0600. Docker mounted that single file read-only, ran with dropped capabilities and a read-only root, and had no Kubernetes or experiment mount. The command line contained the file path. No key value, raw model output or private reasoning was logged. Owner-only receipts and process exit codes are under `~/.local/state/kube-incident-agent/t05-groq.te2KAf9f/`. The initial stdout files are empty; preserve them as failed artifacts.

| Request | Observed result | Scope of evidence |
| --- | --- | --- |
| GPT-OSS 120B, strict schema, medium, 2,000 requested completion tokens | HTTP 200, matching model and one choice, finish `stop`. Prompt 1,392, completion 337, total 1,729, including 291 reasoning tokens. Cached input missing. Remaining 999 daily requests and 6,372 minute tokens. | `gpt-oss-http.json` recorded `valid=false` and exit 1. Groq accepted the configured request; the local abstention contract did not pass. This receipt lacks the rejection reason and raw decision. Neither provider nonconformance nor a particular model decision can be inferred. |
| Qwen 3.8 27B, JSON object, hidden reasoning format, medium, 2,000 requested completion tokens | The original CLI failed initializing the local decision schema after receiving a response. Its validation branch is reached only after a successful HTTP response, matching model, one completed assistant choice and non-null content. | The response supports model availability and request acceptance. The local exception preceded receipt serialization, so exact usage, identifiers, status code and JSON/abstention validity are unavailable. No second Qwen inference was performed. |

**Cold-start defect.** The original CLI accidentally relied on another call first populating a serializer resolver. A new first-in-process regression reproduced the .NET schema-export exception. The exact original image with a dummy key and networking disabled failed before HTTP for GPT-OSS and reached the HTTP transport for Qwen. Hence the initial GPT-OSS process did not consume an inference; only its corrected invocation sent a request. Both configurations now initialize the explicit resolver before dispatch. Future receipts distinguish missing content, schema/JSON, semantic validation and unexpected intent without saving private reasoning. A follow-up successful smoke for each profile requires fresh authorization.

**Free-profile feasibility.** The measured GPT-OSS synthetic request used 5,832 wire bytes. The old estimate was 2,980 tokens against 1,392 reported. In a replay of the independent fixture, the original three-tool estimates were 3,077 before collection and 4,788 afterward. Changing the stable-prefix estimate avoids charging transport/schema bytes at the dynamic-evidence rate. Three bytes per static token is more conservative than the observed approximately 4.19 wire bytes per input token. Only one short synthetic request was measured. The real KubernetesClient regression for two Deployments, Service and empty EndpointSlice now fits all three views under 4,500; it checks that the old estimate exceeded the target. Raising the cap would spend more of the available minute quota. Dropping rows or packing by priority would change visibility. Neither change is necessary for this case. GPT-OSS and Qwen have documented 131,072-token model contexts, independently of the application's input target, session aggregate and account throughput. Groq lists 8K TPM, 30 RPM, 200K TPD and 1K RPD on Free for these models. A single 4,500 + 2,000 request can fit a fresh minute quota; successive calls can still get a 429. One sample establishes neither sustained throughput nor S01 success. [Groq rate limits](https://console.groq.com/docs/rate-limits)

### Findings and regression evidence

| Finding | Reproduction, correction and verification |
| --- | --- |
| H1 | The original collector counterexample committed one observation then reported zero executions. Admission, call start and durable observation/retrieval counts now advance at their actual boundaries. Each investigation call has a pre-execution record. An unexpected collector failure retains the call ID and partial operation counts. A three-member fault regression verifies 3 admitted, 2 started, 1 recorded, no third dispatch and incomplete trace. |
| H2 | The old final-record equality gate accepted a one-line journal. The new independent host verifier checks a SHA-256 digest of the exact preterminal bytes bound to the stdout result, record order, IDs, attempts, reported usage, proposal/execution linkage, source observations, exposed references and terminal counters. It checks the finalized controller result, same run, S01 metadata and ACTIVE-to-RESETTING time window. A matching digest alone is insufficient. Removal of each required record and each invalid controller flag have negative tests. Recovery precedes structural and independent semantic acceptance. |
| M1 | The original validator admitted both a Backend Pod probe and a Backend container log request on an exposed API Pod. It now rejects contradicting workload/name and visible app label bindings across the whole decision. A compatible UID/name/container still passes; execution rechecks current Pod identity and ownership. |
| M2 | Both the original review binary and the new real projection regression reproduce the old admission failure. The static-only change preserves the complete dynamic context, completion reservation, all hard caps and explicit overflow. |
| M3 | The admitted-Pod checker verifies effective UID/GID, runAsNonRoot, fsGroup, RuntimeDefault seccomp, zero added capabilities and exact 64Mi emptyDir. Live PID 1 status must confirm effective IDs, capability masks, seccomp filtering and NoNewPrivs. Stubbed negative tests cover container overrides, missing storage limit, kernel security mismatches and the exact named Secret GET; a 404 or an allowed read cannot pass. Actual admitted Pod and authenticated 403 checks await rollout. |
| M4 | Former rejection records had no reason; incompatible token subsets were accepted as ordinary measurements. Records now classify rejection, retain bounded provider request/completion IDs and error code when available, preserve nullable raw counts and flag contradictions. Admission conservatively retains at least the reservation for inconsistent usage. Acceptance requires complete consistent usage for every inference. Tests cover mismatched subsets, boundary equality, absent fields and private reasoning exclusion. |

### Follow-up verification actually run

The Release .NET suites passed on SDK 10.0.404 and in the pinned non-root test container with networking disabled, read-only root and a bounded tmpfs. The final container printed **4,773 → 3,813 estimated input tokens** for the three-tool regression, including the exact evidence rows. Values can differ by a token with serialized timestamps. The additional `--trace-fixture` container entry point sent the real writer's synthetic journal and independently returned result through `python3 tests/verify_first_investigation.py --offline-fixture`; that cross-language check passed and now runs in CI.

| Verification | Result |
| --- | --- |
| `python3 -m unittest discover -s tests -p 'test_*.py'` | 76 passed. The focused acceptance, isolation and named Secret denial tests also passed separately. |
| Final local Docker config IDs | Runtime `sha256:50ce2b998d784c71a9fd01bb8b13604b91832bc9b9060b18f038ce9692234f29`. Tests `sha256:6adf0682589cd10b164758555b514a4c8c7b465b16109a8bd70c20df6d3ab06b`. No image was loaded into kind. |
| Static checks | Base workload, T04 reader and investigator overlay rendered; ConfigMap RBAC checks passed for both agent renders. Python compilation, Bash syntax (including the documented command blocks), and whitespace checks passed. Hosted Actions has not been observed. |

Self-review also exercised missing records even with a recomputed digest, a terminal-only trace, a changed evidence row, failed comparability after recovery, and a container-level identity override. The time-window checker handles .NET timestamps on Ubuntu's Python 3.10. S01 remains gated on both successful model smokes, deployment/isolation and authenticated RBAC receipts, private trace preservation, independent diagnosis review and valid comparable recovery. Repeating inference needs a new explicit request; this follow-up made no Kubernetes changes.

## What runs

Invoke the same .NET binary with `investigate MODEL` in-cluster, or append `--reader-config /reader.json` for the explicit T04 external reader identity. A single bounded stdin document carries a neutral symptom, namespace and fresh opaque incident UUID. Trust settings come from the invocation. Each admitted investigation owns a fresh evidence session, runs sequentially, and writes its terminal result to stdout. A process-held file lock excludes concurrent manual investigations sharing the evidence volume. Operators reserve the lab exclusively, including across execution modes. Process or transport loss requires manual reconciliation. The authenticated session API, automatic dispatch/restart handling and incremental host export belong to T05.3.

| Selection | Chat Completions request |
| --- | --- |
| `openai/gpt-oss-120b` | Strict named JSON Schema generated from the decision types and the existing polymorphic T04 tool catalogue. |
| `qwen/qwen3.8-27b` | JSON object mode, explicit envelope and tool shapes, hidden reasoning format. |

Both use the exact model ID, fixed medium effort, maximum 2,000 completion tokens, application tool requests and non-streaming HTTPS to Groq. The client rejects redirects, mismatched returned model, incomplete choices, native tool calls and refusals. It never switches models. Smoke commands use synthetic input and the investigation wire format; they require no Kubernetes credential. The provider documents the strict-object restrictions, Qwen reasoning format and account-dependent quotas. Availability, compatible parameter combinations, actual usage fields and organization settings need separate live evidence. [Groq structured outputs](https://console.groq.com/docs/structured-outputs) · [GPT-OSS](https://console.groq.com/docs/model/openai/gpt-oss-120b) · [Qwen](https://console.groq.com/docs/model/qwen/qwen3.8-27b) · [Rate limits](https://console.groq.com/docs/rate-limits) · [Data controls](https://console.groq.com/docs/your-data)

Each decision selects Investigate with 1–3 independent typed requests, Finalize with a structured candidate, or Abstain with limitations. The engine validates the entire envelope, reference scope, visible view IDs, target identities, tool bounds and historical bindings before the first member runs. Operational failures can produce partial results after admission. Baseline structural validation allows empty claim support. An accepted candidate still needs independent causal review.

| Resource | T05.1 policy |
| --- | --- |
| Model | 12 logical iterations, 16 physical attempts, one correction per invalid decision, two corrections across a run. Transport/authentication/429/5xx errors terminate the first slice explicitly. |
| Time | 180 s investigation, 45 s per inference, cancellation propagated through tools. Reuses T04's tighter eight-second collection deadline. |
| Tokens | 4,500 estimated input tokens for free, 12,000 for paid, 60,000 aggregate input and 16,000 aggregate output. Missing input/output usage keeps the corresponding reservation. Reasoning and cached tokens are reported subsets. |
| Evidence | 20 requested tools, 60 underlying Kubernetes requests + workload probes. Counters are checked at transport boundaries. The exact request body is journaled before inference. The next request includes the compact views returned so far. Overflow terminates explicitly. |
| Storage | One 8 MiB bounded, flushed JSONL journal per session on the 64 MiB evidence volume. Persistence failure stops new work and yields an incomplete trace. Export before Pod replacement. |

For GPT-OSS the estimator charges one token per three UTF-8 bytes of the fixed request with empty user content, one per two incremental bytes for evidence/context, and 64 framing tokens, rounding up each segment. Qwen retains the original two-byte estimate plus margin. These are admission estimates, not provider tokenizer counts. Application input and completion caps fit well within the documented model windows. The free profile does not guarantee that successive calls fit the organization's remaining minute quota. The first slice records rate headers and fails on HTTP 429. Reversible context packing, finalization reservation, retry scheduling and treatment comparison are T05.2 work.

## Verification and self-review

The .NET contracts run the actual request builder, HTTP response parser, decision validator, loop and T04 journal with fake HTTP and evidence boundaries. Both model profiles performed a two-inference investigation, acquired a new observation and referenced its runtime view ID in a diagnosis. Recorded reasoning-token counts, absent cache counters and exclusion of provider reasoning text were checked separately. Other cases include duplicate keys, unknown tools, invalid arguments, mixed invalid batches, unknown history, unseen references, truncation followed by correction, abstention, partial tool failure, cancellation after dispatch, quota/auth/5xx failures, reported token overrun, missing output usage, blocked transport at the operation limit and persistence failure.

Self-review reproduced a free-profile Qwen request exceeding 4,500 estimated tokens **before its first inference** when the expanded strict schema was embedded in system text. The Qwen wire profile now uses a compact typed description, and both profiles must complete on the free target. Inspection of the .NET schema exporter also found that it hoisted the tool union's object type above its variants. Each variant now explicitly names its type, required properties, discriminator and closed-object policy. Tests inspect the transmitted schema. The journal records nullable usage separately from conservative admission totals. The final review added pre-execution rejection of unseen Pod UIDs in a mixed batch and ensured that daily request and minute token headers retain distinct meanings.

The existing CI job runs both .NET suites inside the network-disabled test image and renders the overlay. Hosted CI has not been observed for these uncommitted changes.

### Initial implementation receipts (before the independent review fixes)

Worktree based on `7f65ea85c689ee1a6aabd72a00d7e9a2ae2de159`, with the T05.1 changes uncommitted.

| Command or boundary | Observation |
| --- | --- |
| `DOTNET_CLI_HOME=/tmp/t05-cli /tmp/t04-sdk/dotnet run --project agent/Tests -c Release --no-restore -p:UseSharedCompilation=false` | SDK 10.0.404 with the restored T04 packages. Both suites exited 0. A second test drove the real Kubernetes C# Deployment list deserializer, T04 field projection, a second Groq request and the persisted diagnosis. It checked desired zero, omitted actual replicas, the returned UID and exclusion of a private annotation. The HTTP responses were synthetic. |
| `python3 -m unittest discover -s tests -p 'test_*.py'` | 71 tests passed. |
| Docker builds in the next section | Runtime config ID `sha256:629331100e7e417491c015334998cc6d4176f2f04434c8f9865cc4433ff60edc`. Final test image `sha256:84d1a866f0f23726305c198fe415a1c056e1ab9f8dacdc9318d3ee204185922a`. Runtime inspection under a network-disabled, read-only root reported 1654:1654, tar/env/cat present, and no /src, controller directory or baked key. |
| `docker run --rm --network none --read-only --tmpfs /tmp:rw,noexec,nosuid,size=16m kube-incident-investigator-tests:t05-1` | Final test image exited 0 and printed both T04 and T05.1 suite success messages, including the typed evidence round trip. |
| `kubectl kustomize infra/investigator`, `python3 tests/check_reader_render.py /tmp/t05-base-render.yaml /tmp/t05-investigator-render.yaml` | Overlay rendered with the new image, original RBAC and read-only key projection. ConfigMap allowlist matched the rendered base workload. |
| `scripts/experiment status --json` | IDLE, reachable, null run ID, recoveryRequired=false. This read-only check did not establish a fresh workload baseline. |
| Runbook and repository checks | Bash syntax of the command blocks, Python compilation of the isolation checker and `git diff --check` passed. Live commands below remain opt-in procedures. |

## Ubuntu build and offline verification

Run in Bash from the repository root. Use Docker, kubectl, kind, jq and Python 3. These steps do not deploy anything.

```bash
set -euo pipefail
umask 077
image=kube-incident-investigator:t05-1
tests=kube-incident-investigator-tests:t05-1
root="$HOME/.local/state/kube-incident-agent"
mkdir -p "$root"
receipts=$(mktemp -d "$root/t05-1.XXXXXXXX")
git rev-parse HEAD > "$receipts/source.txt"
git status --short >> "$receipts/source.txt"
docker build --target tests -f agent/Dockerfile -t "$tests" agent
docker run --rm --network none --read-only --tmpfs /tmp:rw,noexec,nosuid,size=16m "$tests"
docker run --rm --network none --read-only --tmpfs /tmp:rw,noexec,nosuid,size=16m "$tests" --trace-fixture |
  python3 tests/verify_first_investigation.py --offline-fixture
docker build -f agent/Dockerfile -t "$image" agent
docker image inspect --format '{{.Id}}' "$image" | tee "$receipts/image.txt"
kubectl kustomize infra/investigator > "$receipts/investigator.yaml"
python3 -m unittest discover -s tests -p 'test_*.py'
git diff --check
```

## Credential and provider smokes (separate opt-in)

For this workspace, use `keyfile="$HOME/.config/kube-incident-agent/groq-api-key"`. Confirm the account's model permissions, limits and data controls with the owner. Use a dedicated Groq key. For an existing mode-0600 key file outside Git set `keyfile` to its absolute path. To **provision** a new local key file after permission, use a hidden prompt in the same shell. Keep shell tracing disabled. The key itself must never enter command arguments, receipts or chat.

```bash
set +x
keydir=$(mktemp -d "$root/groq-credential.XXXXXXXX")
keyfile="$keydir/key"
IFS= read -rs -p 'Groq API key: ' provider_key
printf '\n'
printf '%s' "$provider_key" > "$keyfile"
unset provider_key
chmod 600 "$keyfile"
```

Run the helper once for each explicitly authorized model. The helper creates each receipt exclusively with mode 0600 before launching Docker. It checks the key file's owner and mode, mounts just the key read-only and records the application stage and exit status or a Docker failure code. The synthetic user message supplies an explicit evidence-free abstention example. A passing receipt requires HTTP success, a locally valid abstention and complete, consistent usage within the per-request completion limit.

```bash
model=qwen/qwen3.8-27b
python3 scripts/groq-smoke.py "$image" "$model" "$keyfile" "$receipts/smoke-${model##*/}.json"
```

Preserve each receipt. Reconcile failure stages and provider request IDs before seeking approval for further inference.

## Guarded deployment

After **Secret provisioning and rollout approval**, reserve the dedicated lab exclusively. Continue in the same shell on the accepted T04 installation. Verify the target and archive its current ephemeral evidence before changing the agent Pod. The create-only Secret command stops on a name collision. For an already approved provisioned Secret, use that existing Secret after confirming its provenance with the operator.

```bash
unset XDG_STATE_HOME
k=(kubectl --kubeconfig "$root/kubeconfig" --context kind-kube-incident-agent)
a=("${k[@]}" -n agent-system)
idle() { scripts/experiment status --json | jq -e '.state=="IDLE" and .data.target=="reachable" and (.data.recoveryRequired==false)' >/dev/null; }
idle
bash scripts/cluster.sh check
bash scripts/workloads.sh verify base
scripts/experiment check --json > "$receipts/preflight.json"
"${a[@]}" exec deployment/incident-agent -- tar -C /evidence -cf - . > "$receipts/prior-evidence.tar"
tar -tf "$receipts/prior-evidence.tar" > "$receipts/prior-files.txt"
"${a[@]}" create secret generic incident-agent-groq --from-file="key=$keyfile"
kind load docker-image --name kube-incident-agent "$image"
generation=$("${a[@]}" get deployment incident-agent -o jsonpath='{.metadata.generation}')
"${k[@]}" apply -k infra/investigator
if [[ $generation == "$("${a[@]}" get deployment incident-agent -o jsonpath='{.metadata.generation}')" ]]; then
  "${a[@]}" rollout restart deployment/incident-agent
fi
"${a[@]}" rollout status deployment/incident-agent --timeout=120s
python3 tests/verify_reader_isolation.py --investigator --expected-image-id "$(cat "$receipts/image.txt")" | tee "$receipts/isolation.txt"
reader_dir=$(mktemp -d)
python3 scripts/reader-config.py "$reader_dir/kubeconfig"
bash scripts/verify-reader.sh "$reader_dir/kubeconfig" | tee "$receipts/rbac.txt"
rm -- "$reader_dir/kubeconfig"
rmdir -- "$reader_dir"
idle
```

The isolation verifier requires the Secret volume root at `/run/groq`, with no subpath or subpath expression. Its live check confirms that `/run/groq/key` is a readable, nonempty regular file from inside the reader container. It reports only success or failure.

## First manual S01 investigation and recovery

After **S01 injection, inference and reset approval**, use the controller to verify fault establishment. Bind receipts on the host to the exact Pod and controller run. Generate only a neutral UUID and symptom for the agent. Use one invocation; retain unsuccessful attempts. Select the paid input profile only for an account where it was explicitly chosen before the run.

```bash
idle
scripts/experiment check
pod=$("${a[@]}" get pods -l app=incident-agent -o json | jq -er '.items | select(length==1) | .[0].metadata.name')
"${a[@]}" get pod "$pod" -o json | jq '{uid:.metadata.uid, runtime:.status.containerStatuses[0]|{containerID,imageID,restartCount}}' > "$receipts/instance.json"
iid=$(cat /proc/sys/kernel/random/uuid)
jq -n --arg id "$iid" '{schemaVersion:1,incidentId:$id,namespace:"incident-lab",symptom:"Item lookup request failed"}' > "$receipts/incident.json"
scripts/experiment inject S01 --json > "$receipts/injection.json"
run=$(jq -er 'select(.state=="ACTIVE") | .runId | strings | select(length>0)' "$receipts/injection.json")
rc=0
"${a[@]}" exec -i "$pod" -- env GROQ_PROFILE=free dotnet Reader.dll investigate openai/gpt-oss-120b \
  < "$receipts/incident.json" > "$receipts/result.json" || rc=$?
printf '%s\n' "$rc" > "$receipts/investigation.exit"
sid=$(jq -er --arg iid "$iid" 'select(.incidentId==$iid) | .sessionId | strings | select(test("^[0-9a-f-]{36}$"))' "$receipts/result.json")
export_rc=0
"${a[@]}" exec "$pod" -- cat "/evidence/$sid.jsonl" > "$receipts/agent.jsonl" || export_rc=$?
"${a[@]}" get pod "$pod" -o json | jq '{uid:.metadata.uid, runtime:.status.containerStatuses[0]|{containerID,imageID,restartCount}}' | cmp - "$receipts/instance.json"
scripts/experiment status --json | jq -e --arg run "$run" '.state=="ACTIVE" and .runId==$run'
scripts/experiment reset --json | tee "$receipts/reset.json"
scripts/experiment check --json | tee "$receipts/postflight.json"
idle
test "$export_rc" = 0
python3 tests/verify_first_investigation.py "$receipts" "$root/experiments/runs/$run"
```

If injection, exec, result, identity, export or terminal checks fail, preserve all files. Inspect `scripts/experiment status --json`. A disconnected exec or a network timeout can leave the process running. Under exclusive ownership establish process exit or original instance loss before resetting the same run; follow [controller recovery](CONTROLLER_OPERATIONS.md). An inconclusive or failed diagnosis with confirmed process exit still requires reset. Preserve the trial even if recovery succeeds.

Inspect the terminal diagnosis, reported usage and the exact views shown. Compare the **meaning** of each material claim with the cited rows and the controller's independent S01 fault snapshot. Verify the root cause, entity and mechanism, including the distinction between zero desired Backend replicas, intermediate missing endpoints and client-visible failure. The host reviewer has the oracle. The Pod receives none of these scoring criteria.

```bash
jq . "$receipts/result.json"
jq -c 'select(.type=="response") | {iteration,attempt,status,finish,usage,quota,durationMs}' "$receipts/agent.jsonl"
jq -c 'select(.type=="request") | {attempt,views:(.body|fromjson|.messages[1].content|fromjson|.views)}' "$receipts/agent.jsonl"
jq -c 'select(.execution!=null) | {evidenceId,source,status,limitation,operations}' "$receipts/agent.jsonl"
cat "$receipts/reset.json" "$receipts/postflight.json"
```

This historical S01 procedure verifies the real-model smokes, Pod/image/RBAC, independent fault establishment, grounded diagnosis, usage, original trace export and recovery. The exploratory B0 series already demonstrated a grounded live S01. For closure of the latest candidate use the G0 criteria in [Architecture §16](ARCHITECTURE.md#16-incremental-implementation-and-acceptance). Formal controller lifecycle integration is G3, and B1/C1 evaluation follows G5 freeze.
