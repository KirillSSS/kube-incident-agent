using System.Diagnostics;
using static IncidentAgent.InvestigationLimits;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace IncidentAgent;

internal sealed record Incident(int SchemaVersion, Guid IncidentId, string Namespace, string Symptom);
internal sealed record Result(int SchemaVersion, Guid SessionId, Guid IncidentId, string Outcome,
    string ObservedSymptom, Entity? RootCauseEntity, string? FaultCategory, string? CausalMechanism,
    Claim[] FactualClaims, string[] AlternativeHypotheses, string[] Limitations, string TerminationReason,
    bool TraceComplete, string? TraceSha256, int AdmittedTools, int StartedTools, int RecordedTools);

internal sealed class Investigation(EvidenceSession evidence, Groq provider, int inputLimit)
{
    private static string[] CorrectionFeedback(string rejection, string? rule, ToolArgumentRejection[]? errors)
    {
        if (errors is not { Length: > 0 }) return [rule ?? $"Correct {rejection}."];
        var detailed = string.Join(" ", errors.Select(e => $"{e.Tool} toolRequests[{e.RequestIndex}].request.{e.Field}: {e.Rule}."));
        var compact = string.Join(" ", errors.GroupBy(e => e.RequestIndex).Select(group =>
            $"{group.First().Tool} toolRequests[{group.Key}].request: {string.Join(", ", group.Select(e => e.Field))}."));
        var first = errors[0];
        return [detailed, compact, $"{first.Tool} toolRequests[{first.RequestIndex}].request.{first.Field}."];
    }

