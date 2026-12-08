# Day 1.23 engineering validation

## Original Day 1.23 checkpoint

**Disposition.** Offline defense rehearsal passed. Live validation stopped at the deployed image check before the first fault. The dedicated lab was reachable and healthy, with the controller `IDLE`, no active run and `recoveryRequired=false`. No recovery was required for this stage. The Day 1.19.1 staged replay remains the defense demonstration.

## Candidate and preflight

| Check | Result |
| --- | --- |
| Day 1.22 source | All 147 entries in the original manifest matched commit `5903479a26aaf7b5d40ab50fb52295e118ae0ad0`. Manifest SHA-256 `0748e0b6bf8cbece78cdf2b54d4cb7d09db0b9ee3bb087d54a4634a7493ea254`. The starting checkout `2378ccfedf9ad62d5c3d1053085940a5d38e5c73` adds the console revision. Its two mismatched manifest entries were `scripts/defense-dashboard.py` and `tests/test_defense_dashboard.py`. The new CSS and runbook changes are also confined to the console revision. |
| Local Day 1.22 image | `kube-incident-investigator:day122`, Docker config ID `sha256:b342599bd8f0903b77250146a34e5d83da261ed308772c335d0c29799514f03d`. Reader assembly SHA-256 `49ada4bbf0f1444770c732db46a4dd5a71bf2d20e18c02d09be9b0a7e115a336`. The expected user is `1654:1654`. |
| Deployed lab image | One Ready Reader in `kind-kube-incident-agent` was running `kube-incident-investigator:day118-post-evaluation`, Docker config ID `sha256:c9a2be3a37787c114abfb9b393c1df588cd5498e05fc42f98cc6e121987dece4`, with `development-sol-medium-20k`. Day 1.23 authorization restricted cluster mutations to incident injection and guarded recovery. The candidate rollout and a fresh scoped TokenRequest were outside that scope. |
| Controller and recovery boundary | `bash scripts/cluster.sh check` and `scripts/experiment check --json` passed the T01 and base T02 checks. `scripts/experiment status --json` confirmed the healthy idle slot on the pinned context. The lab-owner lock was available at preflight. The candidate watchdog and authenticated Reader checks remain pending at live acceptance. |
| Security and provider access | The deployed Reader passed the runtime isolation verifier for its own image and profile. Its mounted credential check returned `credentialLoaded=true` and zero dispatches. Impersonated RBAC checks confirmed eight allowed reads and seven denials covering writes, Secrets, broad ConfigMap access, other namespaces and Pod exec/port-forward. The existing owner-only host credential returned HTTP 200 on Sol model metadata GET. Completion quota, actual inference latency and the Day 1.22 Pod's effective controls remain unverified. |

## Scenario outcomes and accounting

| Scenario | Day 1.23 disposition | Interpretation |
| --- | --- | --- |
| S01 | Unstarted at the image gate | Historical staged evidence supports an admitted `Deployment/backend` scale-zero diagnosis, actual Path A, Sol Planner `PolicyAccepted` and separately verified reset. Fresh Day 1.22 end-to-end behavior remains open. |
| S02 | Unstarted at the image gate | Four sealed historical prefixes confirmed that the revised page allowance would admit their withheld batches. The two B1 batches included a Deployment template read. Offline ownership projections expose verified Pod → ReplicaSet → Deployment identities when parent reads match. New acquisition, actual Deployment configuration evidence, causal attribution and Planner eligibility remain open. |
| S03 | Unstarted at the image gate | The historical selector-mismatch evidence replays. A fresh diagnostic regression remains open. |
| S04 | Unstarted at the image gate | The historical configuration evidence replays. A fresh diagnostic regression remains open. |
| S09 | Zero-inference pilot and diagnosis both unstarted | Offline controller tests cover the target-port injection, stale evidence rejection and restoration logic. The pilot requires independent runtime symptoms, Reader-accessible evidence and verified restoration before diagnosis. S09 is development-known. |

All five diagnostic sessions, both conditional Planner slots and all six cycles remain unstarted. There were **0 diagnostic and 0 Planner POSTs**, **0 input tokens and 0 completion tokens reserved or used**, **0 uncertain deliveries**, **0 injection/reset cycles**, and **USD 0.00000 estimated inference expense**. The one model metadata GET did not consume an inference reservation. There are no fresh inference latency or semantic outcome denominators. S05 and S06 remain deferred.

## Offline verification and demonstration

