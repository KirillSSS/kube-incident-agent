# T01 verification — 15 November 2026

Scope: only readiness criteria 1–3 of `TEST_ENVIRONMENT.md`. No T02 resources
were implemented. Commands ran in Ubuntu from
`/home/kirill/projects/auk-thesis-agent/kube-incident-agent`, on the existing
`feature/k8s-test-environment` branch as requested. No commits or pushes.

## Prerequisites and image

| Command/check | Actual result |
| --- | --- |
| `uname -a`, `/etc/os-release` | Ubuntu 22.04.3, WSL2 kernel 6.18.33.2-microsoft-standard-WSL2, x86_64 |
| `git status --short --branch` | Clean starting tree, `feature/k8s-test-environment` tracking origin |
| `kind version` | v0.33.0, linux/amd64 |
| `kubectl version --client` | v1.36.1; bundled Kustomize v5.8.1 |
| `file -L` on kind, kubectl, Docker | Linux x86-64 ELF executables; Docker/kubectl supplied through Docker Desktop WSL CLI paths |
| Standalone `kustomize` | Absent; `kubectl kustomize --help` succeeds; no installation needed |
| `docker version` | Linux client/Engine 29.9.3; Docker Desktop 4.99.0; daemon reachable in authorized execution |
| `nproc`, `docker info` | 20 CPUs; Docker memory 16,599,650,304 bytes |
| `free -h` before cluster | 15 GiB total, 1.7 GiB used, 13 GiB available; 4 GiB swap unused |
| `df -h . /tmp` | 950 GiB available on Ubuntu filesystem |
| `docker system df` before provisioning | Images 943.5 MB; stopped container 2.028 GB; volumes 1.648 GB; build cache 686.6 MB |
| `docker ps -a` before creation | Only pre-existing stopped `github-runner`; preserved |
| Temporary node-image container, `df -h /` | Docker overlay 1007 GiB total, 11 GiB used, 945 GiB available |

The agent sandbox initially denied Docker socket access; approved execution
connected without host configuration changes. Git metadata was read-only in the
sandbox; the requested branch change was abandoned when the user instructed us
to keep the existing branch.

The configured `docker-credential-desktop.exe` failed with `exec format error`
on an initial public-image pull attempt. Using a temporary, empty
`/tmp/t01-docker-config` with `docker --config ... pull` succeeded. No Docker
credential configuration, WSL settings, or resource limits were changed.

The [official kind v0.33.0 release](https://github.com/kubernetes-sigs/kind/releases/tag/v0.33.0)
lists `kindest/node:v1.36.4@sha256:099e049362a1526b2db71494e1947aae99bd16290d7c895f2b7ea312e3cbfaed`.
Pulling that exact reference succeeded and Docker printed the identical digest.
The actual server reported v1.36.4, matching the client's v1.36 minor and the
[supported skew policy](https://kubernetes.io/releases/version-skew-policy/).

## Practical execution

- `bash -n scripts/cluster.sh` and `git diff --check`: passed.
- `bash scripts/cluster.sh delete` without `--confirm`: refused, exit 1.
- Invalid script action: usage, exit 2.
- `bash scripts/cluster.sh create`: succeeded, one control-plane/two workers.
- `bash scripts/cluster.sh check`: exit 0; all three nodes Ready; `/readyz`
  returned `ok`; client v1.36.1/server v1.36.4; all 13 system Pods 1/1 Running,
  zero restarts.
- A second `create` while the cluster existed: refused, exit 1.
- `bash scripts/cluster.sh delete --confirm`: succeeded, removed exactly the
  three project nodes. `docker ps -a` afterward still listed only the untouched
  stopped `github-runner`.

Initial resource snapshot (`docker stats --no-stream`, about 2 minutes after
creation): control-plane 580 MiB/7.96% CPU, worker 125.3 MiB/0.84%, worker2
128.1 MiB/1.19%. These are instantaneous Docker measurements, not Kubernetes
requests or peak usage; CPU percentages are Docker's convention. WSL memory:
2.6 GiB used, 12 GiB available, no swap use.

At 12:12:02 UTC, all nodes had MemoryPressure, DiskPressure and PIDPressure
False, Ready True. `docker inspect` showed OOMKilled=false and RestartCount=0
for all three node containers. Warning Events showed startup-only scheduling
taints and transient CoreDNS/scheduler readiness failures; the subsequent Pod
snapshot was healthy. No observed evictions or OOM failures.

## Acceptance status

Recreation with `bash scripts/cluster.sh create` succeeded from the unchanged
configuration. The final `check` exited 0. At 12:15:42 UTC:

- All three nodes Ready on v1.36.4; one control-plane and two workers.
- API `/readyz`: `ok`; all 13 system Pods Running/Ready, zero restarts.
- All node pressure conditions False; all node containers OOMKilled=false,
  RestartCount=0.
- Docker memory: 667.3 MiB control-plane, 140.1 MiB worker, 139.5 MiB worker2
  (946.9 MiB total); CPU 6.96%, 1.16%, 1.14% respectively.
- Recreated cluster left running. Observations covered only the first few
  minutes of each cluster's life, not a sustained soak test.

| Criterion | Status |
| --- | --- |
| 1. Lifecycle | Passed smoke test: create → check → delete → recreate → check, same configuration/image |
| 2. Nodes | Passed: one control-plane and two workers Ready after both creations |
| 3. Stability/resource feasibility | Initial smoke test passed; sustained stability remains unverified |

Sustained stability, Windows desktop responsiveness, Resource Saver resume,
and resource use under future experiment workloads require longer observation.
WSL command execution and available memory support initial resource feasibility;
they do not establish those longer-term properties. No machine-wide changes
are justified by these measurements.
