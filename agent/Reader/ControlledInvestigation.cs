using System.Text.Json;
using System.Text.Json.Nodes;
using System.Net;

namespace IncidentAgent;

// Slot numbers are session-local handles. Replacing a slot preserves its old version in the journal.
internal sealed record Hypothesis(int Slot, string Statement, string Status, string[] Support, string[] Refute);
internal sealed record Assessment(string[] SymptomViews, string[] MechanismViews, string Alternatives,
    string Contradictions, string Uncertainty, bool Sufficient, string Justification);
internal sealed record Control(Hypothesis[] Updates, int? Leading, string? Question, Assessment? Assessment);
internal sealed record InvestigationState(Hypothesis[] Hypotheses, int? Leading, string? Question)
{
    internal static readonly InvestigationState Empty = new([], null, null);
    internal InvestigationState Apply(Control control)
    {
        var slots = Hypotheses.ToDictionary(h => h.Slot);
        foreach (var update in control.Updates) slots[update.Slot] = update;
        return new(slots.Values.OrderBy(h => h.Slot).ToArray(), control.Leading, control.Question);
    }
}

internal static class ControlledInvestigation
{
    internal const int Version = 4;
    private const string AttemptPrefix = "HTTP probe to ";
    private const string AttemptSuffix = " reported a transport error before receiving an HTTP response.";
    internal const string TransportInstructions = """
        A bound probe_http transportError beforeResponse with null statusCode supports only the attempt observation. For sole support of a Supported observation or a factual claim, use exactly: HTTP probe to KIND/NAME PATH reported a transport error before receiving an HTTP response. Copy KIND, NAME and PATH from that view. It may also be a symptomView. Use independent evidence for mechanism, refutation, resource absence and HTTP status.
        """;
    internal const string Instructions = """
        Include control inside decision: {updates:[{slot,statement,status,support,refute}],leading,question,assessment}.
        Update only changed hypotheses. Use slots 1-5, status Plausible/Supported/Contradicted/Unresolved,
        support and refute arrays of exposed viewIds. Replace or reopen a slot when evidence changes.
        leading is a current slot or null. For Investigate give a discriminating question; select the reads yourself.
        Separate observed symptom, intermediate mechanism and proposed cause. Consider meaningful alternatives and contrary observations.
        For Finalize give assessment:{symptomViews,mechanismViews,alternatives,contradictions,uncertainty,sufficient,justification}.
        Cite exposed evidence for symptom, causal mechanism and each material claim. Discuss unavailable or partial data and
        remaining uncertainty. If a material alternative remains open, investigate or abstain. Use assessment=null on Investigate and Abstain.
        When replan=true, reconsider the question after two unproductive decisions. Choose a distinguishing read, finalize or abstain.
        Abstain may use empty updates and null leading/question. Text fields are concise (240 characters); reference lists at most 5.
        """;

    // Common shape and visibility checks also apply when the baseline volunteers notes.
    internal static void ValidateNotes(Control notes, IReadOnlyList<EvidenceView> exposed, bool controlled = false)
    {
        bool References(string[] ids) => ids.Length <= 5 && ids.Distinct().Count() == ids.Length &&
            ids.All(id => controlled ? Decision.Text(id, 80) : exposed.Any(v => v.ViewId == id));
        if (notes.Updates.Length > 5 || notes.Updates.Any(h => h == null || h.Slot is < 1 or > 5 ||
            !Decision.Text(h.Statement, 240) || h.Status is not ("Plausible" or "Supported" or "Contradicted" or "Unresolved") ||
            !References(h.Support) || !References(h.Refute)) || notes.Updates.DistinctBy(h => h.Slot).Count() != notes.Updates.Length ||
            notes.Leading is < 1 or > 5 || notes.Question != null && !Decision.Text(notes.Question, 240))
            throw new DecisionFailure("HypothesisShape", rule: "Use unique slots 1-5, a valid status, concise text and exposed viewIds.");
        if (notes.Assessment is { } a && (!References(a.SymptomViews) || !References(a.MechanismViews) ||
            !new[] { a.Alternatives, a.Contradictions, a.Uncertainty, a.Justification }.All(t => Decision.Text(t, 240))))
            throw new DecisionFailure("AssessmentShape", rule: "Use exposed references and concise text for each assessment field.");
    }

    // Capture only the inputs used by the controlled checks, after shared validation.
    internal static object RejectionInput(Decision decision, Control? control, bool controlled) => new
    {
        claimViews = controlled ? (object?)decision.Diagnosis?.FactualClaims : decision.Diagnosis?.FactualClaims.Select(c => c.EvidenceViews),
        control = control == null ? null : new
        {
            updates = control.Updates.Select(h => controlled ? (object)h : new { h.Slot, h.Status, h.Support, h.Refute }),
            control.Leading,
            hasQuestion = control.Question != null,
            assessment = control.Assessment is not { } a ? null : new { a.SymptomViews, a.MechanismViews, a.Sufficient }
        }
    };

