# Day 1.20 independent assessment handoff

Open a separate evaluator session with access to the consolidated evaluator-only directory. The custodian verifies `sha256sum --strict -c SHA256SUMS` before sharing. The directory includes the frozen rubric, case criteria, 49 opaque records and a ratings template. The custodian keeps the assignment mapping, technical ledger and policy outcomes in separate private custody. Write ratings to the evaluator's session directory.

## Prompt to paste into the evaluator session

> Independently assess the 49 opaque records in the supplied directory using rubric.md and ratings-template.json. Use the supplied case criteria, outputs and model-visible observations. Include one rating per reviewId and preserve missing-output records. Work exclusively from the supplied directory.
>
> For diagnostic conclusions, grade entity, category, mechanism and decisive-evidence grounding separately. Cite the view identifiers and rows behind each material judgment. For an abstention assess whether the terminal exposed evidence justified a conclusion. For missing outputs record the supplied technical disposition and leave semantic dimensions unscored.
>
> For recommendations, grade the original intent for action, target, parameters, rationale and risk. Independently grade the submitted proposal for exact historical identity and state, scoped parameters, risk and proposed application plus unaffected-workload recovery checks. Mark missing proposals explicitly. Existing observations and proposed checks have different meanings. A fully correct proposal must meet every applicable dimension.
>
> Return ratings.json outside the read-only package with one row per opaque reviewId. Include outcome, dimension judgments (pass, fail, uncertain, or not applicable), evidence references, a short justification, and groundedDiagnosticAccuracy or fullRecommendationCorrectness when assessable. Preserve uncertainty and omissions. Return the SHA-256 of ratings.json to the custodian for sealing before any assignment or policy join.
