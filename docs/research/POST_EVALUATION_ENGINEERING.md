# Day 1.18 post-evaluation engineering

The separate candidate starts from clean checkpoint `5c085b06f296e9daf73362c614e1a3b0a0a1aa9b`. The formal candidate, matrix, reports, scores, figures and sealed assessments remain historical. The assignment SHA-256 is `f12c6efa4abe74620ac39bb640ebf4b941d02901e19b646c177d85617e359ea7`. Reconciliation of 72 assignments and 47 original outputs reproduced the published final tables byte for byte in a temporary directory. The supplementary 24 Qwen High slots remain unstarted. [Formal results](formal-evaluation/FINAL_REPORT.md) · [Custody](formal-evaluation/ARTIFACT_INDEX.md)

| Formal observation | Engineering change and offline result |
| --- | --- |
| B1 grounded 14/16 and C1 grounded 4/16. All 12 unsuccessful C1 sessions ended at `CorrectionLimit` after two `ControlContract` rejections. | The replay rechecked all 16 historical C1 admissions and reproduced the 12 paired rejections. Each reused a view whose probe had actually recorded a pre-response transport error. C1 treatment v4 binds the event to the exposed row, acquisition, target identity, scope, endpoint path and failure phase. It admits the bound event as a symptom or as sole support of an exact, narrowly scoped observation statement. A separately supported leading cause and independent mechanism references remain mandatory. A null status stays unknown. Empty reads and unbound views supply no observation. |
| The generic correction did not identify why the reference failed. | Feedback identifies the decision field and view and states its admissible use. For an unseen ID it identifies the field and list index without echoing arbitrary text. The model can revise, investigate or abstain within the existing decision protocol. The 15 scripted trajectories exercised corrected investigation and finalization, abstention, repeated rejection, unsupported status/absence/cause, missing and unbound reads, wrong endpoint or observation, an actual HTTP response and a B1 control. The independent journal consumer also rejected three resealed mutations. The one-correction-per-iteration rule, physical limits and protected finalization reserve continue to apply. |
| The Planner selected the correct action family in 15/15 outputs. Only 3/15 were fully correct. Mechanical omissions and a cross-resource guard caused failures. | Policy v4 uses one model-selected intent with action, target name, parameters, rationale and risk. The shared preparer resolves kind and scope, and binds UID, resource version, current state and view from visible authoritative observations. An absent Deployment template, stale or conflicting state, a Pod-only observation or an unverified continuation cannot supply a guard. The original intent remains visible separately from the constructed proposal. Both input paths retain independent admission, including the zero-dispatch R3 S02 Path B guard. |
| Policy v3 accepted 5/15. Two accepted S01 proposals had completeness deficiencies. No fully favorable contract-compliant proposal was observed to be falsely rejected, and no proposed change was applied. | Policy v4 adds action-specific proposed checks. Scaling requires intended replica counts and Ready endpoints. Selector changes verify the selector and Ready endpoints. Probe and upstream changes verify rollout and applicable local readiness, endpoint or effective-setting checks. All plans include the user-facing item lookup and health of the unaffected workload. The gate checks contract and evidence invariants. Human review still assesses the grounding of free-text rationale, risk, caveats and predictions. Acceptance covers historical evidence and advisory checks. Any change requires separate current-state verification and operator authorization. |

The 15 sealed Planner replies reproduced their original v3 verdicts. For a separate v4 reconstruction, the replay projected each historical output onto the fields that a v4 model selects. It preserved missing parameters and original prose. It reconstructed 10 policy-accepted proposals, two `PreconditionsUnverified` cases and three `InvalidProposal` cases. In R1 S02 the historical Pod probe still cannot supply a Deployment template. Two historical S01 reconstructions now contain explicit Ready endpoint checks. These are engineering counterfactuals using original intent, without new model generation, new semantic scores or measured accuracy gains.

OpenAI `gpt-6.2-sol` Medium is an explicit v4 option on the same host Planner. Groq Qwen Medium remains the default provider and the default contract remains v3 for the accepted workflow. Both v4 providers share the packet, intent schema, preparation, policy, reports and accounting. OpenAI uses strict structured output, the diagnostic integration's Chat Completions semantics, `store=false` and the default service tier. Groq uses best-effort schema mode. The transport uses fixed HTTPS destinations and provider-matched owner-only credential files. V4 permits one POST with a 3,000 completion cap and 45-second deadline. Refusals, truncation, HTTP errors, malformed replies, uncertain delivery, missing usage and policy denial have separate dispositions. Missing counts use conservative estimates and remain marked unknown. [OpenAI model](https://developers.openai.com/api/docs/models/gpt-6.2-sol) · [Chat Completions](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create) · [Groq Structured Outputs](https://console.groq.com/docs/structured-outputs)