    // This scope is derived from the recorded row and cannot be widened by proposal prose.
    internal static string? TransportStatement(EvidenceView view)
    {
        static JsonElement Get(JsonElement obj, string key) =>
            obj.ValueKind == JsonValueKind.Object && obj.TryGetProperty(key, out var value) ? value : default;
        static string? Read(JsonElement obj, string key) =>
            Get(obj, key) is { ValueKind: JsonValueKind.String } value ? value.GetString() : null;
        if (view is not { Status: "Unavailable", Source: Probe probe, Namespace: "incident-lab",
                Rows.Count: 1, TotalStoredRows: 1, NextOffset: null } || !Catalogue.Valid(probe) ||
            view.EvidenceId == Guid.Empty || view.CallId == Guid.Empty ||
            view.ViewId != $"{view.EvidenceId}/0" ||
            !(view.Execution.Tool == probe && view.Execution.CallId == view.CallId && view.Operations.HttpProbes == 1 ||
              view.Execution.Tool is History history && history.EvidenceId == view.EvidenceId && history.Offset == 0 &&
              view.Operations.EvidenceRetrievals == 1))
            return null;
        var row = view.Rows[0];
        var target = Get(row, "target");
        var identity = Get(target, "identity");
        bool pod = probe.Target == "backend-pod";
        string kind = pod ? "Pod" : "Service", path = Catalogue.ProbePath(probe);
        string? name = pod ? probe.Name : probe.Target;
        var uid = Read(identity, "uid");
        if (Read(row, "failurePhase") != "beforeResponse" || Read(row, "failureKind") != "transportError" ||
            Get(row, "statusCode").ValueKind != JsonValueKind.Null || Get(target, "freshConnection").ValueKind != JsonValueKind.True ||
            Read(target, "kind") != kind || Read(target, "path") != path || Read(identity, "name") != name ||
            Read(identity, "namespaceProperty") != view.Namespace || !Catalogue.Id(uid) ||
            pod && probe.Uid != uid || !Guid.TryParseExact(Read(target, "requestId"), "N", out _) ||
            !IPAddress.TryParse(Read(target, "address"), out var address) ||
            address.GetAddressBytes() is not [10, var subnet, _, _] || (pod ? subnet != 244 : subnet is < 96 or > 111) ||
            view.TargetIdentity is not { } expected || !JsonElement.DeepEquals(expected, identity) ||
            string.IsNullOrEmpty(view.ResourceVersion) || Read(identity, "resourceVersion") != view.ResourceVersion)
            return null;
        return $"{AttemptPrefix}{kind}/{name} {path}{AttemptSuffix}";
    }

