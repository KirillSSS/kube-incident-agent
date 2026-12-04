using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace IncidentAgent;

internal sealed record PodHandle(string Handle, string Name, string Uid, string Workload, string ViewId, int Row);
internal sealed record ToolBinding(int RequestIndex, PodHandle Pod);

internal static class PodHandles
{
    internal static PodHandle[] Exposed(Guid sessionId, IReadOnlyList<EvidenceView> views)
    {
        var handles = new Dictionary<string, PodHandle>(StringComparer.Ordinal);
        var conflicts = new HashSet<string>(StringComparer.Ordinal);
        foreach (var view in views)
        {
            if (view.SessionId != sessionId || view.Namespace != "incident-lab" ||
                view.Source is not (Pods or Pod) || view.Status is not (nameof(Status.Success) or nameof(Status.Partial))) continue;
            for (int index = 0; index < view.Rows.Count; index++)
            {
                var row = view.Rows[index];
                if (Text(row, "kind") != "Pod" || Text(row, "ownership") != "verified" ||
                    !row.TryGetProperty("identity", out var identity)) continue;
                var name = Text(identity, "name");
                var uid = Text(identity, "uid");
                var app = Text(identity, "app");
                if (Text(identity, "namespaceProperty") != view.Namespace || !Catalogue.PodName(name) ||
                    !Catalogue.Id(uid) || !Catalogue.App(app) || !name!.StartsWith(app + "-", StringComparison.Ordinal) ||
                    view.Source is Pod named && named.Name != name) continue;

                var handle = "pod-" + Convert.ToHexStringLower(SHA256.HashData(Encoding.UTF8.GetBytes($"{sessionId:D}/{uid}")).AsSpan(0, 12));
                if (handles.TryGetValue(handle, out var previous) &&
                    (previous.Name != name || previous.Uid != uid || previous.Workload != app)) conflicts.Add(handle);
                else handles.TryAdd(handle, new(handle, name, uid!, app!, view.ViewId, index));
            }
        }
        return handles.Values.Where(pod => !conflicts.Contains(pod.Handle)).ToArray();
    }

    // Resolve the complete proposed batch before admission and keep the original mapping for the journal.
    internal static (Decision Decision, ToolBinding[] Bindings) Resolve(Decision decision, IReadOnlyList<PodHandle> exposed)
    {
        if (decision.Intent != "Investigate" || decision.ToolRequests.Length is < 1 or > 3) return (decision, []);
        var requests = (ToolRequest[])decision.ToolRequests.Clone();
        var bindings = new List<ToolBinding>();
        for (int index = 0; index < requests.Length; index++)
        {
            var tool = requests[index]?.Request;
            var alias = tool switch
            {
                Pod p => p.Name,
                Logs l => l.Name,
                Probe { Target: "backend-pod" } p => p.Name,
                _ => null
            };
            if (alias?.StartsWith("pod-", StringComparison.Ordinal) != true) continue;
            var pod = exposed.FirstOrDefault(p => p.Handle == alias);
            var bound = (tool, pod) switch
            {
                (Pod p, not null) => p with { Name = pod.Name, BoundPodUid = pod.Uid },
                (Logs { Uid: "" } l, not null) when l.Container == pod.Workload =>
                    (Tool)(l with { Name = pod.Name, Uid = pod.Uid, BoundPodUid = pod.Uid }),
                (Probe { Uid: "" } p, { Workload: "backend" }) =>
                    p with { Name = pod.Name, Uid = pod.Uid, BoundPodUid = pod.Uid },
                _ => null
            };
            if (bound == null)
                throw new DecisionFailure("InvalidPodHandle", rule:
                    $"toolRequests[{index}].request.name requires an exposed Pod handle matching the tool and workload. Use an empty uid with a handle where uid is required.");
            requests[index] = requests[index] with { Request = bound };
            bindings.Add(new(index, pod!));
        }
        return (decision with { ToolRequests = requests }, bindings.ToArray());
    }

    private static string? Text(JsonElement element, string key) =>
        element.ValueKind == JsonValueKind.Object && element.TryGetProperty(key, out var value) &&
        value.ValueKind == JsonValueKind.String ? value.GetString() : null;
}
