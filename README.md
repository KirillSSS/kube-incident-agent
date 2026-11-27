# kube-incident-agent
An agentic AI system for Kubernetes incident diagnosis, root cause analysis, and safe remediation using LLM-driven investigation and evidence-based recommendations.

For the local three-node Kubernetes cluster, see [T01 setup and lifecycle](infra/kind/README.md).

For the experimental HTTP services and optional checkpoint storage, see [T02 workloads](workloads/README.md).

See [CI checks and limitations](docs/CI.md) for the automated T01–T03 quality gate.

The [Experiment Controller operator guide](docs/CONTROLLER_OPERATIONS.md) covers host-side S01–S04 trials, verification, private records and interrupted-run recovery.

T03 implementation and local acceptance are complete. [T03 verification](docs/T03_VERIFICATION.md) records the accepted revision, eight live cycles, reliability coverage and CI verification limits. The next stage is T04 access control, followed by agent integration.
