# Operating the S01 experiment

Run the executable `scripts/experiment` from this checkout on the Ubuntu host. An absolute path to the launcher works from another directory. Python 3.10+, Git, Docker, kind, kubectl and the T01/T02 stateless deployment are prerequisites. Use one OS account and the dedicated T01 kubeconfig at `~/.local/state/kube-incident-agent/kubeconfig`. This installation pins that default T01 location even when a caller changes XDG_STATE_HOME. The controller checks the kind endpoint and CA, namespace UIDs and managed workload identities.

## Manual trial

```bash
scripts/experiment list
scripts/experiment check --verbose
scripts/experiment inject S01 --json
scripts/experiment status --json
scripts/experiment inspect
scripts/experiment reset --json
scripts/experiment check
```

Injection sets the Backend Deployment replica count to zero and waits for two observations separated by the configured poll interval. Each observation requires a current Deployment generation, zero Backend replicas, Pods and ready endpoints, a Ready API, a successful local readiness request, and an actual correlated HTTP 502 response for item-1. A successful inject leaves this state available for investigation. Status reports the saved verification and target reachability. Inspect measures the predicates again and replaces the latest manual snapshot.

For two consecutive engineering validations, run the following on an idle lab. Each invocation uses its own run ID, evidence and cleanup.

```bash
scripts/experiment validate S01 --json && scripts/experiment validate S01 --json
bash scripts/workloads.sh verify base
```

A verified reset requires the exact original replica count, canonical stateless configuration, T01 system checks, T02 image identity and smoke checks, current Pods and endpoint mapping, and the expected item response. With an idle slot, reset only checks baseline. If preflight finds stale images, review the T02 build record and canonical sources. Arrange an authorized refresh using the existing T02 build/load/deploy workflow before running another preflight.

## Configuration and records

The private root is `~/.local/state/kube-incident-agent/experiments/`. Copy `config/experiment.example.json` to `config.json` there to customize defaults. The command, verification and reset budgets default to 30, 120 and 180 seconds. The poll interval defaults to 2 seconds and each log tail to 100 lines. Subcommand help lists CLI overrides. Use options after the subcommand. Recovery uses the saved effective configuration even when the current configuration is invalid.

`--json` writes one v1 result to stdout. Verbose command timings go to stderr. Exit codes are 0 for success, 2 for input/configuration, 3 for guard/baseline, 4 for conflict, 5 for an unsuccessful operation, 6 for outstanding recovery, and 130 for a handled interruption after cleanup. An active run can survive exit of the injecting process. The lock covers each invocation and the persistent slot reserves the target between invocations. Stop direct kubectl, other checkouts/accounts, CI and T02 mutation scripts from changing the same lab while an experiment owns it.

Find metadata, effective settings, frozen ground truth, lifecycle journal, verification predicates, phase snapshots and final results in `runs/<run-id>/`. Keep these private, outside Git and outside agent inputs. Read the result's validity and reason separately from reset status. A failed trial can recover successfully. Archive failed or manual runs with the research data. To delete one successful finalized engineering validation, run `scripts/experiment clean --run RUN_ID --yes`.

## Interrupted run

1. Run `scripts/experiment status --json`. BUSY means a command holds the lock. An unreachable API can still have a durable run record.
2. Restore connectivity to the original kind instance and run `scripts/experiment reset --verbose`. Reset accepts a previously restored Backend at one replica. Check the saved result and independently run `scripts/experiment check`.
3. For a replaced cluster, corrupt record or unexpected replica count, stop experimentation. Preserve a private copy of the state directory, inspect the recovery plan and compare UIDs and T02 base configuration. Reconcile the original target through the approved T01/T02 procedures under operator control. A rebuild requires separate authorization.
4. If the original run cannot be recovered, explicitly record the abandonment and reason in the private archive. Confirm the replacement target with T01 check and T02 verify base. Only after independent verification and archival, with all controller processes stopped, move the abandoned active record into the private archive. Retain the lock file. Run controller check before starting another experiment.

On an exclusively reserved, approved lab, `python3 tests/verify_s01.py --confirm` automates the manual trial, active-slot rejection, two validations and independent T01/T02 recovery checks. It retains the three private run records.

Offline regression tests run with `python3 -m unittest discover -s tests -v`. The manual trial and consecutive validations above are opt-in real-kind checks and intentionally disrupt the Backend.
