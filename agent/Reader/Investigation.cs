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

internal sealed class Investigation(EvidenceSession evidence, ChatCompletions provider, int inputLimit, int? dispatchLimit = null, TimeProvider? clock = null, string? replayMode = null)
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
        bool sol20k = provider.OpenAi && inputLimit == Sol20kInput && dispatchLimit is >= 0 and <= Sol20kDispatchLimit;
        bool qwenFinal = provider.QwenFinal && inputLimit == Sol20kInput && dispatchLimit is >= 0 and <= Sol20kDispatchLimit;
        if (provider.QwenFinal != qwenFinal) throw new InvalidDataException();
        if (incident.SchemaVersion != 1 || incident.IncidentId == Guid.Empty || incident.Namespace != "incident-lab" ||
            !Decision.Text(incident.Symptom, 256) || (inputLimit is not (ReducedInput or PilotInput) &&
            !(inputLimit == DevelopmentInput && provider.Treatment != null && dispatchLimit.HasValue) && !sol20k && !qwenFinal)) throw new InvalidDataException();
        if (dispatchLimit is < 0 or > Attempts || dispatchLimit.HasValue && !provider.PilotBudget) throw new InvalidDataException();
        if ((provider.QwenHigh || provider.OpenAi) && inputLimit != DevelopmentInput && !sol20k && !qwenFinal) throw new InvalidDataException();
        using var deadline = CancellationTokenSource.CreateLinkedTokenSource(cancellation);
        deadline.CancelAfter(TimeSpan.FromSeconds(WallSeconds));
        var token = deadline.Token;
        var time = clock ?? TimeProvider.System;
        long began = time.GetTimestamp();
        double ElapsedMs() => time.GetElapsedTime(began).TotalMilliseconds;
        var views = new List<EvidenceView>();
        int attempts = 0, corrections = 0, older = 0;
        long input = 0, output = 0;
        int completionLimit = provider.CompletionLimit;
        int finalCompletion = provider.FinalCompletionLimit;
        int outputLimit = provider.AggregateCompletionLimit;
        bool controlled = provider.Treatment == "C1";
        if (provider.Treatment != null && dispatchLimit == null) throw new InvalidDataException();
        var state = InvestigationState.Empty;
        var progress = new InvestigationProgress(controlled);
        var exposed = new HashSet<string>();
        string[] retained = [];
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
                protocolVersion = provider.Compact ? 2 : 1, promptVersion = provider.PromptVersion, modelEffort = provider.Effort, inputLimit,
                maxCompletion = completionLimit, maxInput = Input, maxOutput = outputLimit, maxIterations = Iterations, maxAttempts = Attempts,
                maxTools = Tools, maxOperations = Operations, wallSeconds = WallSeconds, attemptSeconds = AttemptSeconds,
                started = DateTimeOffset.UtcNow }, Catalogue.Json)!.AsObject();
            if (provider.Foundation)
            {
                start["foundationVersion"] = 1;
                start["podHandlePilot"] = provider.Handles;
                start["evidenceJournalVersion"] = 2;
                if (provider.PilotBudget) start["budgetVersion"] = provider.OpenAi ? (sol20k ? Sol20kBudgetVersion : SolBudgetVersion) : qwenFinal ? QwenFinalBudgetVersion : provider.QwenHigh ? QwenHighBudgetVersion :
                    inputLimit == DevelopmentInput ? 3 : PilotBudgetVersion;
            }
            if (provider.OpenAi)
            {
                start["provider"] = "openai";
                start["providerProfile"] = sol20k ? Sol20kProfile : SolProfile;
                start["providerEndpoint"] = ChatCompletions.OpenAiEndpoint;
            }
            if (qwenFinal)
            {
                start["provider"] = "groq";
                start["providerProfile"] = QwenFinalProfile;
                start["providerEndpoint"] = ChatCompletions.GroqEndpoint;
                start["maxFinalCompletion"] = finalCompletion;
            }
            Quota? quota = null;
            bool shared = dispatchLimit.HasValue, finalOnly = false;
            if (shared)
            {
                start["reliabilityVersion"] = 2;
                if (evidence.BoundedSummaryPages) start["viewBudgetVersion"] = 1;
                start["dispatchLimit"] = dispatchLimit;
                if (replayMode != null) start["replayMode"] = replayMode;
            }
            if (provider.Treatment != null)
            {
                start["treatment"] = provider.Treatment;
                start["treatmentVersion"] = controlled ? ControlledInvestigation.Version : 3;
            }
            evidence.Append(start);
            for (int iteration = 1; iteration <= Iterations; iteration++)
            {
                var handles = provider.Handles ? PodHandles.Exposed(evidence.Id, views) : [];
                string[]? correctionsToTry = null;
                while (true)
                {
                    token.ThrowIfCancellationRequested();

                    (string Body, int Estimate) Build(bool final) => InvestigationContext.Build(provider, incident,
                        views, older, correctionsToTry, iteration, Tools - evidence.AdmittedTools, operations.Remaining,
                        dispatchLimit - attempts, final, inputLimit, input, handles, state: controlled ? state : null, retained: retained, replan: progress.Streak >= 2);
                    var (body, estimate) = Build(finalOnly);
                    long admissionMs = (long)ElapsedMs();
                    if (shared) evidence.Append(new { type = "admission", iteration, admissionMs }, timestamp: true);
                    if (shared && !finalOnly && !InvestigationLimits.OrdinaryFits(iteration, attempts, dispatchLimit!.Value,
                            estimate, inputLimit, input, output, completionLimit, outputLimit, admissionMs, quota, finalCompletion))
                    {
                        finalOnly = true;
                        if (correctionsToTry != null)
                        {
                            evidence.Append(new { type = "reserveFinal", iteration, admissionMs }, timestamp: true);
                            break;
                        }
                        (body, estimate) = Build(true);
                    }
                    int requestCompletion = finalOnly ? finalCompletion : completionLimit;
                    if (shared)
                    {
                        if (attempts >= Attempts) throw new InvestigationLimit("AttemptLimit");
                        if (attempts >= dispatchLimit) throw new InvestigationLimit("DispatchLimit");
                        if (quota?.Insufficient(1, estimate + requestCompletion) == true)
                            throw new InvestigationLimit("ProviderQuotaInsufficient");
                        if (admissionMs > (WallSeconds - AttemptSeconds) * 1000)
                            throw new InvestigationLimit("FinalizationTimeInsufficient");
                    }
                    if (estimate > inputLimit) throw new InvestigationLimit("ContextBudgetExceeded");
                    if (input + estimate > Input || output + requestCompletion > outputLimit) throw new InvestigationLimit("TokenBudgetExhausted");
                    if (attempts >= Attempts) throw new InvestigationLimit("AttemptLimit");
                    token.ThrowIfCancellationRequested();
                    if (correctionsToTry != null) corrections++;
                    attempts++;
                    evidence.Append(new { type = "request", iteration, attempt = attempts, estimate, body }, timestamp: provider.Foundation);
                    var currentViews = new HashSet<string>();
                    if (provider.Treatment != null)
                    {
                        var context = JsonNode.Parse(body)!["messages"]![1]!["content"]!.GetValue<string>();
                        foreach (var view in JsonNode.Parse(context)!["views"]!.AsArray()) currentViews.Add((string)view!["viewId"]!);
                        exposed.UnionWith(currentViews);
                    }
                    input += estimate;
                    output += requestCompletion;
                    using var attemptDeadline = new CancellationTokenSource(TimeSpan.FromSeconds(AttemptSeconds), time);
                    using var timeout = CancellationTokenSource.CreateLinkedTokenSource(token, attemptDeadline.Token);
                    Reply reply;
                    var timer = Stopwatch.StartNew();
                    try { reply = await provider.Send(body, timeout.Token, requestCompletion); }
                    catch (Exception ex) when (ex is HttpRequestException or IOException or OperationCanceledException or JsonException)
                    {
                        string reason = ex is OperationCanceledException && attemptDeadline.IsCancellationRequested && !token.IsCancellationRequested
                            ? "ProviderTimeout" : "ProviderTransportOrEnvelope";
                        if (shared)
                            evidence.Append(new { type = "attemptFailure", iteration, attempt = attempts, reason,
                                durationMs = timer.Elapsed.TotalMilliseconds, reservedInput = estimate, reservedOutput = requestCompletion },
                                timestamp: true);
                        else
                            evidence.Append(new { type = "attemptFailure", iteration, attempt = attempts,
                                durationMs = timer.Elapsed.TotalMilliseconds, reservedInput = estimate, reservedOutput = requestCompletion },
                                timestamp: provider.Foundation);
                        token.ThrowIfCancellationRequested();
                        return End("ProviderFailed", shared ? reason :
                            ex is OperationCanceledException ? "ProviderTimeout" : "ProviderTransportOrEnvelope");
                    }
                    var billedInput = reply.Usage.Input ?? estimate;
                    var billedOutput = reply.Usage.Output ?? requestCompletion;
                    long chargedInput = reply.Usage.Inconsistent ? Math.Max(estimate, billedInput) : billedInput;
                    long chargedOutput = reply.Usage.Inconsistent ? Math.Max(requestCompletion, billedOutput) : billedOutput;
                    input += chargedInput - estimate;
                    output += chargedOutput - requestCompletion;
                    if (shared) quota = reply.Quota.AfterRequest(quota, chargedInput + chargedOutput, estimate + requestCompletion);
                    var response = JsonSerializer.SerializeToNode(new { type = "response", iteration, attempt = attempts, reply.Status, reply.Finish,
                        reply.Usage, reply.Quota, reply.RequestId, reply.CompletionId, reply.ErrorCode, reply.ErrorType,
                        reply.ErrorMessage, reply.Rejection, durationMs = timer.Elapsed.TotalMilliseconds,
                        accountedInput = input, accountedOutput = output }, Catalogue.Json)!.AsObject();
                    if (provider.OpenAi) response["reportedModel"] = reply.ReportedModel;
                    evidence.Append(response, timestamp: provider.Foundation);
                    token.ThrowIfCancellationRequested();
                    if (reply.Finish == "model_mismatch") return End("ProviderFailed", "UnexpectedModel");
                    if ((reply.Status is < 200 or >= 300) && reply.Rejection != ChatCompletions.GenerationRejected)
                        return End("ProviderFailed", $"ProviderHttp{reply.Status}");
                    if (reply.Usage.CompletionLimitExceeded) throw new InvestigationLimit("ReportedCompletionOverrun");
                    if (input > Input || output > outputLimit) throw new InvestigationLimit("ReportedTokenOverrun");
                    if (provider.OpenAi && reply.Rejection is "ProviderRefusal" or "ProviderContentFiltered")
                        return End("ProviderFailed", reply.Rejection);
                    if (provider.OpenAi && reply.Usage.Inconsistent)
                        return End("ProviderFailed", "InconsistentProviderUsage");
                    var rejection = "MalformedJson";
                    var validationStage = "provider";
                    Decision? decision = null;
                    Tool[]? validatedTools = null;
                    Control? control = null;
                    var startedBefore = evidence.StartedTools;
                    try
                    {
                        if (reply.Finish != "stop" || reply.Content == null)
                        {
                            rejection = reply.Rejection ?? "IncompleteChoice";
                            throw new JsonException();
                        }
                        validationStage = "parse";
                        decision = provider.ParseDecision(reply.Content, out var assertions, out control, out var retention);
                        rejection = "DecisionContract";
                        validationStage = "envelope";
                        var (resolved, bindings) = provider.Handles ? PodHandles.Resolve(decision, handles) : (decision, []);
                        var visible = provider.Treatment == null ? views : views.Where(v => exposed.Contains(v.ViewId)).ToList();
                        var tools = resolved.Validate(visible);
                        validatedTools = tools;
                        validationStage = "assertions";
                        EvidenceAssertions.Validate(evidence.Id, visible, assertions);
                        validationStage = "retention";
                        if (retention.Distinct().Count() != retention.Length || !retention.All(exposed.Contains)) throw new DecisionFailure("RetentionContract", rule: "Copy only previously exposed viewIds.");
                        validationStage = "notes";
                        if (control != null) ControlledInvestigation.ValidateNotes(control, visible, controlled);
                        validationStage = "policy";
                        var nextState = controlled ? ControlledInvestigation.Validate(resolved, control, state, visible) : null;
                        if (finalOnly && tools.Length > 0) throw new DecisionFailure("FinalizationOnly", rule: "Choose Finalize or Abstain.");
                        validationStage = "binding";
                        long batchMs = 0;
                        if (shared && tools.Length > 0)
                        {
                            evidence.ValidateInvestigationBatch(tools);
                            var forecast = views.Concat(tools.OfType<History>().Select(h => evidence.Recover(h, true))).ToArray();
                            int wireBytes = tools.Where(t => t is not History).Sum(t => InvestigationContext.FutureViewBytes(t, evidence.BoundedSummaryPages));
                            int pageAllowance = (wireBytes + 1) / 2;
                            int cap = inputLimit - pageAllowance;
                            var final = InvestigationContext.Build(provider, incident, forecast, views.Count, null, iteration + 1,
                                Tools - evidence.AdmittedTools - tools.Length, operations.Remaining, dispatchLimit - attempts,
                                true, cap, input + pageAllowance, handles, tools, nextState, retention, replan: false);
                            batchMs = (long)ElapsedMs();
                            if (evidence.AdmittedTools + tools.Length > Tools || operations.Remaining == 0 && tools.Any(t => t is not History)
                                || batchMs + 8000 * tools.Length + AttemptSeconds * 1000 > WallSeconds * 1000
                                || final.Estimate > cap || input + final.Estimate + pageAllowance > Input || output + finalCompletion > outputLimit
                                || quota?.Insufficient(1, final.Estimate + pageAllowance + finalCompletion) == true)
                            {
                                finalOnly = true;
                                if (provider.Treatment != null)
                                    evidence.Append(new { type = "reserveFinal", iteration, admissionMs = batchMs, withheld = resolved, control, retention }, timestamp: true);
                                else evidence.Append(new { type = "reserveFinal", iteration, admissionMs = batchMs, withheld = resolved }, timestamp: true);
                                break;
                            }
                        }
                        if (evidence.AdmittedTools + tools.Length > Tools) throw new InvestigationLimit("ToolRequestLimit");
                        if (operations.Remaining == 0 && tools.Any(t => t is not History)) throw new InvestigationLimit("OperationLimit");
                        token.ThrowIfCancellationRequested();
                        if (tools.Length != 0)
                        {
                            var observations = await evidence.Execute(tools, token, requireKnownEventSubject: true,
                                onAdmission: () =>
                                {
                                    if (provider.Treatment != null)
                                    {
                                        evidence.Append(new { type = "proposedTools", iteration, decision = resolved, submitted = decision,
                                            bindings, assertions, admissionMs = batchMs, control, retention }, timestamp: true);
                                        state = nextState ?? state;
                                        retained = retention;
                                    }
                                    else if (shared)
                                        evidence.Append(new { type = "proposedTools", iteration, decision = resolved,
                                            submitted = decision, bindings, assertions, admissionMs = batchMs }, timestamp: true);
                                    else if (provider.Foundation)
                                        evidence.Append(new { type = "proposedTools", iteration, decision = resolved,
                                            submitted = decision, bindings, assertions }, timestamp: true);
                                    else evidence.Append(new { type = "proposedTools", iteration, decision });
                                }, journalRegistrations: provider.Foundation, wireBound: shared);
                            if (provider.Treatment != null && !token.IsCancellationRequested)
                                progress.Observe(observations, views.Where(v => currentViews.Contains(v.ViewId)));
                            older = views.Count;
                            views.AddRange(observations);
                            if (observations.Count < tools.Length)
                                evidence.Append(new { type = "batchStopped", iteration, remaining = tools.Length - observations.Count,
                                    reason = token.IsCancellationRequested ? "Cancelled" : "OperationLimit" }, timestamp: provider.Foundation);
                            if (provider.Treatment != null && !token.IsCancellationRequested)
                            {
                                evidence.Append(new { type = "progress", iteration, streak = progress.Streak }, timestamp: true);
                                if (controlled && progress.Streak >= 3) return End("NoProgress", "NoProgress");
                            }
                            break;
                        }
                        if (provider.Treatment != null)
                            evidence.Append(new { type = "terminalDecision", iteration, decision, assertions, control, retention }, timestamp: true);
                        else if (provider.Foundation)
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
                            ChatCompletions.GenerationRejected => reply.ErrorMessage,
                            "Truncated" => "Completion limit reached. Return one concise, complete decision. Keep claims and alternatives brief.",
                            _ => (ex as DecisionFailure)?.Rule
                        };
                        if (provider.Treatment != null)
                            evidence.Append(new { type = "rejected", iteration, attempt = attempts, reason = rejection,
                                shape = decision?.Shape(), rule, argumentErrors, validationStage,
                                controlInput = validationStage is "policy" or "binding"
                                    ? ControlledInvestigation.RejectionInput(decision!, control, controlled) : null,
                                bindingTools = validationStage == "binding" ? validatedTools : null }, timestamp: true);
                        else evidence.Append(new { type = "rejected", iteration, attempt = attempts, reason = rejection,
                            shape = decision?.Shape(), rule, argumentErrors }, timestamp: provider.Foundation);
                        if (finalOnly && (qwenFinal || attempts >= dispatchLimit || attempts >= Attempts || correctionsToTry != null ||
                            corrections >= Corrections || ElapsedMs() / 1000 + AttemptSeconds > WallSeconds ||
                            output + completionLimit > outputLimit))
                            return End("InvalidModelResponse", "InvalidFinalDecision");
                        if (correctionsToTry != null || corrections >= Corrections) return End("InvalidModelResponse","CorrectionLimit");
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
            evidence.Append(new { type = "terminal", result, ended = DateTimeOffset.UtcNow, elapsedMs = ElapsedMs(), attempts, toolsUsed = evidence.AdmittedTools, executedTools = evidence.StartedTools, recordedTools = evidence.RecordedTools });
            return result;
        }
        catch (EvidencePersistenceException) { return End("ExecutionFailed","ArtifactsUnavailable",complete:false); }
        finally { OperationBudget.Current.Value = null; }
    }
}