Reports put investigation, admission and policy outcomes before the evidence and advice. They distinguish observed state, Planner inference and unexecuted recovery checks. Rejected proposals are withheld from the human action section. Stdout remains machine-readable and progress stays on stderr. The [defense runbook](../DEFENSE_RUNBOOK.md) retains the live-accepted Reader plus host Groq v3, with S01 primary, S03 alternate and a verified offline replay. The existing [opt-in packaging plan](../OPERATOR_WORKFLOW.md#minimal-in-cluster-increment-after-the-thesis-milestone) is the minimal credible in-cluster approach after live qualification. It requires separate Reader token and provider secret projections, a pinned companion image, digest-bound handoff and independent RBAC, quiescence and failure checks.

## Reproduce the offline verification

```bash
set -o pipefail
python3 -B -m unittest discover -s tests -p 'test_*.py'
python3 -B tests/replay_post_evaluation.py
docker build -f agent/Dockerfile --target tests -t kube-incident-post-evaluation-tests:day118 agent
docker run --rm --network none --read-only --tmpfs /tmp:rw,noexec,nosuid,size=32m \
  kube-incident-post-evaluation-tests:day118 --transport-observation-fixture |
  python3 -B tests/test_treatment_trace.py --transport-observation-fixtures
git diff --check
```

The historical replay reads owner-only custody, validates the original packets against the admitted exports and produces a text summary. Both v4 configurations fit all eight R1 packet bounds. Python discovery passed 129 tests, including mocked Planner transports and credential isolation. The network-disabled Reader suite and independent writer gates passed, including 72 matched B1/C1 journals, 12 Qwen High, 28 Sol and four Sol 20k journals, and 188 tool binding cases. The release and test Reader assemblies matched. The documented offline defense commands reproduced `Admitted / PolicyAccepted` and the stale-version rejection with zero provider POSTs. Kubectl Kustomize rendering and the Reader RBAC verifier passed. Workload and infrastructure files retain the formal checkpoint's identity. Live behavior of the Day 1.18 candidate remains unverified.

## Prospective validation, pending separate authorization

Use fresh private slot directories, version and seal source, overlays, provider configs, request hashes and scoring inputs before inference. Keep experiment records separate from the formal ledger. Treat uncertain delivery as used for authorization. Never replace an exhausted or ambiguous slot. Assess records independently under opaque IDs and join provider or treatment identities and verdicts after scores are sealed.

### Block 1 — Diagnostic reliability

Run one independent controller cycle per treatment and scenario, using the same Sol Medium 20k profile and deployment. Use the same neutral input, scenario revision and budgets. The table gives a counterbalanced initial order. Add repetitions only with separately justified and authorized scope.

| Scenario | First | Second | Main check |
| --- | --- | --- | --- |
| S01 r2 | B1 | C1 | Pre-response observation and independent evidence of unavailable Backend capacity |
| S02 r1 | C1 | B1 | Separate failed Service attempt, Pod state, Deployment identity and template |
| S03 r1 | B1 | C1 | Separate path failure from selector and endpoint evidence |
| S04 r1 | C1 | B1 | Preserve successful evidence use and distinguish local readiness from item lookup |

Use at most five physical reservations per cycle across ordinary, correction and finalization sends, 6,900 completion per POST, 60,000 input and 34,500 completion per session, 180/45 second deadlines, and 20 tool requests / 60 operations. Maximum 40 physical reservations. Use the supervisor in the defense runbook with the reviewed Day 1.18 release image and manifest. Select `--treatment C1 --post-evaluation-c1` for treatment v4 and `--treatment B1` for the B1 control. The initial local release tag is `kube-incident-investigator:day118-post-evaluation`, image ID `sha256:c9a2be3a37787c114abfb9b393c1df588cd5498e05fc42f98cc6e121987dece4` and Reader.dll SHA-256 `ad1336bb1adbfe087a9b5c898117fcc23a64968d8167df22ebbc4739e3bc56db`. Build or use that verified release image, render the existing 20k overlay with the approved tag, and use the exact same pin for both treatments. Establish baseline, custody and guarded reset independently for each cycle.

Grade grounded correctness and technical completion separately. Record the observed mechanism, exposed references, whether a negative event or genuinely missing observation was cited, correction reasons and frequency, the terminal outcome, tokens, operations and time. Flag B1 regression and S04 regression even if S01–S03 improve. Keep the S02 missing-template/context-reserve question as a separately authorized experiment. A matched pair controls configuration for that fault; the four fault clusters and one pair each provide limited generalization.

### Block 2 — Planner provider feasibility

Use the eight sealed R1 packets covering S01–S04 × Path A/B. Compare Groq Qwen Medium and OpenAI Sol Medium once on each packet. Use Groq first on S01 A, S02 B, S03 A and S04 B, and Sol first on the other four. Use v4, a common packet, prompt, schema fields, policy, completion cap and deadline. Transport schema enforcement differs by provider. Maximum 16 physical POSTs. R3 S02 Path B remains an offline admission guard with zero POSTs.

For each authorized provider/packet, copy the exact historical export and, on Path B, its canonical reference to a new private directory. Use digests from the original trusted artifacts. This example selects S01 Path B and OpenAI. For Path A omit the reference options. For Groq change the provider, model and credential option as shown below. Never point a live command at the formal custody directory.

```bash
set -euo pipefail
umask 077
state="$HOME/.local/state/kube-incident-agent"
formal="$state/day115/formal"
scenario=S01
arm=B
original="$formal/sol-R1-$scenario-B1/session"
sealed="$formal/planner-R1-$scenario-$arm"
(cd "$sealed" && sha256sum --strict -c --quiet artifacts.sha256)
slot=$(mktemp -d "$state/post-evaluation-planner.XXXXXX")
cp "$original/export.json" "$slot/export.json"
export_pin=$(jq -er '.admission.exportSha256' "$sealed/operator.json")
ref=()
if [[ $arm == B ]]; then
  mkdir "$slot/path-b"
  cp "$original/path-b/reference.json" "$slot/path-b/reference.json"
  ref=(--reference "$slot/path-b/reference.json" --reference-sha256 \
    "$(jq -er '.admission.referenceSha256' "$sealed/operator.json")")
fi
selection=(--planner-provider openai --planner-model gpt-6.2-sol)
credential=(--planner-openai-key-file "$state/openai-api-key")
# For the matched Groq slot, use a fresh directory and select:
# selection=(--planner-provider groq --planner-model qwen/qwen3.8-27b)
# credential=(--planner-key-file "$HOME/.config/kube-incident-agent/groq-api-key")
packet=(export --export "$slot/export.json" --export-sha256 "$export_pin" "${ref[@]}" --planner-contract 4)
python3 -B -m recommendation "${packet[@]}" "${selection[@]}" --format request > "$slot/preflight-request.json"
# Run the next command only under a separately authorized one-POST reservation.
python3 -B -m recommendation "${packet[@]}" "${selection[@]}" "${credential[@]}" \
  --planner-dispatch-limit 1 --format json --progress --report-file "$slot/report.md" > "$slot/result.json"
```

Grade selected intent, exact bound target, parameters, historical preconditions, proposed recovery checks, grounded rationale, risk awareness and complete semantic correctness. Join policy acceptance and completeness escapes only after grading. Record latency, input, completion, reasoning, cache components and unknown or uncertain consumption. These reused packets contain familiar faults and evidence and do not estimate generalization to newly acquired evidence.

**Estimated provider expenditure.** Block 1 reserves USD 5.160 before tax at 8 × USD 0.645 using the conservative 12-hour cache-write rate. For Block 2 the eight requests per model total an estimated 70,130 Groq and 70,149 OpenAI input tokens, plus at most 24,000 completion tokens per provider. The conservative estimates are USD 0.1521 Groq and USD 0.5907 OpenAI. Using the full Planner request-size bound gives approximately USD 0.896 for Block 2 and USD 6.056 combined. Token forecasts are engineering estimates. Actual access, quota, billing and authorization must be verified before sending. This stage spent zero on inference. [OpenAI short-context pricing](https://developers.openai.com/api/docs/models/gpt-6.2-sol) · [Groq models and pricing](https://console.groq.com/docs/models)
