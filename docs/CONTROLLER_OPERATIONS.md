# Ubuntu operator guide

Use the Ubuntu host and OS account that owns the dedicated three-node kind lab. The checkout used for this installation is:

```bash
cd /home/kirill/projects/auk-thesis-agent/kube-incident-agent
scripts/experiment --help
```

Python 3.10+, Git, Docker, kind and kubectl must be available. T01 must already be running and T02 base deployed with the current source build and image identity records in `.workloads/`. The launcher uses the Python standard library. No package installation, virtual environment, shell activation or controller configuration is required. From another directory use the absolute path to `scripts/experiment`.

The controller pins the OS account's `~/.local/state/kube-incident-agent/kubeconfig`, context `kind-kube-incident-agent` and namespace `incident-lab`. It compares the kind endpoint and CA and records resource UIDs. Reserve the lab exclusively for the entire trial. The lock coordinates controller commands from this installation. Independent kubectl users, other OS accounts and T02 mutation scripts can still change the cluster.

## Commands and effects

| Command | Purpose and effect |
| --- | --- |
| `scripts/experiment list` | List implemented scenarios locally. |
| `scripts/experiment check` | Read-only T01 and T02 checks, canonical stateless configuration, readiness, endpoints and item fixture. |
| `scripts/experiment inject S02` | Verify baseline, durably reserve the lab and verify the selected incident. Leave it active. |
| `scripts/experiment status` | Report the saved phase, run ID, artifact location and target reachability. A saved verification describes a past observation. |
| `scripts/experiment inspect` | Read the active incident and replace the local `evidence/manual.json`. |
| `scripts/experiment reset` | Recover the active run, confirm baseline and finalize the record. With an idle slot it only checks baseline. |
| `scripts/experiment validate S02` | Inject, verify and recover the selected incident. Success requires valid original evidence and verified recovery. |
| `scripts/experiment clean --run RUN_ID --yes` | Delete one eligible local run directory. Requires a complete, successful, finalized engineering validation. |

Only inject, active reset and validate can change Kubernetes resources. Read-only probes generate normal workload requests and logs. Clean permanently deletes local data. Keep failed, invalid and historical research records in private storage.

## Manual trial

Run the mutating commands only on an authorized, reserved lab. Review the baseline and stop if it fails.

```bash
cd /home/kirill/projects/auk-thesis-agent/kube-incident-agent
scripts/experiment list
if scripts/experiment check --verbose && scripts/experiment inject S02 --json; then
    scripts/experiment status --json
    scripts/experiment inspect --json
    scripts/experiment reset --json && scripts/experiment check
fi
```

Substitute any ID from `list`. Each active incident requires two consistent samples of the fault, a Ready API with local HTTP 200, and HTTP 502 on the API item lookup.

| ID | Evidence and recovery |
| --- | --- |
| S01 | Backend has zero desired and actual replicas, Pods and ready endpoints. Reset restores one replica. |
| S02 | Backend scales to zero first. After the old Pod and ready endpoint disappear, a single conditional patch sets the faulty readiness path and scales back to one. The replacement must run without restarts, stay NotReady and produce a fresh kubelet readiness HTTP 404 event. Reset handles both the intermediate scale-down and the faulty template. |
| S03 | The original Backend Pod stays Ready and returns the fixture over a direct Pod port-forward. The Service selector matches no Pods and EndpointSlices expose no endpoints. Reset restores the exact selector. |
| S04 | A literal origin for an absent cluster-local Service replaces the API template's upstream ConfigMap reference. A replacement Ready API Pod must log that hostname with a DNS or connection error for the same 502 request. Backend stays Ready and serves its fixture directly. Reset restores the ConfigMap reference and verifies the API rollout. |

## Automated acceptance

The accepted S01–S04 revision and retained live run IDs are recorded in
[T03 verification](T03_VERIFICATION.md). The API uses a shared client with a
10-second connection lifetime across all scenarios. Established connections can
briefly outlive Service endpoint removal, so S03 waits for independently observed
502 responses. Compare experiments using the same source build and connection
policy. A changed workload source requires the existing build/load/deploy and T02
identity verification workflow before acceptance.

Run the offline regression suite at any time. For an authorized live acceptance test, use the reviewed commit in a clean checkout. The harness checks the commit and dirty flag, runs exactly two sequential validations, verifies each private result and both fault observations, and confirms final IDLE and independent T01/T02 recovery.

```bash
(
    cd /home/kirill/projects/auk-thesis-agent/kube-incident-agent || exit $?
    python3 -m unittest discover -s tests -v || exit $?
    for scenario in S01 S02 S03 S04; do
        python3 tests/verify_s01.py --scenario "$scenario" --validations-only --confirm || exit $?
    done
)
```

A single engineering cycle is `scripts/experiment validate S04 --json`. The harness defaults to S01 when `--scenario` is omitted. Omitting `--validations-only` from the live harness also authorizes a manual trial before the two validations. The harness retains the records.

## Output, configuration and artifacts

Place options after the subcommand. All eight commands accept `--json` (one v1 result on stdout) and `--verbose` (command timings on stderr). Use `scripts/experiment validate --help` for options. Check, inject, inspect, status, reset and validate accept the four timeout/poll flags below.

