# Operator workflow and deployment decision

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

Use the command without the key and dispatch options for an abstained or incomplete investigation. The CLI emits `NoAction` with no inference. Use `--reply "$RECORDED_REPLY"` without live options for an offline reproduction. `--format markdown` prints a standalone Markdown report. `--format text` preserves historical plain-text rendering. Policy decisions in the report are advisory. Review the present resource identity, version, current state and supporting observations before considering any change.

## Minimal in-cluster increment after the thesis milestone

Keep the existing host-side Planner for the December 7 deliverable. Packaging is feasible, but validating a changed trust boundary and rerunning deployment checks would compete with the remaining formal evaluation. The operational option with the smallest security regression is a companion container in the existing investigator Pod, invoked on demand by the existing CLI workflow. Keep one logical deployment and retain the Experiment Controller, lab admin credentials, private ground truth and research scoring on the host.

- Package `recommendation/` in a pinned Python image along with its four standard-library verifier modules, `tests/verify_first_investigation.py`, `tests/foundation_trace.py`, `tests/shared_capacity.py` and `tests/treatment_trace.py`. Preserve the source layout expected by `recommendation/inputs.py`. Exclude fixtures, rubrics, controller records and kubeconfigs. Keep Path B host-only for evaluation. Exercise `python3 -m recommendation export` offline in the built image.
- Extend `infra/agent/deployment.yaml` through an opt-in investigator overlay. Give only the Reader the scoped Kubernetes token projection and diagnostic credential. Disable automatic token mounts and explicitly project the Reader token, CA and namespace at its current expected path. Mount the Planner key only into the companion. Keep the existing reader RBAC and use non-root users, read-only roots, bounded storage and explicit resources. Verify in each container that the other credential and token are inaccessible. Packing Python into the .NET image would reuse one process container but put both provider credentials in its mount namespace and add Python to the Reader image.
- Keep trusted admission on the existing digest-pinned export boundary. Let the companion read the closed export from a bounded shared handoff volume and receive the expected digest through the trusted invocation. Persist Planner reservations and reports separately from diagnostic evidence. The supervisor still independently verifies the original process, trace and custody before authorizing planning. Component placement supplies no authority to inject, reset or remediate.
- Update `tests/verify_reader_isolation.py` for the opt-in two-container deployment, and `scripts/supervise-qwen-high-s03.py` only if a later deployment needs explicit container selection and bounded companion invocation. Verify image pins, read-only access, projections, duplicate and uncertain delivery, cancellation of both processes, artifact survival and export before recovery. Measure Pod resource use and preserve matched conditions across treatments before including this deployment in formal evaluation.
