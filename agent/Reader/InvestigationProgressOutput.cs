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
        var detail = "";
        if (rows.ValueKind == JsonValueKind.Array)
        {
            var statusCode = rows.GetArrayLength() > 0 ? Number(rows[0], "statusCode") : "unknown";
            detail = statusCode != "unknown" && Label(tool, "tool") == "probe_http"
                ? $" | HTTP {statusCode}" : $" | {rows.GetArrayLength()} projected rows";
        }
        return $"[TOOL] {Tool(tool)} -> {Label(entry, "status")}{detail}";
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
                (Label(result, "outcome") == "Diagnosed" ? $" | {Label(result, "faultCategory")}" : "") +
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
