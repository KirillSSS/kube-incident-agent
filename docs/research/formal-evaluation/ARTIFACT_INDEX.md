# Custody and reproduction

The private root is `~/.local/state/kube-incident-agent/`. Verify each available manifest with `sha256sum --strict -c artifacts.sha256` from its directory. For Day 1.15, the Git base is `e24f3e8c435d7dc25a6417d966c0da284c365acf`. The Reader release config ID is `sha256:5ed9c33e579d95cd9191b744d75e6a4823b16dbdfb70747004b4821833c10786` and the Reader assembly SHA-256 is `206347c123b8d266e5a76eb0ce2496899a232b9c42b542497364c1226297a2e1`. The manifests retain the changed source files, candidate diff and rendered deployments.

| Private scope relative to the root | Material |
| --- | --- |
| `day115/g5-sol` | First rendering failure before rollout, injection and dispatch |
| `day115/g5-sol-resume` | Reproduced Sol rollout and two independent S02 B1/C1 cycles |
| `day115/g5-qwen` | Qwen rollout and per-slot S03 G5 artifacts |
| `day115/formal` | Formal custody when initialized. Assignment snapshot, oracle, runner, freeze pins and separate per-slot directories |
| `day115/formal/matched-offline-r1-c6twwoe8` | Exact offline Path A/B wire bodies, matching export and context digests, and separate private historically bound references |
| `day115/formal/matched-offline-r3-du04wi98` | Seven exact offline round-three Planner bodies and the S02 Path B missing-identity disposition |
| `day16-focused-live-01/A-01`, `day19-qwen-high-01/session` | Historical Qwen 3,000 and 6,900 finalization failures |
| `day110-qwen-capacity-01` | Preserved exact final-only request and 16,000-cap replay |
| `day111-sol-b1-01/session`, `day112-sol-b1-01/session` | Sol 16k abstention, Sol 20k diagnosis and original Planner result |
| `day113-path-a-planner-01`, `day114-sol-b1-s01-01` | Preserved policy-accepted advisory recommendations and related assessments |

Day 1.15 diagnostic slot receipts include the start pins, archived journal, exact export and digest, typed admission, operator progress, watchdog and original-process exit proofs, independent controller record, postflight and manifest. Planner slots retain the exact private packet, durable per-POST reservation, provider receipt, terminal result and report. Use the sanitized data tables for thesis writing and consult private originals by slot and recorded digest when checking a result.

The final assessment snapshot is `day115/formal/assessment-3e98e813d6e647f4a67554c8f242a583`. The original core snapshot is `day115/formal/assessment-82190122ea1e4aa7bf1d486ea78175eb`. Start review with the [assessor handoff](ASSESSOR_HANDOFF.md). The Qwen formal hold is recorded separately at `day115/formal/qwen-diagnostic-hold.json`.


## Day 1.17 custody and reproduction

- Primary seal and outputs are in `~/.local/state/kube-incident-agent/day116-primary-assessment-pqlfbl43/`.
- Second seal, output and historical SHA256SUMS are in `~/.local/state/kube-incident-agent/day116-3-assessment-ApZC1A31/`. The original ratings SHA-256 is `3953b0bb10460ae9443b2be19940642b7063b45f1f3b3c7051ebcf4f33c742a8`.
- The pre-unblinding comparison and its seal are in `~/.local/state/kube-incident-agent/day117-reconciliation/`. The blind reconciliation SHA-256 is `b4ccdf14a0557db6d4eeae65ad5b6b3ac6406a71bc09709f80a25a6bae8db7f3`. The same directory holds a separately sealed private controlled join. Share the sanitized data only.
- After verifying the source holds and archives, the two redundant untracked assessment directories were removed. Both content seals and all original bytes are preserved in private custody.

On the custodian host, run the existing `tools/summarize.py` from the repository root to verify diagnostic journals and export bindings and reproduce the technical ledger. Then run `python3 -B docs/research/formal-evaluation/tools/reconcile_assessments.py release` to validate the blind seal, private archives and slot bindings, replay Policy Gate, and reproduce the sanitized final metrics. Run `python3 -B docs/research/formal-evaluation/tools/plot_consumption.py` to regenerate the figures. No provider or Kubernetes access is required.
