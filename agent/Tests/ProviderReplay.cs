using System.Security.Cryptography;
using System.Text.Json;
using IncidentAgent;

// Acceptance driver. Only the provider transport and collection source vary from the supported loop.
internal static class ProviderReplay
{
    private sealed record ReplayInput(Incident Incident, string Profile, ReplayRead[] Reads);
    private sealed record ReplayRead(Tool Tool, JsonElement[] Rows, string? ResourceVersion);

    internal static async Task<int> Run(string directory, string model, string mode)
    {
        if (model is not (Groq.Primary or Groq.Alternative) || mode is not ("offline" or "authorized-provider"))
            return 2;

        using var input = Console.OpenStandardInput();
        var bytes = new byte[256 * 1024 + 1];
        var length = await input.ReadAtLeastAsync(bytes, bytes.Length, false);
        if (length == bytes.Length) throw new InvalidDataException("Replay exceeds the input limit.");
        var specification = JsonSerializer.Deserialize<ReplayInput>(bytes.AsSpan(0, length), Decision.Wire)
            ?? throw new InvalidDataException("Replay input is missing.");
        var limit = InvestigationLimits.InputForProfile(specification.Profile);
        if (specification.Profile is not ("free" or "paid") || specification.Reads.Length > 20 ||
            specification.Reads.Any(read => read == null || !Catalogue.Valid(read.Tool) ||
                read.Tool is not (Workloads { Cursor: null } or Deployment or Service or Config or Endpoints { Cursor: null }) ||
                read.Rows.Length is < 1 or > 50 || read.Rows.Any(row => row.ValueKind != JsonValueKind.Object)) ||
            specification.Reads.Select(read => read.Tool).Distinct().Count() != specification.Reads.Length)
            throw new InvalidDataException("Replay requires distinct scoped snapshot reads.");

        using var http = mode == "offline" ? FixtureProvider(model, specification) : Groq.Connect();
        using var stop = new CancellationTokenSource();
        ConsoleCancelEventHandler cancel = (_, e) => { e.Cancel = true; stop.Cancel(); };
        Console.CancelKeyPress += cancel;
        try
        {
            var session = new EvidenceSession(directory, new Snapshot(specification.Reads));
            var result = await InvestigationCli.Investigate(model, session, http, limit, specification.Incident, stop.Token);
            var path = Path.Combine(directory, session.Id + ".jsonl");
            Console.WriteLine(JsonSerializer.Serialize(new
            {
                mode, model, inputSha256 = Digest(bytes.AsSpan(0, length)),
                readerSha256 = Digest(File.ReadAllBytes(typeof(EvidenceSession).Assembly.Location)),
                incident = specification.Incident, result,
                journal = File.Exists(path) ? Convert.ToBase64String(File.ReadAllBytes(path)) : null
            }, Catalogue.Json));
            return result is { Outcome: "Diagnosed" or "Inconclusive", TraceComplete: true } ? 0 : 1;
        }
        finally { Console.CancelKeyPress -= cancel; }
    }

    private static string Digest(ReadOnlySpan<byte> value) => Convert.ToHexStringLower(SHA256.HashData(value));

    private sealed class Snapshot(ReplayRead[] reads) : IEvidenceSource
    {
        public Task<Collection> Read(Tool tool, string? continuation, EventSubjects subjects, CancellationToken token)
        {
            token.ThrowIfCancellationRequested();
            var replay = continuation == null ? Array.Find(reads, read => read.Tool == tool) : null;
            if (replay == null)
                return Task.FromResult(new Collection([], "No replay observation for this query", Outcome: Status.Unavailable));
            if (OperationCounts.Current.Value is { } counts)
            {
                OperationBudget.Current.Value?.Consume();
                counts.KubernetesRequests++;
            }
            return Task.FromResult(new Collection(replay.Rows.Cast<object>().ToArray(), ResourceVersion: replay.ResourceVersion));
        }
    }

    private static HttpClient FixtureProvider(string model, ReplayInput specification)
    {
        var transport = new StubHandler();
        transport.Respond = request =>
        {
            // This deterministic provider is used only for the rehearsal.
            if (specification.Reads.Length == 0)
                return FoundationContracts.Reply(model, new(1, "Abstain", [], null, ["No corroborating observations"]), []);
            using var body = JsonDocument.Parse(request.Content!.ReadAsStringAsync().GetAwaiter().GetResult());
            using var context = JsonDocument.Parse(body.RootElement.GetProperty("messages")[1].GetProperty("content").GetString()!);
            var views = context.RootElement.GetProperty("views");
            if (views.GetArrayLength() == 0)
                return FoundationContracts.Reply(model, new(1, "Investigate",
                    [new("Inspect the workload inventory", new Workloads())], null, []), []);
            var view = views[0];
            var row = view.GetProperty("rows")[0];
            var identity = row.GetProperty("identity");
            var root = new Entity("Deployment", specification.Incident.Namespace,
                identity.GetProperty("name").GetString()!, identity.GetProperty("uid").GetString());
            string viewId = view.GetProperty("viewId").GetString()!;
            var candidate = new Candidate(specification.Incident.Symptom, root, "WorkloadAvailability",
                "The workload has a replica shortfall.", [new("The workload has a configured replica count.", [viewId])], [], []);
            return FoundationContracts.Reply(model, new(1, "Finalize", [], candidate, []),
                [new(viewId, 0, root, nameof(EvidenceField.DeploymentDesiredReplicas), row.GetProperty("desired"))]);
        };
        return new HttpClient(transport);
    }
}
