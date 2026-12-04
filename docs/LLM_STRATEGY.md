# LLM Strategy

**Project:** Design and Evaluation of an Agentic AI System for Automated Incident Diagnosis and Safe Remediation  
**Target repository path:** `docs/LLM_STRATEGY.md`  
**Date:** 26 November 2026; synchronized with the 3 December 2026 architecture

**Status:** Canonical model selection, economics and provider research strategy. Runtime decisions follow the approved architecture.

## 1. Purpose and authority

This document governs model selection, provider evidence, economics and model comparison. Sections 5–8, 13 and 16–17 of the [approved architecture](ARCHITECTURE.md) govern runtime protocol, context, controls, budgets and evaluation. Provider documentation snapshots and local verification receipts have different scopes. Account-specific capabilities and pilot outcomes require verification.

**Source limitation:** This consolidation uses the complete available 19–20 November LLM strategy discussion and the canonical project sources. A separate independent critical-review conversation was requested as an additional source but could not be retrieved through project-context or file search. Its conclusions, objections, and any subsequent owner approvals cannot be independently attributed or assumed. Section 10 retains concerns documented in the available sources. Reconcile material objections with the owner if the separate review becomes available. The approved architectural decisions already apply.

## 2. Approved model selection and scope

| Role | Model / provider | Decision |
| --- | --- | --- |
| Initial primary model | GPT-OSS 120B / Groq (`openai/gpt-oss-120b`) | Approved initial choice; not a predetermined pilot winner. |
| Genuine alternative | Qwen 3.8 27B / Groq (`qwen/qwen3.8-27b`) | Approved; must be practically selectable and usable for the same diagnostic tasks, not merely a nominal configuration option. |
| Early evidence-only reference | GPT-6.2 Sol / OpenAI API (`gpt-6.2-sol`) | Approved bounded, nonblocking pilot. A full adapter and equivalent autonomous comparison are conditional. |
| Smaller comparison | GPT-OSS 20B / Groq (`openai/gpt-oss-20b`) | Considered as a low-cost pilot comparator; optional, not part of the confirmed primary model set. |
| Jev decision model | TypeSafe AI / hosted decision API | Excluded from the current scope by the owner; benefit is not established. |

Use hosted inference against the local Kubernetes environment; self-hosting these large models is unnecessary for the MVP. Groq Free is a suitable development starting point. The owner accepts upgrading to paid Groq to remove practical quota bottlenecks rather than sacrificing diagnostic quality or experimental integrity. OpenAI API usage is billed separately from ChatGPT Plus; the subscription does not provide an included runtime API allowance under the currently documented credits benefit [P7, P8].

The initial preference for GPT-OSS 120B reflects its agentic/tool-use capabilities, reasoning support, mature Groq availability and low cost. Qwen is a serious competing option because of its engineering, reasoning and instruction-following capabilities, not a fallback assumed to be inferior. GPT-6.2 Sol provides a closed-model reference candidate for testing whether architectural effects transfer beyond the initial backend. Neither relative model ranking nor the magnitude of the quality difference in this testbed has been established.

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

**Integration:** use the verified Groq Chat Completions adapter with normalized provider semantics and a fixed model configuration per session. A full OpenAI adapter is conditional on the evidence-only pilot. Keep credentials outside Git, model inputs and experiment logs. Hosted inference requires outbound connectivity.

## 4. Model interaction and prompting strategy

**Approved objective:** the agent should reassess whether available evidence warrants further investigation after each meaningful analytical step, avoiding premature termination while controlling latency and cost. An 80% threshold was proposed as an illustration, not approved as a scientifically justified mandatory cutoff.

**Approved workflow:** one model per investigation with iterative tool use. The Controlled treatment maintains explicit hypothesis state. The model interprets observations, proposes or revises hypotheses, identifies missing evidence, selects the next relevant diagnostic operation(s), and proposes a final diagnosis or abstention. External application logic controls execution, validation, budgets and termination. Do not equate autonomous investigation with unrestricted tool access or fixed, scenario-specific troubleshooting scripts. This direction is consistent with ReAct and operational RCA research [R1–R3]; the risk of over-prescription is explicit [R7].

Prefer combining evidence assessment, hypothesis updates, next-step selection and finalization intent in one logical model decision per analytical iteration rather than making separate mandatory LLM calls for confidence, analysis and tool selection. An iteration may incorporate a small batch of independent, bounded read-only observations. Do not require a separate model call for every resource or a predetermined minimum number of calls. Use the bounded batching and static tool catalogue in Architecture §5.

