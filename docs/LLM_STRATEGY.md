# LLM Strategy

**Project:** Design and Evaluation of an Agentic AI System for Automated Incident Diagnosis and Safe Remediation  
**Target repository path:** `docs/LLM_STRATEGY.md`  
**Date:** 26 November 2026  
**Status:** Canonical consolidation of confirmed LLM decisions and provisional design guidance; independent-review reconciliation pending.

## 1. Purpose and authority

This document governs LLM selection, interaction principles, provider integration, and the LLM-related requirements for experimental evaluation. It informs Agent Architecture & Design and subsequent Codex tasks; it is not an implementation specification or a final agent architecture. Read it alongside `PROJECT_FRAMING.md`, `ROADMAP.md`, `LITERATURE_EVIDENCE.md`, `TEST_ENVIRONMENT.md`, `TEST_WORKLOADS.md`, `EXPERIMENT_CONTROLLER.md`, and `T03_VERIFICATION.md`. Existing repository contracts and verified implementation take precedence over illustrative interfaces in the strategy discussion.

Decision status is intentional:

- **Approved:** explicitly agreed by the project owner or already established in the canonical project framing.
- **Recommended:** preferred direction from the strategy discussion, subject to architecture review and practical validation.
- **Unverified:** empirical assumption, illustrative parameter, or potential benefit not demonstrated in this project.
- **Open:** decision still required; do not treat it as an implementation requirement.
- **Deferred:** outside the immediate LLM scope; reconsider only with a justified need and available capacity.

**Source limitation:** This consolidation uses the complete available 19–20 November LLM strategy discussion and the canonical project sources. A separate independent critical-review conversation was requested as an additional source but could not be retrieved through project-context or file search. Its conclusions, objections, and any subsequent owner approvals cannot be independently attributed or assumed. Section 10 preserves the unresolved objections actually documented in the available discussion. Reconcile this document against the separate review before claiming that review is incorporated or freezing any disputed design choices.

## 2. Approved model selection and scope

| Role | Model / provider | Decision |
| --- | --- | --- |
| Initial primary model | GPT-OSS 120B / Groq (`openai/gpt-oss-120b`) | Approved initial choice; not a predetermined pilot winner. |
| Genuine alternative | Qwen 3.8 27B / Groq (`qwen/qwen3.8-27b`) | Approved; must be practically selectable and usable for the same diagnostic tasks, not merely a nominal configuration option. |
| Later comparison | GPT-6.2 Sol / OpenAI API (`gpt-6.2-sol`) | Approved for subsequent testing after the Groq open-weight models; full evaluation breadth remains open. |
| Smaller comparison | GPT-OSS 20B / Groq (`openai/gpt-oss-20b`) | Considered as a low-cost pilot comparator; optional, not part of the confirmed primary model set. |
| Jev decision model | TypeSafe AI / hosted decision API | Excluded from the current scope by the owner; benefit is not established. |

Use hosted inference against the local Kubernetes environment; self-hosting these large models is unnecessary for the MVP. Groq Free is a suitable development starting point. The owner accepts upgrading to paid Groq to remove practical quota bottlenecks rather than sacrificing diagnostic quality or experimental integrity. OpenAI API usage is billed separately from ChatGPT Plus; the subscription does not provide an included runtime API allowance under the currently documented credits benefit [P7, P8].

The initial preference for GPT-OSS 120B reflects its agentic/tool-use capabilities, reasoning support, mature Groq availability and low cost. Qwen is a serious competing option because of its engineering, reasoning and instruction-following capabilities, not a fallback assumed to be inferior. GPT-6.2 Sol provides a stronger closed-model reference candidate for testing whether architectural effects transfer beyond the initial backend. Neither relative model ranking nor the magnitude of the quality difference in this testbed has been established.

### Evidence informing selection

