# Kubernetes Incident Agent

A Kubernetes incident can surface as an HTTP error even when the fault lies in a Deployment, Service, or application configuration. This master's thesis project evaluates whether a bounded LLM agent can trace that symptom to a root cause using operational evidence and turn the diagnosis into a policy-checked remediation advisory.

The engineering contribution is a reproducible kind lab and a pipeline that makes each decision traceable from observation to advisory. A recorded session lets reviewers inspect what the agent observed, how it justified the diagnosis, which preconditions supported the proposal, and why the policy accepted or withheld it.

## Capabilities

- **Autonomous investigation within a supervised session.** An operator starts the C# Reader with a symptom and a namespace. The Reader selects scoped, read-only Kubernetes queries and HTTP probes within fixed resource limits.
- **Evidence-grounded diagnosis.** The Reader cites recorded observations to support its findings and can report insufficient evidence. A host verifier checks the diagnosis and its evidence before planning can proceed.
- **Policy-checked recommendations.** The Python Planner proposes an action from a predefined catalogue. Deterministic preparation binds the proposal to the recorded target and its preconditions. Policy Gate v4 checks the proposal and required verification steps, and the report presents the resulting advisory or reason for withholding it.

## Architecture

```mermaid
flowchart TD
    subgraph cluster["Kubernetes lab"]
        reader["C# Reader and evidence journal"]
        workload["Kubernetes API and workloads"]
        reader -->|"Read-only queries and probes"| workload
    end

    subgraph host["Trusted host"]
        verifier["Diagnosis verifier"] --> planner["Python Planner"]
        planner --> gate["Deterministic preparation and policy"]
        gate --> report["Report and read-only console"]
        controller["Experiment Controller"]
    end

    provider["External LLM provider"]
    reader <-->|"Investigation"| provider
    planner <-->|"Planning"| provider
    reader -->|"Diagnosis and evidence"| verifier
    controller -->|"Lab fault injection and restoration"| workload
    controller -->|"Separate recovery receipt"| report
```

The diagnostic and planning stages call the external model separately. The host verifies the evidence handoff between them. The Experiment Controller manages lab trials under its own authority and keeps the expected fault outside the Reader's input. [Architecture](docs/ARCHITECTURE.md) · [Operator workflow](docs/OPERATOR_WORKFLOW.md)

## Evaluation

The formal and follow-up studies use independent blinded AI assessments for semantic quality. Final acceptance and the exploratory challenges use unblinded engineering review. A grounded diagnosis requires the correct responsible resource and mechanism, supported by sufficient evidence. The advisory results distinguish policy acceptance from meeting the full semantic rubric.

| Study | Diagnosis | Advisories |
| --- | --- | --- |
| [Formal evaluation](docs/research/formal-evaluation/FINAL_REPORT.md) | 18/32 grounded across four fault mechanisms. The tool-using baseline (B1) achieved 14/16 versus 4/16 with added hypothesis and sufficiency controls (C1), which had 12 technical noncompletions. | 5/15 outputs passed v3 policy. 3/16 assigned cases met the full rubric. Two accepted outputs fell short. |
| [Follow-up evaluation](docs/research/post-evaluation/REPORT.md) | 11/16 grounded. | 22/29 outputs passed v4 policy. 14/30 eligible cases met the full rubric. Risk assessment remained a source of incomplete advisories. |
| [Final engineering acceptance](docs/DAY_1_26_ACCEPTANCE.md) | 10/10 grounded across two repetitions of five previously exercised mechanisms. Controller restoration verified in 10/10. | 8/8 eligible advisories were suitable and policy-accepted (8/10 overall). The other two cases required an unsupported action. |
| [Exploratory challenges](docs/research/EXPLORATORY_SCENARIO_EVALUATION.md) | 2/2 partial diagnoses and 0/2 fully grounded on the injected root cause. | Both cases required actions outside the catalogue. |

## Try it

**From the checkout.** With Python 3, run the included fixture from the repository root to inspect how the CLI renders an advisory. This example replays a stored reply through the earlier v3 policy and needs neither a cluster nor provider credentials.

```bash
python3 -B -m recommendation diagnosed --reply tests/fixtures/recommendation/diagnosed-reply.json --format markdown
```

**Recorded dashboard demonstration.** With access to the private session artifacts, follow the Defense Runbook to launch the local Incident Console. The primary replay shows an HTTP 502 traced to zero Backend replicas, a scale advisory, and a separate restoration receipt. Replay makes zero provider requests. [Defense Runbook](docs/DEFENSE_RUNBOOK.md)

**Lab setup.** The documented Ubuntu/WSL setup uses Docker, kind, kubectl, and Bash. The setup guides cover cluster creation, test workloads, and controller operation. [Cluster setup](infra/kind/README.md) · [Workloads](workloads/README.md) · [Controller operations](docs/CONTROLLER_OPERATIONS.md)

## Repository structure

| Path | Contents |
| --- | --- |
| [`agent/`](agent/) | C# Reader and investigation tests |
| [`recommendation/`](recommendation/) | Diagnosis intake, planning, policy, and reporting |
| [`experiment_controller/`](experiment_controller/) and [`scripts/`](scripts/) | Lab control, supervision, and the Incident Console |
| [`infra/`](infra/) and [`workloads/`](workloads/) | kind configuration, Kubernetes manifests, and test applications |
| [`tests/`](tests/) and [`docs/`](docs/) | Verification, fixtures, runbooks, and research records |

The project framing describes the research questions. The evaluation protocol and rubric define the comparisons and scoring, and the evidence index locates the reports and reproducibility artifacts. [Research framing](docs/PROJECT_FRAMING.md) · [Evaluation protocol](docs/research/FORMAL_EVALUATION_PROTOCOL.md) · [Scoring rubric](docs/research/formal-evaluation/SEMANTIC_EVALUATION_GUIDE.md) · [Evidence index](docs/research/THESIS_EVIDENCE_INDEX.md)

## Scope and limitations

The agent investigates autonomously after launch and has no remediation execution path. Policy validates a proposed action against recorded state and allowed operations. An operator must check fresh cluster state and separately authorize any change. The controller's verified restorations apply only to experimental faults in the dedicated lab.

The studies use one application topology, a small set of repeated fault mechanisms, and a limited action catalogue. The results characterize the tested configurations under lab conditions. Production reliability, execution safety, and accuracy on unseen incidents remain unestablished.
