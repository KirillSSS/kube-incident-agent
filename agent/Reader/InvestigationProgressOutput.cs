using System.Text.Json;

namespace IncidentAgent;

// Interpret only fixed journal fields after persistence. Never print model prose,
// request bodies, raw rows, log messages, identifiers, or provider error messages.
internal static class InvestigationProgressOutput
{
    internal static void Write(TextWriter output, byte[] data)
    {
        try
        {
            using var json = JsonDocument.Parse(data);
            if (Describe(json.RootElement) is { } line)
                output.WriteLine(line);
        }
        catch (Exception ex) when (ex is IOException or ObjectDisposedException or JsonException)
        {
            // Console availability has no bearing on the committed evidence.
        }
    }

    private static JsonElement Field(JsonElement value, string key) =>
        value.ValueKind == JsonValueKind.Object && value.TryGetProperty(key, out var item) ? item : default;

    private static string Label(JsonElement value, string key)
    {
        var item = Field(value, key);
        return item.ValueKind == JsonValueKind.String ? item.GetString()! : "unknown";
    }

    private static string Number(JsonElement value, string key)
    {
        var item = Field(value, key);
        return item.ValueKind == JsonValueKind.Number && item.TryGetDouble(out double n)
            ? n.ToString("0.###", System.Globalization.CultureInfo.InvariantCulture) : "unknown";
    }

    private static string Tool(JsonElement tool)
    {
        var name = Label(tool, "tool");
        var argument = Label(tool, "name");
        if (argument is not ("api" or "backend" or "api-config"))
            argument = Label(tool, "app");
        if (argument is not ("api" or "backend" or "api-config"))
            argument = Label(tool, "target");
        return argument is "api" or "backend" or "api-config" or "backend-pod"
            ? $"{name}({argument})" : name;
    }

    private static string Observation(JsonElement entry)
    {
        var tool = Field(entry, "source");
        var rows = Field(entry, "rows");
        var name = Label(tool, "tool");
        var status = Label(entry, "status");
        var details = new List<string>();
        if (rows.ValueKind == JsonValueKind.Array)
        {
            bool complete = status == "Success" &&
                Field(entry, "cursor").ValueKind != JsonValueKind.String &&
                Field(entry, "nextOffset").ValueKind != JsonValueKind.Number;
            switch (name)
            {
                case "probe_http" when rows.GetArrayLength() > 0:
                    details.Add(Label(tool, "target") == "backend-pod" ? "direct Pod path" : "Service path");
                    AddNumber(details, rows[0], "statusCode", "observed HTTP ");
                    var failure = Label(rows[0], "failureKind");
                    if (failure is "transportError" or "interrupted") details.Add(failure);
                    break;
                case "list_workloads" or "get_deployment":
                    foreach (var row in rows.EnumerateArray().Take(3))
                    {
                        var resource = Label(Field(row, "identity"), "name");
                        if (resource is "api" or "backend")
                            AddNumber(details, row, "desired", $"{resource}: desired replicas=");
                    }
                    break;
                case "get_service" when rows.GetArrayLength() > 0:
                    var selector = Label(rows[0], "appSelector");
                    if (selector.Length <= 63 && selector != "unknown" &&
                        selector.All(c => char.IsAsciiLetterOrDigit(c) || c is '-' or '_' or '.'))
                        details.Add($"selector app={selector}");
                    AddNumber(details, rows[0], "excludedSelectorCount", "excluded selectors=");
                    break;
                case "get_service_endpoints" when complete &&
                    rows.EnumerateArray().All(row => Field(row, "endpointCount") is { ValueKind: JsonValueKind.Number } count && count.TryGetInt32(out _)):
                    details.Add($"endpoints={rows.EnumerateArray().Sum(row => Field(row, "endpointCount").GetInt32())}");
                    break;
                case "list_pods" when complete:
                    details.Add($"matched Pods={rows.GetArrayLength()}");
                    break;
            }
            if (!complete || details.Count == 0) details.Add($"{rows.GetArrayLength()} projected rows");
            if (status == "Success" && !complete) details.Add("more rows available");
        }
        return $"[TOOL] {Tool(tool)} -> {status}" +
            (details.Count == 0 ? "" : $" | {string.Join(" | ", details)}");
    }

    private static void AddNumber(List<string> details, JsonElement row, string key, string prefix)
    {
        if (Field(row, key).ValueKind == JsonValueKind.Number)
            details.Add(prefix + Number(row, key));
    }

    private static string Subject(JsonElement result)
    {
        var root = Field(result, "rootCauseEntity");
        var kind = Label(root, "kind");
        var name = Label(root, "name");
        return kind is "Deployment" or "Pod" or "Service" or "ConfigMap" && name != "unknown" &&
            name.Length <= 63 && name.All(c => char.IsAsciiLetterOrDigit(c) || c is '-' or '.')
            ? $" | {kind}/{name}" : "";
    }

    private static string? Describe(JsonElement entry)
    {
        var decision = Field(entry, "decision");
        var result = Field(entry, "result");
        var usage = Field(entry, "usage");
        var step = $"iteration {Number(entry, "iteration")}";
        return Label(entry, "type") switch
        {
            "start" => $"[INFO] Investigation started | {(Label(entry, "provider") == "openai" ? "OpenAI" : "Groq")} | " +
                $"{Label(entry, "model")} | effort {Label(entry, "modelEffort")} | {Label(entry, "treatment")}",
            "request" => $"[STEP] {step} | POST reservation {Number(entry, "attempt")} | input estimate {Number(entry, "estimate")}",
            "response" => $"[PROVIDER] {step} | HTTP {Number(entry, "status")} | {Label(entry, "finish")} | " +
                $"{Number(entry, "durationMs")} ms | reported input {Number(usage, "input")}, completion {Number(usage, "output")}",
            "attemptFailure" => $"[PROVIDER] {step} | {Label(entry, "reason")}",
            "proposedTools" => $"[STEP] {step} | Investigate | admitted {ToolCount(decision)} requested tool(s)",
            "toolStart" => $"[TOOL] {Tool(Field(entry, "tool"))} started",
            "collectorFailure" => "[TOOL] Collector failed",
            "batchStopped" => $"[STEP] Batch stopped | {Number(entry, "remaining")} unstarted tool(s)",
            "rejected" => $"[STEP] {step} | decision rejected | {Label(entry, "reason")}",
            "reserveFinal" => $"[STEP] {step} | protecting finalization" +
                (Field(entry, "withheld").ValueKind == JsonValueKind.Object ? " | read batch withheld" : ""),
            "progress" when Number(entry, "streak") != "0" => $"[STEP] {step} | no-progress streak {Number(entry, "streak")}",
            "terminalDecision" => $"[STEP] {step} | {Label(decision, "intent")}",
            "terminal" => $"[RESULT] {Label(result, "outcome")} | {Label(result, "terminationReason")}" +
                (Label(result, "outcome") == "Diagnosed" ? $"{Subject(result)} | {Label(result, "faultCategory")}" : "") +
                $" | {Number(entry, "attempts")} POST reservations | {Number(entry, "recordedTools")} tool results" +
                $" | {Number(entry, "elapsedMs")} ms",
            _ when Field(entry, "source").ValueKind == JsonValueKind.Object => Observation(entry),
            _ when Field(entry, "originalCallId").ValueKind == JsonValueKind.String => "[TOOL] Stored observation recovered",
            _ => null
        };
    }

    private static int ToolCount(JsonElement decision) =>
        Field(decision, "toolRequests") is { ValueKind: JsonValueKind.Array } tools ? tools.GetArrayLength() : 0;
}
