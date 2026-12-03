# kube-incident-agent
A research prototype for Kubernetes incident diagnosis and constrained remediation. The verified lab and exploratory investigations provide the starting point for the planned controlled evaluation.

For the local three-node Kubernetes cluster, see [T01 setup and lifecycle](infra/kind/README.md).

For the experimental HTTP services and optional checkpoint storage, see [T02 workloads](workloads/README.md).

See [CI checks and limitations](docs/CI.md) for the automated T01–T05.1 offline quality gate.

The [Experiment Controller operator guide](docs/CONTROLLER_OPERATIONS.md) covers host-side S01–S04 trials, verification, private records and interrupted-run recovery.

T01–T04 are accepted. The historical T05.1 exploratory series includes a grounded live S01 diagnosis, and the latest candidate awaits G0 review and live verification. See the [verification record](docs/T05_1_VERIFICATION.md), [approved architecture](docs/ARCHITECTURE.md) and [revised roadmap](docs/ROADMAP.md).
