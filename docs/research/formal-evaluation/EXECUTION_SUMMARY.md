# Day 1.15 execution checkpoint

Starting phase: engineering preparation. Starting revision and initial candidate source: `e24f3e8c435d7dc25a6417d966c0da284c365acf`, clean working tree at inspection. The modified candidate has yet to be identified or frozen.

| Work | State | Dependency |
| --- | --- | --- |
| Operator output, runtime inspection, historical analysis | In progress | Baseline contracts and receipts |
| Formal supervisor, Path B and Qwen profile | Pending inspection | Existing lifecycle, verified evidence, profile reservations |
| G5 Sol S02.1 B1 then C1 | Unstarted | Tested Sol candidate, lab preflight, financial reservation |
| G5 Qwen S03.1 B1 then C1 | Unstarted | Tested Qwen candidate, lab preflight, financial reservation |
| Formal Sol 32, Qwen 24, Planner 16 | Unstarted and eligibility pending | Per-configuration G5, prospective freeze and custody |
| Blinded assessment | Pending | Verified formal artifacts and isolated assessor |

Day 1.15 so far has zero assigned-slot reservations, provider POSTs, reported tokens, or estimated expenditure. Local ceilings are USD 9.83 OpenAI and USD 5 Groq, subject to lower verified limits. Prior-day consumption belongs to historical records. No current billing assumption is verified. The assignment specification will be recorded separately from execution status.

The next safe action is to inspect the approved supervisor, provider profile/reserve code, trust binding, layout and historical receipts, then perform offline implementation and verification.

## Preparation and initial live preflight

The existing Sol and Groq key files have owner-only mode. Both approved metadata queries returned HTTP 200 without quota-window headers. Effective balance and independently verified billing remain unknown. Controller status and the independent baseline check passed before deployment preparation. The Day 1.15 release image is `sha256:5ed9c33e579d95cd9191b744d75e6a4823b16dbdfb70747004b4821833c10786`. The Reader test image is `sha256:89c576beb43545bc7ebb1d8a28b06cb2723961def05786e546f56101e9ceeef6`. The offline Reader gate and ten split-Qwen fixtures passed. [Assignments](data/assignments.csv)

The first Sol preparation stopped during manifest rendering, before rollout, injection or inference, because quoting consumed the end-of-line regular-expression anchor. Its artifacts are preserved in private custody at `day115/g5-sol`. The corrected preflight may resume the same two unused assignments using the original candidate and a fresh receipt directory.

## Matched development results and Sol freeze

The Sol pair completed both assigned cycles. B1 produced an admitted ModelFinalized on S02 and C1 produced InvalidFinalDecision after a rejected C1 control proposal and a rejected sufficiency assessment. Both had five confirmed POST responses and verified controller recovery. Groq responded to six Qwen requests across the two S03 G5 cycles, including two HTTP 400 `json_validate_failed` responses with unknown usage. Both Qwen terminal outcomes are ProviderHttp400. Neither session reached the expanded final request. Both recovered and neither had a Planner POST. The [execution ledger](data/execution.csv) records the technical counts and [provider-attempt table](data/provider-attempts.csv) records the usage.

The Sol runtime, rubric, oracle and assignment snapshot were sealed at `day115/formal/sol-freeze.json` before any formal inference. The first core launch stopped in the host rollout adapter. The same pinned deployment was configured, while the CLI's agent-system namespace argument rejected the manifest's incident-lab RBAC objects. The roster remained untouched. The bounded correction applies the same manifest at its declared namespaces and waits for rollout. The original freeze is retained and the corrected runner is pinned separately before any formal dispatch.

Both G5 paired lifecycles and private manifests verified. The current formal runner identity is `1035f4cf54262634ac3efb54af4c5803bfc911ead0ba008c9f76445b09220460`. Sol and Qwen freezes are separately preserved under the formal directory. Qwen's negative development outcomes were kept as generation failures with unknown usage on the error replies. The freeze records the prior supported 16,000-token request and current reserve tests as distinct evidence from the live G5 results. [Freeze record](CONFIGURATION_FREEZE.md)

## Formal execution

The fixed Sol core began through the guarded supervisor. The first matched S02 pair has one technical admission in B1 and one verified CorrectionLimit in C1. Both cycles were independently recovered and sealed. Subsequent outcomes and consumed versus unstarted assignments are recorded in the [execution ledger](data/execution.csv) and [matched pairs](data/pairs.csv). The durable slot status written by the runner remains authoritative during an active cycle. Avoid launching a second runner while its execution lease is held. An existing slot directory without a sealed status requires reconciliation.

Automatic approval review initially rejected a parallel-looking Qwen development invocation while Sol C1 still held an unresolved reservation. The invocation was repeated after both Sol checksums, verified recovery receipts and a fresh IDLE status were available. Review also held the amended Sol core command while the two provider-specific overlay hashes appeared inconsistent. Direct comparison of both freeze records against their own rendered manifests established the intended distinct projections and common release, assembly, source and baseline identities. The same core command then received approval. Neither hold consumed a research slot.

The first blinded snapshot occupies a separate custodian-only directory under `day115/formal`. Its successfully sealed review copy uses an opaque identifier from the fixed roster. The first packaging attempt encountered a seven-place .NET timestamp and used the repository's existing timestamp parser on retry. Packaging dispatched zero POSTs and original artifacts stayed in custody.

The Sol core has 16 verified cycles and 59 confirmed OpenAI POSTs. The eight RQ3 round-one slots have eight confirmed Groq POSTs. All live reserved Planner bodies matched the earlier offline request hashes. The 24-output Sol core and Planner R1 snapshot is sealed at `day115/formal/assessment-82190122ea1e4aa7bf1d486ea78175eb`. The reassessment key remains with the custodian.

Automatic approval review rejected the Qwen core launch because neither assigned G5 session exercised the expanded protected request live. The 24 supplementary assignments remain unchanged and unstarted. The candidate freeze is available for future validation, and no new G5 or formal slot may substitute for either consumed development slot under the current authorization. Sol extension and its round-three Planner assignments continued independently. [Technical results](TECHNICAL_RESULTS.md)


## Final reconciliation after interruption

The existing Sol extension runner completed all 16 remaining cycles and exited successfully across the Codex interruption. Its per-slot manifests, independent journals, quiescence receipts and recovery bindings verified. The execution lease was free on resume. The frozen runner, source manifest and configuration pins match. No prior diagnostic or Planner assignment was rerun.

Planner R3 used seven confirmed Groq POSTs. S02 Path B kept its assigned ReferenceIdentityUnavailable disposition and used zero POSTs. The 15 live R1 and R3 reservations matched the independently prepared offline bodies. All completed and absent assignments are recorded in the [execution ledger](data/execution.csv). The 24 Qwen formal slots remain unstarted under the component-specific scope hold, with no paid validation or replacement runs during continuation.

The dedicated controller was IDLE, reachable and required no recovery at resume. The final T01/T02 baseline check returned the frozen rendered baseline hash. Both supervised block processes and the host Planner exited. These are controller lifecycle and custody results.

The next safe action is independent semantic scoring from the final sealed package. The execution and assessment artifacts, commands and scope boundaries are indexed in the [assessor handoff](ASSESSOR_HANDOFF.md).
