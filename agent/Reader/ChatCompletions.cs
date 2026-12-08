using System.Net.Http.Headers;
using System.Text;
using System.Text.Encodings.Web;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Text.Json.Serialization;

namespace IncidentAgent;

internal sealed record Usage(int? Input = null, int? Output = null, int? Total = null,
    int? Cached = null, int? Reasoning = null,
    [property: JsonIgnore] int CompletionLimit = InvestigationLimits.HistoricalCompletion,
    [property: JsonIgnore(Condition = JsonIgnoreCondition.WhenWritingNull)] int? CacheWrite = null)
{
    public bool CompletionLimitExceeded => Output > CompletionLimit;
    public bool Inconsistent => CompletionLimitExceeded || Cached > Input || Reasoning > Output ||
        CacheWrite > Input || ((long?)Cached + CacheWrite) > Input ||
        (Total.HasValue && Input.HasValue && Output.HasValue && Total != (long)Input + Output);
}
internal sealed record OpenAiQuota(int? RemainingRequests, int? RemainingTokens, int? RemainingProjectTokens,
    string? ResetRequests, string? ResetTokens, string? ResetProjectTokens);

internal sealed record Quota(int? RemainingDailyRequests, int? RemainingMinuteTokens, double? RetryAfterSeconds,
    [property: JsonIgnore(Condition = JsonIgnoreCondition.WhenWritingNull)] OpenAiQuota? OpenAi = null)
{
    internal bool Insufficient(int requests, long tokens) =>
        RemainingDailyRequests < requests || RemainingMinuteTokens < tokens ||
        OpenAi?.RemainingRequests < requests || OpenAi?.RemainingTokens < tokens || OpenAi?.RemainingProjectTokens < tokens;

    internal Quota AfterRequest(Quota? prior, long tokens, long reservedTokens)
    {
        static int? Remaining(int? before, long used) =>
            before.HasValue ? (int)Math.Max(0, before.Value - used) : null;
        if (OpenAi is { } current)
        {
            long debit = Math.Max(tokens, reservedTokens);
            return this with { OpenAi = current with {
                RemainingRequests = current.RemainingRequests ?? Remaining(prior?.OpenAi?.RemainingRequests, 1),
                RemainingTokens = current.RemainingTokens ?? Remaining(prior?.OpenAi?.RemainingTokens, debit),
                RemainingProjectTokens = current.RemainingProjectTokens ?? Remaining(prior?.OpenAi?.RemainingProjectTokens, debit)
            } };
        }
        return this with {
            RemainingDailyRequests = RemainingDailyRequests ?? Remaining(prior?.RemainingDailyRequests, 1),
            RemainingMinuteTokens = RemainingMinuteTokens ?? Remaining(prior?.RemainingMinuteTokens, tokens)
        };
    }
}
internal sealed record Reply(int Status, string Finish, string? Content, Usage Usage, Quota Quota,
    string? RequestId = null, string? CompletionId = null, string? ErrorCode = null, string? Rejection = null,
    string? ErrorType = null, string? ErrorMessage = null, string? ReportedModel = null);

internal enum DecisionProtocol { V4, Compact, Foundation }

