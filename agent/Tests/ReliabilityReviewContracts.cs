using System.Text.Json;
using System.Text.Json.Nodes;
using IncidentAgent;

internal static class ReliabilityReviewContracts
{
    internal sealed class AttemptClock : TimeProvider
    {
        private TimerCallback? expire;
        private object? state;

        public override ITimer CreateTimer(TimerCallback callback, object? value, TimeSpan dueTime, TimeSpan period)
        {
            expire = callback;
            state = value;
            return new InertTimer();
        }

        internal void Expire() => expire!(state);

        private sealed class InertTimer : ITimer
        {
            public bool Change(TimeSpan dueTime, TimeSpan period) => true;
            public void Dispose() { }
            public ValueTask DisposeAsync() => ValueTask.CompletedTask;
        }
    }

    private sealed class Source(string mode) : IEvidenceSource
    {
        internal int Reads;
        public Task<Collection> Read(Tool tool, string? continuation, EventSubjects subjects, CancellationToken token)
        {
            Reads++;
            if (mode == "escaped")
            {
                // Both rows fit the raw page together. The nested JSON string needs a second page.
                string quoted = string.Concat(Enumerable.Repeat("\\", 900));
                return Task.FromResult(new Collection([new { detail = quoted }, new { detail = quoted }]));
            }
            int value = mode == "property-order" ? Reads % 2 : Reads;
            var identity = new { name = "api", namespaceProperty = "incident-lab",
                uid = mode == "uid-change" && Reads > 1 ? "79c707ca-9154-4c72-8b5a-2787f7a89363"
                    : "a06af2ee-126c-452a-8859-dac7be6d966d" };
            string detail = new('a', mode is "growth" or "neighbor" or "property-order" ? 3701 : 500);
            object row = Reads <= 2 ? new { kind = "Deployment", identity, ready = value, detail }
                : new { detail, ready = value, identity, kind = "Deployment" };
            return Task.FromResult(new Collection([row]));
        }
    }

    internal static async Task Export(string directory)
    {
        foreach (var model in new[] { ChatCompletions.Primary, ChatCompletions.Alternative })
        foreach (var mode in new[] { "growth", "neighbor", "escaped", "property-order", "uid-change", "timeout", "transport", "interrupted" })
        {
            var incident = new Incident(1, Guid.NewGuid(), "incident-lab", "Item lookup failed");
            var source = new Source(mode);
            var session = new EvidenceSession(directory, source);
            var transport = new StubHandler();
            var clock = new AttemptClock();
            transport.Respond = request =>
            {
                var ctx = ReadContext(request);
                bool final = (string?)ctx["allowedIntents"] == "Finalize or Abstain";
                if (mode == "timeout")
                {
                    clock.Expire();
                    throw new OperationCanceledException();
                }
                if (mode == "interrupted") throw new OperationCanceledException();
                if (mode == "transport") throw new HttpRequestException();
                if (final)
                    return FoundationContracts.Reply(model, new(1, "Abstain", [], null, ["Insufficient evidence"]), []);
                int count = transport.Calls == 2 ? mode switch { "growth" => 3, "neighbor" => 2, _ => 1 } : 1;
                Tool tool = new Workloads();
                if (mode == "uid-change" && transport.Calls > 1) tool = new Deployment("api");
                return FoundationContracts.Reply(model, new(1, "Investigate",
                    Enumerable.Range(0, count).Select(_ => new ToolRequest("Inspect evidence", tool)).ToArray(), null, []), []);
            };
            using var http = new HttpClient(transport);
            int cap = mode switch { "property-order" => 7, "escaped" => 2,
                "growth" or "neighbor" or "uid-change" => 3, _ => 1 };
            var result = await new Investigation(session, new ChatCompletions(http, model, DecisionProtocol.Foundation), 12000,
                cap, mode == "timeout" ? clock : null).Run(incident, default);
            if (mode == "uid-change")
            {
                var files = File.ReadLines(Path.Combine(directory, session.Id + ".jsonl"));
                var views = files.Select(line => JsonNode.Parse(line)!)
                    .Where(eventRecord => eventRecord["source"] != null)
                    .Select(eventRecord => eventRecord.Deserialize<Observation>(Catalogue.Json)!)
                    .Select(o => new EvidenceView(o.SessionId, o.EvidenceId, $"{o.EvidenceId}/0", o.CallId, o.Source, o.Namespace,
                        o.Started, o.Ended, o.DurationMs, o.Status, o.Limitation, o.ResourceVersion, o.Cursor, null, o.Operations,
                        o.Execution, o.Rows.Length, null, o.Rows)).ToArray();
                var packed = InvestigationContext.Pack(views, views.Length);
                if (views.Length != 2 || packed.Full.Length != 2 || packed.Index.Length != 0)
                    throw new Exception("A replacement UID hid the original resource observation");
            }
            Console.WriteLine(JsonSerializer.Serialize(new { mode, incident, result, reads = source.Reads,
                journal = Convert.ToBase64String(File.ReadAllBytes(Path.Combine(directory, session.Id + ".jsonl"))) }, Catalogue.Json));
        }
    }

    private static JsonNode ReadContext(HttpRequestMessage request)
    {
        var body = JsonNode.Parse(request.Content!.ReadAsStringAsync().Result)!;
        return JsonNode.Parse((string)body["messages"]![1]!["content"]!)!;
    }
}
