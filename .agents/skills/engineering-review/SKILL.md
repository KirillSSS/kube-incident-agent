---
name: engineering-review
description: Independently review a specified repository change or recheck named engineering findings after a fix. Use for review requests and focused follow-ups.
---

# Engineering review

1. Establish the revision or working diff and the review scope. On a follow-up, start with the named findings and the changes since the prior review. Trace affected callers, contracts and tests only as needed to verify the behavior independently.
2. Check claims against the implementation and relevant repository contracts. Reuse applicable verification results per [AGENTS.md](../../../AGENTS.md). Run focused offline checks when inspection and existing evidence leave a material question open. Keep the worktree read-only unless fixes were requested. Leave live acceptance to its own authorized workflow.
3. Report confirmed findings first in severity order, with file and line, triggering conditions and impact. In a follow-up, say which findings are resolved, still open or unverified. Report checks run or reused and any material gaps. Finish when the requested findings or change have been assessed. Expand the review only when an affected contract warrants it.
