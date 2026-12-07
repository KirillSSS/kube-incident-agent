# Day 1.19 post-evaluation validation

Start with the [primary report](REPORT.md). [Prospective protocol](PROTOCOL.md) · [Frozen assignments](assignments.csv) · [Defense runbook](../../DEFENSE_RUNBOOK.md)

- [Technical ledger](execution.csv), [provider-attempt ledger](provider-attempts.csv) and [resource summaries](metrics.json).
- [Matched Planner pairs](planner-pairs.csv), [technical-outcome figure](technical-outcomes.svg), [paired Planner latency](planner-latency.svg), [repetition comparisons](consistency.csv) and [offline policy cases](policy-cases.csv).
- [Independent assessment prompt](HANDOFF.md). The custodian shares only the opaque private review directory listed in the primary report.

The [continuation amendment](CONTINUATION.md) records the one-time authorization for eligible unstarted slots. The original published dataset is available at Git checkpoint `c2f587f`. The combined execution ledger retains each original disposition and identifies the collection cohort.

## Reproduction and custody

[Public artifact checksums](SHA256SUMS) cover the released protocol, datasets, figures and tools.

Raw evidence and provider payloads are under `~/.local/state/kube-incident-agent/day119/`. Each completed assignment contains `artifacts.sha256`. Its status is released only if the seal verifies. The root `freeze.sha256` binds the assignment list, protocol, rubric, candidate and source manifest, rendered deployment, runner snapshot and matched request hashes. The original, pre-dispatch deployment attempt remains in `day119-pre-dispatch/`. No assignment had started when the namespace-selection command was corrected. The archived runner amendment binds the post-recovery journal reader correction and conservative accounting correction without changing the prospectively frozen design.

```bash
state="$HOME/.local/state/kube-incident-agent/day119"
(cd "$state" && sha256sum --strict -c --quiet freeze.sha256)
python3 -B tests/replay_post_evaluation.py
python3 -B docs/research/post-evaluation/policy_cases.py
python3 -B docs/research/post-evaluation/summarize.py --continuation
```

Run from the repository root. The summary scripts use sealed artifacts and issue zero POSTs. To produce a fresh private assessor snapshot, run `python3 -B docs/research/post-evaluation/summarize.py --continuation --blind` on the custodian host. Keep the separately stored mapping out of the review directory. Never share raw session archives, credentials, controller records or prior blinded mappings.

The one-time live continuation is recorded under the private `continuation-v1/` directory, with its own freeze, preflight, checkpoint, dispositions and final manifest. The existing per-assignment locations are retained. The continuation command is `python3 -B docs/research/post-evaluation/continue_study.py`. It refuses to open a second continuation if the initial eligible roster or receipt history has changed. See the [controller interruption procedure](../../CONTROLLER_OPERATIONS.md#interruption-and-recovery) for a current slot with unresolved recovery.
