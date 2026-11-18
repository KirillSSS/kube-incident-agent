# T03 verification — 18 November 2026

## Scope and accepted revision

T03.1–T03.4 are complete for the host-side Experiment Controller and stateless
S01–S04. The approved acceptance contract is Section 10 of
[EXPERIMENT_CONTROLLER.md](EXPERIMENT_CONTROLLER.md). The final live acceptance
used clean commit `b4f469e47e2231e08e8445ddfef4be138f147b37` on the dedicated
three-node kind lab. This closure updates documentation and CI static checks.
Controller, workload and acceptance-verifier behavior match that accepted revision.

Commands ran from `/home/kirill/projects/auk-thesis-agent/kube-incident-agent`
on Ubuntu/WSL. Python tests use the standard library. Workload contracts and
builds use the existing digest-pinned .NET 10 containers. Kubernetes server is
v1.36.4, kubectl v1.36.1, with API and Backend on separate workers.

## Final live acceptance

The explicitly authorized fail-fast workflow ran exactly two consecutive
validations per scenario and exited 0. Each run passed independent
`tests/verify_s01.py` verification of both observations, mandatory diagnostics,
run ownership, timestamp ordering/freshness, original manifest and runtime image
identities, scenario-specific Pod preservation, recovery and terminal journal.
All eight persisted records were independently re-read and verified during closure.

| Scenario | Run ID | Recorded duration |
| --- | --- | ---: |
| S01, cycle 1 | `2716a3196a88435ab8af6de0c82b01d7` | 58.20 s |
| S01, cycle 2 | `1c09248b0e524e8099fb0bf8198947b9` | 59.28 s |
| S02, cycle 1 | `966fbba7a7964105a487494762b811b1` | 61.77 s |
| S02, cycle 2 | `a249fc29c8b44c99864905e06bd80946` | 62.88 s |
| S03, cycle 1 | `9f996f7b11084369ace498ac03015f79` | 61.86 s |
| S03, cycle 2 | `80b769995a1c453a824fb601ce035447` | 59.22 s |
| S04, cycle 1 | `63f776e5016e4447a2556958726692cd` | 64.95 s |
| S04, cycle 2 | `22064a0e66c34d4c89f09a56d543ba1f` | 64.88 s |

Duration is `result.end - metadata.start`; baseline preflight before metadata
creation and harness overhead are excluded. Every result has `valid=true`,
`faultEstablished=true`, `evidenceComplete=true`, `comparable=true`,
`interrupted=false` and `reset=verified`. Recovery snapshots confirm one healthy
replica and ready endpoint per workload and the expected API item fixture.
Each scenario pair ended with independent T01/T02 verification and IDLE.

- S01 had zero desired/actual Backend replicas, Pods and ready endpoints, local
  API readiness 200 and item lookup 502.
- S02 had one Running/NotReady replacement Backend with the incorrect readiness
  path, zero ready endpoints and API lookup 502. Fresh kubelet `Unhealthy`
  readiness HTTP 404 Events were observed at 12:36:41Z and 12:37:43Z.
- S03 preserved both original Ready Pods. The changed selector matched zero
  Pods, EndpointSlices contained no endpoints, direct Backend fixture returned
  200, and API lookup returned 502. Reset restored the exact selector.
- S04 had a replacement Ready API consuming the incorrect literal hostname,
  lookup 502 and fresh correlated `backend_lookup` DNS failures from that Pod.
  The final probe log times were 12:42:07.7377599Z and 12:43:13.2847948Z.
  The original Backend remained healthy and directly returned its fixture.

Records remain under the private OS-account path
`~/.local/state/kube-incident-agent/experiments/runs/<run-id>/`.
The acceptance transcript is `~/.local/state/kube-incident-agent/acceptance-t03.ygoZ5XfR.log`.
Metadata, verification, lifecycle, result, snapshots and ground truth remain in
private storage. This document records run references and outcomes only.

## S03 correction and build comparability

Historical S03 run `61e5296961e4441889c5b2834af88b1d` failed correctly when API
continued to receive 200 after endpoints disappeared. Authorized diagnostic run
`be6daa4a4e5c424a9340700046f07b30` distinguished new connections from an existing
flow in the same API Pod. New connections to the Service were refused after
kube-proxy installed its no-endpoint REJECT rule. The existing API socket kept
its inode/source port, increasing byte counters, and a conntrack mapping to the
original healthy Backend. Both failed runs recovered and remain preserved.

The accepted API shares one HttpClient with `PooledConnectionLifetime=10 s`.
Connections are periodically renewed even under continuous requests. In-flight
requests retain their ordinary timeout. This bounds how long a surviving route
can conceal endpoint removal while retaining normal connection reuse. The
isolated contract test forwards an accepted TCP stream to real Backend Kestrel,
withdraws the listening socket, confirms warm reuse, then requires the API to
observe a connection failure while remaining locally healthy. It failed against
the former unbounded-lifetime API and passes with the correction.

The policy applies across all scenarios and evaluation conditions. Subsequent
experiments must use the same workload build for comparable results. Earlier
S01/S02 successes on the old policy remain historical evidence. The final eight
cycles above all use the corrected build. T02 HTTP/status/correlation contracts
continue to pass, and its exact source/image identity gate remains mandatory.