- OpenAI's GPT-OSS model card reports high-effort tau-bench Retail scores of 67.8% (120B) and 54.8% (20B), and Airline scores of 49.2% and 38.0% respectively [P1]. These are vendor-reported tool-interaction benchmarks, not Kubernetes incident accuracy. They motivate preferring 120B over 20B for the initial agent, not a prediction of the improvement in this project.
- Qwen's published capabilities and benchmark claims make it a plausible competitor [P3]. General coding, reasoning and tool-use benchmarks are not interchangeable with RCA benchmarks; parameter count alone does not determine suitability.
- Cloud-OpsBench reports that correct localization and fault classification can coexist with incomplete supporting investigations [R8]. ITBench and AIOpsLab demonstrate the difficulty of operational agent evaluation [R3, R9]. The initial discussion also considered ITBench-AA and industrial SRE-agent evaluations as supplementary context; different harnesses, scoring rules and datasets prevent direct comparison or transfer of their percentages to this project.
- No controlled evidence from this project establishes the quality penalty of using Groq open-weight models instead of GPT-6.2 Sol. Test the actual model/provider/harness combination, including factual support, tool behavior, and end-to-end completion.

## 3. Provider capabilities, economics and integration

The following is a documentation snapshot checked on 26 November 2026, not an account-specific entitlement or a frozen benchmark configuration. Recheck availability, model identifiers, feature combinations, deprecation notices, actual quotas and pricing before implementation and formal trials [P2–P6, P9].

| Model | Context / maximum output | Published generation speed | Standard input/output USD per 1M tokens | Reasoning and output support |
| --- | --- | ---: | --- | --- |
| GPT-OSS 120B (Groq) | 131,072 / 65,536 | ~500 tokens/s | $0.15 / $0.60 | Low, medium, high; native tools; strict structured outputs. |
| Qwen 3.8 27B (Groq) | 131,072 / 16,384 | ~450 tokens/s | $0.80 / $4.00 | None, default, low, medium, high; native tools (including parallel tool calls where supported); JSON mode / best-effort structured outputs, not documented strict mode. Preview availability is a risk. |
| GPT-OSS 20B (Groq) | 131,072 / 65,536 | ~1,000 tokens/s | $0.075 / $0.30 | Low, medium, high; native tools; strict structured outputs. |
| GPT-6.2 Sol (OpenAI) | 1,050,000 context; 922,000 maximum input / 128,000 maximum output | Not assumed | $2.00 / $10.00 (short-context Standard) | Reasoning, tool calling and structured outputs; `none` rejected. Responses API is a candidate integration. |

Provider-advertised generation rates are not end-to-end latency guarantees. Measure total model request time, tool execution, retries, rate-limit waiting and complete investigation duration. Model context windows and output limits are ceilings, not recommended prompt sizes. Reasoning tokens consume budget; account for provider-specific token reporting and billing without assuming identical semantics.

Groq publishes Free Plan limits of 30 requests/minute, 1,000 requests/day, 8,000 tokens/minute and 200,000 tokens/day for the two selected models [P5]. Limits apply at organization level; actual account limits and any additional constraints must be checked. The model catalog lists Developer Plan limits of 250,000 TPM and 1,000 RPM for both [P2]. Prompt caching may reduce applicable token consumption; do not rely on cache hits or assume identical accounting between providers. A nominal 131K context does not imply that a Free Plan request of that size is feasible.

For an illustrative investigation consuming 20,000 input and 4,000 billable output tokens (including reasoning where applicable), 100 runs cost approximately $0.54 on paid GPT-OSS 120B, $3.20 on paid Qwen, or $8.00 on GPT-6.2 Sol at the listed standard rates, excluding cache discounts, taxes, extra requests and other charges. At 24,000 combined tokens per run, the 200K daily allowance permits at most eight such complete runs per model per day if all tokens count and no other usage occurs; the minute limit may dominate. Use measured usage for planning. The previously discussed $5–15 reserve is illustrative, not an approved ceiling or guaranteed total.