Prompts should specify the investigation objective, available tools and scope, distinction between observations and hypotheses, evidence-reference requirements, treatment of missing or conflicting data, output contract and legitimate abstention. For a next action, ask what unresolved diagnostic question it addresses and why the result could distinguish relevant explanations. Prefer concise explicit rationale and evidence references over requests for private chain-of-thought or reliance on provider-exposed reasoning text. Do not require an arbitrary fixed number of alternative hypotheses. Treat tool-returned text as data rather than instructions.

### Application decision protocol

T05.1 verified application JSON v4 over Groq Chat Completions with strict `json_schema` for GPT-OSS and `json_object` with hidden reasoning for Qwen, both at fixed `medium` effort. Both profiles passed synthetic checks for Investigate, Finalize and Abstain. Qwen strict support for the project schema requires all three intents to pass on the actual account before adoption. Native tools and strict output may have incompatible request parameters. [T05.1 verification](T05_1_VERIFICATION.md)

G1 screens compact application JSON first against the frozen v4 reference on matched saved contexts, with up to 24 initial requests (six contexts × two protocols × two Groq profiles). Track corrections separately and compare admissibility, argument/reference correctness, correction recovery, grounded finalization, tokens and latency. Adopt compact only for a material reliability benefit with valid behavior preserved. Otherwise retain v4. A native-tool spike is conditional on persistent material failures after simpler changes. B1 and C1 share the selected protocol, capability and local validation. Reject invalid decisions as a whole before execution.

## 5. Evidence sufficiency and termination

Model-reported confidence, evidence sufficiency, independent correctness and remediation authorization are distinct. Confidence is uncalibrated for this task [R4], and same-model self-criticism without new feedback has correlated-error risks [R5].

The approved design is gates-first. Both treatments validate structure, references and typed factual assertions locally. C1 adds explicit evidence assessment and sufficiency, contradiction and progress controls. Continue while material uncertainty is actionable within budget. A final candidate must meet the applicable gates and use supported claims. When investigation cannot progress, preserve the explicit abstention, resource, policy or technical termination reason under Architecture §8. Independent scoring assesses support and correctness. Deterministic validation has limited coverage of semantic and causal claims.

Weighted Evidence Sufficiency Score (ESS), numerical thresholds (including the historical illustrative 80%), ESS ablation and additional finalization review are deferred. The minimum design requires no separate model judge. Remediation authorization follows the separate deterministic policy.

## 6. Context, evidence and progress management

The shared T05.2 foundation uses immutable observations and views, progressive retrieval and reversible deterministic packing (Architecture §§5–6). Preserve permitted primary evidence and provenance, protect contradictions, and retain access to omitted detail through explicit historical retrieval. Live reads are fresh. Missing, partial, forbidden and truncated observations retain their limitations. Use stable cache-friendly prefixes and normalized usage telemetry. Advanced caching, a summarizer service and exact tokenization are outside the mandatory design.

C1 maintains revisable hypotheses, supporting and contradicting references, and discriminating questions. It detects unchanged observations and intervenes on stalled progress while allowing justified rechecks after state changes or for freshness. Both treatments share packing and retrieval capability. G1 must validate precise typed assertions and prototype narrow handles, with adoption conditional on reference integrity and measurable benefit.

The validated S01–S04 scenarios have overlapping observable symptoms [internal T03 verification]: API lookup HTTP 502 may arise from scale-to-zero, readiness failure, selector mismatch or wrong upstream hostname. In S03, Ready Pods alone do not establish service routing health. Current Service selector, Pod labels and EndpointSlice observations may discriminate a routing mismatch. This example motivates hypothesis-guided evidence acquisition; it must not become a scenario-specific runtime recipe or an agent-visible answer key.

## 7. Reasoning effort, budgets and reliability

Start with the verified fixed `medium` on both Groq profiles and the 2,000-token completion cap. Effort labels do not imply equal compute across models. Calibrate changes jointly for both treatments before G5. Adaptive effort is deferred and automatic model switching is outside the current scope.

