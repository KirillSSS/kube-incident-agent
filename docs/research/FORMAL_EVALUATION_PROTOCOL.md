# G5 readiness and G6 formal evaluation protocol

Day 1.15 prospectively expands the Day 1.14 design. The original proposal remains in Git at `e24f3e8c435d7dc25a6417d966c0da284c365acf:docs/research/FORMAL_EVALUATION_PROTOCOL.md`. The two-round Sol core retains its original order. Screening, historical live development, fixtures and the four new development assignments contribute zero formal trials. RQ1 measures grounded diagnosis on controlled incidents. RQ2 compares the existing B1/C1 control bundles. RQ3 evaluates advisory recommendations under Policy Gate v3. [Research questions](../PROJECT_FRAMING.md#4-preliminary-research-questions) · [Evaluation rules](../ARCHITECTURE.md#13-experimental-treatments-and-bounded-evaluation)

## Assignments and order

[Assignment ledger](formal-evaluation/data/assignments.csv) specifies each slot, order, pairing, scenario revision, phase, component, dispatch ceiling, source assignment and second-review designation. Use S01 revision 2 and S02–S04 revision 1. The common incident symptom is `Item lookup request failed` in `incident-lab`, with a fresh opaque UUID per cycle. Each diagnostic slot starts from a newly verified baseline and receives a separately confirmed fault, identity-bound export and independent controller recovery. Keep controller state, expected causes, remediation and scoring on the host.

| Block | Cycles or slots | Maximum POSTs |
| --- | ---: | ---: |
| G5 Sol S02 B1 then C1 | 2 | 10 OpenAI |
| G5 Qwen S03 B1 then C1 | 2 | 10 Groq |
| Sol core, rounds 1–2 | 16 | 80 OpenAI |
| Planner core, round 1 sources | 8 | 8 Groq |
| Qwen core, rounds 1–2 | 16 | 80 Groq |
| Sol extension, rounds 3–4 | 16 | 80 OpenAI |
| Planner extension, round 3 sources | 8 | 8 Groq |
| Qwen extension, round 3 | 8 | 40 Groq |
| Formal total | 72 | 296 |
| Combined ceiling | 76 | 316 |

| Round | Pair 1 | Pair 2 | Pair 3 | Pair 4 |
| --- | --- | --- | --- | --- |
| 1 | S02 B1 → C1 | S04 C1 → B1 | S01 B1 → C1 | S03 C1 → B1 |
| 2 | S03 B1 → C1 | S01 C1 → B1 | S04 B1 → C1 | S02 C1 → B1 |
| 3 | S04 B1 → C1 | S02 C1 → B1 | S03 B1 → C1 | S01 C1 → B1 |
| 4, Sol only | S01 B1 → C1 | S03 C1 → B1 | S02 B1 → C1 | S04 C1 → B1 |

Recommendation sources are the four round 1 and four round 3 Sol B1 assignments. Path A retains the original technically admitted diagnosis, including semantic errors. An absent diagnosis after an executed source is end-to-end noncompletion with zero Planner POSTs. Path B uses the independently established normalized reference bound to the exact trusted export and historical identity. Both receive the same serialized incident and ordered evidence views. Preserve unverifiable context and absent source assignments in the ledger. An unstarted source leaves its Planner assignments unstarted. Run Planner pairs in scenario order. In round 1, S01/S03 start with A and S02/S04 start with B. Reverse that order in round 3.

## Profile and custody pins

- Sol Medium uses OpenAI `gpt-6.2-sol`, `development-sol-medium-20k`, 20,000 estimated input and 6,900 completion per request, 60,000/34,500 aggregate input/output, five POSTs, 180-second session and 45-second attempt.
- Supplementary Qwen High uses Groq `qwen/qwen3.8-27b`, `development-qwen-high-20k-final16k`, 20,000 estimated input per request, 6,900 ordinary and 16,000 protected completion, 60,000/43,600 aggregate input/output and the same dispatch and elapsed limits. The protected request has no correction POST. The existing final-capable ordinary envelope still permits early Finalize or Abstain. Both treatments receive the same model configuration. Development validates the expanded profile independently of Sol.
- Planner uses Groq Qwen Medium, the current flat schema, 3,000 completion cap, 45-second deadline, one POST per slot and Policy Gate v3. Development diagnostics make zero Planner POSTs.
- Before a component's first formal POST, pin the candidate base revision, complete changed source hashes, release and test identities, assembly hash, projected manifests, workload identities, controller definitions, prompts/schema, private oracle/rubric, neutral symptom and unchanged assignments. Each dispatch requires a durable reservation. Seal each original export, accounting and recovery receipt in private custody. A consumed or uncertain assignment has a single disposition. No replacement slots. Reconcile process exit and controller recovery before the next injection.

## Spending and interruptions

Budget an entire matched pair before its first member. The local OpenAI ceiling is USD 9.83, subject to a lower verified limit. The short-context Standard reservation for Sol is `60,000 × $5/M + 34,500 × $10/M = $0.645` and the full 34-slot book ceiling is USD 21.93. Groq's current Qwen rates imply `60,000 × $0.80/M + 43,600 × $4/M = $0.2224` per Qwen diagnostic slot and about USD 0.022 per capped Planner slot. The combined Groq reservation is USD 6.1344 for 26 diagnostic and 16 Planner slots. The local Groq ceiling is USD 5, subject to a lower verified limit. Reduce reservations only using verified complete accounting. Retain the full allocation for unknown usage, uncertain delivery, or unreconciled artifacts. Report charges as estimates and billing as a separate observation. [OpenAI Standard pricing](https://developers.openai.com/api/docs/pricing) · [Groq supported models and pricing](https://console.groq.com/docs/models)

Independent provider and Planner disruptions leave other eligible slots available. Safety, identity, duplicate accounting and recovery failures suspend dependent live operations. Stop for budget, quota, availability or safety constraints and preserve unfinished pairs. Outcome quality cannot change the schedule, configuration, eligibility or rubric.

## Scoring and missing outcomes

- Each assigned slot retains its original controller and runtime receipts, export, terminal outcome and digests. Eligibility requires independently confirmed fault and a valid start under the assigned configuration. Inability to start and externally noncomparable conditions have separate dispositions with timestamped reasons. Once validly started, incorrect, inconclusive, provider, deadline, budget, interruption and artifact-loss outcomes remain in the assigned ledger. Missing measurements stay unknown. Report any difference between planned and eligible denominators and withhold effects for unavailable matched pairs. No replacement slots, selective reruns, or changes to criteria after dispatch.
- Grade entity, category and underlying causal mechanism individually. Check every material factual or causal clause against the final exposed views and identify decisive evidence acquisition, retention and use. Score GDA over eligible trials, along with joint accuracy, coverage, selective risk and unsupported claims. For a lost record show unknown counts and lower/upper bounds on GDA, with every eligible slot included in the denominator. Model-selected abstention needs a specific defensible evidential limitation. Keep justified abstention, premature abstention, unsupported inference and technical noncompletion distinct.
- Grade RQ3 action, target, parameters, justification, historical preconditions and proposed recovery and unaffected-workload checks independently of policy. Preserve the exact response type, attempt count, policy verdict and reason. Compare standalone Path B and end-to-end Path A over assigned comparable inputs and also report action success conditional on an admitted diagnosis. Report NoAction and justified abstention separately. Count independently adjudicated incorrect approvals or false rejections separately from technical failures. Agent-applied changes and recovery caused by recommendations are outside evaluation.
- Record physical POST reservations, confirmed/uncertain sends, timeouts, tool executions, API/HTTP operations, budgets, wall and provider duration, input/output/optional reasoning/cache tokens and estimated cost. Keep missing usage explicit. Report per-slot and pooled results with both raw and quality-adjusted resource use. Denominators of zero yield N/A. [Metric definitions](../ARCHITECTURE.md#133-unchanged-diagnostic-scoring)

## Assessment and analysis

[Semantic evaluation guide](formal-evaluation/SEMANTIC_EVALUATION_GUIDE.md) specifies private custody and sealing. Preserve the original eight second ratings: both treatments in the round 1 S01 and S04 Sol pairs, and both paths in the round 1 S01 and S04 Planner pairs. A valid terminal decision or accepted policy remains a technical event until its semantics are independently graded.

Compare paired outcomes per scenario and per round, including discordant pairs and unstarted or noncomparable assignments. Report core, extension and complete design separately. For Sol, 16 observations per arm give 6.25 percentage-point pooled resolution. The unchanged 25 percentage-point descriptive scale corresponds to two net successes per arm in the core and four in the expanded design. Qwen has 12 assigned observations per arm with approximately 8.33 percentage-point resolution. Eight Planner assignments per path give 12.5 percentage-point resolution. Keep Qwen exploratory and separate from the Sol treatment-effect estimate. Cluster interpretation by the four incident mechanisms. These comparisons support limited mechanism-specific conclusions.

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
