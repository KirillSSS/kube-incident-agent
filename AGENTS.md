# Repository Instructions

## Project

Kubernetes incident diagnosis and safe remediation using an evidence-grounded Agentic AI system.

This is a reproducible Software Engineering research prototype, not a production platform.

- Primary agent stack: C#/.NET and Groq.
- Primary agent runtime: in-cluster; external execution remains supported.
- Test environment: local kind cluster, custom HTTP workloads, Kustomize, and a host-side experiment controller.

## Source of Truth

- `docs/PROJECT_FRAMING.md` — research scope and constraints.
- `docs/ROADMAP.md` — priorities and milestones.
- `docs/TEST_ENVIRONMENT.md` — infrastructure architecture, implementation stages, and acceptance criteria.
- `docs/TEST_WORKLOADS.md` — T02 workload contracts and acceptance criteria.
- `docs/ARCHITECTURE.md` — approved agent architecture and implementation contracts.
- `docs/LLM_STRATEGY.md` — LLM integration and efficiency strategy.
- `docs/EXPERIMENT_CONTROLLER.md` — experiment controller contracts.
- `docs/CONTROLLER_OPERATIONS.md` — laboratory operations.
- `.github/workflows/ci.yml` — current offline quality gate.
- `docs/*_VERIFICATION.md` — stage verification records and live acceptance procedures.

Do not invent missing architectural decisions.

## Engineering Principles

- Prefer minimal, reproducible, maintainable implementations.
- Follow established conventions and use official documentation for version-sensitive decisions.
- Keep infrastructure configuration and code under version control.
- Add focused automated verification where practical.
- Preserve security boundaries and least-privilege access.
- Never commit credentials, kubeconfigs, or generated secrets.
- Verify the Kubernetes context before cluster modifications; do not alter unrelated clusters.
- Avoid unnecessary dependencies, frameworks, and speculative abstractions.

## Task Execution

- Work only within the explicitly requested task and its acceptance criteria.
- Report the commands run, results obtained or reused, and any unverified assumptions or requirements.
- Do not automatically commit, push, or start the next task.
- Explain significant trade-offs concisely.
- Use English for source code and repository documentation.
- Start with the requested scope and changed files. Read relevant document sections and expand to affected contracts and callers as needed.
- Match verification to the change risk. Use focused regression checks for material failure modes and require the full documented quality gate for stage acceptance.
- Reuse recorded builds, tests, and reviews when the relevant inputs and environment still match. Rerun checks when changes or missing evidence affect the result, or when the procedure requires a fresh run.
- Use concise command summaries. Inspect targeted log excerpts when needed to diagnose failures.
- Require explicit authorization before live inference, credential provisioning, Kubernetes mutations (including recovery), and fault injection. Stay within the approved target and scope.

Keep implementation focused on delivering a working, independently verifiable research MVP.
