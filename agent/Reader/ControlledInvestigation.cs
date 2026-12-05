using System.Text.Json;
using System.Text.Json.Nodes;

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
    internal static void ValidateNotes(Control notes, IReadOnlyList<EvidenceView> exposed)
    {
        bool References(string[] ids) => ids.Length <= 5 && ids.Distinct().Count() == ids.Length &&
            ids.All(id => exposed.Any(v => v.ViewId == id));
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
    internal static object RejectionInput(Decision decision, Control? control) => new
    {
        claimViews = decision.Diagnosis?.FactualClaims.Select(c => c.EvidenceViews),
        control = control == null ? null : new
        {
            updates = control.Updates.Select(h => new { h.Slot, h.Status, h.Support, h.Refute }),
            control.Leading,
            hasQuestion = control.Question != null,
            assessment = control.Assessment is not { } a ? null : new { a.SymptomViews, a.MechanismViews, a.Sufficient }
        }
    };

    internal static InvestigationState Validate(Decision decision, Control? control, InvestigationState prior,
        IReadOnlyList<EvidenceView> exposed)
    {
        static void Check(bool ok, string rule)
        {
            if (!ok) throw new DecisionFailure("ControlContract", rule: rule);
        }
        bool Observed(string id) => exposed.Any(v => v.ViewId == id && (v.Status == "Success" ||
            v.Status == "Partial" && v.Rows.Count > 0 || v.Status == "NotFound" && v.Source is Deployment or Service or Config or Pod));
        bool Grounded(string[] ids) => ids.Length > 0 && ids.All(Observed);
        if (control == null) throw new DecisionFailure("ControlContract", rule: "Include control in the decision.");
        Check(control.Updates.All(h => (h.Status != "Supported" || Grounded(h.Support)) &&
            (h.Status != "Contradicted" || Grounded(h.Refute))), "Ground Supported or Contradicted status with observed evidence.");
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
        if (lead?.Status != "Supported" || a == null || !a.Sufficient ||
            !Grounded(a.SymptomViews) ||
            !Grounded(a.MechanismViews) || !lead.Support.Intersect(a.MechanismViews).Any() ||
            diagnosis.FactualClaims.Length == 0 || diagnosis.FactualClaims.Any(c => !Grounded(c.EvidenceViews)))
            throw new DecisionFailure("InsufficientEvidence", rule: "Finalize needs a supported leading cause, observed symptom and mechanism references linked to its support, grounded claims and an explicit assessment of alternatives, contradictions, uncertainty and sufficiency. Revise, investigate or abstain.");
        return next;
    }
}

internal sealed class InvestigationProgress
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
            bool useful = view.Status is "Success" or "NotFound" || view.Status == "Partial" && view.Rows.Count > 0;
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
