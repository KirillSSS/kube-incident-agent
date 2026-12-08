using System.Text.Json;
using System.Text.Json.Nodes;
using IncidentAgent;

// Compare the parsed tool contract against the independent journal checker.
internal static class ToolBindingContracts
{
    private const string Registered = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa";
    private const string Unregistered = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb";
    private const string Unseen = "cccccccc-cccc-cccc-cccc-cccccccccccc";
    private const string Empty = "00000000-0000-0000-0000-000000000000";
    private const string PodName = "backend-a1-b2";

    private sealed class Source : IEvidenceSource
    {
        public Task<Collection> Read(Tool tool, string? continuation, EventSubjects subjects, CancellationToken token)
        {
            if (tool is Workloads) return Task.FromResult(new Collection([new { ready = 1 }, new { ready = 0 }], Next: "next"));
            if (tool is Pods)
            {
                subjects.Remember(Registered, PodName);
                return Task.FromResult(new Collection([
                    new { identity = new { name = PodName, uid = Registered, app = "backend", namespaceProperty = "incident-lab" } },
                    new { identity = new { name = "backend-c3-d4", uid = Unregistered, app = "backend", namespaceProperty = "incident-lab" } }
                ]));
            }
            return Task.FromResult(new Collection([], Outcome: Status.Unavailable));
        }
    }

    internal static async Task Export(string directory)
    {
        var session = new EvidenceSession(directory, new Source());
        var views = await session.Execute([new Workloads(), new Pods(), new Service("api")], default);
        var page = views[0];
        var empty = views[2];
        var unknown = Guid.Parse(Unseen);
        (string Name, Tool[] Tools)[] typed =
        [
            ("history-empty-id", [new History(Guid.Empty)]),
            ("history-unknown-id", [new History(unknown)]),
            ("history-zero-offset", [new History(page.EvidenceId)]),
            ("history-last-row", [new History(page.EvidenceId, 1)]),
            ("history-at-row-count", [new History(page.EvidenceId, 2)]),
            ("history-negative-offset", [new History(page.EvidenceId, -1)]),
            ("history-max-offset", [new History(page.EvidenceId, int.MaxValue)]),
            ("history-empty-page", [new History(empty.EvidenceId)]),
            ("history-after-empty-page", [new History(empty.EvidenceId, 1)]),
            ("history-invalid-before-earlier-unbound", [new History(unknown), new History(Guid.Empty)]),
            ("cursor-null", [new Workloads()]),
            ("cursor-empty-string", [new Workloads("")]),
            ("cursor-empty-guid", [new Workloads(Empty)]),
            ("cursor-malformed", [new Workloads("invalid")]),
            ("cursor-wrong-format", [new Workloads(unknown.ToString("N"))]),
            ("cursor-exact", [new Workloads(page.Cursor)]),
            ("cursor-other-query", [new Pods(Cursor: page.Cursor)]),
            ("cursor-padded-exact", [new Workloads($"\u00a0{page.Cursor}\t")]),
            ("cursor-prefixed-hex", [new Workloads("+0x00000-0000-0000-0000-000000000000")]),
            ("cursor-reversed-prefix", [new Workloads("0x+00000-0000-0000-0000-000000000000")]),
            ("events-bound", [new Events(Registered, 1)]),
            ("events-bound-max-lookback", [new Events(Registered, 3600)]),
            ("events-empty-uid", [new Events("")]),
            ("events-empty-guid", [new Events(Empty)]),
            ("events-padded-uid", [new Events($" {Registered} ")]),
            ("events-different-case", [new Events(Registered.ToUpperInvariant())]),
            ("events-unseen", [new Events(Unseen)]),
            ("events-unregistered", [new Events(Unregistered)]),
            ("events-unregistered-before-cursor", [new Events(Unregistered, Cursor: Unseen)]),
            ("events-bound-cursor-wrong-query", [new Events(Registered, Cursor: page.Cursor)]),
            ("events-lookback-below", [new Events(Unregistered, 0)]),
            ("events-lookback-above", [new Events(Unregistered, 3601)]),
            ("pod-valid-name", [new Pod(PodName)]),
            ("pod-malformed-name", [new Pod("backend-a1-")]),
            ("logs-mismatched-workload", [new Logs(PodName, Registered, "api")]),
            ("logs-valid-boundaries", [new Logs(PodName, Registered, "backend", Lines: 100, RequestId: new string('a', 64))]),
            ("logs-argument-before-workload", [new Logs(PodName, Registered, "api", Lines: 101)]),
            ("probe-service-binding-arguments", [new Probe("backend", "ready", PodName, Registered)]),
            ("probe-pod-uid-unseen", [new Probe("backend-pod", "ready", PodName, Unseen)]),
            ("history-before-cursor", [new History(unknown), new Workloads(Unseen)]),
            ("cursor-before-history", [new Workloads(Unseen), new History(unknown)])
        ];
        foreach (var model in new[] { ChatCompletions.Primary, ChatCompletions.Alternative })
        foreach (var treatment in new[] { "B1", "C1" })
        {
            using var http = new HttpClient(new StubHandler());
            var provider = new ChatCompletions(http, model, DecisionProtocol.Foundation, treatment: treatment);
            object Check(string name, Tool[] tools, Action<JsonObject>? change = null)
            {
                var decision = new Decision(1, "Investigate",
                    tools.Select(tool => new ToolRequest("Check the scoped observation", tool)).ToArray(), null, []);
                var fields = JsonSerializer.SerializeToNode(decision, Catalogue.Json)!.AsObject();
                fields["assertions"] = new JsonArray();
                var request = fields["toolRequests"]![0]!["request"]!.AsObject();
                change?.Invoke(request);
                var envelope = new JsonObject { ["decision"] = fields };
                string stage = "parse";
                Tool[]? parsed = null;
                string? reason = null, rule = null;
                try
                {
                    decision = provider.ParseDecision(envelope.ToJsonString());
                    parsed = decision.ToolRequests.Select(r => r.Request).ToArray();
                    stage = "envelope";
                    var validated = decision.Validate(views);
                    stage = "binding";
                    session.ValidateInvestigationBatch(validated);
                    stage = "accepted";
                }
                catch (DecisionFailure error)
                {
                    (reason, rule) = (error.Code, error.Rule);
                }
                var submitted = fields["toolRequests"]!.AsArray().Select(r => r!["request"]);
                return new { name, stage, reason, rule, submitted, parsed };
            }

            var cases = typed.Select(c => Check(c.Name, c.Tools)).ToList();
            cases.Add(Check("history-missing-id", [new History(unknown)], r => r.Remove("evidenceId")));
            cases.Add(Check("history-missing-offset", [new History(unknown)], r => r.Remove("offset")));
            cases.Add(Check("history-malformed-id", [new History(unknown)], r => r["evidenceId"] = "invalid"));
            cases.Add(Check("history-uppercased-id", [new History(page.EvidenceId)], r =>
                r["evidenceId"] = page.EvidenceId.ToString().ToUpperInvariant()));
            cases.Add(Check("history-offset-overflow", [new History(unknown)], r => r["offset"] = (long)int.MaxValue + 1));
            cases.Add(Check("cursor-missing", [new Workloads()], r => r.Remove("cursor")));
            Console.WriteLine(JsonSerializer.Serialize(new
            {
                model, treatment, views = views.Select(InvestigationContext.Project),
                cursors = new Dictionary<string, Tool> { [page.Cursor!] = new Workloads() },
                registered = new[] { Registered }, cases
            }, Catalogue.Json));
        }
    }
}
