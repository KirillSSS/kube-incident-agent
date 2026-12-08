using System.Security.Cryptography;
using System.Text;
using System.Text.Encodings.Web;
using System.Text.Json;
using System.Text.Json.Nodes;
using IncidentAgent;

// Single saved transition. No tool execution, correction, or investigation journal.
internal static class DecisionProbe
{
    internal const string Guidance = """
        Use the fewest material claims needed. Cite each observed fact and assert its matching typed fields. In causalMechanism, explain what those observations establish about the named subject. Mark any unverified link to the reported symptom as a hypothesis in that sentence. Keep optional lists short or empty.
        Unavailable means the read gave no evidence. Partial results support only the returned scope. Choose another read if its result could distinguish causes and there is reason to expect new evidence. If the cause is unresolved and no such read is justified, use Abstain and name the missing corroboration. A retry needs a reason to expect a different observation.
        """;

    internal static async Task<int> Run(string arm, string cap, string mode)
    {
        if (arm is not ("original" or "candidate") || cap is not ("2000" or "3000") ||
            mode is not ("prepare" or "authorized-provider")) return 2;
        // Archived wire body on stdin. The original constructor fixes all other provider settings.
        var archived = await Console.In.ReadToEndAsync();
        using var document = JsonDocument.Parse(archived);
        var model = document.RootElement.GetProperty("model").GetString()!;
        var context = document.RootElement.GetProperty("messages")[1].GetProperty("content").GetString()!;
        var transport = new ReplayTransport(1, new SingleRequest(ChatCompletions.GroqEndpoint));
        var key = mode == "prepare" ? null : File.ReadAllText("/run/groq/key").Trim();
        if (key != null && (key.Length is < 1 or > 512 || key.Any(char.IsWhiteSpace)))
            throw new InvalidDataException("Invalid credential file.");
        using var http = ReplayTransport.Client(transport, key);
        var provider = new ChatCompletions(http, model, DecisionProtocol.Foundation);
        if (provider.Request(context, InvestigationLimits.HistoricalCompletion) != archived) throw new InvalidDataException("Archived request differs from prompt 10.");

        string Request(string user)
        {
            var body = JsonNode.Parse(provider.Request(user, int.Parse(cap)))!;
            var system = body["messages"]![0]!;
            if (arm == "candidate") system["content"] = system["content"]!.GetValue<string>() + "\n" + Guidance;
            return body.ToJsonString(new JsonSerializerOptions { Encoder = JavaScriptEncoder.UnsafeRelaxedJsonEscaping });
        }
        var request = Request(context);
        var bytes = Encoding.UTF8.GetBytes(request);
        int prefix = model == ChatCompletions.Primary ? Encoding.UTF8.GetByteCount(Request("")) : 0;
        int estimate = 64 + (prefix + 2) / 3 + (bytes.Length - prefix + 1) / 2;
        var requestSha256 = Convert.ToHexStringLower(SHA256.HashData(bytes));
        if (mode == "prepare")
        {
            Console.WriteLine(JsonSerializer.Serialize(new { request, requestSha256, estimate }));
            return 0;
        }
        using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(InvestigationLimits.AttemptSeconds));
        var timer = System.Diagnostics.Stopwatch.StartNew();
        var reply = await provider.Send(request, timeout.Token);
        // Export raw usage because the probe can use a different cap from production.
        var usage = new { reply.Usage.Input, reply.Usage.Output, reply.Usage.Total, reply.Usage.Reasoning, reply.Usage.Cached };
        Console.WriteLine(JsonSerializer.Serialize(new { requestSha256, estimate, dispatch = transport.Accounting,
            durationMs = timer.Elapsed.TotalMilliseconds, reply.Status, reply.Finish, reply.Rejection, reply.Content,
            reply.RequestId, reply.CompletionId, reply.ErrorCode, reply.ErrorType, reply.ErrorMessage, reply.Quota, usage }, Catalogue.Json));
        return 0;
    }
}
