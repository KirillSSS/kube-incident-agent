# Repository Instructions

## Project

Kubernetes incident diagnosis and safe remediation using an evidence-grounded Agentic AI system.

This is a reproducible Software Engineering research prototype, not a production platform.

- Primary agent stack: C#/.NET and Groq.
- Primary agent runtime: in-cluster; external execution remains supported.
- Test environment: local kind cluster, custom HTTP workloads, Kustomize, and a host-side experiment controller.

## Source of Truth

- `docs/TEST_ENVIRONMENT.md` — infrastructure architecture, implementation stages, and acceptance criteria.
- `docs/PROJECT_FRAMING.md` — research scope and constraints.
- `docs/ROADMAP.md` — priorities and milestones.
- `docs/ARCHITECTURE.md` — agent architecture, once approved.

Consult only the documents relevant to the current task. Do not invent missing architectural decisions.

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
- Validate changes and report actual commands, test results, and unverified assumptions.
- Do not claim a requirement is satisfied without evidence.
- Do not automatically commit, push, or start the next task.
- Explain significant trade-offs concisely.
- Use English for source code and repository documentation.

Keep implementation focused on delivering a working, independently verifiable research MVP.