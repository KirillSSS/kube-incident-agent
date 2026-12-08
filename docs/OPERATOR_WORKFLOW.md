# Operator workflow and deployment decision

Use the [defense runbook](DEFENSE_RUNBOOK.md) for the accepted S01 sequence and historical offline replay. The post-evaluation Planner is explicitly selected with `--planner-contract 4`. Its provider choices are `--planner-provider groq --planner-model qwen/qwen3.8-27b` with `--planner-key-file`, or `--planner-provider openai --planner-model gpt-6.2-sol` with `--planner-openai-key-file`. Both require one authorized dispatch at most and the same trusted export or reference admission. V3 remains the default. [Offline verification and prospective protocol](research/POST_EVALUATION_ENGINEERING.md)

For the Day 1.22 candidate, `--engineering-candidate` selects Sol Medium with the newer prompt and Policy Gate v4 for Planner export. Technical admission precedes independent corroboration and conditional planning. The defense uses the sealed Day 1.19.1 S01 replay for an accepted advisory. The fresh Day 1.23.1 S01 session demonstrates a grounded diagnosis and a v4 refusal with separate controller recovery. [Day 1.23 validation](DAY_1_23_VALIDATION.md)

For the Day 1.24b host candidate, select `--final-candidate`. Preview with `--format request` before a paid dispatch. The compact wire context retains the original view references and Policy Gate evaluates the complete admitted packet with revision `acquisition-v1`. The Markdown report and Console verify the recorded policy revision before displaying an accepted advisory. `--release-candidate` selects the first Day 1.24 context format for replay. [Day 1.24 validation](DAY_1_24_RELEASE.md)

Markdown and the Console show a rejected v4 change intent under **Unverified proposal — requires manual review** when the original structured reply can be matched to the recorded attempt. The section describes the action class, in-scope target and visible target evidence through report aliases. The original verdict and exact refusal reason stay visible. The display excludes rejected parameters, raw Planner prose, and executable material. The private receipt retains the original reply and intent for audit. CLI progress adds the same warning label on stderr. The machine-readable result is unchanged.

An accepted advisory requires a fresh read of the target identity, resource version, current state and supporting observations, plus separate operator authorization. Its verification checks are proposed steps. An independently verified controller reset is a separate receipt. A genuine NoAction, unavailable Planner result or invalid reply without a usable change intent retains its own outcome. The action catalogue covers scale, Service selector, readiness probe and upstream configuration. Service target-port changes remain outside the catalogue.

## Diagnose and review

Run the read-only CLI with an explicitly configured provider, model, profile and dispatch allowance. The incident document contains a UUID, namespace `incident-lab`, `schemaVersion: 1` and a neutral `symptom`. In an operational session the operator supplies the observed symptom. Research faults and controller ground truth belong to the separate supervised procedure.

```bash
umask 077
kubectl --context "$APPROVED_CONTEXT" -n agent-system exec -i "$AGENT_POD" -- \
  env INVESTIGATION_TREATMENT=B1 INVESTIGATION_DISPATCH_LIMIT=5 \
  dotnet Reader.dll investigate gpt-6.2-sol --progress \
  < "$PRIVATE_RUN/incident.json" > "$PRIVATE_RUN/reader.stdout"
```

