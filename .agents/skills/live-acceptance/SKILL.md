---
name: live-acceptance
description: Verify live acceptance of a named repository stage in the dedicated kind lab using its documented procedure.
---

# Live acceptance

Select the named stage and read its procedure and relevant acceptance criteria. Use the existing commands and verifiers.

- **T01:** [Environment criteria](../../../docs/TEST_ENVIRONMENT.md#6-deployment-and-acceptance) and the [T01 verification record](../../../docs/T01_VERIFICATION.md).
- **T02:** [Workload acceptance criteria](../../../docs/TEST_WORKLOADS.md#6-t02-codex-handoff-required-now-and-acceptance) and the [T02 verification record](../../../docs/T02_VERIFICATION.md).
- **T03:** [Controller acceptance criteria](../../../docs/EXPERIMENT_CONTROLLER.md#10-implementation-sequence-tests-and-acceptance) and [automated acceptance](../../../docs/CONTROLLER_OPERATIONS.md#automated-acceptance), which uses `tests/verify_s01.py`.
- **T04:** [Reader deployment and scenario procedures](../../../docs/T04_VERIFICATION.md#deployment-and-permissions-procedure), including `scripts/verify-reader-scenario.sh`.
- **T05.1:** [Investigation procedure](../../../docs/T05_1_VERIFICATION.md#credential-and-provider-smokes-separate-opt-in) for provider smokes, guarded deployment, S01 and recovery. Use the documented host verifier and independent assessment of the diagnosis.

Run the required quality gate, reusing applicable results per [AGENTS.md](../../../AGENTS.md) where the procedure permits. Check the reviewed revision and deployed identity as required by the stage. Verify the pinned lab target and reserve the lab exclusively before live changes. Use fresh observations for the stage's baseline and readiness checks.

Confirm that the user's explicit authorization covers the planned credential provisioning, Kubernetes changes, fault injection, live inference and recovery. Stay within the approved scenario and request limits. Keep credentials, kubeconfigs and private receipts out of chat and Git. Keep controller ground truth and scoring on the host.

Stop launching trials on a failed prerequisite, failed check, ambiguous state or exhausted authorization. For an active run, preserve artifacts, check `scripts/experiment status --json` and follow authorized [controller recovery](../../../docs/CONTROLLER_OPERATIONS.md#interruption-and-recovery) for that run. Report a recovery blocker immediately if safe recovery cannot proceed. Stop after the documented gate and required recovery checks. Report the revision, checks run or reused, private receipt locations or run IDs, recovery status and any unmet criteria.
