using System.Text.Json;
using System.Text.Json.Nodes;
using IncidentAgent;

internal static class SharedReliabilityContracts
{
    private sealed class Clock : TimeProvider
    {
        internal long Milliseconds;
        public override long TimestampFrequency => 1000;
        public override long GetTimestamp() => Milliseconds;
    }

    private sealed class Source(bool indexed) : IEvidenceSource
    {
        internal int Reads;
        public Task<Collection> Read(Tool tool, string? continuation, EventSubjects subjects, CancellationToken token)
        {
            Reads++;
            if (indexed)
            {
                var (kind, name) = tool switch
                {
                    Deployment d => ("Deployment", d.Name), Service svc => ("Service", svc.Name),
                    Config cfg => ("ConfigMap", cfg.Name), _ => ("Deployment", "api")
                };
                return Task.FromResult(new Collection([new { kind, identity = new { name, namespaceProperty = "incident-lab",
                    uid = Guid.NewGuid().ToString() }, detail = new string('b', 3500) }]));
            }
            if (tool is Config) return Task.FromResult(new Collection([], "Read unavailable", Outcome: Status.Unavailable));
            return Task.FromResult(new Collection([new { kind = "Deployment", identity = new { name = "api",
                namespaceProperty = "incident-lab", uid = "a06af2ee-126c-452a-8859-dac7be6d966d" },
                ready = Reads >= 4 ? 1 : 0, detail = new string('a', 2800) }]));
        }
    }

