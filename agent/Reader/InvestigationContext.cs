using System.Text.Json;
using System.Text.Json.Nodes;
using static IncidentAgent.InvestigationLimits;

namespace IncidentAgent;

internal static class InvestigationContext
{
    internal static (string Body, int Estimate) Build(ChatCompletions provider, Incident incident, IReadOnlyList<EvidenceView> views,
        int older, string[]? correctionsToTry, int iteration, int remainingTools, int remainingOps,
        int? remainingDispatches, bool final, int inputLimit, long input, PodHandle[] handles, IReadOnlyList<Tool>? incoming = null,
        InvestigationState? state = null, string[]? retained = null, bool replan = false)
    {
        var protectedIds = (retained ?? []).Concat(state?.Hypotheses.SelectMany(h => h.Support.Concat(h.Refute)) ?? []).ToHashSet();
        bool shared = remainingDispatches.HasValue;
        int estimate = int.MaxValue;
        string body = "";
        foreach (var feedback in correctionsToTry ?? new string?[] { null })
        {
            var full = views.Select(Project).ToArray();
            object[] index = [];
            for (int pass = 0; pass <= (shared ? 2 : 0); pass++)
            {
                if (pass > 0) (full, index) = Pack(views, pass == 2 ? older : 0, incoming, protectedIds);
                var context = JsonSerializer.Serialize(new { incident, views = full, feedback, iteration,
                    remainingToolRequests = remainingTools, remainingOperations = remainingOps }, Catalogue.Json);
                if (provider.Handles || shared)
                {
                    var fields = JsonNode.Parse(context)!.AsObject();
                    if (provider.Treatment != null) fields["retainViews"] = JsonSerializer.SerializeToNode(retained ?? []);
                    if (provider.Treatment == "C1")
                    {
                        fields["state"] = JsonSerializer.SerializeToNode(state, Catalogue.Json);
                        fields["replan"] = replan;
                    }
                    if (provider.Handles) fields["podHandles"] = JsonSerializer.SerializeToNode(handles, Catalogue.Json);
                    if (shared)
                    {
                        fields["allowedIntents"] = final ? "Finalize or Abstain" : "Investigate, Finalize or Abstain";
                        fields["remainingDispatches"] = remainingDispatches;
                        fields["evidenceIndex"] = JsonSerializer.SerializeToNode(index, Catalogue.Json);
                    }
                    context = fields.ToJsonString(Catalogue.Json);
                }
                var candidate = provider.Request(context, final ? provider.FinalCompletionLimit : null);
                int size = provider.EstimateInput(candidate);
                if (size < estimate) (body, estimate) = (candidate, size);
                if (size <= inputLimit && input + size <= Input) return (body, estimate);
            }
        }
        return (body, estimate);
    }

    internal static object Project(EvidenceView v) => new { v.ViewId, v.EvidenceId, v.Source, v.Started, v.Ended,
        v.Status, v.Limitation, v.ResourceVersion, v.Cursor, v.TotalStoredRows, v.NextOffset, v.TargetIdentity, v.Rows };

    // Measure the whole view envelope in the same nested JSON encoding as the request.
    // The collector bounds the escaped row array payload for this journal version.
    internal static int FutureViewBytes(Tool tool, bool boundedSummaryPages = false)
    {
        var time = new DateTimeOffset(2026, 1, 1, 0, 0, 0, TimeSpan.Zero).AddTicks(1234567);
        var scope = new { name = new string('a', 63), namespaceProperty = "incident-lab",
            uid = Guid.Empty, resourceVersion = ulong.MaxValue.ToString(System.Globalization.CultureInfo.InvariantCulture),
            generation = long.MaxValue, creationTimestamp = "2026-01-01T00:00:00.1234567+00:00",
            app = "backend", revision = new string('a', 63),
            owner = new { kind = "ReplicaSet", name = new string('a', 63), uid = Guid.Empty } };
        var shape = new { viewId = $"{Guid.Empty}/{250 * 1024}", evidenceId = Guid.Empty, source = tool,
            started = time, ended = time, status = "InvalidArguments",
            limitation = "Operational environment values or references restricted by projection policy. Collection storage bound omitted records",
            resourceVersion = scope.resourceVersion, cursor = Guid.Empty, totalStoredRows = 250 * 1024, nextOffset = 250 * 1024,
            targetIdentity = tool is Deployment or Pod or Service or Config or Logs or Probe ? scope : null,
            rows = Array.Empty<object>() };
        var json = JsonNode.Parse(JsonSerializer.Serialize(shape, Catalogue.Json))!.ToJsonString(Catalogue.Json);
        return ChatCompletions.ContextWireBytes(json) + EvidenceSession.ViewLimit(tool, boundedSummaryPages) + 1;
    }