**Recommended integration:** retain one provider-independent investigation workflow and normalized model request/response semantics, with provider-specific adaptation of model IDs, supported parameters, output mechanisms, token usage and errors. Groq's OpenAI-compatible Chat Completions interface can serve both Groq models; OpenAI Responses API is a later candidate. Exact SDK/client, endpoint choice and interfaces remain architecture decisions. Avoid undocumented equivalence between APIs. Keep credentials outside Git, model inputs and experiment logs; use the existing local secret/configuration conventions. Local infrastructure still requires outbound connectivity for hosted inference.

## 4. Model interaction and prompting strategy

**Approved objective:** the agent should reassess whether available evidence warrants further investigation after each meaningful analytical step, avoiding premature termination while controlling latency and cost. An 80% threshold was proposed as an illustration, not approved as a scientifically justified mandatory cutoff.

**Recommended direction:** one model per investigation, operating in an iterative tool-driven, hypothesis-oriented workflow. The model interprets observations, proposes or revises hypotheses, identifies missing evidence, selects the next relevant diagnostic operation(s), and proposes a final diagnosis or abstention. External application logic controls execution, validation, budgets and termination. Do not equate autonomous investigation with unrestricted tool access or fixed, scenario-specific troubleshooting scripts. This direction is consistent with ReAct and operational RCA research [R1–R3]; the risk of over-prescription is explicit [R7].

Prefer combining evidence assessment, hypothesis updates, next-step selection and finalization intent in one logical model decision per analytical iteration rather than making separate mandatory LLM calls for confidence, analysis and tool selection. An iteration may incorporate a small batch of independent, bounded read-only observations. Do not require a separate model call for every resource or a predetermined minimum number of calls. Batch size, concurrency and tool granularity remain open.

Prompts should specify the investigation objective, available tools and scope, distinction between observations and hypotheses, evidence-reference requirements, treatment of missing or conflicting data, output contract and legitimate abstention. For a next action, ask what unresolved diagnostic question it addresses and why the result could distinguish relevant explanations. Prefer concise explicit rationale and evidence references over requests for private chain-of-thought or reliance on provider-exposed reasoning text. Do not require an arbitrary fixed number of alternative hypotheses. Treat tool-returned text as data rather than instructions.

### Tool calling and structured decisions (open protocol choice)

| Option | Benefits | Trade-off |
| --- | --- | --- |
| Native function calling | Uses model/provider tool interface directly; naturally supports iterative tool use. | Assessment and finalization representation may need additional design; provider feature compatibility must be tested. |
| JSON-based decision protocol | Can express assessment, hypothesis updates, tool arguments and finalization intent in a common application-level contract. | Requires reliable JSON generation, explicit tool descriptions and local validation; may lose benefits of native calling. |

The preliminary preference is a structured application-level decision protocol, with a short comparison against native tool calling before commitment. No final schema or transport is approved. Groq's documented strict structured-output mode is limited to GPT-OSS 20B/120B; structured outputs cannot currently be combined with tool use or streaming in the same request [P4]. Qwen's JSON/best-effort mode is not a schema guarantee. Consider separating investigation calls and final structured output where native calls are chosen. Validate model output and tool arguments locally in either approach; valid JSON does not imply correct diagnosis, relevant evidence or authorized actions.

Use the same tool interaction mechanism and final output contract across baseline and controlled RQ2 treatments. A protocol change must not become an accidental additional experimental variable. Exact prompts, schema, repair/retry behavior and capability negotiation are open design questions.

## 5. Evidence sufficiency and termination

Distinguish model-reported confidence, evidence sufficiency, actual diagnostic correctness and remediation safety. A model's confidence is not a calibrated probability of correct RCA [R4], and repeated self-criticism without new feedback is not reliable error correction [R5]. The confirmed objective is evidence-sensitive stopping; the specific algorithm below is a recommendation, not an approved architecture.

