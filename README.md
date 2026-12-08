# kube-incident-agent
A research prototype for Kubernetes incident diagnosis and constrained remediation. The verified lab and exploratory investigations provide the starting point for the planned controlled evaluation.

For the local three-node Kubernetes cluster, see [T01 setup and lifecycle](infra/kind/README.md).

For the experimental HTTP services and optional checkpoint storage, see [T02 workloads](workloads/README.md).

See [CI checks and limitations](docs/CI.md) for the automated T01–T05.1 offline quality gate.

The [Experiment Controller operator guide](docs/CONTROLLER_OPERATIONS.md) covers host-side S01–S04 trials, verification, private records and interrupted-run recovery.

T01–T04, G0, G1 Engineering, G2 Engineering and the offline Recommendation Foundation have passed their recorded checks. The original G1 behavioral failure and the open real Path A and G4-R gates remain in the record. See the [research evidence index](docs/research/README.md) for the chronological verification history, Screening v2 results and development selection. The [approved architecture](docs/ARCHITECTURE.md) and [roadmap](docs/ROADMAP.md) govern the remaining gates.