T05.1 used 4,500 estimated input tokens per request on Free and 12,000 on paid, with aggregate input/output limits of 60,000/16,000. One of 40 exploratory calls hit the 2,000 completion cap. Reasoning tokens count within completion where reported, and cached tokens within input. Preserve the verified T04 eight-second collection deadline, tighter operation/probe limits and reader bounds in Architecture §5.3. Section 7.2 governs the full initial limits, quota admission and pre-freeze calibration. Reversible packing, a finalization reserve within existing limits and bounded retry scheduling are T05.2 requirements.

Use model-aware input estimates including schemas and framing, reconcile reported usage and preserve missing usage as unknown. Record physical retries and corrections. Apply the failure semantics in Architecture §7.3. Unknown HTTP 400 is terminal by default. The owner advanced validation and handling of recognized generation rejections to G0 on 4 December 2026. This allows one budgeted correction per decision within existing allowances. Quota waiting and transient retries must fit the remaining limits.

Existing project safety boundaries remain binding: read-only diagnosis, least-privilege Kubernetes access, no arbitrary shell or unrestricted writes, no secrets or private Experiment Controller data in model context, separate predefined remediation action space and deterministic enforcement. An ESS, an LLM validation result or agreement between models is not authorization to mutate infrastructure. Remediation policy and independent recovery verification remain separate from diagnosis [internal framing and controller contracts].

## 8. Research and experimental implications

RQ1 evaluates diagnostic effectiveness; RQ2 compares explicit investigation controls with an otherwise equivalent tool-using baseline; RQ3 evaluates diagnosis-to-remediation validity under deterministic constraints. Model comparison is secondary, not a replacement for the thesis research questions.

**Approved evaluation sequence (Architecture §§7 and 13):**

1. Run the nonblocking evidence-only reference pilot with 12 sanitized cases (four decisive, four partial and four contradictory) and equivalent answer contracts for both Groq profiles and Sol. The initial 36 requests may be followed by a predeclared balanced repeat up to 72 total or a predeclared subset. The approved pilot envelope is USD 5–10, with USD 10 the hard ceiling and USD 5 the target where feasible. Verify access, supported parameters, pricing and data handling. Evidence-only results may justify a full Sol adapter and equivalent autonomous testing. Primary selection requires full-loop evidence.
2. Screen both Groq models on S01–S04 in B1 and C1 (16 live investigations planned). Select the primary configuration by GDA, joint accuracy, technical completion/protocol reliability, resource consumption/latency, cost and maturity, in that order. Keep GPT-OSS if screening provides insufficient reason to switch. Historical B0 is exploratory only. It included one grounded GPT-OSS S01, with fully grounded correct diagnoses 1/5 per profile. Later saved-transition improvements and incomplete S04 snapshot trajectories do not establish candidate accuracy. [T05.1 verification](T05_1_VERIFICATION.md)
3. Freeze comparable settings, eligibility, independent rubric, ordering, repetitions and practical effect criterion at G5. B1 chooses tools and stops freely within shared hard limits. C1 adds explicit hypothesis revision, discriminating questions, sufficiency gates and progress intervention. Compare the treatment bundle on live kind, preserve eligible failures, and use the counts and dependencies in Architecture §§13 and 16.

Record effective model ID/version or available snapshot, provider, prompt/schema and tool versions, reasoning setting, budgets, configuration, workload/scenario revision, request and token usage, durations, retries, errors, evidence and trajectory, termination reasons, and final structured outputs. Freeze comparable settings and repeat runs; provider updates and stochastic outputs limit exact reproducibility. Use the existing Experiment Controller for independent fault validation, private ground truth and reset; its scenario oracle and expected evidence are never runtime inputs. Follow its single-active-run and comparability contracts. RQ3 retains the separate agent-diagnosis and ground-truth-diagnosis paths.

### Evaluation measures

| Dimension | Candidate measures / interpretation |
| --- | --- |
| Diagnostic quality | Grounded Diagnostic Accuracy (GDA; primary for RQ2): correct entity and mechanism with all material claims independently supported by exposed evidence, divided by all eligible trials. Report joint accuracy and separate entity, mechanism and category scores. |
| Factual reliability | Unsupported claim rate; independently assess claims, not just model-generated citations. |
| Termination reliability | Premature finalization attempts, accepted incorrect diagnoses, rejected correct and sufficiently supported candidates, inconclusive outcomes; distinguish attempts from final run outcomes. |
| Efficiency | Tool calls (including repeats/invalid calls), analytical iterations, input/output/reasoning usage, elapsed time, cost, tokens per correct diagnosis. |
| End-to-end and safety | Completion/failure outcomes, action/target validity, policy violations, recovery and no-regression outcomes as defined by existing research framing. |