    internal static InvestigationState Validate(Decision decision, Control? control, InvestigationState prior,
        IReadOnlyList<EvidenceView> exposed)
    {
        static void Check(bool ok, string rule)
        {
            if (!ok) throw new DecisionFailure("ControlContract", rule: rule);
        }
        EvidenceView? Find(string id) => exposed.LastOrDefault(v => v.ViewId == id);
        void CheckVisible(string[] ids, string field)
        {
            for (int i = 0; i < ids.Length; i++)
                Check(Find(ids[i]) != null,
                    $"{decision.Intent} {field}[{i}] is not an exposed viewId. Copy a supporting viewId with its offset, investigate or abstain.");
        }
        bool Observed(string id) => Find(id) is { } v && (v.Status == "Success" ||
            v.Status == "Partial" && v.Rows.Count > 0 || v.Status == "NotFound" && v.Source is Deployment or Service or Config or Pod);
        string? Transport(string id) => Find(id) is { } v ? TransportStatement(v) : null;
        void RequireReferences(string code, string field, string[] ids, string? statement = null, bool symptom = false)
        {
            if (ids.Length == 0)
                throw new DecisionFailure(code, rule: $"{decision.Intent} {field} needs an exposed observation. Add supporting evidence, revise, investigate or abstain.");
            bool attemptClaim = statement != null && statement.StartsWith(AttemptPrefix, StringComparison.Ordinal) &&
                statement.EndsWith(AttemptSuffix, StringComparison.Ordinal);
            foreach (var id in ids)
            {
                if (!attemptClaim && Observed(id)) continue;
                var transport = Transport(id);
                if (transport != null && (symptom || ids.Length == 1 && statement == transport)) continue;
                var limitation = transport == null ? (Observed(id) ?
                    "This reference does not establish the specified transport attempt." : "This reference provides no admissible observation.") :
                    "This probe only recorded a transport error before an HTTP response. It establishes no status, resource absence or cause.";
                var alternative = transport != null && statement != null ?
                    $" For a separate observation, cite this view alone with: {transport}" : "";
                throw new DecisionFailure(code, rule:
                    $"{decision.Intent} {field} rejects {id}. {limitation}{alternative} Use supporting evidence, revise, investigate or abstain.");
            }
        }
        if (control == null) throw new DecisionFailure("ControlContract", rule: "Include control in the decision.");
        for (int i = 0; i < control.Updates.Length; i++)
        {
            var h = control.Updates[i];
            CheckVisible(h.Support, $"control.updates[{i}].support");
            CheckVisible(h.Refute, $"control.updates[{i}].refute");
            if (h.Status == "Supported") RequireReferences("ControlContract", $"control.updates[{i}].support", h.Support, h.Statement);
            if (h.Status == "Contradicted") RequireReferences("ControlContract", $"control.updates[{i}].refute", h.Refute);
        }
        if (control.Assessment is { } assessment)
        {
            CheckVisible(assessment.SymptomViews, "control.assessment.symptomViews");
            CheckVisible(assessment.MechanismViews, "control.assessment.mechanismViews");
        }
        var next = prior.Apply(control);
        var lead = next.Hypotheses.FirstOrDefault(h => h.Slot == next.Leading);
        Check(next.Leading == null || lead != null, "Select a registered leading slot or null.");
        Check(control.Question == null ? decision.Intent != "Investigate" : Decision.Text(control.Question, 240),
            "Supply a concise discriminating question for Investigate.");
        if (decision.Diagnosis is not { } diagnosis)
        {
            Check(control.Assessment == null, "Supply assessment only on Finalize.");
            return next;
        }
        var a = control.Assessment;
        if (lead?.Status != "Supported" || a == null || !a.Sufficient)
            throw new DecisionFailure("InsufficientEvidence", rule: "Finalize needs a supported leading cause, observed symptom and mechanism references linked to its support, grounded claims and an explicit assessment of alternatives, contradictions, uncertainty and sufficiency. Revise, investigate or abstain.");
        RequireReferences("InsufficientEvidence", "control.assessment.symptomViews", a.SymptomViews, symptom: true);
        RequireReferences("InsufficientEvidence", "control.assessment.mechanismViews", a.MechanismViews);
        if (!lead.Support.Intersect(a.MechanismViews).Any() || diagnosis.FactualClaims.Length == 0)
            throw new DecisionFailure("InsufficientEvidence", rule: "Finalize needs mechanism evidence supporting the leading cause and at least one factual claim. Revise, investigate or abstain.");
        for (int i = 0; i < diagnosis.FactualClaims.Length; i++)
            RequireReferences("InsufficientEvidence", $"factualClaims[{i}].evidenceViews",
                diagnosis.FactualClaims[i].EvidenceViews, diagnosis.FactualClaims[i].Statement);
        return next;
    }
}

internal sealed class InvestigationProgress(bool controlled = false)
{
    private readonly Dictionary<Tool, JsonElement> latest = [];
    private readonly List<JsonElement> recovered = [];
    internal int Streak { get; private set; }

    internal void Observe(IReadOnlyList<EvidenceView> batch, IEnumerable<EvidenceView> visible)
    {
        bool changed = false;
        // An alias has a full representative in the request. Compare content
        // without granting the alias itself the standing of an exposed view.
        var represented = visible.Select(Material).ToList();
        foreach (var view in batch)
        {
            var projection = Material(view);
            bool useful = view.Status is "Success" or "NotFound" || view.Status == "Partial" && view.Rows.Count > 0 ||
                controlled && ControlledInvestigation.TransportStatement(view) != null;
            if (view.Execution.Tool is History)
            {
                if (useful && !represented.Any(p => JsonElement.DeepEquals(p, projection)) &&
                    !recovered.Any(p => JsonElement.DeepEquals(p, projection)))
                {
                    recovered.Add(projection);
                    changed = true;
                }
            }
            else
            {
                changed |= useful && (!latest.TryGetValue(view.Source, out var previous) ||
                    !JsonElement.DeepEquals(previous, projection));
                latest[view.Source] = projection;
            }
            represented.Add(projection);
        }
        Streak = changed ? 0 : Streak + 1;
    }

    private static JsonElement Material(EvidenceView view)
    {
        var material = JsonSerializer.SerializeToNode(new { view.Source, view.Rows, view.TargetIdentity, view.Status, view.Limitation,
            view.TotalStoredRows, view.NextOffset, offset = view.ViewId.Split('/')[1] }, Catalogue.Json)!;
        Normalize(material, view.Source is Probe);
        return JsonSerializer.SerializeToElement(material);
    }

    private static void Normalize(JsonNode? node, bool probe)
    {
        if (node is JsonObject obj)
        {
            obj.Remove("resourceVersion");
            if (probe)
            {
                obj.Remove("elapsedMs");
                obj.Remove("requestId");
            }
            foreach (var pair in obj) Normalize(pair.Value, probe);
        }
        else if (node is JsonArray array) foreach (var item in array) Normalize(item, probe);
    }
}
