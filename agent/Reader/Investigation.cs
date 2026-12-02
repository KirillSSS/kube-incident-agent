using System.Diagnostics;
using static IncidentAgent.InvestigationLimits;
using System.Text.Json;

namespace IncidentAgent;

internal sealed record Incident(int SchemaVersion, Guid IncidentId, string Namespace, string Symptom);
internal sealed record Result(int SchemaVersion, Guid SessionId, Guid IncidentId, string Outcome,
    string ObservedSymptom, Entity? RootCauseEntity, string? FaultCategory, string? CausalMechanism,
    Claim[] FactualClaims, string[] AlternativeHypotheses, string[] Limitations, string TerminationReason,
    bool TraceComplete, string? TraceSha256, int AdmittedTools, int StartedTools, int RecordedTools);

internal sealed class Investigation(EvidenceSession evidence, Groq provider, int inputLimit)
{
    internal async Task<Result> Run(Incident incident, CancellationToken cancellation)
    {
        if (incident.SchemaVersion != 1 || incident.IncidentId == Guid.Empty || incident.Namespace != "incident-lab" ||
            !Decision.Text(incident.Symptom, 256) || inputLimit is not (4500 or 6000)) throw new InvalidDataException();
        using var deadline = CancellationTokenSource.CreateLinkedTokenSource(cancellation);
        deadline.CancelAfter(TimeSpan.FromSeconds(WallSeconds));
        var token = deadline.Token;
        var elapsed = Stopwatch.StartNew();
        var views = new List<EvidenceView>();
        int attempts = 0, corrections = 0;
        long input = 0, output = 0;
        var operations = new OperationBudget();
        OperationBudget.Current.Value = operations;

        Result End(string outcome, string reason, Decision? decision = null, bool complete = true)
        {
            var d = decision?.Diagnosis;
            return new(1, evidence.Id, incident.IncidentId, outcome, d?.ObservedSymptom ?? incident.Symptom,
                d?.RootCauseEntity, d?.FaultCategory, d?.CausalMechanism, d?.FactualClaims ?? [],
                d?.AlternativeHypotheses ?? [], [.. d?.Limitations ?? [], .. decision?.Limitations ?? []], reason, complete && evidence.StartedTools == evidence.RecordedTools, null,
                evidence.AdmittedTools, evidence.StartedTools, evidence.RecordedTools);
        }

        async Task<Result> Investigate()
        {
            evidence.Append(new { type = "start", incident, sessionId = evidence.Id, model = provider.Model,
                protocolVersion = 1, promptVersion = Decision.PromptVersion, modelEffort = "medium", inputLimit,
                maxCompletion = Completion, maxInput = Input, maxOutput = Output, maxIterations = Iterations, maxAttempts = Attempts,
                maxTools = Tools, maxOperations = Operations, wallSeconds = WallSeconds, attemptSeconds = AttemptSeconds, started = DateTimeOffset.UtcNow });
            for (int iteration = 1; iteration <= Iterations; iteration++)
            {
                string? feedback = null;
                while (true)
                {
                    token.ThrowIfCancellationRequested();
                    var context = JsonSerializer.Serialize(new { incident, views = views.Select(v => new { v.ViewId, v.EvidenceId,
                            v.Source, v.Started, v.Ended, v.Status, v.Limitation, v.ResourceVersion, v.Cursor,
                            v.TotalStoredRows, v.NextOffset, v.TargetIdentity, v.Rows }), feedback, iteration,
                        remainingToolRequests = Tools - evidence.AdmittedTools, remainingOperations = operations.Remaining }, Catalogue.Json);
                    var body = provider.Request(context);
                    // Include framing, tool catalogue and provider schema in admission.
                    int estimate = provider.EstimateInput(body);
                    if (estimate > inputLimit) throw new InvestigationLimit("ContextBudgetExceeded");
                    if (input + estimate > Input || output + Completion > Output) throw new InvestigationLimit("TokenBudgetExhausted");
                    if (attempts >= Attempts) throw new InvestigationLimit("AttemptLimit");
                    attempts++;
                    evidence.Append(new { type = "request", iteration, attempt = attempts, estimate, body });
                    input += estimate;
                    output += Completion;
                    using var timeout = CancellationTokenSource.CreateLinkedTokenSource(token);
                    timeout.CancelAfter(TimeSpan.FromSeconds(AttemptSeconds));
                    Reply reply;
                    var timer = Stopwatch.StartNew();
                    try { reply = await provider.Send(body, timeout.Token); }
                    catch (Exception ex) when (ex is HttpRequestException or IOException or OperationCanceledException or JsonException)
                    {
                        evidence.Append(new { type = "attemptFailure", iteration, attempt = attempts,
                            durationMs = timer.Elapsed.TotalMilliseconds, reservedInput = estimate, reservedOutput = Completion });
                        token.ThrowIfCancellationRequested();
                        return End("ProviderFailed", ex is OperationCanceledException ? "ProviderTimeout" : "ProviderTransportOrEnvelope");
                    }
                    var billedInput = reply.Usage.Input ?? estimate;
                    var billedOutput = reply.Usage.Output ?? Completion;
                    input += (reply.Usage.Inconsistent ? Math.Max(estimate, billedInput) : billedInput) - (long)estimate;
                    output += (reply.Usage.Inconsistent ? Math.Max(Completion, billedOutput) : billedOutput) - (long)Completion;
                    evidence.Append(new { type = "response", iteration, attempt = attempts, reply.Status, reply.Finish,
                        reply.Usage, reply.Quota, reply.RequestId, reply.CompletionId, reply.ErrorCode, durationMs = timer.Elapsed.TotalMilliseconds, accountedInput = input, accountedOutput = output });
                    token.ThrowIfCancellationRequested();
                    if (reply.Finish == "model_mismatch") return End("ProviderFailed", "UnexpectedModel");
                    if (reply.Status is < 200 or >= 300)
                        return End("ProviderFailed", $"ProviderHttp{reply.Status}");
                    if (reply.Usage.CompletionLimitExceeded) throw new InvestigationLimit("ReportedCompletionOverrun");
                    if (input > Input || output > Output) throw new InvestigationLimit("ReportedTokenOverrun");
                    var rejection = "MalformedJson";
                    var startedBefore = evidence.StartedTools;
                    try
                    {
                        if (reply.Finish != "stop" || reply.Content == null)
                        {
                            rejection = reply.Rejection ?? "IncompleteChoice";
                            throw new JsonException();
                        }
                        using var json = JsonDocument.Parse(reply.Content, new JsonDocumentOptions { MaxDepth = 16, AllowDuplicateProperties = false });
                        rejection = "SchemaOrToolType";
                        var decision = json.RootElement.Deserialize<Decision>(Decision.Wire) ?? throw new JsonException();
                        rejection = "DecisionContract";
                        var tools = decision.Validate(views);
                        if (evidence.AdmittedTools + tools.Length > Tools) throw new InvestigationLimit("ToolRequestLimit");
                        if (operations.Remaining == 0 && tools.Any(t => t is not History)) throw new InvestigationLimit("OperationLimit");
                        token.ThrowIfCancellationRequested();
                        if (tools.Length != 0)
                        {
                            evidence.Append(new { type = "proposedTools", iteration, decision });
                            var observations = await evidence.Execute(tools, token, requireKnownEventSubject: true);
                            views.AddRange(observations);
                            if (observations.Count < tools.Length)
                                evidence.Append(new { type = "batchStopped", iteration, remaining = tools.Length - observations.Count,
                                    reason = token.IsCancellationRequested ? "Cancelled" : "OperationLimit" });
                            break;
                        }
                        evidence.Append(new { type = "terminalDecision", iteration, decision });
                        return decision.Intent == "Finalize" ? End("Diagnosed","ModelFinalized",decision) :
                            End("Inconclusive","ModelAbstained",decision);
                    }
                    catch (Exception ex) when (evidence.StartedTools == startedBefore && ex is (JsonException or EvidenceFailure or NotSupportedException))
                    {
                        rejection = ex switch { DecisionFailure failure => failure.Code, EvidenceFailure => "SessionBinding", _ => rejection };
                        var argumentErrors = (ex as DecisionFailure)?.ArgumentErrors;
                        evidence.Append(new { type = "rejected", iteration, attempt = attempts, reason = rejection, argumentErrors });
                        if (feedback != null || corrections >= Corrections) return End("InvalidModelResponse","CorrectionLimit");
                        corrections++;
                        var details = argumentErrors == null ? "" : string.Concat(argumentErrors.Select(error =>
                            $" toolRequests[{error.RequestIndex}].request.{error.Field} ({error.Tool}): {error.Rule}."));
                        feedback = $"Rejected: {rejection}.{details} Return a complete decision with permitted targets and exposed references.";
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