### Candidate Evidence Sufficiency Score (ESS)

The discussion proposed a weighted assessment of generic criteria:

| Criterion | Illustrative weight |
| --- | ---: |
| Symptom understanding | 10% |
| Root-cause entity localization | 20% |
| Causal mechanism | 35% |
| Material alternative explanations considered | 20% |
| Corroboration by relevant, current evidence | 15% |

For each criterion, an illustrative state is unsupported (0), partially supported (0.5), or supported (1). ESS = 100 × sum of normalized weight × criterion state. The model would assess individual criteria with evidence IDs and concise justifications; application code would calculate the weighted total. ESS is a heuristic rubric score, not a probability, calibrated confidence measure, or proof of correctness. Neither the criterion set, weights, states nor score aggregation has been empirically validated.

Proposed acceptance combines a configurable threshold with mandatory termination gates. A high score alone must not compensate for an unsupported causal mechanism, material unresolved contradictions or alternatives, invalid evidence references, or confusion between symptom and cause. The discussion's illustrative hard requirements included supported symptom, localization and causal mechanism. The exact mandatory criteria and handling of applicability are open. Prefer reviewing the leading hypothesis in the light of fresh observations rather than maximizing score; ESS may decrease as hypotheses are contradicted.

Programmatic validation can check provenance, existence, scope, freshness, schema and known factual relationships (e.g., actual selector/label compatibility). It cannot generally determine semantic entailment, relevance or completeness of arbitrary claims. If the same LLM judges these aspects, its errors can propagate into the score. Do not claim that deterministic arithmetic makes the underlying semantic assessment objective or independently verified. Do not encode private scenario-specific expected evidence or fault labels into runtime scoring. Independent post-run evaluation remains the source of correctness judgments.

### Candidate stopping behavior

Continue while material uncertainty is actionable within the available budget. Finalize only a supported candidate meeting the selected policy; otherwise return an explicit inconclusive or incomplete outcome when the investigation cannot progress. A possible outcome vocabulary is `Diagnosed`, `Inconclusive`, `BudgetExceeded`, `NoProgress`, `ExecutionFailed`, and `Cancelled`; names and schema are not frozen. A best-effort hypothesis may accompany a non-success outcome, but must be labelled unconfirmed and must not become an automatically eligible remediation diagnosis.

A separate final semantic validation call using the same model was considered as a selective option, not a mandatory second pass. It would need primary evidence and the ability to reject unsupported claims. Its incremental benefit, cost and correlated-error risk remain unverified. No independent AI judge is required for the runtime workflow.

## 6. Context, evidence and progress management

**Recommended:** distinguish durable observations from compact, mutable investigation state. Preserve complete permitted run artifacts for reproducibility; send only relevant, bounded evidence and the state necessary for the next decision. The proposed logical concepts (`EvidenceStore`, `InvestigationState`, hypothesis registry) are not prescribed classes, storage technologies or services.

- Evidence records should identify the source/tool, target/resource identity, observation time, result/status, bounded actual data, and truncation where relevant. Resource UID, resource version, log time and request correlation may be useful for freshness and attribution. Model interpretations must be distinguishable from observed data. A failed or forbidden read is not evidence that the resource is absent.
- Candidate state contains leading and alternative hypotheses, supporting/refuting evidence references, unresolved questions and recent tool outcomes. Rejected hypotheses may be reopened when the state changes. Avoid retaining speculative conclusions as established facts.
- The proposed context includes stable instructions, incident scope, current state, selected primary evidence, latest observations and budget/gate feedback. Retain access to original evidence so that summaries do not become the sole source of truth. Long context capacity does not ensure effective evidence use [R6]. Start with simple bounded selection rather than vector retrieval or additional summarizer calls.
- Repeated requests with unchanged relevant observations can indicate a stalled loop. Track normalized action identity and meaningful changes, not merely new timestamps or an increasing ESS. Rechecking can be justified by Kubernetes eventual consistency, changed state or freshness needs; do not globally forbid duplicates. Negative evidence or a refuted hypothesis may represent genuine progress even if the score falls.

