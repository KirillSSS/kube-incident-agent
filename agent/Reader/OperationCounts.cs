namespace IncidentAgent;

// Count at the HTTP boundary, including failed calls and ownership lookups.
public sealed class OperationCounts
{
    internal static readonly AsyncLocal<OperationCounts?> Current = new();
    public int KubernetesRequests { get; internal set; }
    public int EvidenceRetrievals { get; internal set; }
    public int HttpProbes { get; internal set; }
}