    internal static async Task Run(string directory, bool export)
    {
        foreach (string mode in new[] { "zero", "correct", "protected", "time", "quota", "aggregate", "packed", "indexed", "invalid-final", "last-quota" })
        {
            var clock = new Clock();
            var incident = new Incident(1, Guid.NewGuid(), "incident-lab", "Item lookup failed");
            var source = new Source(mode == "indexed");
            var session = new EvidenceSession(directory, source);
            var transport = new StubHandler();
            var seen = new List<bool>();
            bool recovered = false;
            Guid original = Guid.Empty;
            transport.Respond = request =>
            {
                var body = JsonNode.Parse(request.Content!.ReadAsStringAsync().Result)!;
                var ctx = JsonNode.Parse((string)body["messages"]![1]!["content"]!)!;
                bool final = (string?)ctx["allowedIntents"] == "Finalize or Abstain";
                seen.Add(final);
                var stop = new Decision(1, "Abstain", [], null, ["Insufficient evidence"]);
                Tool tool = new Workloads();
                if (mode == "correct" && seen.Count == 1)
                    return FoundationContracts.Reply(ChatCompletions.Primary, stop, [], "length");
                if (mode == "time") clock.Milliseconds = 136000;
                if (mode == "last-quota")
                {
                    if (seen.Count == 1)
                    {
                        var first = FoundationContracts.Reply(ChatCompletions.Primary, new(1, "Investigate",
                            [new("Inspect evidence", tool)], null, []), []);
                        first.Headers.Add("x-ratelimit-remaining-requests", "1");
                        return first;
                    }
                    return FoundationContracts.Reply(ChatCompletions.Primary, stop, [], "length");
                }
                if (mode == "invalid-final")
                {
                    if (seen.Count == 1)
                    {
                        clock.Milliseconds = 70000;
                        return FoundationContracts.Reply(ChatCompletions.Primary, new(1, "Investigate",
                            [new("Inspect evidence", tool)], null, []), []);
                    }
                    return FoundationContracts.Reply(ChatCompletions.Primary, stop, [], "length");
                }
                if (mode == "indexed")
                {
                    var views = ctx["views"]!.AsArray();
                    if (original != Guid.Empty)
                    {
                        recovered = views.Any(v => (string?)v!["evidenceId"] == original.ToString()
                            && (string?)v["rows"]![0]!["detail"] == new string('b', 3500));
                        return FoundationContracts.Reply(ChatCompletions.Primary, stop, []);
                    }
                    var entry = ctx["evidenceIndex"]!.AsArray().FirstOrDefault(v => (string?)v!["recoverWith"] == "get_evidence");
                    if (entry != null)
                    {
                        original = Guid.Parse((string)entry["evidenceId"]!);
                        if (views.Any(v => (string?)v!["evidenceId"] == original.ToString()))
                            throw new Exception("Recovery index already contains the full page");
                        tool = new History(original);
                    }
                    else tool = seen.Count switch
                    {
                        1 => new Service("api"), 2 => new Deployment("api"), 3 => new Deployment("backend"),
                        4 => new Service("backend"), 5 => new Config("api-config"), _ => new Workloads()
                    };
                }
                if (mode == "packed")
                {
                    if (seen.Count == 5) tool = new Config("api-config");
                    if (seen.Count == 6) tool = new Workloads();
                    if (seen.Count == 7)
                    {
                        var views = ctx["views"]!.AsArray();
                        var ready = views.Where(v => (string?)v!["status"] == "Success")
                            .Select(v => (int)v!["rows"]![0]!["ready"]!).ToHashSet();
                        if (!ready.SetEquals([0, 1]) || !views.Any(v => (string?)v!["status"] == "Unavailable"))
                            throw new Exception("Packing lost a contradiction or a failed read");
                        var alias = ctx["evidenceIndex"]!.AsArray().First()!;
                        original = Guid.Parse((string)alias["evidenceId"]!);
                        tool = new History(original);
                    }
                    if (seen.Count == 8)
                    {
                        recovered = ctx["views"]!.AsArray().Any(v => (string?)v!["evidenceId"] == original.ToString()
                            && (int)v["rows"]![0]!["ready"]! == 0);
                        return FoundationContracts.Reply(ChatCompletions.Primary, stop, []);
                    }
                }
                var answer = final ? stop : new Decision(1, "Investigate", [new("Inspect evidence", tool)], null, []);
                var reply = FoundationContracts.Reply(ChatCompletions.Primary, answer, []);
                if (mode == "quota") reply.Headers.Add("x-ratelimit-remaining-requests", "0");
                if (mode == "aggregate")
                {
                    var envelope = JsonNode.Parse(reply.Content.ReadAsStringAsync().Result)!;
                    envelope["usage"]!["prompt_tokens"] = 59999;
                    envelope["usage"]!["total_tokens"] = 60399;
                    reply.Content = new StringContent(envelope.ToJsonString());
                }
                return reply;
            };
            using var http = new HttpClient(transport);
            int cap = mode switch { "zero" => 0, "correct" => 2, "protected" => 3, _ => 16 };
            var result = await new Investigation(session, new ChatCompletions(http, ChatCompletions.Primary, DecisionProtocol.Foundation),
                12000, cap, clock).Run(incident, default);
            bool ok = mode switch
            {
                "zero" => result.TerminationReason == "DispatchLimit" && seen.Count == 0,
                "time" => result.TerminationReason == "FinalizationTimeInsufficient" && seen.Count == 1 && source.Reads == 0,
                "quota" => result.TerminationReason == "ProviderQuotaInsufficient" && seen.Count == 1,
                "aggregate" => result.TerminationReason == "TokenBudgetExhausted" && seen.Count == 1 && source.Reads == 0,
                "correct" => result.TerminationReason == "ModelAbstained" && seen.SequenceEqual([false, true]) && source.Reads == 0,
                "protected" => result.TerminationReason == "ModelAbstained" && seen.SequenceEqual([false, false, true]) && source.Reads == 2,
                "indexed" => result.TerminationReason == "ModelAbstained" && recovered,
                "last-quota" => result.TerminationReason == "ProviderQuotaInsufficient" && seen.SequenceEqual([false, true]),
                "invalid-final" => result.TerminationReason == "InvalidFinalDecision" && seen.SequenceEqual([false, true, true]),
                _ => result.TerminationReason == "ModelAbstained" && recovered && source.Reads == 6
            };
            if (!ok) throw new Exception($"Shared scenario {mode}: {result.TerminationReason}, {seen.Count} sends, {source.Reads} reads");
            if (export) Console.WriteLine(JsonSerializer.Serialize(new { mode, incident, result,
                journal = Convert.ToBase64String(File.ReadAllBytes(Path.Combine(directory, session.Id + ".jsonl"))) }, Catalogue.Json));
        }

        bool Fits(int iteration = 1, int attempts = 0, int cap = 16, long input = 0, long output = 0, long elapsed = 0) =>
            InvestigationLimits.OrdinaryFits(iteration, attempts, cap, 4000, 12000, input, output, 3000, 16000, elapsed);
        if (!Fits(input: 44000, output: 10000, elapsed: 66000) || Fits(input: 44001) || Fits(output: 10001) ||
            Fits(elapsed: 66001) || Fits(iteration: 12) || Fits(attempts: 15) ||
            !Fits(attempts: 3, cap: 5) || Fits(attempts: 4, cap: 5))
            throw new Exception("Shared admission boundary");

        bool HighFits(long input = 28000, long output = 20700, int quota = 45800, long ms = 66000, int attempts = 3) =>
            InvestigationLimits.OrdinaryFits(3, attempts, 5, 16000, 16000, input, output, 6900, 34500, ms, new(2, quota, null));
        if (!HighFits() || HighFits(input: 28001) || HighFits(output: 20701) ||
            HighFits(quota: 45799) || HighFits(ms: 66001) || HighFits(attempts: 4))
            throw new Exception("Qwen High admission boundary");
    }
}
