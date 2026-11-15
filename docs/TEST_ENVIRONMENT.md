# Kubernetes Test Environment — Architecture v1

**Status:** Approved design; T01 foundation implemented. Criteria 1–2 smoke-tested; criterion 3 initially feasible, sustained stability unverified. See [T01 verification](T01_VERIFICATION.md).
**Thesis:** Design and Evaluation of an Agentic AI System for Automated Incident Diagnosis and Safe Remediation  
**Date:** 14 November 2026

## 1. Purpose and Constraints

Provide a minimal, reproducible local Kubernetes testbed for controlled diagnosis and constrained-remediation experiments supporting RQ1–RQ3. The testbed is **not** the research contribution. Investigations start after an incident exists; alerting/detection research is excluded. No public cloud is required; Groq API inference needs outbound internet access.

Preserve RQ2 comparison: identical model, tools, scenarios, permissions, and output contract. For RQ3, independently assess action selection using agent-produced and ground-truth diagnoses. Prioritize verified ground truth, repeatability, and delivery over infrastructure breadth. Canonical context: `PROJECT_FRAMING.md`, `ROADMAP.md`, `LITERATURE_EVIDENCE.md` (notably RCAEval and AIOpsLab).

## 2. Verified Development Environment

- **Host:** Windows 11, Intel Core i7-13700H, 32 GB installed RAM, NVIDIA RTX 4070 Laptop GPU (8 GB; unnecessary for Groq inference). Available RAM, allocated CPU, and free disk capacity are **unverified**.
- **WSL:** v2.7.11.0; kernel 6.18.33.2-2; Ubuntu is the running default WSL2 distribution; Docker Desktop's WSL2 distribution is running.
- **Docker Desktop:** WSL2 backend; Ubuntu integration enabled. Resource Saver enabled (300 seconds); experimental features disabled; insecure Docker TCP exposure disabled. Build-cache GC enabled (`defaultKeepStorage=20GB`, not a disk-free-space measurement). Existing image storage: `C:\Users\savch\AppData\Local\Docker\wsl`.
- **Windows PowerShell tools:** kind v0.33.0 (Windows AMD64), kubectl v1.36.1, Kustomize v5.8.1. **Linux-native Ubuntu CLI availability is unverified.**
- **Repository:** `/home/kirill/projects/auk-thesis-agent`, created under Ubuntu `~/projects` during T01; avoid `/mnt/c`. Prefer Ubuntu for repository, Docker CLI, kind, kubectl, and Kustomize operations.

**Readiness assessment:** No known critical configuration defect. Do not modify Docker Engine, `.wslconfig`, WSL limits, Docker disk path, or daemon networking. Check Ubuntu commands, daemon connectivity, resources, storage, and image pulls before provisioning. Change Resource Saver if idle/resume disrupts experiments.

## 3. Architecture and Responsibilities

**Preferred cluster:** kind with **one control-plane and two workers**, all containers on one WSL2/Docker host. This permits cross-node placement and scheduling experiments but provides **neither production isolation nor HA**. If resource tests fail, fall back to single-node without changing agent interfaces.

**Version compatibility:** kind v0.33.0 defaults to Kubernetes v1.37.0 and also distributes a v1.36.4 node image; kubectl v1.36.1 is compatible with both (Kubernetes supports ±1 minor-version client/server skew). During T01, select a supported node image, preferably v1.36.4 to match the client minor, and pin its published **SHA-256 digest**. Confirm actual Ubuntu client and cluster versions afterward.

| Location | Component | Responsibility |
| --- | --- | --- |
| `agent-system` | In-cluster C#/.NET agent | Uses Groq; gathers diagnostic evidence; emits structured diagnosis/remediation proposals. |
| `incident-lab` | Custom API Service | HTTP entry point; calls Backend; emits meaningful dependency errors. |
| `incident-lab` | Custom Backend Service | Downstream endpoint; provides health/readiness and injectable faults. |
| Ubuntu host, outside cluster | Experiment Controller | Injects faults, orchestrates runs, resets environment, retains ground truth, independently evaluates outcomes. |

Use Deployments, ClusterIP Services, ConfigMaps, and health/readiness probes. Initial cross-worker placement should use controlled node labels/affinity; account for placement during resets. No initial database, Ingress, or persistent volume. Agent external mode uses **the same implementation** with kubeconfig authentication; no parallel architecture. Agent internals and execution interface remain with stage `05 — Agent Architecture & Design`.

## 4. Security and Isolation

- Dedicated agent ServiceAccount and namespace-scoped Role/RoleBinding grant only necessary read access in `incident-lab`: Pods/logs, Deployments, ReplicaSets, Services, EndpointSlices, Events, and non-sensitive ConfigMaps. Do **not** permit Secret reads or general mutation.
- Privileged controller kubeconfig, injection metadata, and scenario answers remain on the Ubuntu host, never mounted into agent Pods. Avoid revealing injected faults through resource names, labels, or readable logs.
- Diagnostic credentials must not permit bypassing the deterministic **Policy Gate**. Future permitted remediation uses a separately scoped execution identity and action allowlist; possible first executable action: validated `ScaleDeployment`.
- Create `GROQ_API_KEY` as a local Kubernetes Secret excluded from Git; use secure local configuration externally. Do not log or forward credential values in LLM diagnostic context.
- This is bounded academic MVP security, not a production-grade safety guarantee.