The validated S01–S04 scenarios have overlapping observable symptoms [internal T03 verification]: API lookup HTTP 502 may arise from scale-to-zero, readiness failure, selector mismatch or wrong upstream hostname. In S03, Ready Pods alone do not establish service routing health. Current Service selector, Pod labels and EndpointSlice observations may discriminate a routing mismatch. This example motivates hypothesis-guided evidence acquisition; it must not become a scenario-specific runtime recipe or an agent-visible answer key.

## 7. Reasoning effort, budgets and reliability

**Open:** optimal reasoning effort is model- and task-dependent. Initial recommendation: pilot fixed `medium` for all three selected models; compare medium/high for GPT-OSS and Sol, and low/medium/high for Qwen as time permits. The same effort label does not guarantee equivalent reasoning compute, latency or token consumption. Higher effort may improve difficult interpretation but cannot replace missing observations. The owner has not chosen final settings.

Adaptive effort was considered for contradictory evidence, ambiguity or stalled progress. Prefer retrieving missing information rather than escalating reasoning merely because a score is low. Defer adaptive effort during the main comparison unless intentionally included and evaluated as a treatment. Automatic cross-model fallback or routing within a trial is not recommended because it obscures model attribution. Keep the selected model fixed per run; changing it creates a new run/configuration, not an invisible retry.

Illustrative starting limits from the discussion (pilot values only): 12 analytical iterations, 20 tool calls, 60K aggregate input tokens, 16K aggregate output/reasoning tokens, 180 seconds wall time, at most two transient API retries, and at most two repeated actions without new information before intervention. These are aggregate run budgets, not per-request limits; reconcile with provider/account quotas and reserve sufficient capacity for final output. No numerical value is mandatory. Exact counting, retry/backoff behavior, no-progress policy, timeouts and budget reservation require architecture definition and measurement.

Handle rate limits (including HTTP 429), temporary provider failures, malformed/truncated output, invalid or unauthorized tool arguments, inaccessible/stale evidence, cancellation and exhausted budgets explicitly. Bound retries within remaining time/tokens and record both attempts and failures. Do not silently substitute models, assume successful tool execution or convert missing observations into factual claims. Infrastructure/API failures should be distinguished from incorrect diagnoses while still being reflected in end-to-end outcomes.

Existing project safety boundaries remain binding: read-only diagnosis, least-privilege Kubernetes access, no arbitrary shell or unrestricted writes, no secrets or private Experiment Controller data in model context, separate predefined remediation action space and deterministic enforcement. An ESS, an LLM validation result or agreement between models is not authorization to mutate infrastructure. Remediation policy and independent recovery verification remain separate from diagnosis [internal framing and controller contracts].

## 8. Research and experimental implications

RQ1 evaluates diagnostic effectiveness; RQ2 compares explicit investigation controls with an otherwise equivalent tool-using baseline; RQ3 evaluates diagnosis-to-remediation validity under deterministic constraints. Model comparison is secondary, not a replacement for the thesis research questions.

**Recommended evaluation sequence:**

