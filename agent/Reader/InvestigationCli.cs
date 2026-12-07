using System.Text.Json;

namespace IncidentAgent;

internal static class InvestigationCli
{
    internal static async Task<int> Smoke(string model, Func<HttpClient> connect, TextWriter output)
    {
        var stage = "configuration";
        object receipt;
        var exitStatus = 1;
        string? selectedModel = model is ChatCompletions.Primary or ChatCompletions.Alternative ? model : null;
        try
        {
            if (selectedModel == null) throw new InvalidDataException();
            stage = "credential";
            using var http = connect();
            stage = "requestInitialization";
            var provider = SharedProvider(http, selectedModel);
            var body = provider.Request("""
                Synthetic protocol check. There is no evidence. Return this JSON decision:
                {"decision":{"schemaVersion":1,"intent":"Abstain","toolRequests":[],"diagnosis":null,"limitations":["No evidence available"],"assertions":[]}}
                """);
            var estimate = provider.EstimateInput(body);
            using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(InvestigationLimits.AttemptSeconds));
            stage = "providerRequest";
            var reply = await provider.Send(body, timeout.Token);
            stage = "responseValidation";
            var (validDecision, validation, intent) = ValidateSmoke(reply, provider);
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
                reply.Usage, reply.Quota, reply.RequestId, reply.CompletionId, reply.ErrorCode, reply.ErrorType, reply.ErrorMessage,
                wireBytes = System.Text.Encoding.UTF8.GetByteCount(body), validDecision, validation, usageValidation,
                intent, estimate, effort = "medium", maxCompletion = provider.CompletionLimit, valid = ok };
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

    internal static (bool ValidDecision, string Validation, string? Intent) ValidateSmoke(Reply reply, ChatCompletions? provider = null)
    {
        if (reply.Status is < 200 or >= 300) return (false,"ProviderHttpError",null);
        if (reply.Finish == "model_mismatch") return (false,"UnexpectedModel",null);
        if (reply.Rejection is { } rejection) return (false,rejection,null);
        if (reply.Finish != "stop" || reply.Content == null) return (false,"IncompleteChoice",null);
        string? intent = null;
        try
        {
            var decision = provider == null ? Decision.Parse(reply.Content) : provider.ParseDecision(reply.Content);
            intent = decision.Intent is "Investigate" or "Finalize" or "Abstain" ? decision.Intent : null;
            decision.Validate([]);
            return intent == "Abstain" ? (true,"Passed",intent) : (false,"UnexpectedIntent",intent);
        }
        catch (DecisionFailure failure) { return (false,failure.Code,intent); }
    }

    internal static async Task<int> Run(string model, EvidenceSession session)
    {
        var (openAi, profile) = ProviderConfiguration();
        int limit = openAi ? profile switch
        {
            InvestigationLimits.SolProfile => InvestigationLimits.DevelopmentInput,
            InvestigationLimits.Sol20kProfile => InvestigationLimits.Sol20kInput,
            _ => throw new InvalidDataException()
        } : InvestigationLimits.InputForProfile(profile);
        bool qwenFinal = !openAi && profile == InvestigationLimits.QwenFinalProfile;
        bool qwenHigh = qwenFinal || !openAi && profile == InvestigationLimits.QwenHighProfile;
        var dispatchSetting = Environment.GetEnvironmentVariable("INVESTIGATION_DISPATCH_LIMIT");
        if (qwenHigh && (dispatchSetting == null || model != ChatCompletions.Alternative))
            throw new InvalidDataException("Qwen High requires Qwen and an explicit dispatch limit");
        if (openAi && (dispatchSetting == null || model != ChatCompletions.Sol))
            throw new InvalidDataException("Sol Medium requires Sol and an explicit dispatch limit");
        if (!openAi && model is not (ChatCompletions.Primary or ChatCompletions.Alternative))
            throw new InvalidDataException("Unsupported Groq model");
        int dispatchLimit = dispatchSetting == null ? InvestigationLimits.Attempts : int.Parse(dispatchSetting,
            System.Globalization.CultureInfo.InvariantCulture);
        if (dispatchLimit is < 0 or > InvestigationLimits.Attempts ||
            limit == InvestigationLimits.Sol20kInput && dispatchLimit > InvestigationLimits.Sol20kDispatchLimit)
            throw new InvalidDataException();
        var buffer = new char[1025];
        var count = await Console.In.ReadBlockAsync(buffer.AsMemory());
        if (count == buffer.Length) throw new InvalidDataException();
        var incident = JsonSerializer.Deserialize<Incident>(buffer.AsSpan(0,count), Decision.Wire) ?? throw new InvalidDataException();
        using var lease = new FileStream("/evidence/investigation.lock", FileMode.OpenOrCreate, FileAccess.Write, FileShare.None);
        using var http = ChatCompletions.Connect(openAi);
        using var stop = new CancellationTokenSource();
        ConsoleCancelEventHandler cancel = (_, e) => { e.Cancel = true; stop.Cancel(); };
        Console.CancelKeyPress += cancel;
        try
        {
            var result = await Investigate(model, session, http, limit, incident, stop.Token, dispatchLimit,
                treatment: Environment.GetEnvironmentVariable("INVESTIGATION_TREATMENT") ?? "B1", qwenHigh: qwenHigh,
                openAi: openAi, qwenFinal: qwenFinal);
            Console.WriteLine(JsonSerializer.Serialize(result, Catalogue.Json));
            return result.Outcome is "Diagnosed" or "Inconclusive" ? 0 : 1;
        }
        finally { Console.CancelKeyPress -= cancel; }
    }

    internal static Task<Result> Investigate(string model, EvidenceSession session, HttpClient http, int inputLimit,
        Incident incident, CancellationToken token, int dispatchLimit = InvestigationLimits.Attempts, string? replayMode = null,
        string? treatment = null, bool qwenHigh = false, bool openAi = false, bool qwenFinal = false) =>
        new Investigation(session, new ChatCompletions(http, model, DecisionProtocol.Foundation, treatment: treatment,
            qwenHigh: qwenHigh, openAi: openAi, qwenFinal: qwenFinal),
            inputLimit, dispatchLimit, replayMode: replayMode).Run(incident, token);

    internal static (bool OpenAi, string? Profile) ProviderConfiguration() =>
        SelectProvider(Environment.GetEnvironmentVariable("INVESTIGATION_PROVIDER"),
            Environment.GetEnvironmentVariable("GROQ_PROFILE"), Environment.GetEnvironmentVariable("OPENAI_PROFILE"));

    internal static (bool OpenAi, string? Profile) SelectProvider(string? provider, string? groqProfile, string? openAiProfile) =>
        provider switch
        {
            null or "groq" when openAiProfile == null => (false, groqProfile),
            "openai" when openAiProfile is InvestigationLimits.SolProfile or InvestigationLimits.Sol20kProfile && groqProfile == null => (true, openAiProfile),
            _ => throw new InvalidDataException("Incompatible investigation provider and profile")
        };

    private static ChatCompletions SharedProvider(HttpClient http, string model) => new(http, model, DecisionProtocol.Foundation);
}
