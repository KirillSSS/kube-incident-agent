# Kubernetes Test Environment — Architecture v1

**Status:** T01–T04 accepted. The default experiment baseline is stateless and the opt-in T02 storage overlay is verified. [T01](T01_VERIFICATION.md), [T02](T02_VERIFICATION.md), [T03](T03_VERIFICATION.md), [T04](T04_VERIFICATION.md)

**Thesis:** Design and Evaluation of an Agentic AI System for Automated Incident Diagnosis and Safe Remediation  
**Date:** 14 November 2026

## 1. Purpose and Constraints

Provide a minimal, reproducible local Kubernetes testbed for controlled diagnosis and constrained-remediation experiments supporting RQ1–RQ3. The testbed is **not** the research contribution. Investigations start after an incident exists; alerting/detection research is excluded. No public cloud is required; Groq API inference needs outbound internet access.

Preserve RQ2 comparison: identical model, tools, scenarios, permissions, and output contract. For RQ3, independently assess action selection using agent-produced and ground-truth diagnoses. Prioritize verified ground truth, repeatability, and delivery over infrastructure breadth. Canonical context: `PROJECT_FRAMING.md`, `ROADMAP.md`, `LITERATURE_EVIDENCE.md` (notably RCAEval and AIOpsLab).

## 2. Verified Development Environment

- **Host:** Windows 11, Intel Core i7-13700H, 32 GB installed RAM, NVIDIA RTX 4070 Laptop GPU (8 GB; unnecessary for Groq inference). See T01 receipts for the resource measurements at acceptance.
- **WSL:** v2.7.11.0; kernel 6.18.33.2-2; Ubuntu is the running default WSL2 distribution; Docker Desktop's WSL2 distribution is running.
- **Docker Desktop:** WSL2 backend; Ubuntu integration enabled. Resource Saver enabled (300 seconds); experimental features disabled; insecure Docker TCP exposure disabled. Build-cache GC enabled (`defaultKeepStorage=20GB`, not a disk-free-space measurement). Existing image storage: `C:\Users\savch\AppData\Local\Docker\wsl`.
- **Windows PowerShell tools:** kind v0.33.0 (Windows AMD64), kubectl v1.36.1, Kustomize v5.8.1. Linux-native kind, kubectl and Docker were checked at T01. See the [T01 receipts](T01_VERIFICATION.md) for effective versions and bundled Kustomize.
- **Repository:** `/home/kirill/projects/auk-thesis-agent/kube-incident-agent`, created under Ubuntu `~/projects` during T01; avoid `/mnt/c`. Prefer Ubuntu for repository, Docker CLI, kind, kubectl, and Kustomize operations.

**Readiness assessment:** No known critical configuration defect. Do not modify Docker Engine, `.wslconfig`, WSL limits, Docker disk path, or daemon networking. Check Ubuntu commands, daemon connectivity, resources, storage, and image pulls before provisioning. Change Resource Saver if idle/resume disrupts experiments.

## 3. Architecture and Responsibilities

**Accepted cluster:** kind with **one control-plane and two workers**, all containers on one WSL2/Docker host. This permits cross-node placement and scheduling experiments but provides **neither production isolation nor HA**. Use this topology for comparable formal trials.

**Verified version pairing:** T01 pinned the kind Kubernetes v1.36.4 image by digest and verified kubectl v1.36.1. See the [T01 receipts](T01_VERIFICATION.md) for the pin and observed versions.

| Location | Component | Responsibility |
| --- | --- | --- |
| `agent-system` | In-cluster C#/.NET agent | Collects scoped evidence and runs the T05.1 Groq investigator. Remediation proposals belong to the planned evaluation path. |
| `incident-lab` | Custom API Service | HTTP entry point; calls Backend; emits meaningful dependency errors. |
| `incident-lab` | Custom Backend Service | Downstream endpoint; provides health/readiness and injectable faults. |
| Ubuntu host, outside cluster | Experiment Controller | Establishes faults, verifies symptoms, resets the lab and retains private ground truth. Integrated agent invocation is planned for G3. |

Use Deployments, ClusterIP Services, ConfigMaps, and health/readiness probes. Initial cross-worker placement should use controlled node labels/affinity; account for placement during resets. The default baseline has no database, Ingress or PVC. The separate opt-in Backend storage overlay is verified in T02. Agent external mode uses **the same implementation** with kubeconfig authentication; no parallel architecture. Agent internals and lifecycle requirements are defined in the [approved architecture](ARCHITECTURE.md). T04 external API reads passed and external workload probes timed out.

## 4. Security and Isolation

- Dedicated agent ServiceAccount and namespace-scoped Role/RoleBinding grant only necessary read access in `incident-lab`: Pods/logs, Deployments, ReplicaSets, Services, EndpointSlices, Events, and non-sensitive ConfigMaps. Do **not** permit Secret reads or general mutation.
- Privileged controller kubeconfig, injection metadata, and scenario answers remain on the Ubuntu host, never mounted into agent Pods. Avoid revealing injected faults through resource names, labels, or readable logs.
- Diagnostic credentials must not permit bypassing the deterministic **Policy Gate**. Future permitted remediation uses a separately scoped execution identity and action allowlist; the initial executable action is the conditional S01 `ScaleDeployment`, subject to G4 acceptance.
- Create `GROQ_API_KEY` as a local Kubernetes Secret excluded from Git; use secure local configuration externally. Do not log or forward credential values in LLM diagnostic context.
- This is bounded academic MVP security, not a production-grade safety guarantee.