1. Run a small engineering/model pilot on validated S01–S04 with the same incident inputs and tools, comparing GPT-OSS 120B and Qwen. GPT-OSS 20B and later Sol comparisons are optional additions to pilot breadth. The previous example of four models × four scenarios × three repeats (48 runs) was illustrative; three repeats are for screening, not a statistically conclusive model ranking. Select the final primary configuration using measured diagnostic/evidence quality, completion, tool reliability and cost, not generic leaderboards.
2. Freeze the main RQ2 configuration and compare baseline versus controlled investigation using the same model, provider, reasoning setting, tool access, permissions, scenarios, output contract and common external resource/safety limits. The baseline must be competent and free to choose tools and stop; it must not be deliberately weakened. Define treatment-specific state, prompting, evidence requirements and termination rules explicitly. Keep shared context/transport choices comparable; if changed as part of the treatment, report the bundle rather than claiming isolation of ESS.
3. Test the later OpenAI reference on equivalent baseline/controlled conditions as feasible. Additional model/provider comparisons assess transferability, not model-independent causal proof. Preserve model, provider and treatment identities in the analysis.
4. If justified and feasible, compare candidate ESS thresholds (70/80/90) and a gates-only treatment. Offline scoring of stored trajectories can screen candidates but cannot reconstruct the changed trajectory caused by earlier or later stopping. Use live trials for behavioral effects. Freeze selected settings before main evaluation; separate tuning observations from confirmatory results and disclose reuse of scenarios. A baseline-versus-controlled comparison establishes only the combined treatment effect; isolating ESS requires an ablation.

Record effective model ID/version or available snapshot, provider, prompt/schema and tool versions, reasoning setting, budgets, configuration, workload/scenario revision, request and token usage, durations, retries, errors, evidence and trajectory, termination reasons, and final structured outputs. Freeze comparable settings and repeat runs; provider updates and stochastic outputs limit exact reproducibility. Use the existing Experiment Controller for independent fault validation, private ground truth and reset; its scenario oracle and expected evidence are never runtime inputs. Follow its single-active-run and comparability contracts. RQ3 retains the separate agent-diagnosis and ground-truth-diagnosis paths.

### Candidate measures

| Dimension | Candidate measures / interpretation |
| --- | --- |
| Diagnostic quality | Root-cause correctness, entity localization, fault-type correctness, evidence-supported diagnosis rate; avoid conflating localization and classification. |
| Factual reliability | Unsupported claim rate; independently assess claims, not just model-generated citations. |
| Termination reliability | Premature finalization attempts, accepted incorrect diagnoses, rejected correct and sufficiently supported candidates, inconclusive outcomes; distinguish attempts from final run outcomes. |
| Efficiency | Tool calls (including repeats/invalid calls), analytical iterations, input/output/reasoning usage, elapsed time, cost, tokens per correct diagnosis. |
| End-to-end and safety | Completion/failure outcomes, action/target validity, policy violations, recovery and no-regression outcomes as defined by existing research framing. |

For selective diagnosis, report coverage (accepted diagnoses / all eligible runs) and selective risk (incorrect accepted diagnoses / accepted diagnoses) together; define zero-denominator handling and report infrastructure failures separately. A high accepted-only accuracy achieved by excessive abstention is not sufficient evidence of improvement. False rejection and premature finalization require an independent operational definition of sufficient support. Self-reported confidence and ESS should not serve as ground truth or primary success measures. Exact denominators, annotation methods, repeat counts, aggregation and statistical analysis remain open.

## 9. Alternatives and deferred capabilities

| Alternative | Disposition and rationale |
| --- | --- |
| Jev as semantic sufficiency gate, hypothesis ranker, routing or action reviewer | Owner rejected for current scope: no demonstrated incremental Kubernetes RCA benefit, correlated evidence errors, new integration/dependency and experimental variable. Low API cost is insufficient justification. Never a replacement for deterministic safety policy. |
| Dedicated LLM critic every iteration / multiple cooperating models | Deferred: additional requests, latency, context and correlated errors; no demonstrated need for the MVP. Selective same-model final validation remains open. |
| Multi-agent decomposition, Tree of Thoughts, exhaustive branching | Deferred: increases complexity and cost; may overconstrain investigation or confound RQ2. |
| Formal Bayesian information gain / calibrated probabilistic causal model | Deferred: reliable priors, likelihoods and calibration data are unavailable. Use targeted uncertainty-reducing diagnostic questions as a heuristic. |
| Automatic model routing, fallback or adaptive reasoning | Deferred for the primary fixed-model experiment; only revisit as a distinct, measured optimization. |
| RAG/vector database, dedicated summarization pipeline, self-hosting, training/fine-tuning | Not required for the initial strategy; additional scope without demonstrated necessity. Fine-tuning is already out of scope in the framing. |
| Larger paid models, additional vendors and GPT-OSS 20B | Optional comparisons only; prioritize the two approved Groq models and later Sol. |

