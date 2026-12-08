# Day 1.10 Qwen High finalization capacity

The experiment tested whether the Day 1.9 final-only request could complete at a higher output cap. The historical investigation is still classified `InvalidModelResponse / InvalidFinalDecision`. It acquired seven views and exhausted five physical dispatches after two 6,900-token truncations. Its reported total was 19,732 input, 21,796 completion and 17,211 reasoning tokens in 45.267 seconds, with zero Planner POSTs. [Day 1.9 verification](../T05_2_VERIFICATION.md#day-19-targeted-independent-acceptance-and-live-s03-6-december-2026)

## Controlled comparison

The original request was read byte for byte from dispatch five in the verified Day 1.9 export. The decoded journal matched the separately retained session journal, and the independent verifier reproduced its terminal outcome. The export SHA-256 was `c7034ee8a2b4392c0ee5766786ae9acede6206cec0bb4d25abcefdfb5929486c`. Both variants expose the same seven views and restrict the decision to Finalize or Abstain. The body keeps `qwen/qwen3.8-27b`, High effort, hidden reasoning, JSON object output, non-streaming mode and the original implicit sampling settings. The sole byte change replaced `6900` with `16000` in `max_completion_tokens`. Groq documents a 16,384-token maximum for this model. The replay used a 120-second whole-transport deadline (45 seconds in Day 1.9). Local input estimate was 8,020, within the authorized 16,000. [Groq supported models and pricing](https://console.groq.com/docs/models)

| Measure | Day 1.9 dispatch five | Day 1.10 replay |
| --- | --- | --- |
| Exact request SHA-256 | `f6c525363f58eaa52af83144fccaf541c92c76fc47d22e556112993a9a18b552` | `06b315847d1e37b7c37d8ce6bbc5dd922c34e225fdba5e36005ca3e4b3739fdb` |
| HTTP and finish | 200 / `length` | 200 / `stop` |
| Input / completion / reasoning | 5,336 / 6,900 / 4,379 | 5,336 / 12,920 / 11,151 |
| Cached input | 5,120 | Unreported |
| Technical classification | Truncation | Valid `Finalize` |
| Transport duration and estimated cost | 14.638 s | 27.581 s, $0.05595 at uncached list rates before tax |

Groq request ID `req_01m9661zp3ek9sy4pnq78tb3s0`. One dispatch reservation was durably recorded before opening the connection. A single physical POST returned a confirmed response. The run did not retry, correct or submit a Planner request. The private directory `~/.local/state/kube-incident-agent/day110-qwen-capacity-01/` holds both exact requests, the reservation, provider response and receipt. Response SHA-256 `fcc8425c376f3f74ed2b40d8af00f749c7ebada22346fc92e190aad5d5733879`.

## Assessment and implication

The independent structural rules accepted the final-only decision, scope, Service UID, visible references and all five typed assertions. The unblinded semantic assessment credited `incident-lab/Service/backend`, category `ServiceRouting`, and the selector mismatch excluding the Ready Backend Pod from the observed empty EndpointSlice. The projected selector, Pod, EndpointSlice, API 502 and direct Pod 200 support all five material factual claims. The reply described the service path as a likely causal link and limited its health and failure claims to the probes. The alternative about API base URL configuration was weakly argued. The 502 with a successful direct Pod probe cannot distinguish that alternative by itself, and the ConfigMap does not establish effective container configuration. That residual uncertainty does not overturn the grounded selector diagnosis.

The single replay demonstrates successful finalization on supplied historical evidence. Sampling, backend revision, cache state and the transport deadline limit causal attribution to the cap change alone. Autonomous acquisition, reproducibility, live normalized admission and recommendation effectiveness require fresh evidence. The replay remains outside Path A and formal RQ1–RQ3 evaluation.

A subsequent Qwen development candidate can test a 16,000-token cap only for the reserved terminal dispatch, preserve 6,900 for ordinary decisions, and reserve the actual terminal cap before sending or admitting any read. The existing 34,500 aggregate may force an earlier transition after high usage or missing usage. Review that feasibility and the corresponding verifier before authorizing a separate supervised S03 slot. The canonical Qwen budgets retain their Day 1.8 values.
