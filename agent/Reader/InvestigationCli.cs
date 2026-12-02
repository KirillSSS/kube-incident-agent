using System.Text.Json;

namespace IncidentAgent;

internal static class InvestigationCli
{
    internal static async Task<int> Smoke(string model, Func<HttpClient> connect, TextWriter output)
    {
        var stage = "configuration";
        object receipt;
        var exitStatus = 1;
        string? selectedModel = model is Groq.Primary or Groq.Alternative ? model : null;
        try
        {
            if (selectedModel == null) throw new InvalidDataException();
            stage = "credential";
            using var http = connect();
            stage = "requestInitialization";
            var provider = new Groq(http, selectedModel);
            _ = Decision.Schema; // Initialize both profiles before dispatch.
            var body = provider.Request("""
                Synthetic protocol check. There is no evidence. Return this JSON decision:
                {"schemaVersion":1,"intent":"Abstain","toolRequests":[],"diagnosis":null,"limitations":["No evidence available"]}
                """);
            var estimate = provider.EstimateInput(body);
            using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(InvestigationLimits.AttemptSeconds));
            stage = "providerRequest";
            var reply = await provider.Send(body, timeout.Token);
            stage = "responseValidation";
            var (validDecision, validation, intent) = ValidateSmoke(reply);
            var usageValidation = reply.Usage switch
            {
                { CompletionLimitExceeded: true } => "CompletionLimitExceeded",
                { Inconsistent: true } => "InconsistentUsage",
                { Input: null } or { Output: null } or { Total: null } => "MissingUsage",
                _ => "Passed"
            };
            var ok = validDecision && usageValidation == "Passed";
            if (ok) exitStatus = 0;
            receipt = new { model, stage = ok ? "complete" : stage, exitStatus, reply.Status, reply.Finish,
                reply.Usage, reply.Quota, reply.RequestId, reply.CompletionId, reply.ErrorCode,
                wireBytes = System.Text.Encoding.UTF8.GetByteCount(body), validDecision, validation, usageValidation,
                intent, estimate, effort = "medium", maxCompletion = InvestigationLimits.Completion, valid = ok };
        }
        catch (Exception ex)
        {
            var failure = (stage, ex) switch
            {
                ("configuration", InvalidDataException) => "UnsupportedModel",
                ("credential", FileNotFoundException or DirectoryNotFoundException) => "CredentialFileMissing",
                ("credential", UnauthorizedAccessException) => "CredentialFileUnreadable",
                ("credential", InvalidDataException or FormatException) => "InvalidCredentialFile",
                ("providerRequest", OperationCanceledException) => "ProviderTimeout",
                ("providerRequest", HttpRequestException httpError) => httpError.HttpRequestError.ToString(),
                ("providerRequest", IOException) => "ProviderResponseIo",
                (_, TypeInitializationException) => "TypeInitializationFailed",
                _ => ex.GetType().Name
            };
            receipt = new { model = selectedModel, stage, exitStatus, failure, valid = false };
        }
        output.WriteLine(JsonSerializer.Serialize(receipt, Catalogue.Json));
        return exitStatus;
    }

    internal static (bool ValidDecision, string Validation, string? Intent) ValidateSmoke(Reply reply)
    {
        if (reply.Status is < 200 or >= 300) return (false,"ProviderHttpError",null);
        if (reply.Finish == "model_mismatch") return (false,"UnexpectedModel",null);
        if (reply.Rejection is { } rejection) return (false,rejection,null);
        if (reply.Finish != "stop" || reply.Content == null) return (false,"IncompleteChoice",null);
        string? intent = null;
        var failureCode = "MalformedDecisionJson";
        try
        {
            using var json = JsonDocument.Parse(reply.Content, new JsonDocumentOptions { MaxDepth = 16, AllowDuplicateProperties = false });
            failureCode = "DecisionSchemaMismatch";
            var decision = json.RootElement.Deserialize<Decision>(Decision.Wire) ?? throw new JsonException();
            intent = decision.Intent is "Investigate" or "Finalize" or "Abstain" ? decision.Intent : null;
            decision.Validate([]);
            return intent == "Abstain" ? (true,"Passed",intent) : (false,"UnexpectedIntent",intent);
        }
        catch (DecisionFailure failure) { return (false,failure.Code,intent); }
        catch (Exception ex) when (ex is JsonException or NotSupportedException) { return (false,failureCode,intent); }
    }

    internal static async Task<int> Run(string model, EvidenceSession session)
    {
        int limit = Environment.GetEnvironmentVariable("GROQ_PROFILE") switch
        { null or "free" => 4500, "paid" => 6000, _ => throw new InvalidDataException() };
        var buffer = new char[1025];
        var count = await Console.In.ReadBlockAsync(buffer.AsMemory());
        if (count == buffer.Length) throw new InvalidDataException();
        var incident = JsonSerializer.Deserialize<Incident>(buffer.AsSpan(0,count), Decision.Wire) ?? throw new InvalidDataException();
        using var lease = new FileStream("/evidence/investigation.lock", FileMode.OpenOrCreate, FileAccess.Write, FileShare.None);
        using var http = Groq.Connect();
        using var stop = new CancellationTokenSource();
        ConsoleCancelEventHandler cancel = (_, e) => { e.Cancel = true; stop.Cancel(); };
        Console.CancelKeyPress += cancel;
        try
        {
            var result = await new Investigation(session, new Groq(http, model), limit).Run(incident, stop.Token);
            Console.WriteLine(JsonSerializer.Serialize(result, Catalogue.Json));
            return result.Outcome is "Diagnosed" or "Inconclusive" ? 0 : 1;
        }
        finally { Console.CancelKeyPress -= cancel; }
    }
}