internal sealed class ChatCompletions(HttpClient client, string model, DecisionProtocol protocol = DecisionProtocol.V4,
    bool podHandlePilot = false, string? treatment = null, bool qwenHigh = false, bool openAi = false, bool qwenFinal = false)
{
    internal const string Primary = "openai/gpt-oss-120b", Alternative = "qwen/qwen3.8-27b";
    internal const string Sol = "gpt-6.2-sol";
    internal const string GroqEndpoint = "https://api.groq.com/openai/v1/chat/completions";
    internal const string OpenAiEndpoint = "https://api.openai.com/v1/chat/completions";
    internal const string GroqCredential = "/run/groq/key", OpenAiCredential = "/run/openai/key";
    internal const string GenerationRejected = "ProviderGenerationRejected";
    internal bool OpenAi { get; } = openAi;
    internal string Model { get; } = (openAi
        ? model == Sol && protocol == DecisionProtocol.Foundation && !podHandlePilot && !qwenHigh && treatment is "B1" or "C1"
        : model is Primary or Alternative) ? model :
        throw new InvalidDataException("Unsupported model");
    internal string? Treatment { get; } = treatment switch
    {
        null => null,
        "B1" or "C1" when protocol == DecisionProtocol.Foundation && !podHandlePilot => treatment,
        _ => throw new InvalidDataException("Unknown investigation treatment or incompatible protocol")
    };
    internal int PromptVersion => Treatment != null ? 11 : Foundation ? 10 : Compact ? 9 : 8;
    internal bool Compact => protocol == DecisionProtocol.Compact;
    internal bool Foundation => protocol == DecisionProtocol.Foundation;
    internal bool Handles => Foundation && podHandlePilot;
    internal bool PilotBudget => Foundation && !Handles;
    internal bool QwenHigh { get; } = !qwenHigh ? false :
        model == Alternative && protocol == DecisionProtocol.Foundation && !podHandlePilot && treatment is "B1" or "C1"
            ? true : throw new InvalidDataException("Qwen High requires a treated Qwen investigation");
    internal bool QwenFinal { get; } = !qwenFinal ? false :
        qwenHigh && !openAi ? true : throw new InvalidDataException("Expanded finalization requires Qwen High");
    internal int FinalCompletionLimit => QwenFinal ? InvestigationLimits.QwenFinalCompletion : CompletionLimit;
    internal string Effort => QwenHigh ? "high" : "medium";
    internal int AggregateCompletionLimit => QwenFinal ? InvestigationLimits.QwenFinalOutput : QwenHigh || OpenAi ? InvestigationLimits.DevelopmentOutput : InvestigationLimits.Output;
    internal int CompletionLimit => QwenHigh || OpenAi ? InvestigationLimits.DevelopmentCompletion : PilotBudget
        ? InvestigationLimits.PilotCompletion : InvestigationLimits.HistoricalCompletion;
    internal Decision ParseDecision(string content) => ParseDecision(content, out _);

    internal Decision ParseDecision(string content, out EvidenceAssertion[] assertions)
    {
        return ParseDecision(content, out assertions, out _, out _);
    }

    internal Decision ParseDecision(string content, out EvidenceAssertion[] assertions, out Control? control, out string[] retained)
    {
        assertions = [];
        control = null;
        retained = [];
        if (!Foundation) return Decision.Parse(content, Compact);
        JsonObject? root;
        try
        {
            root = JsonNode.Parse(content, documentOptions:
                new JsonDocumentOptions { MaxDepth = 16, AllowDuplicateProperties = false }) as JsonObject;
        }
        catch (JsonException)
        {
            throw new DecisionFailure("MalformedDecisionJson", rule: "Return one JSON object with unique fields and bounded nesting.");
        }
        if (root is not { Count: 1 } || root["decision"] is not JsonObject fields)
            return Decision.Parse(content);
        if (Treatment != null)
        {
            if (OpenAi && (!fields.ContainsKey("retainViews") || !fields.ContainsKey("control") ||
                          Treatment == "C1" && fields["control"] == null))
                throw new DecisionFailure("DecisionSchemaMismatch", rule: "Include retainViews and the treatment's declared control field.");
            if (fields.Remove("retainViews", out var hint))
            {
                if (hint is not JsonArray { Count: <= 5 } list || list.Any(id => id?.GetValueKind() != JsonValueKind.String))
                    throw new DecisionFailure("RetentionContract", rule: "Use retainViews=[] or up to five exposed viewIds.");
                retained = list.Deserialize<string[]>(Decision.Wire)!;
            }
            if (fields.ContainsKey("control"))
            {
                try { control = fields["control"]?.Deserialize<Control>(Decision.Wire); }
                catch (JsonException)
                {
                    throw new DecisionFailure("DecisionSchemaMismatch", rule: "Use the declared control fields and types for updates, leading, question and assessment.");
                }
                fields.Remove("control");
            }
        }
        if (!fields.TryGetPropertyValue("assertions", out var value) ||
            value is not JsonArray { Count: <= 16 })
            throw new DecisionFailure("InvalidEvidenceAssertion", rule: "Include assertions as an array of at most 16 entries.");
        try { assertions = value.Deserialize<EvidenceAssertion[]>(Decision.Wire)!; }
        catch (JsonException)
        {
            throw new DecisionFailure("InvalidEvidenceAssertion", rule: "Each assertion requires viewId, row, subject, field and value.");
        }
        fields.Remove("assertions");
        var decision = Decision.Parse(root.ToJsonString());
        if (assertions.Length != 0 && decision.Intent != "Finalize")
            throw new DecisionFailure("InvalidEvidenceAssertion", rule: "Only Finalize may include typed assertions.");
        return decision;
    }

    private static readonly JsonNode FoundationSchema = EvidenceSchema();

    private static readonly JsonNode BaselineSchema = EvidenceSchema("B1");
    private static readonly JsonNode ControlledSchema = EvidenceSchema("C1");

    private static readonly JsonNode SolBaselineSchema = EvidenceSchema("B1", strictControl: true);
    private static readonly JsonNode SolControlledSchema = EvidenceSchema("C1", strictControl: true);

    private static void CloseControlObjects(JsonObject schema)
    {
        schema.Remove("format");
        schema.Remove("default");
        if (schema["items"] is JsonObject items) CloseControlObjects(items);
        if (schema["properties"] is not JsonObject properties) return;
        schema["additionalProperties"] = false;
        schema["required"] = new JsonArray(properties.Select(p => (JsonNode?)JsonValue.Create(p.Key)).ToArray());
        foreach (var field in properties) CloseControlObjects(field.Value!.AsObject());
    }

    private static JsonNode EvidenceSchema(string? treatment = null, bool strictControl = false)
    {
        var schema = Decision.ProviderSchema.DeepClone();
        var assertions = EvidenceAssertions.WireSchema.DeepClone();
        assertions["items"]!["properties"]!["field"]!["enum"] =
            JsonSerializer.SerializeToNode(Enum.GetNames<EvidenceField>());
        if (strictControl)
            assertions["items"]!["properties"]!["value"] = JsonNode.Parse(
                """{"anyOf":[{"type":"integer"},{"type":"string"}]}""");
        foreach (var branch in schema["properties"]!["decision"]!["anyOf"]!.AsArray())
        {
            var fields = branch!["properties"]!;
            fields["assertions"] = (string?)fields["intent"]!["enum"]![0] == "Finalize" ? assertions :
                new JsonObject { ["type"] = "array", ["items"] = new JsonObject { ["type"] = "null" }, ["maxItems"] = 0 };
            if (treatment != null)
            {
                fields["retainViews"] = new JsonObject { ["type"] = "array", ["items"] = new JsonObject { ["type"] = "string" }, ["maxItems"] = 5 };
                branch["required"]!.AsArray().Add("retainViews");
                var notes = System.Text.Json.Schema.JsonSchemaExporter.GetJsonSchemaAsNode(Decision.Wire, typeof(Control),
                    new() { TreatNullObliviousAsNonNullable = true });
                if (treatment == "B1") notes["type"] = new JsonArray("object", "null");
                if (strictControl) CloseControlObjects(notes.AsObject());
                fields["control"] = notes;
                branch["required"]!.AsArray().Add("control");
            }
            branch["required"]!.AsArray().Add("assertions");
        }
        return schema;
    }

    internal static HttpClient Connect() => Connect(openAi: false);

    private static string ReadOpenAiCredential()
    {
        using var file = new FileStream(OpenAiCredential, FileMode.Open, FileAccess.Read);
        if (file.Length is < 1 or > 1024) throw new InvalidDataException();
        using var reader = new StreamReader(file);
        var buffer = new char[1025];
        int length = reader.ReadBlock(buffer, 0, buffer.Length);
        if (length == buffer.Length) throw new InvalidDataException();
        return new string(buffer, 0, length).Trim();
    }

    internal static HttpClient Connect(bool openAi)
    {
        var key = openAi ? ReadOpenAiCredential() : File.ReadAllText(GroqCredential).Trim();
        if (key.Length is < 1 or > 512 || key.Any(char.IsWhiteSpace)) throw new InvalidDataException();
        var http = new HttpClient(new SingleRequest(openAi ? OpenAiEndpoint : GroqEndpoint))
        { Timeout = Timeout.InfiniteTimeSpan, MaxResponseContentBufferSize = 128 * 1024 };
        http.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", key);
        return http;
    }

    private static readonly JsonSerializerOptions TransportJson = new() { Encoder = JavaScriptEncoder.UnsafeRelaxedJsonEscaping };

    internal string Request(string context, int? completionLimit = null)
    {
        var strict = Model == Primary || OpenAi;
        var instructions = Decision.Instructions(Compact);
        if (strict) instructions += Compact
            ? "\nFinalize uses the same object. Include both limitations and diagnosis.limitations, even when empty."
            : "\nFinalize uses the same outer decision object. Include both decision.limitations and decision.diagnosis.limitations, even when empty.";
        else
        {
            const string example = """{"schemaVersion":1,"intent":"Investigate","toolRequests":[{"purpose":"Inspect workload inventory","request":{"tool":"list_workloads","cursor":null}}],"diagnosis":null,"limitations":[]}""";
            var decisionExample = Foundation ? example[..^1] + ",\"assertions\":[]}" : example;
            if (Treatment != null) decisionExample = decisionExample[..^1] + ",\"retainViews\":[]}";
            if (Treatment == "C1")
                decisionExample = decisionExample[..^1] + ""","control":{"updates":[],"leading":null,"question":"Which workloads show an observable availability change?","assessment":null}}""";
            string formattedExample = Compact ? decisionExample : "{\"decision\":" + decisionExample + "}";
            instructions += "\n" + Decision.ToolInstructions + $$$"""

            The decision fields are {schemaVersion,intent,toolRequests,diagnosis,limitations}.
            Each toolRequests item is {purpose,request:{tool,...arguments}}.
            Diagnosis when present: {observedSymptom,rootCauseEntity:{kind,namespace,name,uid},
            faultCategory,causalMechanism,factualClaims:[{statement,evidenceViews:[string]}],
            alternativeHypotheses:[string],limitations:[string]}. Use null for absent UID.
            Include every decision field and every diagnosis field when diagnosis is present.
            {{{(Compact ? "JSON example:" : "JSON envelope example:")}}}
            {{{formattedExample}}}
            {{{(Compact ? "Use the same root fields for every intent." : """Use exactly the outer key "decision" for every intent.""")}}}
            """;
        }
        if (Foundation)
            instructions += """

                Inside decision include assertions=[] unless Finalize supplies a typed fact. Each fact uses
                {viewId,row,subject:{kind,namespace,name,uid},field,value}, with a zero-based exposed row and exact UID.
                Use assertions for material facts that match these fields and are exposed. A null value is unknown unless
                a complete named lookup or map establishes absence. An omitted row/field or an unavailable read supplies no value.
                A named NotFound applies only to that lookup and time. A cursor, nextOffset or collection limit constrains completeness.
                EndpointSliceEndpointCount counts entries in one slice (endpointsWereNil means normalized zero), regardless of readiness.
                In a Service summary, appSelector=null with selectorKeyCount means the app key is absent.
                ConfigUpstreamTimeoutMs is the parsed permitted ConfigMap
                setting, not a container's effective environment. ProbeHttpStatus is the returned status for the shown target/path,
                not an inference about kubelet checks, routing, or failures before a response.
                """ + " Fields: " + string.Join(", ", Enum.GetNames<EvidenceField>()) + ".";
        if (Treatment != null)
            instructions += " Include retainViews inside decision: [] or up to five previously exposed viewIds to keep in context.";
        if (Treatment == "B1")
            instructions += " Optional structured hypothesis notes may be supplied in control. Use null when unused.";
        if (Treatment == "C1") instructions += "\n" + ControlledInvestigation.Instructions + "\n" + ControlledInvestigation.TransportInstructions;
        if (Handles)
            instructions += " For get_pod, get_container_logs and backend-pod probes you may copy a podHandles handle into name. " +
                "Use uid=\"\" with that handle when the tool has a uid field.";
        var body = new Dictionary<string, object>
        {
            ["model"] = Model, ["reasoning_effort"] = Effort, ["max_completion_tokens"] = completionLimit ?? CompletionLimit,
            ["stream"] = false, ["messages"] = new[] { new { role = "system", content = instructions },
                new { role = "user", content = context } },
            ["response_format"] = strict ? new { type = "json_schema", json_schema = new
                { name = OpenAi ? "investigation_v4_" + Treatment + "_openai_v1" : Treatment != null ? "investigation_v4_" + Treatment + "_v1" : Foundation ? "investigation_v4_grounding_v1" : Compact ? "investigation_compact_v1" : "investigation_v1",
                    strict = true, schema = OpenAi ? (Treatment == "B1" ? SolBaselineSchema : SolControlledSchema) :
                        Treatment == "B1" ? BaselineSchema : Treatment == "C1" ? ControlledSchema : Foundation ? FoundationSchema : Compact ? Decision.Schema : Decision.ProviderSchema } } :
                new { type = "json_object" }
        };
        if (!strict) body["reasoning_format"] = "hidden";
        if (OpenAi)
        {
            body["service_tier"] = "default";
            body["store"] = false;
        }
        return JsonSerializer.Serialize(body, TransportJson);
    }

    internal static int ContextWireBytes(string context) =>
        JsonSerializer.SerializeToUtf8Bytes(context, TransportJson).Length - 2;

    private int? prefixBytes;

    internal int EstimateInput(string request)
    {
        // Only GPT-OSS has a measured strict-schema prefix. Keep the more conservative
        // dynamic estimate for evidence, including transport escaping, on both profiles.
        int bytes = Encoding.UTF8.GetByteCount(request);
        int prefix = Model == Primary ? (prefixBytes ??= Encoding.UTF8.GetByteCount(Request(""))) : 0;
        return 64 + (prefix + 2) / 3 + (bytes - prefix + 1) / 2;
    }

    internal async Task<Reply> Send(string body, CancellationToken token, int? completionLimit = null)
    {
        int cap = completionLimit ?? CompletionLimit;
        using var content = new StringContent(body, Encoding.UTF8, "application/json");
        using var response = await client.PostAsync(OpenAi ? OpenAiEndpoint : GroqEndpoint, content, token);
        var status = (int)response.StatusCode;
        string? Header(string header) => response.Headers.TryGetValues(header, out var values) ? values.FirstOrDefault() : null;
        int? Remaining(string scope) => int.TryParse(Header("x-ratelimit-remaining-" + scope), out var n) && n >= 0 ? n : null;
        string? Reset(string scope)
        {
            var value = Header("x-ratelimit-reset-" + scope);
            return value is { Length: > 0 and <= 48 } && value.All(c => char.IsAsciiDigit(c) || c is '.' or 'h' or 'm' or 's' or 'd')
                ? value : null;
        }
        var retry = response.Headers.RetryAfter?.Delta?.TotalSeconds;
        var quota = OpenAi
            ? new Quota(null, null, retry, new(Remaining("requests"), Remaining("tokens"), Remaining("project-tokens"),
                Reset("requests"), Reset("tokens"), Reset("project-tokens")))
            : new Quota(Remaining("requests"), Remaining("tokens"), retry);
        var requestId = response.Headers.TryGetValues("x-request-id", out var ids) ? Identifier(ids.FirstOrDefault()) : null;
        if (!response.IsSuccessStatusCode)
        {
            string? code = null, type = null, diagnostic = null, generationRejection = null;
            Usage errorUsage = new(CompletionLimit: cap);
            try
            {
                using var error = JsonDocument.Parse(await response.Content.ReadAsByteArrayAsync(token),
                    new JsonDocumentOptions { MaxDepth = 24, AllowDuplicateProperties = false });
                var details = Field(error.RootElement, "error");
                errorUsage = ReadUsage(error.RootElement, cap);
                code = Identifier(String(details, "code"));
                type = Identifier(String(details, "type"));
                if (!OpenAi && status == 400 && type == "invalid_request_error")
                {
                    diagnostic = SafeSchemaError(String(details, "message"));
                    if (diagnostic == null && code == "json_validate_failed")
                    {
                        var generation = String(details, "failed_generation");
                        var rule = RejectedDecisionRule(generation);
                        diagnostic = rule ?? (generation switch
                        {
                            null or "" => "Provider omitted the rejected generation.",
                            { Length: > 32768 } => "Rejected generation exceeds the diagnostic inspection limit.",
                            _ => "Rejected generation parsed locally. Provider constraint unknown."
                        });
                        if (rule != null) generationRejection = GenerationRejected;
                    }
                }
            }
            catch (JsonException) { }
            return new(status, "http_error", null, errorUsage, quota, requestId, ErrorCode: code,
                Rejection: generationRejection, ErrorType: type, ErrorMessage: diagnostic);
        }
        JsonDocument doc;
        try
        {
            doc = JsonDocument.Parse(await response.Content.ReadAsByteArrayAsync(token),
                new JsonDocumentOptions { MaxDepth = 24, AllowDuplicateProperties = false });
        }
        catch (JsonException)
        {
            return new(status, "invalid_response", null, new(CompletionLimit: cap), quota, requestId, Rejection: "MalformedProviderEnvelope");
        }
        using var document = doc;
        var root = doc.RootElement;
        var completionId = Identifier(String(root, "id"));
        if (!OpenAi) requestId ??= Identifier(String(Field(root, "x_groq"), "id"));
        var counts = ReadUsage(root, cap);
        var choices = Field(root, "choices");
        var reportedModel = String(root, "model");
        var recordedModel = OpenAi ? Identifier(reportedModel) : null;
        if (reportedModel == null || OpenAi && recordedModel == null)
            return new(status, "invalid_response", null, counts, quota, requestId, completionId, Rejection: "MissingResponseModel");
        if (reportedModel != Model) return new(status, "model_mismatch", null, counts, quota, requestId, completionId, ReportedModel: recordedModel);
        if (OpenAi && (String(root, "object") != "chat.completion" || completionId == null))
            return new(status, "invalid_response", null, counts, quota, requestId, completionId,
                Rejection: "MalformedProviderEnvelope", ReportedModel: recordedModel);
        if (choices.ValueKind != JsonValueKind.Array || choices.GetArrayLength() != 1)
            return new(status, "invalid_response", null, counts, quota, requestId, completionId, Rejection: "InvalidChoiceCount", ReportedModel: recordedModel);
        var choice = choices[0];
        if (OpenAi && Number(choice, "index") != 0)
            return new(status, "invalid_response", null, counts, quota, requestId, completionId,
                Rejection: "InvalidChoiceIndex", ReportedModel: recordedModel);
        var message = Field(choice, "message");
        var finish = String(choice, "finish_reason") switch
        {
            "stop" => "stop", "length" => "length",
            "content_filter" when OpenAi => "content_filter",
            "tool_calls" when OpenAi => "tool_calls",
            "function_call" when OpenAi => "function_call",
            _ => "invalid_finish"
        };
        bool Present(string field) => Field(message, field).ValueKind is not (JsonValueKind.Null or JsonValueKind.Undefined);
        bool HasCalls(string field) => Present(field) && !(Field(message,field) is { ValueKind: JsonValueKind.Array } list && list.GetArrayLength() == 0);
        var decision = String(message, "content");
        string? rejection;
        if (Present("refusal")) rejection = "ProviderRefusal";
        else if (finish == "content_filter") rejection = "ProviderContentFiltered";
        else if (HasCalls("tool_calls") || HasCalls("executed_tools") || Present("function_call") ||
                 finish is "tool_calls" or "function_call")
            rejection = "UnexpectedProviderToolCall";
        else if (finish == "length") rejection = "Truncated";
        else if (finish != "stop") rejection = "UnsuccessfulFinish";
        else if (String(message, "role") != "assistant") rejection = "InvalidMessageRole";
        else rejection = string.IsNullOrWhiteSpace(decision) ? "MissingDecisionContent" : null;
        return new(status, finish, rejection == null ? decision : null, counts, quota, requestId, completionId,
            Rejection: rejection, ReportedModel: recordedModel);
    }

    private static string? Identifier(string? value) => value is { Length: > 0 and <= 128 } &&
        value.All(c => char.IsAsciiLetterOrDigit(c) || c is '-' or '_' or '.') ? value : null;

    private string? RejectedDecisionRule(string? generation)
    {
        // Inspect only the wire shape in memory. An error payload is never an admitted decision.
        if (generation is { Length: > 0 and <= 32768 })
        {
            try { ParseDecision(generation); }
            catch (DecisionFailure failure) when (failure.Rule != null) { return failure.Rule; }
        }
        return null;
    }

    private static string? SafeSchemaError(string? message)
    {
        const string prefix = "invalid JSON schema for response_format: 'investigation_v1': ";
        const string discriminator = prefix + "/properties/decision/anyOf: anyOf disambiguation failed: anyOf: " +
            "discriminator: multiple candidate properties ";
        const string suffix = " [discriminator_multiple_candidates]";
        // Provider messages can echo request data. Only retain the known static diagnostic.
        if (message == discriminator + "intent, schemaVersion" + suffix ||
            message == discriminator + "schemaVersion, intent" + suffix)
            return message;
        if (message?.StartsWith(prefix, StringComparison.Ordinal) == true)
            return "Provider rejected the investigation_v1 response schema.";
        if (message?.StartsWith("invalid JSON schema for response_format: 'investigation_v4_grounding_v1': ", StringComparison.Ordinal) == true)
            return "Provider rejected the investigation_v4_grounding_v1 response schema.";
        if (message?.StartsWith("invalid JSON schema for response_format: 'investigation_v4_B1_v1': ", StringComparison.Ordinal) == true ||
            message?.StartsWith("invalid JSON schema for response_format: 'investigation_v4_C1_v1': ", StringComparison.Ordinal) == true)
            return "Provider rejected the investigation treatment schema.";
        return message?.StartsWith("invalid JSON schema for response_format: 'investigation_compact_v1': ", StringComparison.Ordinal) == true ||
            message?.StartsWith("invalid JSON schema for response_format: 'investigation_foundation_v1': ", StringComparison.Ordinal) == true
            ? "Provider rejected the pilot response schema." : null;
    }

    private Usage ReadUsage(JsonElement root, int cap)
    {
        var usage = Field(root, "usage");
        return new(Number(usage,"prompt_tokens"), Number(usage,"completion_tokens"),
            Number(usage,"total_tokens"), Number(Field(usage,"prompt_tokens_details"),"cached_tokens"),
            Number(Field(usage,"completion_tokens_details"),"reasoning_tokens"), cap,
            OpenAi ? Number(Field(usage,"prompt_tokens_details"),"cache_write_tokens") : null);
    }

    private static JsonElement Field(JsonElement parent, string name) => parent.ValueKind == JsonValueKind.Object &&
        parent.TryGetProperty(name, out var value) ? value : default;
    private static string? String(JsonElement parent, string name) =>
        Field(parent,name) is { ValueKind: JsonValueKind.String } value ? value.GetString() : null;
    private static int? Number(JsonElement parent, string name) =>
        Field(parent,name) is { ValueKind: JsonValueKind.Number } value && value.TryGetInt32(out int n) && n >= 0 ? n : null;
}