## 5. Initial Experiment Environment

| Scenario | Fault | Evidence to validate |
| --- | --- | --- |
| S01 | Backend replicas set to zero | Replica state, unavailable endpoints, upstream errors. |
| S02 | Incorrect Backend readiness probe | Running but NotReady Pod, Events, missing ready endpoints. |
| S03 | Backend Service selector mismatch | Ready Pods but no matching EndpointSlice backends. |
| S04 | Incorrect API upstream address | Pods healthy, request failure, API dependency logs/configuration. |

These are **candidates, not yet validated experiments**. Each scenario has private annotations for injected cause, root-cause entity, fault class, observable failure, required evidence, admissible/forbidden action-target combinations, and recovery criteria. Separate injected faults from observable failures. Start with one valid incident, then four; expand toward approximately 8–12 only if reliable.

**Lifecycle:** restore healthy baseline → independently verify workload health/placement → inject one fault → verify symptoms → investigate → record diagnosis/trajectory/action/policy outcome → independently test recovery and regressions → reset and recheck baseline. Collect bounded evidence snapshots before reset. Persist scenario/run IDs, versions, model settings, timing, results, and failures. RQ2 configurations receive identical tools and permissions; ground truth is never agent-visible.

Initially expose Kubernetes state, topology/ownership, Events, current/previous container logs, Services/EndpointSlices, and HTTP health checks. Simple incidents reset through baseline manifests and health validation; disruptive node incidents may require full cluster recreation.

## 6. Deployment and Acceptance

Use version-controlled kind configuration, digest-pinned images, Kubernetes YAML, and Kustomize. No Helm or heavyweight observability stack. Define modest workload requests/limits and measure actual resource use; **no measurements or successful cluster tests are claimed**.

**Seven Environment Readiness Criteria (overall):**

1. **Lifecycle:** create/delete/recreate reliably from the same configuration.
2. **Nodes:** one control-plane and two workers report `Ready`.
3. **Stability:** no unexpected OOM/evictions; host and WSL remain usable, with measured resource use recorded.
4. **Workloads:** both services are healthy on selected workers; API-to-Backend calls succeed.
5. **Access:** agent reads permitted resources; forbidden mutation and Secret access are rejected.
6. **Repeatability:** at least one injected fault shows expected symptoms and passes independent recovery/reset checks.
7. **Isolation:** agent cannot access controller privileges or hidden ground truth.

**T01 acceptance is exclusively criteria 1–3**; criteria 4–7 are verified by later tasks. Criteria 1–2 passed T01 smoke tests; criterion 3 has only initial resource/stability evidence. See [actual results](T01_VERIFICATION.md).

## 7. Codex Handoff

- **T01 — Local Kubernetes Cluster Foundation:** verify Ubuntu CLI/daemon/resources; create repository directory, pinned three-node kind configuration, repeatable lifecycle commands, and recorded criteria 1–3. **No agent implementation.**
- **T02 — Test Workloads:** implement/deploy two custom HTTP services, probes, dependency behavior, and controlled worker placement; verify criterion 4.
- **T03 — Incident Injection and Reset:** host-side controller, initial scenarios, private ground truth, fault/health/recovery checks; verify criterion 6.
- **T04 — RBAC and Evidence Access:** least-privilege access, denied-operation tests, evidence retrieval, leakage checks; verify criteria 5 and 7.
- **T05 — Agent Integration Smoke Test:** coordinate with stage 05; investigate one incident from in-cluster agent, preserve run artifacts, and confirm common external Kubernetes access interface.

**Roadmap:** environment target **15 November 2026**; mandatory working end-to-end MVP **22 November 2026**. Do not delay the MVP for optional infrastructure.

## 8. Optional Extensions

Only if scenarios require them: Metrics Server; Prometheus/distributed traces; PV/PVC/stateful workloads; CNI-backed NetworkPolicy testing (do not assume kindnet enforces policies); scheduling and worker availability faults; kubelet experiments with careful recovery; richer remediation/rollback. Kafka, service meshes, distributed databases, and multi-control-plane HA are excluded from v1.

## 9. Open Checks for T01

1. Confirm Linux-native `kind`, `kubectl`, Kustomize and Docker CLI execute in Ubuntu; confirm Docker daemon connectivity.
2. Measure WSL/host CPU and memory availability, filesystem/Docker free space, and registry pull access; establish whether three nodes run stably.
3. Pin and verify Kubernetes node-image digest; record actual API-server version and kubectl version skew.

**Official documentation:** [Docker WSL2](https://docs.docker.com/desktop/features/wsl/), [WSL filesystem guidance](https://docs.docker.com/desktop/features/wsl/best-practices/), [Microsoft WSL configuration](https://learn.microsoft.com/en-us/windows/wsl/wsl-config), [kind quick start](https://kind.sigs.k8s.io/docs/user/quick-start/), [kind v0.33.0 release](https://github.com/kubernetes-sigs/kind/releases/tag/v0.33.0), [Kubernetes version skew](https://kubernetes.io/releases/version-skew-policy/).
