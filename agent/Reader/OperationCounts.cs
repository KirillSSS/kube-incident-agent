namespace IncidentAgent;

// Count at the HTTP boundary, including failed calls and ownership lookups.
public sealed class OperationCounts
{
    internal static readonly AsyncLocal<OperationCounts?> Current = new();
    public int KubernetesRequests { get; internal set; }
    public int EvidenceRetrievals { get; internal set; }
    public int HttpProbes { get; internal set; }
}

internal sealed class OperationBudget
{
    internal static readonly AsyncLocal<OperationBudget?> Current = new();
    internal int Remaining { get; private set; } = InvestigationLimits.Operations;
    internal void Consume()
    {
        if (Remaining == 0) throw new InvestigationLimit("OperationLimit");
        Remaining--;
    }
}
internal sealed class InvestigationLimit(string reason) : Exception(reason);