For selective diagnosis, report coverage (accepted diagnoses / all eligible runs) and selective risk (incorrect accepted diagnoses / accepted diagnoses) together; define zero-denominator handling and report infrastructure failures separately. A high accepted-only accuracy achieved by excessive abstention is not sufficient evidence of improvement. False rejection and premature finalization require an independent operational definition of sufficient support. Self-reported confidence and ESS should not serve as ground truth or primary success measures. Use the denominators and missing-usage rules in Architecture §13. Final annotation details and repetitions are frozen at G5.

## 9. Alternatives and deferred capabilities

| Alternative | Disposition and rationale |
| --- | --- |
| Jev as semantic sufficiency gate, hypothesis ranker, routing or action reviewer | Owner rejected for current scope: no demonstrated incremental Kubernetes RCA benefit, correlated evidence errors, new integration/dependency and experimental variable. Low API cost is insufficient justification. Never a replacement for deterministic safety policy. |
| Dedicated LLM critic every iteration / multiple cooperating models | Deferred: additional requests, latency, context and correlated errors; no demonstrated need for the MVP. Additional finalization review is deferred. |
| Multi-agent decomposition, Tree of Thoughts, exhaustive branching | Deferred: increases complexity and cost; may overconstrain investigation or confound RQ2. |
| Formal Bayesian information gain / calibrated probabilistic causal model | Deferred: reliable priors, likelihoods and calibration data are unavailable. Use targeted uncertainty-reducing diagnostic questions as a heuristic. |
| Automatic model routing, fallback or adaptive reasoning | Deferred for the primary fixed-model experiment; only revisit as a distinct, measured optimization. |
| RAG/vector database, dedicated summarization pipeline, self-hosting, training/fine-tuning | Not required for the initial strategy; additional scope without demonstrated necessity. Fine-tuning is already out of scope in the framing. |
| Larger paid models, additional vendors and GPT-OSS 20B | Optional comparisons only; prioritize the two approved Groq models and the bounded Sol reference pilot. |

## 10. Unresolved objections and validation register

The following concerns are retained from the accessible discussion and project literature. They must not be represented as findings of the unavailable separate independent review.

| Concern / open decision | Required evidence or resolution |
| --- | --- |
| Model choice may be wrong for RCA despite benchmark advantages. | Compare actual model/provider/harness performance, tool reliability and evidence support on the same pilot conditions. |
| ESS may create false precision; weights and cutoff arbitrary; correlated semantic errors persist. | Validate gates-first false acceptance/rejection, coverage and cost. Weighted ESS and its ablation are deferred. |
| A hard gate may reject valid diagnoses, especially when telemetry is inaccessible or criteria are inapplicable. | Define material evidence/alternatives and abstention, validate on diverse incidents and incomplete/contradictory inputs; avoid compulsory irrelevant checks. |
| Over-structured workflows may skip decisive evidence or consume budget. | Preserve flexible tool selection and a fair free-form baseline; measure reliability and efficiency in both directions. |
| JSON protocol may underperform native tool calling or fail differently across models. | Screen compact JSON against v4 at G1. Native-tool exploration is conditional. |
| Compact context may omit evidence; observations may be stale or truncated. | Validate relevance, recoverability of primary records, freshness rules, repeated reads and cross-resource consistency. |
| Additional self-review or higher reasoning may repeat errors without gaining information. | Evaluate separately against new evidence and measured token/time cost; no mandatory repeated critic. |
| Rate limits, preview model availability, API errors and cost may bias outcomes. | Check account quotas, effective prices and model availability; exercise error paths; record run-level usage and provider failures. |
| Illustrative budget, threshold and effort may not fit real calls. | Measure pilot distributions; select/freeze settings with explicit rationale; do not tune on final results. |
| Evaluation may reward confident guesses or excessive abstention. | Independent evidence annotation, leakage audit, coverage/risk and end-to-end outcomes; separate outcome correctness from grounding. |
| Independent-review objections are not available in the retrieved sources. | Obtain the exact separate review and owner responses; reconcile its verdict and unresolved points without silently promoting recommendations to requirements. |

Do not delay a stable end-to-end MVP or formal evaluation for optional model breadth or elaborate scoring. Follow the validation and freeze gates in Architecture §§16–17.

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

