# T01–T05.2 quality gate

`.github/workflows/ci.yml` runs on pull requests, pushes to `main` and `feature/**`,
and manual dispatch. One Ubuntu 24.04 GitHub-hosted job has a 20-minute timeout,
read-only repository token, and no persisted checkout credentials. Checkout is
pinned to the verified v7.0.1 commit. No repository secrets or external paid
services are required. The job never loads images into kind or deploys anything.

The workflow uses existing executable checks:

1. Bash syntax for `scripts/*.sh` and `scripts/experiment`; whitespace checks on the latest commit diff
   (Markdown excluded because existing hard line breaks are intentional).
2. `python3 -m compileall -q experiment_controller tests` and
   `python3 -m unittest discover -s tests -p 'test_*.py' -v` runs the discovered
   regressions across the lab, workloads, controller, reader and investigation tooling. Controller coverage includes real
   signal handling, partial/ambiguous writes, persisted recovery, evidence and
   identity checks, configuration, target isolation and cleanup. These use
   temporary files and mocks without a cluster or Docker daemon for Python tests.
   The opt-in `tests/verify_s01.py` live harness is outside the discovery pattern.
3. `bash scripts/workloads.sh test`: compiles both apps and runs the dependency-free
   .NET console contract suite in the pinned SDK container. It is **not** a
   `dotnet test` project. Fake upstreams and real permission failures remain
   isolated from Kubernetes.
4. `bash scripts/workloads.sh build`: builds both final runtime images, records
   their actual Docker IDs and source tag, and renders deployment manifests.
5. `bash scripts/workloads.sh render` and `kubectl kustomize` on the generated
   base and storage configurations, rejecting unresolved image placeholders.
   The CLI is pinned to v1.36.1 with its official SHA-256 checksum checked.
6. Render `infra/agent` and check its RBAC against the generated base workload configuration using `tests/check_reader_render.py`.
7. Build the investigator test image and run the offline .NET contracts with no network and a read-only root. Pipe the G0 writer fixture to `tests/verify_first_investigation.py --offline-fixture`. Pipe G1 writer fixtures to `tests/test_foundation_trace.py --writer-fixtures`. Rehearse diagnosis and abstention for both profiles with `tests/verify_g1_replay.py` and match the reader assembly to the release image. Render `infra/investigator` and check its image reference.

The offline gate covers reader and investigation contracts. G0 closure and any later stage acceptance also require the applicable review and live receipts in Architecture §16.

Compilation treats warnings as errors. No new test framework, package feed,
host SDK installation, kind cluster, caching framework or monitoring service
is introduced. CI needs outbound access to GitHub, the official CLI download,
and the existing Microsoft container images. Public pull-request code executes
only on the disposable runner through the ordinary `pull_request` event.

These checks do **not** prove Kubernetes API schema/admission acceptance,
scheduling, cross-worker traffic, probe behavior, PVC binding/locality or
persistence in kind. Kustomize rendering validates composition, not server-side
admission. T01 configuration/topology and actual workload integration remain
local verification responsibilities. CI does not invoke `verify storage`,
`storage-off`, `cleanup`, `load` or `deploy`. No claim is made that a GitHub run
passed until the workflow has been committed/pushed and actually executed.
To enforce checks before merging, maintainers must configure the repository's
branch protection/ruleset to require the `check` job after its first run; this
task does not change repository settings.

Run the same checks locally using the workload README and commands above.
The build creates ignored `.workloads` artifacts; local verification still
requires loading/deploying that exact build. `render` and `source-id` do not
contact Kubernetes. Workflow syntax was additionally checked locally with
checksum-verified actionlint v1.7.12; actionlint is not a required runtime or CI
dependency. Update the checkout pin and CLI version deliberately when needed.

GitHub's [secure-use guidance](https://docs.github.com/en/actions/reference/security/secure-use)
supports least-privilege tokens and immutable action references. The pinned
[checkout source](https://github.com/actions/checkout/tree/3d3c42e5aac5ba805825da76410c181273ba90b1)
was checked for the supported inputs/runtime.

## Historical T03 Codex Skill decision

T03 now has a validated experiment lifecycle. Keep the existing deterministic scripts and
tests, documented in `AGENTS.md` and repository guides. A Skill would duplicate
those checks without adding substantial value now. No Skill scaffolding is added.