| JSON setting | Default | Inclusive range | CLI flag |
| --- | ---: | ---: | --- |
| `command_timeout_seconds` | 30 | 5–120 | `--command-timeout` |
| `verify_timeout_seconds` | 120 | 15–600 | `--verify-timeout` |
| `reset_timeout_seconds` | 180 | 30–900 | `--reset-timeout` |
| `poll_interval_seconds` | 2 | 1–10 | `--poll-interval` |
| `log_tail_lines` | 100 | 20–1000 | Local config only |

Defaults are overridden by the optional private `config.json`, then by explicit CLI flags. Use `config/experiment.example.json` as a template. For an active run, status, inspect and reset use its saved settings and report a mismatch with current configuration. The private root is fixed independently of the working directory and ambient XDG settings.

Inspect locally with the following commands. Substitute the full run ID printed by the CLI.

```bash
state="$HOME/.local/state/kube-incident-agent/experiments"
ls -lt "$state/runs"
test ! -f "$state/config.json" || python3 -m json.tool "$state/config.json"
read -rp 'Run ID: ' run_id
run="$state/runs/$run_id"
for file in metadata ground-truth verification result; do
    test ! -f "$run/$file.json" || python3 -m json.tool "$run/$file.json"
done
cat "$run/lifecycle.jsonl"
ls "$run/evidence"
```

Metadata includes the saved effective configuration, scenario revision, Git identity, protected UIDs and original runtime images. Phase snapshots contain bounded observations, HTTP correlations and sanitized logs. Before entering ACTIVE, the controller collects the fault snapshot and checks the scenario's mandatory evidence, including any required correlated logs. The snapshot, its two samples and its verification entries carry the run ID. Their observation times must fall inside this run's verification phase. Historical records without these bindings remain available for inspection and cannot pass current acceptance or cleanup checks. Reset can write a separate pre-reset observation. Review `faultEstablished`, `evidenceComplete`, `valid`, `interrupted`, `comparable` and `reset` separately. While the active slot exists, any result on disk is provisional. If release is retried after the terminal journal marker, reset rechecks recovery and updates the result the marker references. An interrupt delivered after slot removal preserves the completed result. A recovered environment can have an invalid experiment. Keep ground truth and all controller records outside agent inputs.

To remove **one selected disposable validation**, first inspect its result, then use `scripts/experiment clean --run "$run_id" --yes`. Clean rejects active, unsuccessful, incomplete, manual and evaluation runs. Never delete the lock or active slot to perform retention.

## Interruption and recovery

- `IDLE` means no outstanding run. `BUSY` means a command holds the lock. The normal phases are `PREFLIGHT`, `INJECTING`, `VERIFYING`, `ACTIVE`, `RESETTING`, then a finalized record and an idle slot. A successful manual inject intentionally leaves the incident active until reset.
- To interrupt validation, send Ctrl+C once and allow bounded cleanup to finish. SIGTERM follows the same path. Use `scripts/experiment status --json` afterward. A killed host/process can leave a durable slot. A later reset of an abandoned validation records an unsuccessful trial.
- For `RECOVERY_REQUIRED`, keep the lab reserved, restore access to the same instance and run `scripts/experiment reset --verbose`. Reset validates the saved scenario plan. Optional pre-reset observations share at most five seconds and one fifth of the remaining reset budget. Final checks compare the original resource identities and runtime images. A different rendered manifest hash blocks recovery with exit 6. Restore the original manifests and retry reset. A successful retry releases the slot and retains the unsuccessful trial outcome. Different runtime images or replacement of an unaffected Pod invalidate comparability even after a verified reset. A changed protected UID blocks automatic release.
- Scenario patches test UID, old field values and the target's opaque resourceVersion. S02–S04 persist the last patch intent before writing. If injection timed out and the original version is still current, a late request can still commit. The controller retains the slot. Restore API connectivity, let the request settle, then retry reset. A read-only observation of one replica at the same version cannot establish cancellation. If the object version never changes, keep the slot blocked and arrange operator reconciliation under exclusive ownership. A separately approved real update of the same target that advances its version prevents the old conditional patch from applying. Confirm the UID and intended configuration before and after reconciliation, then retry reset. [Kubernetes API concurrency control](https://kubernetes.io/docs/reference/using-api/api-concepts/#updates-to-existing-resources)
- For a replaced cluster, unreadable or incompatible recovery contract (including an outstanding revision-1 S01), preserve a private copy and inspect the original identities and plan. If safe recovery is impossible, record the abandonment as invalid and archive the original state. Independently verify the authorized replacement with T01 check and T02 verify base. Only after verification and archival, with every controller process stopped, move the abandoned slot into the private archive. Retain the lock file and run controller check before another experiment.

| Exit | Meaning |
| ---: | --- |
| 0 | Command succeeded. Inspect result fields for run validity when recovering a previous failed trial. |
| 2 | Invalid input or configuration. |
| 3 | Target guard, metadata prerequisite or baseline failed. |
| 4 | Controller busy, run conflict or ineligible operation. |
| 5 | Operation failed, with cleanup completed or unnecessary. |
| 6 | Recovery or finalization remains outstanding. |
| 130 | Interrupted with no outstanding recovery. |
