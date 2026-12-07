using System.Net;
using System.Text.Json;
using System.Text.RegularExpressions;
using k8s.Models;

namespace IncidentAgent;

internal static class Projection
{
    internal static object Identity(V1ObjectMeta m) => new { m.Name, m.NamespaceProperty, m.Uid, m.ResourceVersion,
        m.Generation, m.CreationTimestamp, app = m.Labels?.GetValueOrDefaultSafe("app"),
        revision = m.Labels?.GetValueOrDefaultSafe("pod-template-hash"),
        owner = m.OwnerReferences?.Where(o => o.Controller == true).Select(o => new { o.Kind, o.Name, o.Uid }).FirstOrDefault() };

    internal static string? GetValueOrDefaultSafe(this IDictionary<string, string> map, string key) =>
        map.TryGetValue(key, out var value) ? value : null;

    internal static string? Origin(string? value) =>
        Uri.TryCreate(value, UriKind.Absolute, out var u) && u.Scheme is "http" or "https" &&
        u.UserInfo == "" && u.AbsolutePath == "/" && u.Query == "" && u.Fragment == "" &&
        LabHost(u.Host) ? u.GetLeftPart(UriPartial.Authority) : null;

    private static bool LabHost(string host) => Regex.IsMatch(host,
        @"\A[a-z0-9][a-z0-9-]{0,62}\.incident-lab\.svc\.cluster\.local\.?\z");

    internal static bool OperationalSetting(string name) => name is "BACKEND_BASE_URL" or "UPSTREAM_TIMEOUT_MS";

    internal static object? Setting(string name, string? value) => name switch
    {
        "BACKEND_BASE_URL" => Origin(value),
        "UPSTREAM_TIMEOUT_MS" when int.TryParse(value, out var ms) && ms is >= 100 and <= 30000 => ms,
        _ => null
    };

    internal static string? Reason(string? value) => value switch
    {
        "Unhealthy" or "Scheduled" or "Pulled" or "Pulling" or "Created" or "Started" or "Killing"
            or "BackOff" or "Failed" or "FailedScheduling" or "FailedMount" or "FailedCreate"
            or "MinimumReplicasAvailable" or "MinimumReplicasUnavailable" or "NewReplicaSetAvailable"
            or "ReplicaSetUpdated" or "ProgressDeadlineExceeded" or "ContainersNotReady" or "PodCompleted"
            or "OOMKilled" or "Completed" or "Error" or "CrashLoopBackOff" or "ContainerCreating"
            or "ImagePullBackOff" or "ErrImagePull" => value,
        _ => null
    };

    internal static (object Row, bool Restricted) Container(V1Container c)
    {
        var environment = c.Env?.Where(e => OperationalSetting(e.Name)).Select(e =>
        {
            var reference = e.ValueFrom?.ConfigMapKeyRef is { } r && r.Name == "api-config" && r.Key == e.Name
                ? new { r.Name, r.Key } : null;
            var value = e.ValueFrom == null ? Setting(e.Name, e.Value) : null;
            var valueStatus = e.ValueFrom != null ? (reference != null ? "reference" : "restricted")
                : e.Value == null ? "absent" : value == null ? "restricted" : "included";
            return new { e.Name, source = e.ValueFrom == null ? "literal" : "reference", value, reference, valueStatus };
        }).ToArray();
        int restricted = environment?.Count(e => e.valueStatus == "restricted") ?? 0;
        return (new { c.Name, readiness = ProbeSpec(c.ReadinessProbe), liveness = ProbeSpec(c.LivenessProbe),
            excludedEnvironmentCount = (c.Env?.Count ?? 0) - (environment?.Length ?? 0) + restricted,
            environment }, restricted != 0);
    }

    private static object? ProbeSpec(V1Probe? p)
    {
        var get = p?.HttpGet;
        if (get == null) return null;
        return new { path = get.Path is {Length: <= 100} && Regex.IsMatch(get.Path, @"\A/[a-zA-Z0-9/_-]*\z")
            ? get.Path : null, port = get.Port?.ToString(), p!.PeriodSeconds, p.FailureThreshold };
    }

