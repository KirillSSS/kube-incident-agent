namespace IncidentAgent;

// Model-independent diagnosis data for the future shared planner boundary.
// The terminal result remains the authority for outcome and evidence provenance.
internal sealed record NormalizedDiagnosis(Entity RootCauseEntity, string FaultCategory, string CausalMechanism)
{
    public int SchemaVersion => 1;

    internal static NormalizedDiagnosis FromCandidate(Candidate diagnosis) =>
        new(diagnosis.RootCauseEntity, diagnosis.FaultCategory, diagnosis.CausalMechanism);

    // Checks result shape only. Admission requires independent verification of the full G1 journal.
    internal static NormalizedDiagnosis? FromCompletedResult(Result result) =>
        result is { SchemaVersion: 1, Outcome: "Diagnosed", TerminationReason: "ModelFinalized",
            TraceComplete: true, TraceSha256: { Length: 64 } digest,
            RootCauseEntity: { } entity, FaultCategory: { } category, CausalMechanism: { } mechanism } &&
        result.SessionId != Guid.Empty && result.IncidentId != Guid.Empty &&
        digest.All(c => c is >= '0' and <= '9' or >= 'a' and <= 'f') &&
        result.AdmittedTools is >= 0 and <= InvestigationLimits.Tools &&
        result.StartedTools >= 0 && result.StartedTools <= result.AdmittedTools &&
        result.RecordedTools == result.StartedTools &&
        Decision.ValidNormalizedDiagnosis(entity, category, mechanism)
        ? new(entity, category, mechanism) : null;
}
