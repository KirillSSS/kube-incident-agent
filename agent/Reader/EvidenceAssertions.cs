using System.Text.Json;
using System.Text.Json.Nodes;

namespace IncidentAgent;

internal enum EvidenceField
{
    DeploymentDesiredReplicas, DeploymentActualReplicas, DeploymentReadyReplicas, DeploymentAvailableReplicas,
    ServiceAppSelector, EndpointSliceEndpointCount, PodPhase, ProbeHttpStatus, ConfigUpstreamTimeoutMs
}

internal sealed record EvidenceFieldReference(string ViewId, int Row, Entity Subject, EvidenceField Field);
internal sealed record EvidenceAssertion(string ViewId, int Row, Entity Subject, string Field, JsonElement Value);

internal enum EvidenceAssertionResult
{
    Match, MatchApiNormalized, MatchProjectionNormalized, ViewNotExposed, ObservationUnavailable,
    SubjectAbsent, SubjectMismatch, FieldAbsent, FieldNotExposed, UnknownValue,
    InvalidValueType, ValueMismatch, ConflictingView
}

// Validate the exact exposed projection. No archive or live reads are needed.
internal static class EvidenceAssertions
{
    internal static readonly JsonNode WireSchema = JsonNode.Parse("""
        {"type":"array","maxItems":16,"items":{"type":"object","additionalProperties":false,
         "required":["viewId","row","subject","field","value"],"properties":{
         "viewId":{"type":"string"},"row":{"type":"integer","minimum":0},
         "subject":{"type":"object","additionalProperties":false,"required":["kind","namespace","name","uid"],
          "properties":{"kind":{"type":"string"},"namespace":{"type":"string"},"name":{"type":"string"},"uid":{"type":"string"}}},
         "field":{"type":"string"},"value":{"type":["integer","string"]}}}}
        """)!;

    internal static void Validate(Guid sessionId, IReadOnlyList<EvidenceView> views, EvidenceAssertion[] assertions)
    {
        for (int index = 0; index < assertions.Length; index++)
        {
            var assertion = assertions[index];
            if (assertion?.Subject?.Uid == null || !Decision.Text(assertion.ViewId, 80) ||
                !Enum.TryParse<EvidenceField>(assertion.Field, out var field) || field.ToString() != assertion.Field)
                throw new DecisionFailure("InvalidEvidenceAssertion", rule:
                    $"assertions[{index}] requires an exposed viewId, typed field and exact subject UID.");
            var result = Verify(sessionId, views,
                new(assertion.ViewId, assertion.Row, assertion.Subject, field), assertion.Value);
            if (result is not (EvidenceAssertionResult.Match or EvidenceAssertionResult.MatchApiNormalized
                or EvidenceAssertionResult.MatchProjectionNormalized))
                throw new DecisionFailure("InvalidEvidenceAssertion", rule: $"assertions[{index}]: {result}. Use a matching exposed subject and value or omit the assertion.");
        }
    }

    internal static EvidenceAssertionResult Verify(Guid sessionId, IReadOnlyList<EvidenceView> exposedViews,
        EvidenceFieldReference reference, JsonElement expected)
    {
        var result = EvidenceAssertionResult.ViewNotExposed;
        EvidenceView? first = null;
        foreach (var view in exposedViews)
        {
            if (view.SessionId != sessionId || view.ViewId != reference.ViewId) continue;
            if (first != null && !SameProjection(first, view))
                return EvidenceAssertionResult.ConflictingView;
            first = view;
            result = Verify(view, reference, expected);
        }
        return result;
    }

