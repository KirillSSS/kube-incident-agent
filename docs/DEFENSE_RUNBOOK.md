# Thesis defense runbook

## Start the demo

From the repository root on the lab custodian host, run:

```bash
python3 scripts/demo.py
```

Open [Incident Console](http://127.0.0.1:8765/). Startup prints a unique private session path, checks the dedicated kind cluster and workload baseline, verifies the deployed Day 1.22 Reader image and assembly, checks existing credentials without sending provider requests, and hashes the current checkout. The live demo requires the accepted `day122` Reader build. A blocked preflight gives a private log path and leaves Session History available. See [Recovery and fallback](#recovery-and-fallback) to resolve lab or custody issues.

1. Select S01, S02, S03 or S04. For the primary demo, choose **S01 · Backend replicas**. Check the authorization for one injection and up to five paid Reader requests, then click **Start Investigation**. The launcher creates the 15-minute Reader kubeconfig immediately before the supervisor call and removes it when the call exits.
2. Follow the live progress. After export, review **Investigation** and compare the diagnosis and historical target state with **Independent fault observations** in the overview. The controller's full fault capture path is in that disclosure.
3. Explicitly authorize **Reset Laboratory**. The supervisor checks lab ownership, quiescence and durable artifact custody before recovery. Proceed only after the separate controller recovery receipt says **Verified**.
4. Attest to independent corroboration and authorize one paid POST with **Run Recommendation**. Planning requires an admitted export and an idle, healthy lab after verified recovery. Inspect the proposal and Policy Gate verdict under **Recommendation**. The proposed checks remain pending operator review. The controller reset and the Planner advisory are separate.

Use **Offline Replay** to open Session History and choose an available verified recording. To start directly in the sealed Day 1.19.1 replay with no lab preflight, run `python3 scripts/demo.py --offline`. Use the Day 1.26.1 replay procedure below to show the accepted S01 and S02 recordings. The recorded paths require the corresponding private custody artifacts.

### CLI fallback

Use the private directory printed by startup. Run the same workflows in a second terminal and keep the dashboard open for progress. Only one action can run per session. A session supports one investigation and one Planner reservation.

```bash
work=/absolute/path/printed/by/demo
python3 scripts/demo.py check --work "$work"
python3 scripts/demo.py investigate --work "$work" --scenario S01 --confirm
# Review "$work/session/reader.stdout", "$work/session/injection.json" and the controller
# run's evidence/fault.json before independently corroborating the historical diagnosis.
python3 scripts/demo.py reset --work "$work" --confirm
python3 scripts/demo.py recommend --work "$work" --corroborated --confirm
```

Run each command with the same authorization and evidence requirements as its browser control. Read `"$work/session/operator-report.md"` after planning. To reopen the dashboard, run `python3 scripts/demo.py --work "$work"`. Use `--port 8766` if port 8765 is already in use. If source verification reports changes, preserve the original manifest. Close any active run using [Guarded reset](#guarded-reset), verify the lab is idle and healthy, then start a new demo for a fresh manifest. If a fault or reset may have been interrupted, preserve the session and follow the [controller interruption procedure](CONTROLLER_OPERATIONS.md#interruption-and-recovery) with the custodian.

## Accepted Day 1.26.1 recording

Use S01 as the primary zero-inference demonstration and S02 for the readiness and ownership boundary. Keep the sealed Day 1.19.1 console as the fallback. The [Day 1.23.1 session](DAY_1_23_VALIDATION.md#s01-fresh-integrated-demonstration) provides a genuine refusal example.

```bash
root="$HOME/projects/auk-thesis-agent/thesis-handoff-private/day126"
record="$root/R1-S01-B1"  # Use R1-S02-B1 for the readiness example.
(cd "$root" && sha256sum --strict -c --quiet resume/final.sha256)
(cd "$record" && sha256sum --strict -c --quiet slot.sha256)
python3 -B scripts/defense-dashboard.py --replay-session "$record/session" --port 8766
```

In another terminal, open the sealed Markdown at `$record/session/operator-report.md`. Show the original symptom and selected reads, decisive evidence, accepted advisory and pending checks, followed by the separate controller recovery receipt. The replay shows recorded inference and issues zero new provider requests. [Final acceptance](DAY_1_26_ACCEPTANCE.md)

## Incident Console

From the repository root on the custodian host, start the read-only console.

```bash
python3 -B scripts/defense-dashboard.py
```

Open [the console on loopback](http://127.0.0.1:8765/). The default **Offline replay** opens the sealed S01 Day 1.19.1 diagnosis, staged Sol Planner advisory and controller recovery receipt under `~/.local/state/kube-incident-agent/day119`. To use another custodian copy, pass `--state /absolute/path/to/day119`. Every session is verified when opened. Replay and page navigation make zero provider requests.

For the Day 1.24 accepted S01 advisory, open the verified recording on a separate port.

```bash
record="$HOME/.local/state/kube-incident-agent/day124-final/R1-S01-B1"
(cd "$record" && sha256sum --strict -c --quiet diagnostic.sha256 && sha256sum --strict -c --quiet advisory.sha256)
python3 -B scripts/defense-dashboard.py --replay-session "$record/session" --port 8766
```

This monitor view reads the captured live S01 evidence, five Reader requests, one Sol Planner request, accepted scale advisory, pending checks and the separate verified baseline restoration. Use the same presentation sequence below. [Recorded session monitor](http://127.0.0.1:8766/)

For a secondary zero-inference demonstration, open the grounded S02 diagnosis and defended `NoAction` with its separate controller receipt. Show the difference between the observed HTTP 200 on the Backend Pod item route and an unverified Backend readiness route.

```bash
record="$HOME/.local/state/kube-incident-agent/day124b-final/handoff-R1-S02-B1"
(cd "$record" && sha256sum --strict -c --quiet diagnostic.sha256 && sha256sum --strict -c --quiet advisory.sha256)
python3 -B scripts/defense-dashboard.py --replay-session "$record/session" --port 8767
```

| View | Presentation sequence |
| --- | --- |
| Overview | Point out the **Offline replay** badge, observed HTTP 502, Sol Medium B1 profile and component statuses. Show `Deployment/backend` and the advisory to scale to one. The metric strip records the original Reader usage. |
| Investigation | Open the HTTP probe and workload inventory. The probe collected an HTTP 502 successfully. The inventory observed zero desired Backend replicas. Follow the claim links to the terminal evidence and expand payloads only when needed. |
| Recommendation | Show the observed and proposed replica counts, v4 verdict, risk and pending operator checks. The separate Experiment Controller receipt records restoration of the lab before the staged Planner call. Use browser print for the advisory view, or the original Markdown report in the sealed artifacts. |
| Session History and Research | If asked for another case, select a sealed diagnostic export or return to **Open staged replay**. Research tables keep screening, formal results and Day 1.19–1.21 engineering outcomes in separate cohorts. Use the [v4 fixture](#day-119-evidence-and-v4-rejection) to demonstrate denial with zero provider requests. |

### Preserved manual Day 1.26 live procedure

Keep the replay open in one tab. Use the pinned Day 1.22 Reader, Day 1.24b Planner with Policy Gate v4 and the corrected host verifier. The following procedure assumes the Reader is already deployed in the dedicated lab. Use a new directory for a separately authorized demonstration and confirm the provider access and request budget before injection. The supervisor repeats runtime, RBAC and watchdog checks. [Candidate and acceptance status](DAY_1_26_ACCEPTANCE.md)

Day 1.26.1 exercised this S01 workflow on the frozen candidate. The live monitor showed tool progress before export. The Reader traced the incident to zero Backend replicas, the controller restored the lab, and the admitted historical export yielded a suitable scale advisory. The proposed verification checklist remained pending.

```bash
set -euo pipefail
umask 077
tag=kube-incident-investigator:day122
image=sha256:b342599bd8f0903b77250146a34e5d83da261ed308772c335d0c29799514f03d
reader=49ada4bbf0f1444770c732db46a4dd5a71bf2d20e18c02d09be9b0a7e115a336
state="$HOME/.local/state/kube-incident-agent"
frozen="$HOME/projects/auk-thesis-agent/thesis-handoff-private/day126"
sol_key="$state/openai-api-key"
work=$(mktemp -d "$state/defense-day124.XXXXXX")
(cd "$frozen" && sha256sum --strict -c --quiet freeze.sha256)
sha256sum --strict -c --quiet "$frozen/host-source.sha256"
cp "$frozen/host-source.sha256" "$work/host-source.sha256"
bash scripts/cluster.sh check
scripts/experiment check --json | jq -e '.ok and .state == "IDLE"'
python3 -B tests/verify_reader_isolation.py --investigator --provider openai \
  --openai-profile development-sol-medium-20k --image-ref "$tag" --expected-image-id "$image"
python3 -B scripts/reader-config.py "$work/reader.kubeconfig"
session="$work/session"
python3 -B scripts/defense-dashboard.py --session "$session" --port 8766 &
monitor_pid=$!
```

Open the session monitor and run the authorized supervisor in the same shell. After the demonstration, stop the console with `kill "$monitor_pid"`. [Session monitor](http://127.0.0.1:8766/)

```bash
python3 -B scripts/supervise-qwen-high-s03.py diagnose "$session" --confirm \
  --engineering-candidate --scenario S01 --treatment B1 --progress \
  --source-manifest "$work/host-source.sha256" --image-id "$image" --image-ref "$tag" \
  --reader-sha256 "$reader" --reader-kubeconfig "$work/reader.kubeconfig"
```

The monitor reads sanitized progress, then opens the verified export. Independently corroborate the diagnosis and verify the historical target state against the independently collected fault observations. Preserve the export, archive and quiescence receipts. Follow [Guarded reset](#guarded-reset) and check the restored baseline before the separately authorized Planner POST, as in the verified Day 1.24 sequence. The Planner receives the same sealed historical input. The request preview is offline and checks the existing input and output limits before dispatch. Use the existing owner-only Sol key file.

```bash
jq -e '.status == "Admitted"' "$session/admission.json"
planner=(python3 -B -m recommendation export --final-candidate
  --export "$session/export.json" --export-sha256 "$(cat "$session/export.sha256")")
"${planner[@]}" --format request | python3 -c '
import json, sys
from recommendation.planner import wire
body = json.load(sys.stdin)
estimate = 64 + (len(wire(body)) + 1) // 2
sys.exit(not (estimate <= 12064 and body["max_completion_tokens"] == 3000))'
"${planner[@]}" \
  --planner-openai-key-file "$sol_key" --planner-dispatch-limit 1 --format json --progress \
  --report-file "$session/operator-report.md" > "$work/recommendation.pending.json"
mv "$work/recommendation.pending.json" "$session/recommendation.json"
jq '.planning | {policyVersion,policyRevision,status,reason,physicalDispatches}' "$session/recommendation.json"
less "$session/operator-report.md"
```

Open **Recommendation** after the Planner exits and refresh the console. Present **Controller recovery** as a separate earlier action and the advisory checklist as pending.

For a zero-inference view of the Day 1.23.1 S01 receipts from the same custodian host, use the sealed live session in the external monitor.

```bash
record="$HOME/.local/state/kube-incident-agent/day1231-live/S01"
(cd "$record" && sha256sum --strict -c --quiet artifacts.sha256)
python3 -B scripts/defense-dashboard.py --replay-session "$record/session" --port 8768
```

The [historical rejection replay](http://127.0.0.1:8768/) shows an admitted `Deployment/backend` diagnosis, the original `PreconditionsUnverified` verdict and exact missing precondition. Show the unverified summary, then switch to the staged replay on port 8765 for a historical accepted proposal and pending verification. Use [the research index](research/THESIS_EVIDENCE_INDEX.md) for cohort results, limitations and comparisons.

The standalone monitor in this manual procedure provides **Choose recorded session**, replay links, view navigation, evidence disclosure and **Refresh receipts**. For the streamlined operator controls, use [Start the demo](#start-the-demo). C1 and alternative provider profiles remain available through their documented supervisor procedures. Keep S09 out of the live demo.

### Recovery and fallback

Follow [Guarded reset](#guarded-reset) in the supervisor terminal. Confirm process quiescence, durable artifact custody and lab ownership before recovery. Use the existing [controller recovery procedure](CONTROLLER_OPERATIONS.md#interruption-and-recovery) for unresolved recovery. A missing receipt is displayed as unavailable and does not establish a safe cluster state.

If artifact verification fails, check the selected custodian directory and manifests. Use **Session History** for the preserved diagnostic exports. If private custody is unavailable, use the CLI fixture and explain its fixture provenance. A host timeout, nonzero process exit or export that remains pending requires checking the supervisor terminal. The monitor polls before export verification and uses manual refresh after verification, so open evidence disclosures remain readable.

## Preserved demonstration procedures

The original live-accepted Day 1.14 demonstration used the Groq Policy Gate v3 path. S01 is the primary scenario. Its verified symptom was HTTP 502 on API item lookup while the API stayed locally Ready and Backend desired replicas were zero. S03 is an alternative with a Service selector mismatch and a Ready Backend Pod. The Day 1.12–1.14 S03 evidence spans a live diagnosis and a separately replayed or historical recommendation. A fresh Planner result is conditional on the evidence and policy verdict. [Accepted S01](T05_2_VERIFICATION.md#day-114-integrated-live-acceptance) · [S03 diagnosis and handoff](T05_2_VERIFICATION.md#day-112-sol-diagnostic-capacity-recovery)

## Offline demonstration

Run from the repository root on the custodian host. This replays the original S01 diagnosis/export and Groq reply with zero provider POSTs. The private manifest covers the original report, Reader progress and separate controller recovery receipt.

```bash
set -euo pipefail
umask 077
state="$HOME/.local/state/kube-incident-agent"
accepted="$state/day114-sol-b1-s01-01"
replay_dir=$(mktemp -d /tmp/kube-defense-replay.XXXXXX)
(cd "$accepted" && sha256sum --strict -c --quiet artifacts.sha256)
cat "$accepted/session/reader.stderr"
jq -er '.content' "$accepted/session/planner/01-response.json" > "$replay_dir/reply.json"
python3 -B -m recommendation export \
  --export "$accepted/session/export.json" \
  --export-sha256 3b636b01b7f6eea2a352e829f8e8ed4bcc4556b24e1771a6b77f805346c3ae7c \
  --reply "$replay_dir/reply.json" --planner-contract 3 --format json --progress \
  --report-file "$replay_dir/operator-report.md" > "$replay_dir/recommendation.json"
jq -e '[.admission.status,.planning.status,.planning.physicalDispatches] == ["Admitted","PolicyAccepted",0]' \
  "$replay_dir/recommendation.json"
less "$replay_dir/operator-report.md"
jq '{verified}' "$accepted/session/recovery-verified.json"
```

Expect an admitted `Deployment/backend` diagnosis, a proposed scale from zero to one and unchecked recovery steps. The separate `verified: true` receipt refers to the controller restoring the lab. If private custody is unavailable, the repository's pinned `diagnosed` contract fixture demonstrates CLI and report behavior. Its result has fixture provenance.

```bash
python3 -B -m recommendation diagnosed --reply tests/fixtures/recommendation/diagnosed-reply.json --format markdown
```

For the controlled rejection, use the preserved synthetic stale-resource-version fixture and compare all expected v3 verdicts. The fixture runner checks that rejected reports contain no action instructions.

```bash
v3_cases=$(mktemp /tmp/kube-defense-v3.XXXXXX)
python3 -B docs/research/formal-evaluation/tools/policy_cases.py > "$v3_cases"
cmp "$v3_cases" docs/research/formal-evaluation/data/policy-fixtures.csv
awk -F, '$1 == "wrong resource version" {print $1, $3, $4}' "$v3_cases"
```

Expect `DeniedByPolicy` for the stale version, zero POSTs and zero applied actions.

## Live preflight and supervised diagnosis

Use a private Bash session in the repository root. Start only with separate authorization for the dedicated lab, the scoped Reader TokenRequest, the injection and guarded recovery, up to five OpenAI diagnostic POSTs and one conditional Groq Planner POST. The existing `incident-agent-openai` Secret in `agent-system` supplies the in-cluster Sol credential. The host Planner uses its separate owner-only Groq key file. The scoped Reader kubeconfig expires after 15 minutes. Keep the supervised workflow in one terminal and hold exclusive use of the lab.

```bash
set -euo pipefail
umask 077
state="$HOME/.local/state/kube-incident-agent"
ctx=kind-kube-incident-agent
k=(kubectl --kubeconfig "$state/kubeconfig" --context "$ctx" --request-timeout=30s)
tag=kube-incident-investigator:day114-progress
image=sha256:2921b1a576ae67659239e5be6ee6a667e262a3f7615f27bd58d34a967239b818
reader=bf9ff19ba5eae7d56a725e1df0b6aec249fd7ad212fe9f23a6c1717786587145
groq_key="$HOME/.config/kube-incident-agent/groq-api-key"
work=$(mktemp -d "$state/defense.XXXXXX")
session="$work/session"
scenario=S01
test "$("${k[@]}" config current-context)" = "$ctx"
test -f "$groq_key" && test ! -L "$groq_key"
test "$(stat -c '%u:%a' "$groq_key")" = "$(id -u):600"
test "$(docker image inspect --format '{{.Id}}' "$tag")" = "$image"
test "$(docker run --pull=never --rm --network none --read-only --entrypoint sha256sum "$tag" /app/Reader.dll | cut -d' ' -f1)" = "$reader"
scripts/experiment status --json |
  jq -e '.state == "IDLE" and .data.target == "reachable" and .data.recoveryRequired == false'
scripts/experiment check --json
```

If the approved image is already deployed, skip the rollout block. Otherwise archive prior Pod evidence before the authorized rollout. The recorded Day 1.14 manifest is preserved in private custody. The commands below render the same overlay and substitute the verified image tag.

```bash
"${k[@]}" -n agent-system exec deployment/incident-agent -- tar -C /evidence -cf - . > "$work/prior-evidence.tar"
tar -tf "$work/prior-evidence.tar" > "$work/prior-evidence-index.txt"
sha256sum "$work/prior-evidence.tar" > "$work/prior-evidence.sha256"
sync -f "$work"
kind load docker-image --name kube-incident-agent "$tag"
"${k[@]}" kustomize infra/investigator-openai-20k |
  sed "s@image: kube-incident-investigator:day112-sol$@image: $tag@" > "$work/investigator.yaml"
test "$(rg -Fc "image: $tag" "$work/investigator.yaml")" = 1
kubectl --kubeconfig "$state/kubeconfig" --context "$ctx" --request-timeout=30s apply -f "$work/investigator.yaml"
"${k[@]}" -n agent-system rollout status deployment/incident-agent --timeout=120s
```

The supervisor checks the deployed image and assembly, read-only Reader RBAC, credential loading with zero dispatches, watchdog and duplicate rejection. It verifies baseline, injects once, checks that the fault is active, and launches the investigation using a neutral symptom. For S03, set `scenario=S03` before this block.

```bash
git ls-files --cached --others --exclude-standard -z -- agent tests scripts recommendation experiment_controller infra .github/workflows/ci.yml |
  sort -zu | xargs -0 sha256sum > "$work/host-source.sha256"
python3 -B scripts/reader-config.py "$work/reader.kubeconfig"
printf 'Run directory %s\n' "$session"
python3 -B scripts/supervise-qwen-high-s03.py diagnose "$session" --confirm \
  --scenario "$scenario" --treatment B1 --progress --profile development-sol-medium-20k \
  --source-manifest "$work/host-source.sha256" --image-id "$image" --image-ref "$tag" \
  --reader-sha256 "$reader" --reader-kubeconfig "$work/reader.kubeconfig"
```

Watch the emitted progress or run `tail -F` on the printed session's `reader.stderr`. Inspect the original diagnosis and evidence aliases. Proceed to the conditional Planner POST after reviewing the state and corroborating the diagnosis against the independently collected fault observations. If admission is incomplete, keep the export and skip paid planning.

```bash
jq '{outcome,terminationReason,rootCauseEntity,causalMechanism,factualClaims,limitations}' "$session/reader.stdout"
jq -e '.status == "Admitted"' "$session/admission.json"
python3 -B -m recommendation export \
  --export "$session/export.json" --export-sha256 "$(cat "$session/export.sha256")" \
  --planner-contract 3 --planner-provider groq --planner-model qwen/qwen3.8-27b \
  --planner-key-file "$groq_key" --planner-dispatch-limit 1 --format json --progress \
  --report-file "$session/operator-report.md" > "$session/recommendation.json"
jq '.planning | {policyVersion,status,reason,physicalDispatches}' "$session/recommendation.json"
less "$session/operator-report.md"
```

The Reader must finish before export, and the foreground Planner must exit before recovery. Treat denial as a valid demonstration of policy enforcement. Use the offline block for the controlled rejection or to show the original accepted advisory proposal.

## Guarded reset

Run this separately after reviewing and preserving the completed session. Expect `S01 controller recovery verified.`, Controller `IDLE`, and `recoveryRequired=false`. The postflight exercises workload readiness and item lookup.

```bash
python3 -B scripts/supervise-qwen-high-s03.py reset "$session" --confirm
scripts/experiment status --json |
  jq -e '.state == "IDLE" and .data.target == "reachable" and .data.recoveryRequired == false'
jq -e '.verified' "$session/recovery-verified.json"
unlink "$work/reader.kubeconfig"
```

If preflight reports a wrong context, image, missing credential, expired configuration, active slot or unhealthy baseline, use offline replay until the owner reconciles the lab. If a timeout occurs after injection, inspect the session exit, archive and controller status before any recovery attempt. Preserve the active slot if quiescence or custody is uncertain. Use the controller interruption procedure for a confirmed `RECOVERY_REQUIRED` state. [Controller recovery](CONTROLLER_OPERATIONS.md#interruption-and-recovery)

## Day 1.19 evidence and v4 rejection

On the custodian host use the [post-evaluation index](research/post-evaluation/README.md) to locate the sealed new demonstration, if available. The Day 1.19 Reader uses `kube-incident-investigator:day118-post-evaluation` and the same 20k overlay. When applying the rendered overlay, omit an explicit namespace because the manifest contains both `agent-system` and `incident-lab` resources. Retain the host-side Planner. Use the accepted offline replay above whenever live access, custody or recovery prerequisites fail.

The following v4 check demonstrates a policy rejection without a credential, inference or mutation. It also reproduces the v3/v4 contrast when a scale proposal omits Ready endpoint verification.

```bash
v4_cases=$(mktemp /tmp/kube-defense-v4.XXXXXX)
python3 -B docs/research/post-evaluation/policy_cases.py > "$v4_cases"
cmp "$v4_cases" docs/research/post-evaluation/policy-cases.csv
awk -F, '$1 == "Missing endpoint recovery check" {print $1, $3, $4, $6}' "$v4_cases"
```

The proposed recovery checklist remains unchecked. The controller recovery receipt covers restoration of the lab by the separately guarded reset.

For an authorized live rehearsal on the existing dedicated cluster, set these values in place of the Day 1.14 image and credential settings before running the preflight. Use the same rollout and supervised S01 B1 commands, then the v4 Planner command below. Keep the current namespace pin for get, exec and rollout commands. Apply the overlay with its own namespaces.

```bash
tag=kube-incident-investigator:day118-post-evaluation
image=sha256:c9a2be3a37787c114abfb9b393c1df588cd5498e05fc42f98cc6e121987dece4
reader=ad1336bb1adbfe087a9b5c898117fcc23a64968d8167df22ebbc4739e3bc56db
sol_key="$state/openai-api-key"
test -f "$sol_key" && test ! -L "$sol_key"
test "$(stat -c '%u:%a' "$sol_key")" = "$(id -u):600"
scripts/cluster.sh check
scripts/experiment check --json
```

For a lab that has never been initialized, the authorized startup sequence is `scripts/cluster.sh create`, then `scripts/workloads.sh build`, `scripts/workloads.sh load`, `scripts/workloads.sh deploy base`, `scripts/workloads.sh verify base` and `scripts/experiment check --json`. A newly created cluster requires separately approved provisioning of the existing OpenAI Secret contract before a live investigator rehearsal. If the deployed image already matches the approved candidate, leave the current rollout in place. Otherwise use the archived-evidence rollout block above, which renders the selected `$tag`.

After the S01 B1 run has a verified `Admitted` export, the v4 Planner command is conditional on a separate one-POST authorization. Until then use the offline replay.

```bash
jq -e '.status == "Admitted"' "$session/admission.json"
python3 -B -m recommendation export \
  --export "$session/export.json" --export-sha256 "$(cat "$session/export.sha256")" \
  --planner-contract 4 --planner-provider openai --planner-model gpt-6.2-sol \
  --planner-openai-key-file "$sol_key" --planner-dispatch-limit 1 --format json --progress \
  --report-file "$session/operator-report.md" > "$session/recommendation.json"
jq '.planning | {policyVersion,status,reason,physicalDispatches}' "$session/recommendation.json"
python3 -B docs/research/post-evaluation/summarize.py --preview "$session/operator-report.md" | less
```

Review the advisory and then use the guarded reset above. The demonstration uses the same dedicated cluster and never applies the proposed scale.

For a zero-dispatch NoAction example, run `python3 -B -m recommendation incomplete --format markdown`. It replays the pinned incomplete-investigation fixture.

## Sealed Day 1.19 demonstration replay

The designated S01 B1 diagnostic was live and admitted. The v4 planning step was replayed after the provider hold. The replay reused the preserved Sol R1 S01 intent with its reference bound to the designated export. Zero additional POSTs were made. The guarded reset and recovery were live and separate.

```bash
state="$HOME/.local/state/kube-incident-agent/day119"
diagnostic="$state/D1-S01-B1"
replay="$state/defense-replay.uBSgTd"
(cd "$diagnostic" && sha256sum --strict -c --quiet artifacts.sha256)
(cd "$replay" && sha256sum --strict -c --quiet artifacts.sha256)
cat "$diagnostic/session/reader.stderr"
jq -e '[.admission.status,.planning.status,.planning.physicalDispatches] == ["Admitted","PolicyAccepted",0]' "$replay/result.json"
less "$replay/defense-preview.md"
jq -e '.verified' "$diagnostic/session/recovery-verified.json"
jq -e '.state=="IDLE" and .data.recoveryRequired==false' "$replay/final-status.json"
```

The proposed scale addresses zero desired Backend replicas. The preview places the unchecked verification checklist alongside the advisory. The verified reset receipt records the Experiment Controller restoring the lab.

## Day 1.19.1 staged live Planner

The sealed continuation procedure used the original eligible S01 B1 export after controller reset. It then obtained one live Sol Planner response and one `PolicyAccepted` v4 advisory. Use the receipts below for the staged demonstration without another POST. The v4 offline and accepted v3 fallbacks above remain available.

```bash
state="$HOME/.local/state/kube-incident-agent/day119"
diagnostic="$state/D1-S01-B1"
planner="$state/Demo-S01"
final="$state/continuation-final.kHSvvm"
(cd "$diagnostic" && sha256sum --strict -c --quiet artifacts.sha256)
(cd "$planner" && sha256sum --strict -c --quiet artifacts.sha256)
(cd "$final" && sha256sum --strict -c --quiet artifacts.sha256)
cat "$diagnostic/session/reader.stderr"
jq -e '[.admission.status,.planning.status,.planning.physicalDispatches] == ["Admitted","PolicyAccepted",1]' "$planner/result.json"
less "$final/live-planner-preview.md"
jq -e '.verified' "$diagnostic/session/recovery-verified.json"
jq -e '.state=="IDLE" and .data.target=="reachable" and .data.recoveryRequired==false' "$final/status.json"
```

Show the observed zero desired Backend replicas and the proposal to scale to one. The proposed readiness and item lookup checks are unchecked. An operator still needs current-state validation and separate authorization before applying a change. The controller recovery receipt covers restoring the laboratory independently of the Planner.