- `python3 -B -m unittest discover -s tests -p 'test_*.py'` passed 137 tests. The original pinned .NET image build, no-network Reader tests and Groq, Qwen, Sol, B1 and C1 writer checks were reused against matching runtime and verifier inputs. `tests/replay_post_evaluation.py` independently verified 16 historical C1 admissions and 12 paired transport rejections. `tests/check_day122_history.py` verified all four S02 prefixes.
- The runbook's Day 1.14 CLI replay reproduced `Admitted`, `PolicyAccepted` and zero Planner dispatches. Both frozen policy CSVs reproduced byte-for-byte, including v4 accepted, rejected and `NoAction` outcomes. The accepted v4 result establishes deterministic historical contract compliance. The fixtures also preserve cases where semantic review remains necessary. The changed Sol prompt's treatment of historical facts, expected effects, risks, preconditions and proposed verification still requires a fresh eligible Planner output.
- The console served all five views and 16 historical investigation replays on loopback. The staged S01 view showed the HTTP 502, tool timeline, linked observations, diagnosis, observed and proposed replica counts, preconditions, risks, pending verification, policy verdict, and recorded usage and timing. The external monitor displayed the same genuine artifacts from a private test copy. Altering the copied proposal's resource version produced `DeniedByPolicy` and hid action parameters and verification. The pending and timeout views were checked with synthetic progress. Foreign hosts, unsolicited paths and POST requests were rejected. Real-time artifact arrival remains unverified. The external monitor displays Planner duration as unavailable, while the staged view reads the sealed duration.
- Formal reconciliation of 72 assignments and 47 original outputs and post-evaluation reconciliation of 49 assignments reproduced the frozen metrics, semantic ledgers and post-evaluation figure byte-for-byte in a temporary directory. The Day 1.21 blinded comparison and post-evaluation manifest verified. The historical research populations, C1 and alternative-provider artifacts retain their original dispositions.

## Custody and release decision