## 5. Initial Experiment Environment

| Scenario | Fault | Decisive evidence |
| --- | --- | --- |
| S01 | Backend replicas set to zero | Replica state, unavailable endpoints, upstream errors. |
| S02 | Incorrect Backend readiness probe | Running but NotReady Pod, Events, missing ready endpoints. |
| S03 | Backend Service selector mismatch | Ready Pods but no matching EndpointSlice backends. |
| S04 | Incorrect literal upstream hostname replacing the API Deployment ConfigMap reference | Pods healthy, request failure, API dependency logs/configuration. |

S01–S04 passed independent injection and recovery in [T03](T03_VERIFICATION.md), and T04 verified scoped reader evidence across all four. Ground-truth annotations and recovery criteria remain private. Use the accepted guarded T03 build as the workload comparability reference, including its ten-second API connection lifetime. Revalidate changed builds. The T02 storage overlay has healthy persistence receipts. Storage fault scenarios remain unvalidated.

**Planned integrated evaluation lifecycle:** restore healthy baseline → independently verify workload health/placement → inject one fault → verify symptoms → investigate → record diagnosis/trajectory/action/policy outcome → independently test recovery and regressions → reset and recheck baseline. Collect bounded evidence snapshots before reset. Architecture §12 requires verified quiescence, durable export and reconciliation of any pending write before reset. Persist scenario/run IDs, versions, model settings, timing, results, and failures. RQ2 configurations receive identical tools and permissions; ground truth is never agent-visible.

The reader exposes scoped Kubernetes state, topology/ownership, Events, current/previous container logs, Services/EndpointSlices, and HTTP health checks. Simple incidents reset through baseline manifests and health validation; disruptive node incidents may require full cluster recreation.

## 6. Deployment and Acceptance

Use version-controlled kind configuration, digest-pinned images, Kubernetes YAML, and Kustomize. No Helm or heavyweight observability stack. Define modest workload requests/limits and measure actual resource use; see the linked stage receipts for measured results and their limits.

**Seven Environment Readiness Criteria (overall):**

1. **Lifecycle:** create/delete/recreate reliably from the same configuration.
2. **Nodes:** one control-plane and two workers report `Ready`.
3. **Stability:** no unexpected OOM/evictions; host and WSL remain usable, with measured resource use recorded.
4. **Workloads:** both services are healthy on selected workers; API-to-Backend calls succeed.
5. **Access:** agent reads permitted resources; forbidden mutation and Secret access are rejected.
6. **Repeatability:** at least one injected fault shows expected symptoms and passes independent recovery/reset checks.
7. **Isolation:** agent cannot access controller privileges or hidden ground truth.

T01 covers criteria 1–3 with bounded stability evidence. T02 covers criterion 4, T03 covers criterion 6, and T04 covers criteria 5 and 7. See the stage receipts above.

## 7. Stage Responsibilities

- **T01 — Local Kubernetes Cluster Foundation:** verify Ubuntu CLI/daemon/resources; create repository directory, pinned three-node kind configuration, repeatable lifecycle commands, and recorded criteria 1–3. **No agent implementation.**
- **T02 — Test Workloads:** implement/deploy two custom HTTP services, probes, dependency behavior, and controlled worker placement; verify criterion 4.
- **T03 — Incident Injection and Reset:** host-side controller, initial scenarios, private ground truth, fault/health/recovery checks; verify criterion 6.
- **T04 — RBAC and Evidence Access:** least-privilege access, denied-operation tests, evidence retrieval, leakage checks; verify criteria 5 and 7.
- **T05 — Agent stages:** historical grounded S01 is recorded and the latest candidate remains pending G0. G1–G3 govern the shared contracts, controlled policy and controller integration. [T05.1 verification](T05_1_VERIFICATION.md)

Follow the [revised roadmap](ROADMAP.md) and Architecture §16 for remaining milestones.

## 8. Optional Extensions

Only if scenarios require them: Metrics Server; Prometheus/distributed traces; additional storage fault scenarios; CNI-backed NetworkPolicy testing (do not assume kindnet enforces policies); scheduling and worker availability faults; kubelet experiments with careful recovery; richer remediation/rollback. Kafka, service meshes, distributed databases, and multi-control-plane HA are excluded from v1.

## 9. Verification References

T01 records Ubuntu tooling, daemon access, resource observations and the pinned node image. T02 records workload and storage overlay acceptance. Use those receipts for historical evidence and recheck environment readiness under the guarded controller procedure before new trials.

**Official documentation:** [Docker WSL2](https://docs.docker.com/desktop/features/wsl/), [WSL filesystem guidance](https://docs.docker.com/desktop/features/wsl/best-practices/), [Microsoft WSL configuration](https://learn.microsoft.com/en-us/windows/wsl/wsl-config), [kind quick start](https://kind.sigs.k8s.io/docs/user/quick-start/), [kind v0.33.0 release](https://github.com/kubernetes-sigs/kind/releases/tag/v0.33.0), [Kubernetes version skew](https://kubernetes.io/releases/version-skew-policy/).