## 10. Unresolved objections and validation register

The following concerns are retained from the accessible discussion and project literature. They must not be represented as findings of the unavailable separate independent review.

| Concern / open decision | Required evidence or resolution |
| --- | --- |
| Model choice may be wrong for RCA despite benchmark advantages. | Compare actual model/provider/harness performance, tool reliability and evidence support on the same pilot conditions. |
| ESS may create false precision; weights and cutoff arbitrary; correlated semantic errors persist. | Compare gates-only and weighted-score approaches if feasible; assess false acceptance/rejection, coverage, cost and score behavior. No calibrated-probability claim without calibration evidence. |
| A hard gate may reject valid diagnoses, especially when telemetry is inaccessible or criteria are inapplicable. | Define material evidence/alternatives and abstention, validate on diverse incidents and incomplete/contradictory inputs; avoid compulsory irrelevant checks. |
| Over-structured workflows may skip decisive evidence or consume budget. | Preserve flexible tool selection and a fair free-form baseline; measure reliability and efficiency in both directions. |
| JSON protocol may underperform native tool calling or fail differently across models. | Spike actual capability combinations, parse/argument validity, retry handling and task success; freeze a fair protocol. |
| Compact context may omit evidence; observations may be stale or truncated. | Validate relevance, recoverability of primary records, freshness rules, repeated reads and cross-resource consistency. |
| Additional self-review or higher reasoning may repeat errors without gaining information. | Evaluate separately against new evidence and measured token/time cost; no mandatory repeated critic. |
| Rate limits, preview model availability, API errors and cost may bias outcomes. | Check account quotas, effective prices and model availability; exercise error paths; record run-level usage and provider failures. |
| Illustrative budget, threshold and effort may not fit real calls. | Measure pilot distributions; select/freeze settings with explicit rationale; do not tune on final results. |
| Evaluation may reward confident guesses or excessive abstention. | Independent evidence annotation, leakage audit, coverage/risk and end-to-end outcomes; separate outcome correctness from grounding. |
| Independent-review objections are not available in the retrieved sources. | Obtain the exact separate review and owner responses; reconcile its verdict and unresolved points without silently promoting recommendations to requirements. |

Do not delay a stable end-to-end MVP or formal evaluation for optional model breadth or elaborate scoring. The immediate design stage should resolve only the LLM interaction and evidence-control choices necessary for the research questions, followed by practical provider/tool and investigation pilots.

## 11. References and evidence boundaries

Provider references below were checked during consolidation on 26 November 2026. Research references were identified in the strategy discussion or existing `LITERATURE_EVIDENCE.md`; use that file for the project's detailed evidence records and verify publication versions before thesis citation. These sources motivate the strategy; none validates this project's proposed ESS or guarantees the selected models' performance.

### Provider documentation