    internal async Task<Result> Run(Incident incident, CancellationToken cancellation)
    {
        if (incident.SchemaVersion != 1 || incident.IncidentId == Guid.Empty || incident.Namespace != "incident-lab" ||
            !Decision.Text(incident.Symptom, 256) || inputLimit is not (ReducedInput or PilotInput)) throw new InvalidDataException();
        using var deadline = CancellationTokenSource.CreateLinkedTokenSource(cancellation);
        deadline.CancelAfter(TimeSpan.FromSeconds(WallSeconds));
        var token = deadline.Token;
        var elapsed = Stopwatch.StartNew();
        var views = new List<EvidenceView>();
        int attempts = 0, corrections = 0;
        long input = 0, output = 0;
        int completionLimit = provider.CompletionLimit;
        var operations = new OperationBudget();
        OperationBudget.Current.Value = operations;

        Result End(string outcome, string reason, Decision? decision = null, bool complete = true)
        {
            var d = decision?.Diagnosis;
            var normalized = d == null ? null : NormalizedDiagnosis.FromCandidate(d);
            return new(1, evidence.Id, incident.IncidentId, outcome, d?.ObservedSymptom ?? incident.Symptom,
                normalized?.RootCauseEntity, normalized?.FaultCategory, normalized?.CausalMechanism, d?.FactualClaims ?? [],
                d?.AlternativeHypotheses ?? [], [.. d?.Limitations ?? [], .. decision?.Limitations ?? []], reason, complete && evidence.StartedTools == evidence.RecordedTools, null,
                evidence.AdmittedTools, evidence.StartedTools, evidence.RecordedTools);
        }

        async Task<Result> Investigate()
        {
            var start = JsonSerializer.SerializeToNode(new { type = "start", incident, sessionId = evidence.Id, model = provider.Model,
                protocolVersion = provider.Compact ? 2 : 1, promptVersion = provider.PromptVersion, modelEffort = "medium", inputLimit,
                maxCompletion = completionLimit, maxInput = Input, maxOutput = Output, maxIterations = Iterations, maxAttempts = Attempts,
                maxTools = Tools, maxOperations = Operations, wallSeconds = WallSeconds, attemptSeconds = AttemptSeconds,
                started = DateTimeOffset.UtcNow }, Catalogue.Json)!.AsObject();
            if (provider.Foundation)
            {
                start["foundationVersion"] = 1;
                start["podHandlePilot"] = provider.Handles;
                start["evidenceJournalVersion"] = 2;
                if (provider.PilotBudget) start["budgetVersion"] = PilotBudgetVersion;
            }
            evidence.Append(start);
            for (int iteration = 1; iteration <= Iterations; iteration++)
            {
                var handles = provider.Handles ? PodHandles.Exposed(evidence.Id, views) : [];
                string[]? correctionsToTry = null;
                while (true)
                {
                    token.ThrowIfCancellationRequested();
                    string body = "";
                    int estimate = int.MaxValue;
                    foreach (var feedback in correctionsToTry ?? new string?[] { null })
                    {
                        var context = JsonSerializer.Serialize(new { incident, views = views.Select(v => new { v.ViewId, v.EvidenceId,
                                v.Source, v.Started, v.Ended, v.Status, v.Limitation, v.ResourceVersion, v.Cursor,
                                v.TotalStoredRows, v.NextOffset, v.TargetIdentity, v.Rows }), feedback, iteration,
                            remainingToolRequests = Tools - evidence.AdmittedTools, remainingOperations = operations.Remaining }, Catalogue.Json);
                        if (provider.Handles)
                        {
                            var pilotContext = JsonNode.Parse(context)!.AsObject();
                            pilotContext["podHandles"] = JsonSerializer.SerializeToNode(handles, Catalogue.Json);
                            context = pilotContext.ToJsonString(Catalogue.Json);
                        }
                        var candidate = provider.Request(context);
                        int candidateEstimate = provider.EstimateInput(candidate);
                        if (candidateEstimate < estimate)
                        {
                            body = candidate;
                            estimate = candidateEstimate;
                        }
                        if (estimate <= inputLimit && input + estimate <= Input) break;
                    }
                    if (estimate > inputLimit) throw new InvestigationLimit("ContextBudgetExceeded");
                    if (input + estimate > Input || output + completionLimit > Output) throw new InvestigationLimit("TokenBudgetExhausted");
                    if (attempts >= Attempts) throw new InvestigationLimit("AttemptLimit");
                    token.ThrowIfCancellationRequested();
                    attempts++;
                    evidence.Append(new { type = "request", iteration, attempt = attempts, estimate, body }, timestamp: provider.Foundation);
                    input += estimate;
                    output += completionLimit;
                    using var timeout = CancellationTokenSource.CreateLinkedTokenSource(token);
                    timeout.CancelAfter(TimeSpan.FromSeconds(AttemptSeconds));
                    Reply reply;
                    var timer = Stopwatch.StartNew();
                    try { reply = await provider.Send(body, timeout.Token); }
                    catch (Exception ex) when (ex is HttpRequestException or IOException or OperationCanceledException or JsonException)
                    {
                        evidence.Append(new { type = "attemptFailure", iteration, attempt = attempts,
                            durationMs = timer.Elapsed.TotalMilliseconds, reservedInput = estimate, reservedOutput = completionLimit },
                            timestamp: provider.Foundation);
                        token.ThrowIfCancellationRequested();
                        return End("ProviderFailed", ex is OperationCanceledException ? "ProviderTimeout" : "ProviderTransportOrEnvelope");
                    }
                    var billedInput = reply.Usage.Input ?? estimate;
                    var billedOutput = reply.Usage.Output ?? completionLimit;
                    input += (reply.Usage.Inconsistent ? Math.Max(estimate, billedInput) : billedInput) - (long)estimate;
                    output += (reply.Usage.Inconsistent ? Math.Max(completionLimit, billedOutput) : billedOutput) - (long)completionLimit;
                    evidence.Append(new { type = "response", iteration, attempt = attempts, reply.Status, reply.Finish,
                        reply.Usage, reply.Quota, reply.RequestId, reply.CompletionId, reply.ErrorCode, reply.ErrorType,
                        reply.ErrorMessage, reply.Rejection, durationMs = timer.Elapsed.TotalMilliseconds,
                        accountedInput = input, accountedOutput = output }, timestamp: provider.Foundation);
                    token.ThrowIfCancellationRequested();
                    if (reply.Finish == "model_mismatch") return End("ProviderFailed", "UnexpectedModel");
                    if ((reply.Status is < 200 or >= 300) && reply.Rejection != Groq.GenerationRejected)
                        return End("ProviderFailed", $"ProviderHttp{reply.Status}");
                    if (reply.Usage.CompletionLimitExceeded) throw new InvestigationLimit("ReportedCompletionOverrun");
                    if (input > Input || output > Output) throw new InvestigationLimit("ReportedTokenOverrun");
                    var rejection = "MalformedJson";
                    Decision? decision = null;
                    var startedBefore = evidence.StartedTools;
                    try
                    {
                        if (reply.Finish != "stop" || reply.Content == null)
                        {
                            rejection = reply.Rejection ?? "IncompleteChoice";
                            throw new JsonException();
                        }
                        decision = provider.ParseDecision(reply.Content, out var assertions);
                        rejection = "DecisionContract";
                        var (resolved, bindings) = provider.Handles ? PodHandles.Resolve(decision, handles) : (decision, []);
                        var tools = resolved.Validate(views);
                        EvidenceAssertions.Validate(evidence.Id, views, assertions);
                        if (evidence.AdmittedTools + tools.Length > Tools) throw new InvestigationLimit("ToolRequestLimit");
                        if (operations.Remaining == 0 && tools.Any(t => t is not History)) throw new InvestigationLimit("OperationLimit");
                        token.ThrowIfCancellationRequested();
                        if (tools.Length != 0)
                        {
                            var observations = await evidence.Execute(tools, token, requireKnownEventSubject: true,
                                onAdmission: () =>
                                {
                                    if (provider.Foundation)
                                        evidence.Append(new { type = "proposedTools", iteration, decision = resolved,
                                            submitted = decision, bindings, assertions }, timestamp: true);
                                    else evidence.Append(new { type = "proposedTools", iteration, decision });
                                }, journalRegistrations: provider.Foundation);
                            views.AddRange(observations);
                            if (observations.Count < tools.Length)
                                evidence.Append(new { type = "batchStopped", iteration, remaining = tools.Length - observations.Count,
                                    reason = token.IsCancellationRequested ? "Cancelled" : "OperationLimit" }, timestamp: provider.Foundation);
                            break;
                        }
                        if (provider.Foundation)
                            evidence.Append(new { type = "terminalDecision", iteration, decision, assertions }, timestamp: true);
                        else evidence.Append(new { type = "terminalDecision", iteration, decision });
                        return decision.Intent == "Finalize" ? End("Diagnosed","ModelFinalized",decision) :
                            End("Inconclusive","ModelAbstained",decision);
                    }
                    catch (Exception ex) when (evidence.StartedTools == startedBefore && ex is (JsonException or EvidenceFailure or NotSupportedException))
                    {
                        rejection = ex switch { DecisionFailure failure => failure.Code, EvidenceFailure => "SessionBinding", _ => rejection };
                        var argumentErrors = (ex as DecisionFailure)?.ArgumentErrors;
                        var rule = rejection switch
                        {
                            Groq.GenerationRejected => reply.ErrorMessage,
                            "Truncated" => "Completion limit reached. Return one concise, complete decision. Keep claims and alternatives brief.",
                            _ => (ex as DecisionFailure)?.Rule
                        };
                        evidence.Append(new { type = "rejected", iteration, attempt = attempts, reason = rejection,
                            shape = decision?.Shape(), rule, argumentErrors }, timestamp: provider.Foundation);
                        if (correctionsToTry != null || corrections >= Corrections) return End("InvalidModelResponse","CorrectionLimit");
                        corrections++;
                        correctionsToTry = CorrectionFeedback(rejection, rule, argumentErrors);
                    }
                }
            }
            throw new InvestigationLimit("IterationLimit");
        }

        try
        {
            Result result;
            try { result = await Investigate(); }
            catch (InvestigationLimit limit) { result = End("BudgetExceeded", limit.Message); }
            catch (OperationCanceledException) { result = End(cancellation.IsCancellationRequested ? "Cancelled" :
                "BudgetExceeded", cancellation.IsCancellationRequested ? "Requested" : "Deadline"); }
            catch (Exception ex) when (ex is not EvidencePersistenceException) { result = End("ExecutionFailed","RuntimeFailure", complete:false); }
            result = result with { TraceSha256 = evidence.Digest() };
            evidence.Append(new { type = "terminal", result, ended = DateTimeOffset.UtcNow, elapsedMs = elapsed.Elapsed.TotalMilliseconds, attempts, toolsUsed = evidence.AdmittedTools, executedTools = evidence.StartedTools, recordedTools = evidence.RecordedTools });
            return result;
        }
        catch (EvidencePersistenceException) { return End("ExecutionFailed","ArtifactsUnavailable",complete:false); }
        finally { OperationBudget.Current.Value = null; }
    }
}