The host checkpoint is `~/.local/state/kube-incident-agent/day123-preflight.e9aCGu/`. `CHECKPOINT.sha256` binds the source manifest, checkout and deployed identity, controller status, isolated credential result, RBAC checks, model access and stop decision. Verify it from the checkpoint directory with `sha256sum --strict -c --quiet CHECKPOINT.sha256`. The historical diagnosis, provider receipts, reports and recovery remain under the [existing defense custody](DEFENSE_RUNBOOK.md#day-1191-staged-live-planner). No Day 1.23 scenario receipts exist.

**Defense.** Ready using zero-inference staged replay. Present the historical diagnosis and advisory alongside the separate verified controller recovery. Keep the CLI replay available if the console or its artifact paths fail.

**Merge and live release.** Hold Day 1.22 live acceptance. The material blocker is the deployed image mismatch and the missing candidate live evidence. The offline checks found no new material functional defect. Noncritical limitations include external-monitor Planner timing and the small development-known scenario set. Optional in-cluster Planner packaging and expanded scenarios remain unimplemented. Once the pinned candidate is already deployed through a separately authorized preparation and authenticated preflight passes, resume at S01 under the [Day 1.22 limits and stop rules](DAY_1_22_ENGINEERING.md#day-123-authorization-and-priorities). Verify the checkpoint, a fresh idle baseline and the absence of reservations before resuming. No experimental slot needs a repeat.

## Day 1.23.1 authorized deployment

The continuation verified the original checkpoint, the 147-entry source manifest against `5903479`, and the console-only delta to checkout `2378ccf`. Supervised sessions use the fresh `host-source.sha256` generated from that checkout. The previous image remains available locally. With the exclusive lab-owner lock held, the previous Reader was quiescent and its evidence archive matched a second read byte-for-byte before replacement. The dry-run overlay diff showed the image substitution and its generated Deployment generation change. The deployed config ID and assembly matched both Day 1.22 pins. A fresh scoped TokenRequest authenticated the allowed and denied reads and operations. Candidate isolation, the Sol 20k profile, mounted credential loading without a dispatch, the watchdog and its duplicate fence all passed. The post-rollout controller had no active run and the Reader observed both verified baseline Pods.

The new private cohort starts at `~/.local/state/kube-incident-agent/day1231-live/`. `deployment.sha256` seals the deployment and authenticated preflight, including the previous Pod archive, original and resumed overlay diffs, actual Pod identity, the watchdog receipt and the initial controller state. Use `sha256sum --strict -c --quiet deployment.sha256` from that directory. The private Reader token is short-lived and is excluded from evidence manifests.

### S01 fresh integrated demonstration

Run `834eef28b6b94eb89980b08d6aa65fe9` produced an `Admitted` and independently corroborated `Deployment/backend` diagnosis. Five Sol requests and ten completed tool observations established zero desired replicas, no Backend Pods or endpoints, API item HTTP 502, local API HTTP 200 and a correlated Backend connection error. The model qualified the timing of the separate observations. The live Dashboard showed actual tool progress before the trusted export and then displayed its terminal investigation and policy verdict. Controller reset independently restored item lookup and baseline health. The console showed the bound recovery after refresh.

The genuine Path A Sol Planner intent correctly proposed one Backend replica, described traffic restoration conditionally on readiness and endpoint eligibility, and identified scheduling or readiness failure and single-replica risk. It proposed endpoint and item lookup checks. The independent analysis found a release-blocking false refusal in historical precondition binding. Policy Gate v4 returned `PreconditionsUnverified` and created no prepared proposal. The first page of the Deployment overview carried `desired=0`; the model recovered the container page at offset one. Both pages share one acquisition, timestamp, target UID and resource version. The gate treated both pages as candidates for authoritative scale state and rejected the same-acquisition container page for having no `desired` field. Replaying the unchanged live export and unchanged Planner reply reproduced the refusal with zero POSTs. Dashboard and Markdown withheld the operational proposal. The live Planner sent one request and the agent executed no remediation.

Reproduce the original v4 decision on the custodian host with the sealed export and exact stored intent.

```bash
set -euo pipefail
umask 077
slot="$HOME/.local/state/kube-incident-agent/day1231-live/S01"
(cd "$slot" && sha256sum --strict -c --quiet artifacts.sha256)
session="$slot/session"
reply=$(mktemp /tmp/day1231-s01-reply.XXXXXX)
trap 'unlink "$reply"' EXIT
jq -er '.content' "$session/planner/01-response.json" > "$reply"
python3 -B -m recommendation export --engineering-candidate \
  --export "$session/export.json" --export-sha256 "$(cat "$session/export.sha256")" \
  --reply "$reply" --format json |
  jq -e '.planning | [.status, .physicalDispatches, .proposal] == ["PreconditionsUnverified", 0, null]'
```

### S02 ownership, capacity and attribution

The fresh S02 B1 run was `Admitted` and grounded at the Deployment level. The neutral request contained only the incident schema version, opaque UUID, namespace and generic symptom. The Pod read showed a Running NotReady Backend Pod and a UID-checked ReplicaSet and Deployment chain, including their observed resource versions. The fourth response requested the actual `Deployment/backend` container template, the stored Event detail and a direct readiness probe. All three tools executed. The final request received the observed `/readiness-missing` template, the independently read matching Pod probe, nine kubelet readiness failures reporting HTTP 404, and successful direct health and item observations. A registered endpoint was visible with `ready=false` and `serving=false`. The API item lookup returned 502. The controller established the same faulty template and Pod probe with no eligible endpoint. The diagnosis identified the Deployment configuration and explained the readiness and upstream failure chain with an explicit request-correlation limitation.

The verified request trajectory used five dispatches and twelve tool observations. The fourth batch forecast added a 4,281-token page allowance to a 15,187-token finalization forecast, totaling 19,468 against 20,000. Applying the previous page bounds to the same prefix and selected tools gives 20,468. The actual final request estimate was 16,494, retained the completion reserve and contained the cited template and Event views. All four live batches were admitted. This supplies one direct example where the new limits enabled decisive acquisition. The observed owner chain supports localization, and the template and runtime evidence establish causality. This single run cannot establish a typical success rate or isolate the effect of ownership metadata on the model's tool choice.

The v4 binding function found the required Deployment template precondition with the historical probe values. The conditional Planner stopped at the offline request preview. Twelve admitted views yielded 25,448 bytes against the 24,000-byte request check. The compact wire body was 25,135 bytes, equivalent to a 12,632-token local estimate against the 12,064 authorization limit. The export and policy inputs stayed intact. The offline operator report records `PlanningFailed` with zero Planner reservations and zero Planner POSTs. Allocation of a valid Reader finalization budget therefore leaves a separate Planner handoff limit to resolve.

### Known-path regressions

S03 preserved the historically grounded Service selector diagnosis. The Reader observed `app=unavailable-backend`, a Ready Pod with `app=backend`, an empty EndpointSlice, API item HTTP 502 and a transport failure on the Service path with direct Pod HTTP 200. One `UnseenPodIdentity` rejection consumed a counted correction. The corrected probe and finalization succeeded within five dispatches. A replay of the preserved Sol selector intent used the new diagnosis reference and measured policy handling without a Planner POST.

### Final closure of the Day 1.23.1 cohort

Day 1.24 verified the original seal and guarded recovery for all three executed runs. The controller was reachable and `IDLE` with no active run and `recoveryRequired=false`. No old diagnostic or Planner process remained, and no uncertain delivery or repeat reset was required. S03 had a `PolicyAccepted` offline replay with no physical Planner POST. S04 and both S09 slots were unstarted when the cohort closed. They were carried forward as new assignments under the Day 1.24 candidate.

Day 1.23.1 recorded three admitted and engineering-corroborated diagnoses across three executed B1 slots, fifteen confirmed diagnostic POSTs, one confirmed Planner POST, 77,486 reported input tokens and 9,381 reported completion tokens. At the frozen rates, the combined estimated cost was USD 0.48124 before tax. All three controller resets verified. The independent semantic research denominators remain unchanged. The sanitized totals are reproducible from the sealed closure files in `day1231-live/`. The private `day124-final/day1231-reconciled.json` and `recovery.sha256` seal reconciliation without changing the prior files.
