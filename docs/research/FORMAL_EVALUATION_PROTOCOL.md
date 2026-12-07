# Proposed G5 freeze and G6 trial protocol

The proposal needs prospective owner acceptance. Day 1.14 and the preceding screening, live development, replays and fixture checks contribute zero formal trials. RQ1 measures diagnosis on controlled incidents. RQ2 compares the B1 and C1 investigation-control bundles. RQ3 evaluates advisory recommendations under deterministic policy. [Research questions](../PROJECT_FRAMING.md#4-preliminary-research-questions) · [Approved evaluation rules](../ARCHITECTURE.md#13-experimental-treatments-and-bounded-evaluation)

## Trial matrix

| Purpose | Design | Assigned sessions | Maximum inference POSTs | Upper cost estimate |
| --- | --- | ---: | ---: | ---: |
| G5 matched development check | S02 revision 1, one Sol B1 and one Sol C1, in that order | 2 | 10 OpenAI | $1.290 |
| G6 RQ1/RQ2 | S01–S04 × B1/C1 × two independent cycles | 16 | 80 OpenAI | $10.320 |
| G6 RQ3 | S01–S04 × Path A/Path B × one matched packet pair | 8 | 8 Groq | $0.176 |
| G6 total | 16 lab diagnoses and eight host Planner slots | 24 | 88 | $10.496 |
| G5 and G6 total | One matched development pair plus the formal matrix | 26 | 98 | $11.786 |

Use the Day 1.14 estimate of $0.645 per Sol session and $0.022 per Planner slot, using short-context Standard list rates before tax and the more expensive cache-write assumption. The G6 diagnostic maximum covers 960 diagnostic operations under the shared 60-operation ceiling. Controller, preflight and export operations are separate. A missing Path A diagnosis uses its assigned slot and incurs zero Planner POSTs. Report actual reservations, delivery uncertainty, usage and billed-price assumptions separately. [OpenAI Standard pricing](https://developers.openai.com/api/docs/pricing) · [Groq supported models and pricing](https://console.groq.com/docs/models)

The reduced plan keeps all four mechanisms, both treatments, and one repetition in each treatment order per scenario. Eight observations per diagnostic arm yield 12.5 percentage-point pooled resolution. Each scenario contributes one Path A/B pair, yielding 25 percentage-point resolution per path. Use paired counts and descriptive effects with the four scenarios as clusters. Report per-scenario outcomes and discordant pairs. The sample supports a limited comparison on these faults and has weak precision for generalizing to new incidents or estimating rare policy errors. The previous targets of 16 screening, 40 main and 16 recommendation trials remain historical planning targets. The current schedule favors keeping both comparisons and preserving review time. [Original and contingency designs](../ARCHITECTURE.md#132-freeze-and-sample-plan-eval)

Sol Medium is the proposed primary diagnostic configuration based on actual provider compatibility and two grounded autonomous demonstrations. Qwen High remains a development reference. Its evidence-only performance and live finalization failures inform the engineering choice. Screening v2 used pre-collected inputs, one terminal decision per slot, and configuration-specific serving and response formats. Its single-rater scoring, familiar cases and small sample limit ranking and generalization. The reduced matched pre-freeze check exercises both envelopes in the actual deployment at the primary profile. It tests eligibility, transport, limits and custody, with semantic outcomes retained as development evidence. Acceptance of that reduced screening plan belongs to G5. [Screening methods](model-screening/METHODOLOGY.md) · [Selection and limitations](model-screening/MODEL_SELECTION.md)

## Order, matched inputs and custody

| Round | Block 1 | Block 2 | Block 3 | Block 4 |
| --- | --- | --- | --- | --- |
| 1 | S02 B1 → C1 | S04 C1 → B1 | S01 B1 → C1 | S03 C1 → B1 |
| 2 | S03 B1 → C1 | S01 C1 → B1 | S04 B1 → C1 | S02 C1 → B1 |

Each arrow joins two independent controller inject/verify/reset cycles. Start each session from the verified canonical baseline, with the same workload version, neutral symptom, namespace, tools and RBAC. Fresh opaque incident IDs and resource identities are recorded per cycle. The model receives no schedule, scenario label, expected mechanism or recovery oracle. Record paired conditions, cache usage and order. The treatment changes only its existing controls and associated wire schema.

Preassign each RQ3 pair to the **round 1 B1** slot from its scenario. Run the host Planner after diagnosis-only collection from preserved fault-window artifacts. Run pairs in scenario order S01, S02, S03, S04, with A then B for S01 and S03 and B then A for S02 and S04. Both receive the same incident and ordered evidence views, capped and verified by the shared packet builder. Path A uses the original technically admitted diagnosis, including any subsequently scored semantic error. Path B uses independent normalized controller ground truth with the same root-entity identity contract. Only diagnosis-derived fields may differ. Do not add controller samples, labels, expected actions, repair advice or post-reset observations to the packet. A missing Path A diagnosis is end-to-end noncompletion. Path B can proceed on the same verified views if the trusted fault context was retained. If the context cannot be verified, retain both slot records and their exact reasons.

Freeze one source revision, release and test identities, rendered manifests, controller definitions (S01 revision 2 and S02–S04 revision 1), workload builds, private oracle/rubric SHA-256, trial order, neutral input text, eligibility, physical caps and log/export commands. Pin current Sol Medium B1/C1 20k profile, 6,900 completion per request, 60,000/34,500 aggregate input/output, five POSTs, 180-second session and 45-second attempt. Pin current Qwen Medium Planner schema and instructions, 3,000 completion cap, 45-second deadline, one POST per slot and unchanged Policy Gate v3. Record provider-returned model ID/version when available. Predeclare a descriptive practical effect of at least two net additional grounded successes out of eight slots per treatment (25 percentage points) in either direction, with resource and coverage trade-offs reported. This is a reporting scale with no engineering pass threshold.

## Scoring and missing outcomes

- Each assigned slot retains its original controller and runtime receipts, export, terminal outcome and digests. Eligibility requires independently confirmed fault and a valid start under the assigned configuration. Inability to start and externally noncomparable conditions have separate dispositions with timestamped reasons. Once validly started, incorrect, inconclusive, provider, deadline, budget, interruption and artifact-loss outcomes remain in the assigned ledger. Missing measurements stay unknown. Report any difference between planned and eligible denominators and withhold effects for unavailable matched pairs. No replacement slots, selective reruns, or changes to criteria after dispatch.
- Grade entity, category and underlying causal mechanism individually. Check every material factual or causal clause against the final exposed views and identify decisive evidence acquisition, retention and use. Score GDA over eligible trials, along with joint accuracy, coverage, selective risk and unsupported claims. For a lost record show unknown counts and lower/upper bounds on GDA, with every eligible slot included in the denominator. Model-selected abstention needs a specific defensible evidential limitation. Keep justified abstention, premature abstention, unsupported inference and technical noncompletion distinct.
- Grade RQ3 action, target, parameters, justification, historical preconditions and proposed recovery and unaffected-workload checks independently of policy. Preserve the exact response type, attempt count, policy verdict and reason. Compare standalone Path B and end-to-end Path A over assigned comparable inputs and also report action success conditional on an admitted diagnosis. Report NoAction and justified abstention separately. Count independently adjudicated incorrect approvals or false rejections separately from technical failures. Agent-applied changes and recovery caused by recommendations are outside evaluation.
- Record physical POST reservations, confirmed/uncertain sends, timeouts, tool executions, API/HTTP operations, budgets, wall and provider duration, input/output/optional reasoning/cache tokens and estimated cost. Keep missing usage explicit. Report per-slot and pooled results with both raw and quality-adjusted resource use. Denominators of zero yield N/A. [Metric definitions](../ARCHITECTURE.md#133-unchanged-diagnostic-scoring)

The artifact custodian assigns opaque review IDs, isolates the treatment/path key, and prepares blinded copies of terminal diagnoses or recommendation and visible evidence with the private case-specific scoring rubric. Suppress model labels, path, treatment metadata, order and preliminary policy verdict while independently grading semantics. Reveal trajectories and policy outcomes in a second pass. Record assessor identity, rubric version, claim references, disagreements and any unblinding. Use an independent grader for all 24 formal slots and a second grader for an a priori subset (round 1 diagnostic pairs for S01 and S04, and both recommendation pairs for S01 and S04). Also adjudicate unresolved findings before unlocking the data. A single rater or unavoidable exposure to trajectory signals must be documented. At 10–15 minutes per diagnosis and 8–12 minutes per recommendation, budget 3.7–5.6 hours for the main review and about 1.2–1.8 hours for the eight planned second ratings, plus adjudication.

## Offline rehearsal and remaining G5 evidence

Use a private working directory and check the corresponding source and evidence pins. These commands exercise custody, admission, renderer and fixture Path B under the current API. A stored provider reply may be extracted as authenticated receipt content for comparison. An offline replay has its own mode and physical usage of zero.

```bash
umask 077
python3 -B -m unittest discover -s tests -p 'test_*.py'
python3 -B tests/test_treatment_trace.py --sol-20k-fixtures < "$SOL_20K_FIXTURE_JSONL"
python3 -B -m recommendation export --export "$PRIVATE_RUN/export.json" \
  --export-sha256 "$TRUSTED_EXPORT_SHA256" --format request > "$REHEARSAL/path-a-request.json"
python3 -B -m recommendation export --export "$PRIVATE_RUN/export.json" \
  --export-sha256 "$TRUSTED_EXPORT_SHA256" --reply "$RECORDED_REPLY" --format json \
  --report-file "$REHEARSAL/path-a-report.md" > "$REHEARSAL/path-a-replay.json"
python3 -B -m recommendation ground-truth --format json \
  --reply tests/fixtures/recommendation/ground-truth-reply.json \
  --report-file "$REHEARSAL/path-b-fixture-report.md" > "$REHEARSAL/path-b-fixture-replay.json"
```

For private scoring, maintain one ledger with slot ID, pair/round, eligibility, reason, controller run, export digest, dispatch count, termination, outage/recovery verification, blinded review ID and artifact location. Use one diagnosis scoring row per slot plus one row per material claim, with evidence IDs and support/contradiction/unknown. Use one recommendation scoring row per path, with each rubric dimension, separate policy status, proposal digest and rating evidence. Join the ratings with provider metrics and assignment only after review. Keep an immutable copy of the predeclared ledger and a sealed final version, including every absent, failed or noncomparable slot.

Before G5, verify the existing lifecycle against all four scenarios and both treatment pins. The Day 1.14 supervisor currently exercises S01/S03 in B1. Extend its existing allowlists and profile verification or use a reviewed equivalent manual supervisor for the other scenarios and C1. Reuse the controller's existing independent S02/S04 checks. For formal Path B, add or independently verify the smallest trusted host entry point for private normalized oracle packets tied to the same fault views. The current CLI supports pinned offline Path B fixtures. Verify the matched context by comparing serialized incident and evidence views in both requests and require one durable Planner reservation through the existing adapter. Validate failure, duplicate, export and custody checks offline first. These are formal execution prerequisites. The Day 1.14 result supplies the S01/S03 B1 lifecycle and current Path A Planner evidence.

Allocate 2–3 hours of attended execution for the diagnostic cycles and Planner slots after these prerequisites, allowing 3–6 minutes per serialized lab cycle and time for custody and slot turnover. A matched pre-freeze check needs a separate explicit authorization. A formal freeze must be recorded before formal dispatch. Hold all trials if a required safety check or recovery is unresolved. Report any time-limited dataset as incomplete, with the original assigned slots and counts.