| Build identity | Accepted value |
| --- | --- |
| Workload source SHA-256 | `c22e6e9c6ca8f8c2bd2e1c0145f1008352c9795150c71d991387d87c4768d4f1` |
| API Docker config ID | `sha256:d665b17ab636b4f0ab464205f2c88c26528e8cce4d428f3f3642117e740d002f` |
| Backend Docker config ID | `sha256:b7e38e37d6c7b3e2d50dad43891dbdad1bd6f50f43445c5da53fca4b15ddd361` |
| Rendered baseline SHA-256 | `4744a5e48db8951777702b3a5b344c421d6ea7406a37f3b69f738b1db9b704e5` |

T02 verifies the relationship between node runtime manifest IDs and the recorded
Docker config IDs. Workload tests participate in the source hash. Documentation
and generated build outputs do not. The previous T02 verification report remains
a historical account of its own builds and acceptance.

## Reliability assessment and acceptance matrix

Existing tests cover the material T03.4 failure conditions. No duplicate tests or
behavioral corrections were needed for closure. Test names below identify focused
coverage within `test_experiment.py` and `test_core_scenarios.py`; shared T01/T02
coverage remains in the other two discovered test modules.

| Section 10 criterion | Verification and status |
| --- | --- |
| 1. CLI/configuration/output | Passed locally. Help and scenario-list smoke checks; CLI-driven JSON/exit regressions; invalid settings/duplicate keys and saved-config recovery. Operator guide covers commands, verbose output, options and exit codes. |
| 2. Target isolation/exclusivity | Passed. CA and cluster-instance mismatch, busy lock, existing active-slot rejection, scoped conditional patches and UID/resourceVersion preconditions. |
| 3. Independent baseline | Passed. Reused T01/T02 checks, stale build/runtime rejection, readiness/EndpointSlice semantics, incompatible publishNotReadyAddresses and failed-preflight tests. Current deployed baseline passed during closure. |
| 4. Four core live scenarios | Passed. Eight accepted runs above, with two independently verified observations per fault and scenario-specific diagnostics. |
| 5. Manual and validation lifecycle | Passed. `manual_restart_and_config_recovery`, scenario success/reset tests and live validation recovery. Historical manual S01 trials were reviewed during T03.2; final clean-revision acceptance used validations-only. |
| 6. Durable recovery/finalization | Passed. Real SIGINT/SIGTERM boundaries, subprocess-group timeout cleanup, partial writes and fresh Lifecycle/process recovery, failed reset/retry, manifest drift blocking release, delayed mutation fencing and idempotent terminal journal tests. |
| 7. Evidence/private records/cleanup | Passed. Foreign/stale/missing/contradictory evidence rejected, mandatory scenario logs/Events, bounded/redacted collection, optional collection budget, failed metadata initialization. Cleanup covers active/manual/incomplete records, traversal and symlinks. Evaluation-mode records are excluded by the validation-only cleanup condition. |
| 8. Tests, CI and documentation | All local CI commands passed. Existing discovery executes all controller tests; opt-in live harness stays outside default CI. Remote GitHub Actions and branch-protection enforcement are unverified in this closure. |

Notable regression cases include `signal_between_active_and_reset`,
`sigterm_after_committed_release`, `reverify_after_interrupted_release`,
`delayed_injection_cannot_run_after_release`,
`delayed_second_patch_keeps_slot_until_request_settles`,
`after_commit_interrupt_and_restart_recover_each_partial_mutation`,
`foreign_or_stale_fault_rejected_by_both_verifiers`,
`slow_optional_collection_preserves_recovery_budget`,
`scenario_specific_persisted_contract`, and
`healthy_replacement_of_unaffected_pod_invalidates_restored_trial`.

## Closure checks and limits

| Command/check | Actual local result |
| --- | --- |
| `KUBECONFIG=/dev/null python3 -m unittest discover -s tests -p 'test_*.py' -v` | 59 tests passed in 9.824 s, cluster-free |
| `bash scripts/workloads.sh test` | 230 application contract assertions passed in pinned container |
| `bash scripts/workloads.sh build` | Both images rebuilt from cache with the accepted source hash and identical Docker config IDs |
| `bash scripts/workloads.sh render` and both generated `kubectl kustomize` configurations | Passed, no unresolved image placeholders |
| Bash syntax including launcher; Python compileall; whitespace | Passed |
| Existing actionlint v1.7.12 against updated workflow | Passed |
| `scripts/experiment check --json` | Exit 0, IDLE, current-build T01/T02 passed in 21.113 s at 14:42:36 UTC |
| Re-read accepted private records with independent verifier | All eight passed |

The closure keeps cluster-free CI lightweight and adds compilation of the full
Python tree and Bash syntax checking of the launcher to the existing job. The
workflow name and CI documentation now cover T01–T03. Actual remote Actions execution requires a
subsequent pushed revision and is a separate delivery check.

The lab must remain exclusively reserved. The installation lock cannot coordinate
independent kubectl users or other installations. An uncertain server-side write
can retain RECOVERY_REQUIRED until its conditional mutation can be safely fenced;
operator instructions describe reconciliation. Fault evidence is bounded, so
truncation can invalidate an experiment. Private filesystem storage is the current
ground-truth boundary; T04 must establish agent-facing access isolation.

Eight engineering cycles establish local reproducibility and recovery under the
tested kind configuration. They do not establish production reliability or a
scientific repetition count. S05–S13, storage incident orchestration, agent tools,
RBAC, automated detection and evaluation orchestration remain deferred. T03 is
ready for T04 and subsequent agent integration. No live injection or disruptive
cluster operation was needed during closure.
