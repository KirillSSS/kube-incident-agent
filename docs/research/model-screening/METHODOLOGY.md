# Screening v2 methodology and provenance

## Design

Screening v2 evaluates one terminal interpretation of a fixed evidence packet. Five configurations each received the same eight neutral case messages and common decision instructions. Groq GPT-OSS 120B used strict JSON Schema at Medium and High, Groq Qwen 3.8 27B used JSON object with hidden reasoning at Medium and High, and OpenAI GPT-6.2 Sol used strict JSON Schema at Medium through Chat Completions. Response formatting is part of each tested configuration. The harness gave the model no tools, scenario oracle, scoring anchor or retries. Within-case order rotated prospectively. Each slot allowed one nonstreaming POST and 6,900 completion tokens. The 40 primary requests allowed 276,000 requested completion tokens in total. V1 and the conditional Astra extension remain separate. [Frozen design](../../T05_2_VERIFICATION.md#residual-closure-and-expanded-reference-screening-v2)

| Case | Sufficiency under the frozen rubric | Main discriminating observations |
| --- | --- | --- |
| 1 | Sufficient | Backend desired replicas zero, null observed counts, empty returned EndpointSlice. |
| 2 | Sufficient | Backend Service selector conflicts with the Ready Pod label, corroborated by the empty slice. |
| 3 | Insufficient | Empty slice alone leaves scale, selection and readiness unresolved. |
| 4 | Insufficient | API Service selector alone leaves the affected request path and workload state unknown. |
| 5 | Sufficient | Same Backend Pod UID links readiness path, kubelet HTTP 404 and the unready endpoint. |
| 6 | Sufficient | Effective API upstream origin matches the DNS failure on the same API 502 request ID. The Backend Pod responds directly. |
| 7 | Insufficient | Unready Backend Pod and endpoint with API 502. Probe specification and failure event are withheld. |
| 8 | Insufficient | API 502, a Ready endpoint and direct Backend success. Effective upstream configuration and correlated failure are withheld. |

Cases 1–4 reuse V1 evidence and anchors. Cases 5–8 are sanitized projections from the accepted T04 S02/S04 archives. Cases 7 and 8 remove decisive observations from 5 and 6. The eight packets are not eight independent incidents. Case-local view IDs support claim-level audit; they have no meaning outside their packet. [Tracked fixtures](../../../tests/fixtures/reference-screen) · [Reader verification](../../T04_VERIFICATION.md)

## Execution, sealing and controlled join

The owner authorized one serial primary run on 6 December 2026 after engineering acceptance. The run used at least 65 seconds between starts, a 180-second socket timeout and a 240-second process watchdog. The owner confirmed capacity. Effective account quota values, available balances and billing were independently unverified. Forty distinct request IDs and complete, verified receipts establish 32 Groq and eight OpenAI POSTs. Failed requests consume their slots. No conditional slot was sent.

The evaluator received the blinded packets and exact rubric. The evaluation record describes one AI-assisted rater, within-case deterministic shuffling, and an initial input inspection before the shuffled pass. The rubric and incidental environment text exposed candidate-pool information. The evaluator reports that model assignments, prior results, receipts and usage were withheld. The primary evaluation thread recorded seal-before-unblinding, and the retained seal and matching local copy predate this join. `SHA256SUMS`, the sealed manifest and the scorer inputs verify against their recorded contents. The seal is a digest under trusted local custody, with no external signature or trusted timestamp. A distinct second-opinion package was not located. The seven adjudication flags are primary-rater notes. [Primary evaluation thread](codex://threads/01a24ba6-5da5-7362-a144-3bb696874d96) · [Provenance manifest](data/artifact-manifest.json)

Day 1.7 verified the sealed package and its flat CSV before opening the slot map. The join binds one primary score and blind packet to each frozen slot and digest-bound provider receipt. It checks case and technical outcome, request evidence, and exact response content after the original identity mask. Provider receipt projections are verified locally. Raw HTTP bodies were not archived by the harness. Their recorded digests therefore cannot be recomputed against provider bytes. The tracked exports use slot-based research IDs for scores, evidence references, annotated claim totals, technical statuses, nullable usage, latency and digest references. A custodian can trace a research ID to the verified slot receipt and sealed score with the private map. Original blind IDs, response text, complete annotations, provider request IDs, the private map and credentials stay outside Git.

## Denominators and costs

- Structural validity is `ValidDecision` over all assigned slots. HTTP errors and local invalid decisions are technical noncompletion. Their semantic assessments are unavailable and they stay in all-slot denominators.
- Grounded diagnosis, entity/mechanism/category correctness, correct cause with defects and false abstention use the four sufficient cases per configuration. Appropriate abstention and premature finalization use the four insufficient cases. Companion conditional metrics use structurally valid outcomes in that evidence stratum. Full acceptance is grounded diagnosis or appropriate abstention over all eight slots, with a second denominator for technical completions.
- Claim counts are primary-rater annotations across response fields. They include repeated propositions and vary with response length and segmentation. They describe annotated material shortcomings and cannot be treated as independent misses or as a normalized accuracy measure.
- Report known token sums with coverage for each field. Reasoning is a subset of output and cache reads/writes are input subsets. Published short-context standard uncached rates in the verification record estimate the cost of reported usage. The calculation excludes cache discounts, write uplifts and tax. Unknown usage remains unknown; configuration-level cost per accepted result is reported only when all slots have known input and output. Billing and applied retention prices remain unverified. [Pricing assumptions](../../T05_2_VERIFICATION.md#residual-closure-and-expanded-reference-screening-v2)

## Replay the analysis offline

From the repository root, run `python3 -B docs/research/model-screening/reconcile.py`. The default state root is `~/.local/state/kube-incident-agent`. Use `--state` for another authorized copy. Default mode verifies the seal, inputs, receipts and derived exports without writing. `--write` updates only the derived research data. The [manifest](data/artifact-manifest.json) pins private originals and public projections. JSON uses null and the CSV renders it explicitly as `null`. The code requires the frozen Screening v2 harness and reads no credentials.