- **[P1]** OpenAI, [GPT-OSS model card](https://openai.com/index/gpt-oss-model-card/) and [benchmark tables](https://deploymentsafety.openai.com/gpt-oss). Model design and comparative tool-use evaluation.
- **[P2]** Groq, [Supported models](https://console.groq.com/docs/models) and [GPT-OSS 120B model details](https://console.groq.com/docs/model/openai/gpt-oss-120b). Availability, capacity, speed and pricing.
- **[P3]** Groq, [Qwen 3.8 27B](https://console.groq.com/docs/model/qwen/qwen3.8-27b). Model capabilities and integration.
- **[P4]** Groq, [Structured outputs](https://console.groq.com/docs/structured-outputs) and [Reasoning](https://console.groq.com/docs/reasoning). Supported modes, compatibility and effort settings.
- **[P5]** Groq, [Rate limits](https://console.groq.com/docs/rate-limits), [account limits](https://console.groq.com/settings/limits). Published versus effective quotas.
- **[P6]** OpenAI, [GPT-6.2 Sol model](https://developers.openai.com/api/docs/models/gpt-6.2-sol) and [API pricing](https://developers.openai.com/api/docs/pricing). Model/API capabilities and standard billing.
- **[P7]** OpenAI Help Center, [Managing billing for ChatGPT and the API platform](https://help.openai.com/en/articles/9039756-managing-billing-for-chatgpt-and-the-api-platform).
- **[P8]** OpenAI Help Center, [API credits benefit for eligible ChatGPT subscriptions](https://help.openai.com/en/articles/20001626-api-credits-benefit-for-eligible-chatgpt-subscriptions).
- **[P9]** Groq, [API reference](https://console.groq.com/docs/api-reference) and [Model deprecation](https://console.groq.com/docs/deprecations). Recheck effective capability and lifecycle contracts.

### Research references

- **[R1]** Yao et al. (2023), [ReAct: Synergizing Reasoning and Acting in Language Models](https://arxiv.org/abs/2210.03629), ICLR. Iterative reasoning and external observations.
- **[R2]** Wang et al. (2024), [RCAgent: Cloud Root Cause Analysis by Autonomous Agents with Tool-Augmented Large Language Models](https://doi.org/10.1145/3627673.3680016), CIKM; project evidence S14. Dynamic acquisition, observation context and evidence production.
- **[R3]** Roy et al. (2024), [Exploring LLM-Based Agents for Root Cause Analysis](https://arxiv.org/abs/2403.04123), FSE companion proceedings; project evidence S15. Factual support and diagnosis correctness are distinct.
- **[R4]** Xiong et al. (2024), [Can LLMs Express Their Uncertainty? An Empirical Evaluation of Confidence Elicitation in LLMs](https://arxiv.org/abs/2306.13063), ICLR. Confidence elicitation and calibration limitations.
- **[R5]** Huang et al. (2024), [Large Language Models Cannot Self-Correct Reasoning Yet](https://arxiv.org/abs/2310.01798), ICLR. Limitations of intrinsic self-correction without external feedback.
- **[R6]** Liu et al. (2024), [Lost in the Middle: How Language Models Use Long Contexts](https://arxiv.org/abs/2307.03172), TACL. Context position and retrieval effectiveness.
- **[R7]** Bi et al. (2026), [Free to Look, Free to Reason: Simple LLM Harnesses Outdiagnose Hand-Crafted Root Cause Analysis Agents](https://arxiv.org/abs/2610.35767), preprint; project evidence S20. Counterevidence to fixed investigation procedures; not proof that all controls hurt.
- **[R8]** [Cloud-OpsBench: A Reproducible Benchmark for Agentic Root Cause Analysis in Cloud Systems](https://arxiv.org/abs/2603.00468) (2026), preprint. Evidence closure and outcome accuracy can diverge; check revision-specific figures.
- **[R9]** Chen et al. (2025), [AIOpsLab](https://proceedings.mlsys.org/paper_files/paper/2025/hash/d1f9e4a9f109b6e8b75ed362736f22ec-Abstract-Conference.html), MLSys; project evidence S16; Jha et al. (2025), [ITBench](https://proceedings.mlr.press/v267/jha25a.html), ICML. Agent evaluation under operational tasks, interaction costs and difficult RCA/mitigation.
- **[R10]** Jiang et al. (2023), [Active Retrieval Augmented Generation](https://arxiv.org/abs/2305.06983), EMNLP. Analogy for selective information acquisition; not direct evidence for Kubernetes stopping criteria.

