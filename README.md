# Kubernetes Incident Agent

Diagnosing a Kubernetes incident often requires tracing an application symptom across HTTP responses, logs, and Kubernetes resource state. This master's thesis project evaluates whether a bounded LLM agent can gather that evidence, establish a root cause, and produce a remediation advisory that meets deterministic policy constraints. The repository provides a reproducible kind lab, a read-only investigator, an advisory pipeline, and a console for inspecting recorded decisions.

## Capabilities

- **Autonomous investigation after operator launch.** The in-cluster C# Reader starts from a neutral symptom and selects scoped Kubernetes reads and HTTP probes within request, time, and context limits.
- **Evidence-grounded diagnosis.** A session journal records observations and the evidence cited by the diagnosis. The Reader can report insufficient evidence, and a host verifier checks the export before it can enter planning.
- **Policy-checked advisories.** The host-side Python Planner proposes an intent from the admitted export. Deterministic preparation binds it to recorded target identity and preconditions, adds required verification checks, and passes the proposal to Policy Gate v4 for validation against the action catalogue and scope.
- **Supervised operation.** Operators review evidence, policy verdicts, and pending checks in Markdown or the read-only Incident Console. The separate Experiment Controller owns fault injection and baseline restoration in the lab.

## Architecture

```mermaid
flowchart TD
    subgraph cluster["Dedicated kind lab"]
        reader["C# Reader and evidence journal"]
        workload["Kubernetes API and lab workloads"]
        reader -->|"Scoped reads and HTTP probes"| workload
    end

    subgraph host["Trusted host"]
        supervisor["Operator and supervisor"]
        verifier["Export verifier"]
        planner["Python Planner"]
        gate["Deterministic preparation and Policy Gate v4"]
        console["Markdown report and Incident Console"]
        controller["Experiment Controller"]
        verifier -->|"Admitted evidence"| planner
        planner -->|"Structured intent"| gate
        gate -->|"Advisory or refusal"| console
    end

    provider["External LLM provider"]
    supervisor -->|"Neutral incident"| reader
    reader -->|"Diagnosis and evidence export"| verifier
    reader <-->|"Investigation decisions"| provider
    planner <-->|"Planning request and intent"| provider
    supervisor --> controller
    controller -->|"Lab-only fault injection and restoration"| workload
    controller -->|"Separate recovery receipt"| console
```

[Architecture and evidence contracts](docs/ARCHITECTURE.md) · [Operator workflow](docs/OPERATOR_WORKFLOW.md)

## Evaluation highlights

| Cohort | Results |
| --- | --- |
| Frozen formal evaluation | Across four controlled incident mechanisms, 18/32 eligible diagnostic runs were grounded (56.25%). The tool-using baseline B1 achieved 14/16 versus 4/16 for C1, which added explicit hypothesis and evidence-sufficiency controls. Of 16 assigned advisory slots, 15 produced outputs, 5 passed Policy Gate v3, and 3 met the full semantic rubric. [Formal report](docs/research/formal-evaluation/FINAL_REPORT.md) |
| Frozen post-evaluation engineering study | 11/16 diagnostics were grounded. In the matched v4 Planner study, 22/29 outputs passed policy and 14/30 eligible assignments met the full semantic rubric under primary blind scoring. [Post-evaluation report](docs/research/post-evaluation/REPORT.md) |
| Final engineering acceptance | In two repetitions of five development-known mechanisms, engineering review corroborated 10/10 grounded B1 diagnoses. All 8 eligible handoffs produced suitable policy-accepted advisories, an overall yield of 8/10. The two other cases required an action outside the catalogue. The controller verified all 10 lab restorations. These judgments were unblinded. [Acceptance record](docs/DAY_1_26_ACCEPTANCE.md) |
| Exploratory experiments | The initial eight-candidate screen ran zero trials. A separate continuation ran two challenges with the frozen agent. Both localized the failure to the affected layer and were technically admitted, with 0/2 fully grounded diagnoses of the injected root cause. Neither challenge had a supported advisory action. [Exploratory report](docs/research/EXPLORATORY_SCENARIO_EVALUATION.md) |

## Quick start and demonstration

The recorded S01 demonstration shows an HTTP 502 traced to zero Backend replicas, a policy-accepted scale advisory, and a separate controller recovery receipt. Replay requires the repository checkout, Bash, Python 3, GNU `sha256sum`, a browser, and access to the private Day 1.26 recording. It runs locally with zero provider requests.

From the repository root on the custodian host, verify the recording and launch the dashboard.

```bash
root="$HOME/projects/auk-thesis-agent/thesis-handoff-private/day126"
record="$root/R1-S01-B1"
(cd "$root" && sha256sum --strict -c --quiet resume/final.sha256) &&
  (cd "$record" && sha256sum --strict -c --quiet slot.sha256) &&
  python3 -B scripts/defense-dashboard.py --replay-session "$record/session" --port 8766
```

Open [the Incident Console](http://127.0.0.1:8766/) and follow **Overview → Investigation → Recommendation**. If the private recording is unavailable, the defense runbook provides a repository-only CLI fixture for inspecting report behavior. [Defense runbook](docs/DEFENSE_RUNBOOK.md)

Lab setup uses Docker, kind, kubectl, and Bash on Ubuntu/WSL2. The workload and controller guides cover the remaining prerequisites and operating procedures. [Cluster setup](infra/kind/README.md) · [Workload setup](workloads/README.md) · [Controller operations](docs/CONTROLLER_OPERATIONS.md)

## Repository structure

| Directory | Contents |
| --- | --- |
| [`agent/`](agent/) | .NET Reader, investigation loop, evidence collection, and tests |
| [`recommendation/`](recommendation/) | Export intake, Planner, deterministic preparation, policy, and report rendering |
| [`experiment_controller/`](experiment_controller/) and [`scripts/`](scripts/) | Lab controller, supervisor, and defense dashboard |
| [`infra/`](infra/) and [`workloads/`](workloads/) | kind configuration, Kubernetes manifests, and test applications |
| [`tests/`](tests/) and [`docs/`](docs/) | Verification tools, fixtures, runbooks, and research records |

## Research documentation

- [Research framing and questions](docs/PROJECT_FRAMING.md) · [Formal evaluation protocol](docs/research/FORMAL_EVALUATION_PROTOCOL.md) · [Semantic scoring rubric](docs/research/formal-evaluation/SEMANTIC_EVALUATION_GUIDE.md)
- [Thesis writing guide](docs/research/THESIS_WRITING_GUIDE.md) · [Thesis evidence and reproducibility index](docs/research/THESIS_EVIDENCE_INDEX.md) · [Scenario-independence audit](docs/research/DAY_1_26_SCENARIO_INDEPENDENCE.md)

## Scope and limitations

Investigation is autonomous within a supervised session. Remediation is advisory and has no execution path in the agent. Policy acceptance applies to a proposal and its historical evidence. Any change requires an operator to check fresh cluster state and authorize it separately. The controller's verified restorations are lab operations.

The studies use one fixed application topology, a small set of repeated fault mechanisms, scoped evidence, and a limited action catalogue. The results characterize the evaluated configurations and lab conditions. Production reliability, remediation safety, and accuracy on unseen incidents remain unestablished.
