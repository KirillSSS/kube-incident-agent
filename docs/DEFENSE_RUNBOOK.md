# Thesis defense runbook

Use the live-accepted Day 1.14 Reader and the Groq Policy Gate v3 path for the live demonstration. S01 is the primary scenario. Its verified symptom was HTTP 502 on API item lookup while the API stayed locally Ready and Backend desired replicas were zero. S03 is an alternative with a Service selector mismatch and a Ready Backend Pod. The Day 1.12–1.14 S03 evidence spans a live diagnosis and a separately replayed or historical recommendation. A fresh Planner result is conditional on the evidence and policy verdict. [Accepted S01](T05_2_VERIFICATION.md#day-114-integrated-live-acceptance) · [S03 diagnosis and handoff](T05_2_VERIFICATION.md#day-112-sol-diagnostic-capacity-recovery)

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
  sed 's@image: kube-incident-investigator:day112-sol$@image: kube-incident-investigator:day114-progress@' > "$work/investigator.yaml"
test "$(grep -c 'image: kube-incident-investigator:day114-progress$' "$work/investigator.yaml")" = 1
"${k[@]}" apply -f "$work/investigator.yaml"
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