    // Projection equivalence ignores object member order, while preserving array order,
    // numbers, values, query and projection bounds. Each alias retains its own time and ID.
    internal static (object[] Full, object[] Index) Pack(IReadOnlyList<EvidenceView> views, int older = 0,
        IReadOnlyList<Tool>? incoming = null, HashSet<string>? protectedIds = null)
    {
        var full = new List<object>();
        var index = new List<object>();
        var latest = new List<(JsonElement Projection, string ViewId)>();
        var subjects = views.Select(v => Subjects(v).ToHashSet(StringComparer.Ordinal)).ToArray();
        for (int i = views.Count - 1; i >= 0; i--)
        {
            var v = views[i];
            var key = JsonSerializer.SerializeToElement(new { v.Source, v.Status, v.Limitation, v.ResourceVersion, v.Cursor,
                v.TotalStoredRows, v.NextOffset, v.TargetIdentity, v.Rows, offset = v.ViewId.Split('/')[1] }, Catalogue.Json);
            string? equivalent = latest.FirstOrDefault(e => JsonElement.DeepEquals(e.Projection, key)).ViewId;
            if (equivalent != null && protectedIds?.Contains(v.ViewId) != true)
                index.Add(new { v.ViewId, v.EvidenceId, v.Started, v.Ended, sameProjectionAs = equivalent });
            else
            {
                latest.Add((key, v.ViewId));
                bool recoverable = protectedIds?.Contains(v.ViewId) != true && i < older && v.Status == "Success" && v.Limitation == null && subjects[i].Count > 0
                    && !Enumerable.Range(0, views.Count).Any(j => i != j &&
                        (views[j].Source == v.Source || subjects[i].Overlaps(subjects[j])))
                    && (incoming == null || !incoming.Any(t => CouldOverlap(t, v, subjects[i])));
                if (recoverable)
                    index.Add(new { v.ViewId, v.EvidenceId, v.Source, v.Started, v.Ended, v.Status, v.ResourceVersion,
                        v.Cursor, v.TargetIdentity, v.TotalStoredRows, v.NextOffset, recoverWith = "get_evidence" });
                else full.Add(Project(v));
            }
        }
        full.Reverse();
        index.Reverse();
        return (full.ToArray(), index.ToArray());
    }

    private static bool CouldOverlap(Tool tool, EvidenceView view, HashSet<string> subjects) =>
        tool == view.Source || (tool switch
        {
            History => false, // The exact recovered view is already in the forecast.
            Deployment d => subjects.Contains($"Deployment/{d.Name}"),
            Config c => subjects.Contains($"ConfigMap/{c.Name}"),
            Service s => subjects.Contains($"Service/{s.Name}"),
            _ => true
        });

    private static IEnumerable<string> Subjects(EvidenceView view)
    {
        string? sourceKind = view.Source switch
        {
            Workloads or Deployment => "Deployment", Pods or Pod or Logs => "Pod", Config => "ConfigMap",
            Service => "Service", Endpoints => "EndpointSlice",
            Probe probe => probe.Target == "backend-pod" ? "Pod" : "Service", _ => null
        };
        if (view.TargetIdentity is { } known)
        {
            foreach (var uid in Uids(known)) yield return uid;
            if (sourceKind != null && Text(known, "namespaceProperty") == view.Namespace && Text(known, "name") is { } knownName)
                yield return $"{sourceKind}/{knownName}";
        }
        foreach (var row in view.Rows)
        {
            foreach (var uid in Uids(row)) yield return uid;
            var target = Property(row, "target");
            var identity = Property(row, "identity");
            var fragment = Property(row, "path");
            if (fragment.ValueKind == JsonValueKind.String && fragment.GetString() == "/identity")
                identity = Property(row, "value");
            if (identity.ValueKind == JsonValueKind.Undefined) identity = Property(target, "identity");
            if (identity.ValueKind == JsonValueKind.Undefined) identity = target;
            string? kind = Text(row, "kind") ?? Text(target, "kind") ?? sourceKind;
            if (kind != null && Text(identity, "namespaceProperty") == view.Namespace && Text(identity, "name") is { } name)
                yield return $"{kind}/{name}";
            if (Text(target, "kind") is { } targetKind && Text(target, "namespaceProperty") == view.Namespace &&
                Text(target, "name") is { } targetName)
                yield return $"{targetKind}/{targetName}";
        }
    }

    private static JsonElement Property(JsonElement value, string key) =>
        value.ValueKind == JsonValueKind.Object && value.TryGetProperty(key, out var property) ? property : default;

    private static string? Text(JsonElement value, string key) =>
        Property(value, key) is { ValueKind: JsonValueKind.String } property ? property.GetString() : null;

    private static IEnumerable<string> Uids(JsonElement value)
    {
        if (value.ValueKind == JsonValueKind.Array)
            foreach (var item in value.EnumerateArray())
                foreach (var uid in Uids(item)) yield return uid;
        if (value.ValueKind != JsonValueKind.Object) yield break;
        foreach (var property in value.EnumerateObject())
        {
            if (property.Name.Equals("uid", StringComparison.OrdinalIgnoreCase) && property.Value.ValueKind == JsonValueKind.String)
                yield return property.Value.GetString()!;
            foreach (var uid in Uids(property.Value)) yield return uid;
        }
    }
}