This example requires the Sol 20k profile and provider projection on the Pod and a Reader build containing Day 1.13 progress support. Progress is optional stderr. Stdout carries the existing result JSON. The CLI writes its structured journal in `/evidence`. The process exit code and stdout alone are insufficient to establish custody or quiescence. [Trusted workflow and lifecycle](ARCHITECTURE.md#12-minimal-controller-integration-and-reproducible-demonstration-mvp--eval)

For the supervised research procedure, use `scripts/supervise-qwen-high-s03.py diagnose` with the reviewed identities, scope and explicit authorization in the Day 1.10–1.12 records. It performs controller setup, confirms termination and supplies the trusted export and independently retained digest. Its diagnostic run is separate from semantic adjudication, Planner authorization and controller recovery. Keep the existing supervisor and reset procedure for research slots. For an ordinary incident, use the direct diagnostic CLI and the approved custody and admission steps for the same export triple. Never use an operator-declared checksum alone as a substitute for trusted export and independent admission. [Supervised procedure](T05_2_VERIFICATION.md#proposed-first-supervised-sol-experiment)

After reviewing the admitted diagnosis, the operator can invoke the shared recommendation CLI from a trusted run directory. The explicit live options permit the specified number of Planner dispatches. Use a new report path and a run directory dedicated to the authorized slot. The live CLI reserves attempts durably under `planner/` beside the export and refuses a directory already used for planning.

```bash
python3 -B -m recommendation export \
  --export "$PRIVATE_RUN/export.json" \
  --export-sha256 "$TRUSTED_EXPORT_SHA256" \
  --planner-key-file "$APPROVED_PLANNER_KEY_FILE" \
  --planner-dispatch-limit 1 --format json --progress \
  --report-file "$PRIVATE_RUN/operator-report.md" > "$PRIVATE_RUN/recommendation.json"
```

In the matched research procedure, Path B uses the same pinned export plus a host-custodian reference at `path-b/reference.json` beside it. Add `--reference "$PRIVATE_RUN/path-b/reference.json" --reference-sha256 "$TRUSTED_REFERENCE_SHA256"`. The consumer verifies the reference file's digest, incident and export binding, and the subject's historical UID in the exact shared views. The live reference invocation requires a one-POST allowance and reserves it under `path-b/planner/`. Keep case metadata, expected actions and post-recovery observations outside the reference request. [Formal protocol](research/FORMAL_EVALUATION_PROTOCOL.md)

The Markdown renderer presents a short incident overview, evidence aliases with full historical references, policy status, an advisory parameter comparison and an unchecked recovery checklist. The operator revalidation note is renderer guidance. Evidence and Planner prose remain historical. Runtime progress on stderr distinguishes HTTP status from tool success and distinguishes Service from direct Pod probes. Partial outputs report the available projection. Structured results remain on stdout.

Use the command without the key and dispatch options for an abstained or incomplete investigation. The CLI emits `NoAction` with no inference. Use `--reply "$RECORDED_REPLY"` without live options for an offline reproduction. `--format markdown` prints a standalone Markdown report. `--format text` preserves historical plain-text rendering. Policy decisions in the report are advisory. Review the present resource identity, version, current state and supporting observations before considering any change.

## Supervised Day 1.14 example

The S01 development slot used the Day 1.13 Reader with progress support and the existing 20k overlay with the approved local release image reference. Before any lab change, verify the pinned dedicated context, exclusive ownership, idle baseline, expected Docker config ID, release assembly digest and source manifest. Verify the configured OpenAI projection and authenticate the read-only RBAC checks with the short-lived scoped kubeconfig. Archive the prior Pod evidence before rollout. The supervisor independently checks the active fault and supplies the Reader with a neutral incident document. The following commands document the authorized sequence. Use a new private session directory for any separately authorized run. [S01 run and candidate identities](T05_2_VERIFICATION.md#day-114-integrated-live-acceptance)

```bash
python3 -B scripts/supervise-qwen-high-s03.py diagnose "$PRIVATE_RUN" --confirm \
  --scenario S01 --progress --profile development-sol-medium-20k \
  --source-manifest "$CANDIDATE_MANIFEST" --image-ref "$APPROVED_IMAGE_REF" \
  --image-id "$APPROVED_IMAGE_ID" --reader-sha256 "$APPROVED_READER_SHA256" \
  --reader-kubeconfig "$SCOPED_READER_KUBECONFIG"
```

In another terminal, `tail -F "$PRIVATE_RUN/reader.stderr"` shows runtime progress while `reader.stdout` carries machine JSON. Check `diagnostic-reservation.json`, `quiescent.json`, `archive.json` and the digest and admission for `export.json`. Assess the original diagnosis against the separately stored controller evidence. The Planner command above records reservations, original response and policy decision under `planner/` and emits JSON and Markdown. For Day 1.14 the supervisor used a separate `planner.stderr` and waited for the Planner process to exit before sealing the pre-reset artifacts.

After confirming both processes have stopped, preserving the original evidence and reviewing the report, use the same session directory for the separately guarded reset. If process or export status is uncertain, keep the active slot and reconcile it under the documented controller procedure. [Interruption and recovery](CONTROLLER_OPERATIONS.md#interruption-and-recovery)

```bash
python3 -B scripts/supervise-qwen-high-s03.py reset "$PRIVATE_RUN" --confirm
scripts/experiment status --json
```

Day 1.14 retained `session/operator-report.md`, `session/reader.stderr`, `session/recommendation.json`, the provider receipts and the pre-reset and final seals under the owner-only `~/.local/state/kube-incident-agent/day114-sol-b1-s01-01/`. The report remains a historical advisory record, and recovery verification is in the controller record.

## Minimal in-cluster increment after the thesis milestone

Keep the existing host-side Planner for the December 7 deliverable. Packaging is feasible, but validating a changed trust boundary and rerunning deployment checks would compete with the remaining formal evaluation. The operational option with the smallest security regression is a companion container in the existing investigator Pod, invoked on demand by the existing CLI workflow. Keep one logical deployment and retain the Experiment Controller, lab admin credentials, private ground truth and research scoring on the host.

- Package `recommendation/` in a pinned Python image along with its four standard-library verifier modules, `tests/verify_first_investigation.py`, `tests/foundation_trace.py`, `tests/shared_capacity.py` and `tests/treatment_trace.py`. Preserve the source layout expected by `recommendation/inputs.py`. Exclude fixtures, rubrics, controller records and kubeconfigs. Keep Path B host-only for evaluation. Exercise `python3 -m recommendation export` offline in the built image.
- Extend `infra/agent/deployment.yaml` through an opt-in investigator overlay. Give only the Reader the scoped Kubernetes token projection and diagnostic credential. Disable automatic token mounts and explicitly project the Reader token, CA and namespace at its current expected path. Mount the Planner key only into the companion. Keep the existing reader RBAC and use non-root users, read-only roots, bounded storage and explicit resources. Verify in each container that the other credential and token are inaccessible. Packing Python into the .NET image would reuse one process container but put both provider credentials in its mount namespace and add Python to the Reader image.
- Keep trusted admission on the existing digest-pinned export boundary. Let the companion read the closed export from a bounded shared handoff volume and receive the expected digest through the trusted invocation. Persist Planner reservations and reports separately from diagnostic evidence. The supervisor still independently verifies the original process, trace and custody before authorizing planning. Component placement supplies no authority to inject, reset or remediate.
- Update `tests/verify_reader_isolation.py` for the opt-in two-container deployment, and `scripts/supervise-qwen-high-s03.py` only if a later deployment needs explicit container selection and bounded companion invocation. Verify image pins, read-only access, projections, duplicate and uncertain delivery, cancellation of both processes, artifact survival and export before recovery. Measure Pod resource use and preserve matched conditions across treatments before including this deployment in formal evaluation.

## Day 1.19 operator evidence

The [post-evaluation index](research/post-evaluation/README.md) links the Day 1.19 supervised workflow, technical data and sealed custody instructions. For v4 with Sol Medium, pass `--planner-contract 4 --planner-provider openai --planner-model gpt-6.2-sol --planner-openai-key-file "$APPROVED_PLANNER_KEY_FILE"`. For Groq, pass the v4 contract and the Groq provider, model and credential flags above. Read the report from the explicit `--report-file` path. Consult the separate controller receipt for actual laboratory recovery. The [runbook's offline rejection](DEFENSE_RUNBOOK.md#day-119-evidence-and-v4-rejection) exercises v4 with zero POSTs.