    internal static object Deployment(V1Deployment d) => new { kind = "Deployment", identity = Identity(d.Metadata),
        desired = d.Spec.Replicas, actual = d.Status?.Replicas, ready = d.Status?.ReadyReplicas,
        available = d.Status?.AvailableReplicas, observedGeneration = d.Status?.ObservedGeneration,
        conditions = d.Status?.Conditions?.Select(c => new { c.Type, c.Status, reason = Reason(c.Reason) }) };

    internal static object Pod(V1Pod p, object? controllerChain = null)
    {
        var summary = PodSummary(p);
        if (controllerChain == null) return summary;
        var row = JsonSerializer.SerializeToNode(summary, Catalogue.Json)!.AsObject();
        row["controllerChain"] = JsonSerializer.SerializeToNode(controllerChain, Catalogue.Json);
        return row;
    }

    private static object PodSummary(V1Pod p) => new { kind = "Pod", ownership = "verified", identity = Identity(p.Metadata),
        phase = p.Status?.Phase, podIP = p.Status?.PodIP, p.Spec.NodeName, p.Metadata.DeletionTimestamp,
        conditions = p.Status?.Conditions?.Select(c => new { c.Type, c.Status, reason = Reason(c.Reason) }),
        containers = p.Status?.ContainerStatuses?.Where(c => Catalogue.App(c.Name)).Select(c => new {
            c.Name, c.ContainerID, c.Ready, c.RestartCount, state = State(c.State), previous = State(c.LastState) }) };

    private static object? State(V1ContainerState? s) => s == null ? null : new {
        startedAt = s.Running?.StartedAt, waiting = Reason(s.Waiting?.Reason), terminated = s.Terminated == null ? null :
            new { reason = Reason(s.Terminated.Reason), s.Terminated.ExitCode, s.Terminated.FinishedAt } };

    // Kubernetes may include command output or credentials in free-form messages.
    internal static string? EventMessage(string? value)
    {
        var match = Regex.Match(value ?? "", @"\A(Readiness|Liveness|Startup) probe failed: HTTP probe failed with statuscode: [1-5][0-9]{2}\z");
        return match.Success ? match.Value : null;
    }

    internal static Dictionary<string, object?> Structured(JsonElement json, bool body, out int excluded)
    {
        excluded = 0;
        var fields = new Dictionary<string, object?>();
        if (json.ValueKind != JsonValueKind.Object) return fields;
        foreach (var field in json.EnumerateObject())
        {
            var value = field.Value;
            var s = value.ValueKind == JsonValueKind.String ? value.GetString() : null;
            object? projected = (body, field.Name) switch
            {
                (true, "status") when s is "ready" or "live" => s,
                (true, "id" or "itemId") when s is "item-1" or "item-2" => s,
                (true, "name" or "displayName") when s is "Item One" or "Item Two" => s,
                (true, "code") when s is "UPSTREAM_UNAVAILABLE" or "UPSTREAM_TIMEOUT" or "UPSTREAM_ERROR" or "UPSTREAM_BAD_PAYLOAD" or "ITEM_NOT_FOUND" or "NOT_FOUND" => s,
                (true, "available") when value.ValueKind is JsonValueKind.True or JsonValueKind.False => value.GetBoolean(),
                (true, "priceCents") or (false, "status" or "upstreamStatus" or "durationMs")
                    when value.ValueKind == JsonValueKind.Number && value.TryGetDecimal(out var number) => number,
                (_, "requestId") when Catalogue.Correlation(s) => s,
                (false, "timestamp") when DateTimeOffset.TryParse(s, out var time) => time,
                (false, "upstreamHost") when s != null && LabHost(s) => s,
                (false, "service") when Catalogue.App(s) => s,
                (false, "operation") when s is "backend_lookup" or "/v1/items/{id}" or "/internal/v1/items/{id}" or "unmatched" => s,
                (false, "errorCategory") when s is "dns" or "connection" or "timeout" or "upstream_status" or "invalid_payload" or "internal_error" => s,
                (false, "method") when s == "GET" => s,
                _ => null
            };
            if (projected != null) fields[field.Name] = projected;
            else if (!body && value.ValueKind == JsonValueKind.Null && field.Name is "upstreamStatus" or "errorCategory")
                fields[field.Name] = null;
            else excluded++;
        }
        return fields;
    }
}