    private static EvidenceAssertionResult Verify(EvidenceView view, EvidenceFieldReference reference, JsonElement expected)
    {
        var subject = reference.Subject;
        var probe = view.Source as Probe;
        var deploymentSource = view.Source is Workloads || view.Source is Deployment d && d.Name == subject.Name;
        var (kind, field, sourceMatches) = reference.Field switch
        {
            EvidenceField.DeploymentDesiredReplicas => ("Deployment", "desired", deploymentSource),
            EvidenceField.DeploymentActualReplicas => ("Deployment", "actual", deploymentSource),
            EvidenceField.DeploymentReadyReplicas => ("Deployment", "ready", deploymentSource),
            EvidenceField.DeploymentAvailableReplicas => ("Deployment", "available", deploymentSource),
            EvidenceField.ServiceAppSelector =>
                ("Service", "appSelector", view.Source is Service s && s.Name == subject.Name),
            EvidenceField.EndpointSliceEndpointCount =>
                ("EndpointSlice", "endpointCount", view.Source is Endpoints),
            EvidenceField.PodPhase =>
                ("Pod", "phase", view.Source is Pods || view.Source is Pod pod && pod.Name == subject.Name),
            EvidenceField.ProbeHttpStatus =>
                (probe?.Target == "backend-pod" ? "Pod" : "Service", "statusCode",
                    probe != null && (probe.Target == "backend-pod" ? probe.Name : probe.Target) == subject.Name),
            EvidenceField.ConfigUpstreamTimeoutMs =>
                ("ConfigMap", "UPSTREAM_TIMEOUT_MS", view.Source is Config c && c.Name == subject.Name),
            _ => (null, null, false)
        };
        if (field == null) return EvidenceAssertionResult.FieldNotExposed;
        if (!sourceMatches || subject.Kind != kind || view.Namespace != "incident-lab" || subject.Namespace != view.Namespace)
            return EvidenceAssertionResult.SubjectMismatch;
        if (view.Status == nameof(Status.NotFound) && view.Rows.Count == 0 && view.Source is (Deployment or Service or Config))
            return EvidenceAssertionResult.SubjectAbsent;
        if (view.Status is not (nameof(Status.Success) or nameof(Status.Partial)))
            return EvidenceAssertionResult.ObservationUnavailable;
        if (reference.Row < 0 || reference.Row >= view.Rows.Count)
            return EvidenceAssertionResult.FieldNotExposed;

        var row = view.Rows[reference.Row];
        var target = probe == null ? row : Property(row, "target");
        var identity = Property(target, "identity");
        if (identity.ValueKind == JsonValueKind.Undefined) return EvidenceAssertionResult.FieldNotExposed;
        if ((view.Source is not Config && Text(target, "kind") != kind) ||
            Text(identity, "namespaceProperty") != view.Namespace || subject.Name != Text(identity, "name") ||
            !Catalogue.Id(subject.Uid) || subject.Uid != Text(identity, "uid") ||
            (probe != null && (Text(target, "path") != Catalogue.ProbePath(probe) ||
                probe.Target == "backend-pod" && probe.Uid != subject.Uid)) ||
            (reference.Field == EvidenceField.PodPhase && Text(row, "ownership") != "verified"))
            return EvidenceAssertionResult.SubjectMismatch;

        var observed = Property(view.Source is Config ? Property(row, "settings") : row, field);
        if (reference.Field == EvidenceField.ServiceAppSelector && observed.ValueKind == JsonValueKind.Null &&
            Property(row, "selectorKeyCount").ValueKind is JsonValueKind.Number or JsonValueKind.Null)
            return EvidenceAssertionResult.FieldAbsent;
        if (observed.ValueKind == JsonValueKind.Undefined) return EvidenceAssertionResult.FieldNotExposed;
        if (observed.ValueKind == JsonValueKind.Null) return EvidenceAssertionResult.UnknownValue;
        if (reference.Field is EvidenceField.ServiceAppSelector or EvidenceField.PodPhase)
        {
            if (observed.ValueKind != JsonValueKind.String || expected.ValueKind != JsonValueKind.String)
                return EvidenceAssertionResult.InvalidValueType;
            return observed.GetString() == expected.GetString() ? EvidenceAssertionResult.Match : EvidenceAssertionResult.ValueMismatch;
        }

        var (min, max) = reference.Field switch
        {
            EvidenceField.ProbeHttpStatus => (100, 599),
            EvidenceField.ConfigUpstreamTimeoutMs => (100, 30000),
            _ => (0, int.MaxValue)
        };
        if (!IsInteger(observed, min, max, out int actual) || !IsInteger(expected, min, max, out int claimed))
            return EvidenceAssertionResult.InvalidValueType;
        if (reference.Field == EvidenceField.EndpointSliceEndpointCount)
        {
            return Property(row, "endpointsWereNil").ValueKind switch
            {
                JsonValueKind.True when actual == 0 =>
                    claimed == 0 ? EvidenceAssertionResult.MatchApiNormalized : EvidenceAssertionResult.ValueMismatch,
                JsonValueKind.False => actual == claimed ? EvidenceAssertionResult.Match : EvidenceAssertionResult.ValueMismatch,
                _ => EvidenceAssertionResult.UnknownValue
            };
        }
        if (actual != claimed) return EvidenceAssertionResult.ValueMismatch;
        return reference.Field == EvidenceField.ConfigUpstreamTimeoutMs
            ? EvidenceAssertionResult.MatchProjectionNormalized : EvidenceAssertionResult.Match;
    }

    private static bool SameProjection(EvidenceView left, EvidenceView right) =>
        left.EvidenceId == right.EvidenceId && left.CallId == right.CallId && left.Source == right.Source &&
        left.Namespace == right.Namespace && left.Started == right.Started && left.Ended == right.Ended &&
        left.Status == right.Status && left.ResourceVersion == right.ResourceVersion && left.Cursor == right.Cursor &&
        left.Limitation == right.Limitation && left.TotalStoredRows == right.TotalStoredRows &&
        left.NextOffset == right.NextOffset && SameTarget(left.TargetIdentity, right.TargetIdentity) &&
        left.Rows.Count == right.Rows.Count &&
        left.Rows.Zip(right.Rows).All(pair => pair.First.GetRawText() == pair.Second.GetRawText());

    private static bool SameTarget(JsonElement? left, JsonElement? right) =>
        left is { } target ? right is { } other && target.GetRawText() == other.GetRawText() : right == null;

    private static bool IsInteger(JsonElement value, int min, int max, out int number)
    {
        number = 0;
        return value.ValueKind == JsonValueKind.Number && value.TryGetInt32(out number) && number >= min && number <= max;
    }

    private static JsonElement Property(JsonElement row, string key) =>
        row.ValueKind == JsonValueKind.Object && row.TryGetProperty(key, out var value) ? value : default;

    private static string? Text(JsonElement row, string key) =>
        Property(row, key) is { ValueKind: JsonValueKind.String } value ? value.GetString() : null;
}
