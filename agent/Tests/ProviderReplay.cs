using System.Security.Cryptography;
using System.Text.Json;
using IncidentAgent;

// Acceptance driver. The production loop owns all decisions and runtime limits.
internal static class ProviderReplay
{
    // Older snapshot inputs carry a profile label. Runtime and transport limits come from separate arguments.
    private sealed record ReplayInput(Incident Incident, ReplayRead[] Reads, string? Profile = null);
    private sealed record ReplayRead(Tool Tool, JsonElement[] Rows, string? ResourceVersion);

    internal static async Task<int> Run(string directory, string model, string mode,
        string inputLimit, string dispatchLimit)
    {
        if (model is not (ChatCompletions.Primary or ChatCompletions.Alternative) ||
            mode is not ("offline" or "offline-corrections" or "offline-exhaust" or "offline-g1-exhaust" or "offline-http-failure" or "authorized-provider"))
            return 2;

        bool live = mode == "authorized-provider";
        if (!int.TryParse(inputLimit, out int limit) ||
            !(limit == InvestigationLimits.PilotInput || !live && limit == InvestigationLimits.ReducedInput) ||
            !int.TryParse(dispatchLimit, out int allowance) || allowance is < 1 or > InvestigationLimits.Attempts)
            return 2;

        using var input = Console.OpenStandardInput();
        var bytes = new byte[256 * 1024 + 1];
        var length = await input.ReadAtLeastAsync(bytes, bytes.Length, false);
        if (length == bytes.Length) throw new InvalidDataException("Replay exceeds the input limit.");
        var specification = JsonSerializer.Deserialize<ReplayInput>(bytes.AsSpan(0, length), Decision.Wire)
            ?? throw new InvalidDataException("Replay input is missing.");
        if (specification.Reads.Length > 20 ||
            specification.Reads.Any(read => read == null || !Catalogue.Valid(read.Tool) ||
                read.Tool is not (Workloads { Cursor: null } or Deployment or Service or Config or Endpoints { Cursor: null }) ||
                read.Rows.Length is < 1 or > 50 || read.Rows.Any(row => row.ValueKind != JsonValueKind.Object)) ||
            specification.Reads.Select(read => read.Tool).Distinct().Count() != specification.Reads.Length)
            throw new InvalidDataException("Replay requires distinct scoped snapshot reads.");

        string? key = live ? File.ReadAllText("/run/groq/key").Trim() : null;
        if (key != null && (key.Length is < 1 or > 512 || key.Any(char.IsWhiteSpace)))
            throw new InvalidDataException("Invalid credential file.");
        var transport = new ReplayTransport(allowance,
            live ? new SingleRequest(ChatCompletions.GroqEndpoint) : FixtureProvider(model, specification, mode));
        using var http = ReplayTransport.Client(transport, key);
        using var stop = new CancellationTokenSource();
        ConsoleCancelEventHandler cancel = (_, e) => { e.Cancel = true; stop.Cancel(); };
        Console.CancelKeyPress += cancel;
        try
        {
            var session = new EvidenceSession(directory, new Snapshot(specification.Reads));
            bool historical = mode == "offline-g1-exhaust";
            var result = historical
                ? await new Investigation(session, new ChatCompletions(http, model, DecisionProtocol.Foundation), limit)
                    .Run(specification.Incident, stop.Token)
                : await InvestigationCli.Investigate(model, session, http, limit, specification.Incident, stop.Token, allowance, mode);
            var path = Path.Combine(directory, session.Id + ".jsonl");
            Console.WriteLine(JsonSerializer.Serialize(new
            {
                replayVersion = historical ? 2 : 3, mode, model, inputSha256 = Digest(bytes.AsSpan(0, length)),
                readerSha256 = Digest(File.ReadAllBytes(typeof(EvidenceSession).Assembly.Location)),
                incident = specification.Incident, result, dispatch = transport.Accounting,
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

    private static StubHandler FixtureProvider(string model, ReplayInput specification, string mode)
    {
        var transport = new StubHandler();
        transport.Respond = request =>
        {
            if (mode == "offline-http-failure")
                return new(System.Net.HttpStatusCode.TooManyRequests) { Content = new StringContent("{}") };
            using var body = JsonDocument.Parse(request.Content!.ReadAsStringAsync().GetAwaiter().GetResult());
            using var context = JsonDocument.Parse(body.RootElement.GetProperty("messages")[1].GetProperty("content").GetString()!);
            int iteration = context.RootElement.GetProperty("iteration").GetInt32();
            bool diagnostic = specification.Reads.Length != 0;
            if (mode == "offline-corrections" && iteration <= (diagnostic ? 2 : 1) &&
                context.RootElement.GetProperty("feedback").ValueKind == JsonValueKind.Null)
                return FoundationContracts.Reply(model, new(1, "Abstain", [], null, ["Truncated"]), [], finish: "length");
            if (mode is "offline-exhaust" or "offline-g1-exhaust" || diagnostic && iteration <= 2)
            {
                Tool tool = new Workloads();
                if (diagnostic && iteration == 2)
                    tool = specification.Reads.Select(read => read.Tool).OfType<Deployment>().FirstOrDefault() ?? tool;
                return FoundationContracts.Reply(model, new(1, "Investigate",
                    [new("Inspect the workload configuration", tool)], null, []), []);
            }
            if (!diagnostic)
                return FoundationContracts.Reply(model, new(1, "Abstain", [], null, ["No corroborating observations"]), []);
            var views = context.RootElement.GetProperty("views");
            var view = views[0];
            var row = view.GetProperty("rows")[0];
            var identity = row.GetProperty("identity");
            var root = new Entity("Deployment", specification.Incident.Namespace,
                identity.GetProperty("name").GetString()!, identity.GetProperty("uid").GetString());
            string viewId = view.GetProperty("viewId").GetString()!;
            var desired = row.GetProperty("desired");
            bool scaledDown = desired.GetInt32() == 0;
            var mechanism = scaledDown ? "The Deployment is configured for zero replicas." : "The workload has a replica shortfall.";
            var candidate = new Candidate(specification.Incident.Symptom, root, "WorkloadAvailability",
                mechanism, [new($"The Deployment has {desired.GetInt32()} desired replicas.", [viewId])], [],
                ["The available snapshot does not trace a failed application request."]);
            return FoundationContracts.Reply(model, new(1, "Finalize", [], candidate, []),
                [new(viewId, 0, root, nameof(EvidenceField.DeploymentDesiredReplicas), row.GetProperty("desired"))]);
        };
        return transport;
    }
}
