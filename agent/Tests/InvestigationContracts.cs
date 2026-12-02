using System.Net;
using System.Text;
using System.Text.Json;
using IncidentAgent;
using k8s;

internal static class InvestigationContracts
{
    private static readonly Incident Input = new(1, Guid.NewGuid(), "incident-lab", "Item lookup request failed");
    private static readonly Decision Abstain = new(1, "Abstain", [], null, ["Insufficient evidence"]);
    private static ToolRequest Tool(Tool request) => new("Inspect current state", request);
    private static readonly ToolRequest Inventory = Tool(new Workloads());
    private static Decision Inspect(params ToolRequest[] requests) => new(1, "Investigate", requests, null, []);
    private static Decision Diagnose(string viewId) => new(1, "Finalize", [], new("Request failed",
        new("Deployment", "incident-lab", "backend", null), "WorkloadAvailability", "Unavailable replicas",
        [new("Workload inventory returned", [viewId])], [], []), []);
    private static string Json(object value) => JsonSerializer.Serialize(value, Catalogue.Json);

    private static void Check(bool ok, string description)
    { if (!ok) throw new Exception(description); }

    private sealed class Transport(Func<int,JsonElement,(string content,string finish)> reply, string model,
        int status, Action? after = null, int? reportedInput = 1100, int? reportedOutput = 600) : HttpMessageHandler
    {
        public int Calls;
        protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken token)
        {
            var body = JsonDocument.Parse(await request.Content!.ReadAsByteArrayAsync(token)).RootElement;
            var strict = model == Groq.Primary;
            Check(request.RequestUri?.Host == "api.groq.com" && body.GetProperty("model").GetString() == model &&
                !body.TryGetProperty("tools",out _) && body.GetProperty("max_completion_tokens").GetInt32() == 2000 &&
                body.GetProperty("reasoning_effort").GetString() == "medium", "Unexpected inference configuration");
            var format = body.GetProperty("response_format");
            Check(format.GetProperty("type").GetString() == (strict ? "json_schema" : "json_object"), "Response format");
            if (strict)
            {
                var schema = format.GetProperty("json_schema");
                Check(schema.GetProperty("strict").GetBoolean(), "Missing strict mode");
                VerifySchema(schema.GetProperty("schema"));
            }
            else Check(body.GetProperty("reasoning_format").GetString() == "hidden", "Qwen reasoning format");
            var context = JsonDocument.Parse(body.GetProperty("messages")[1].GetProperty("content").GetString()!).RootElement;
            var (content,finish) = reply(++Calls,context);
            after?.Invoke();
            var completion = new { model, choices = new[] { new { index = 0, finish_reason = finish,
                message = new { role = "assistant", content, reasoning = "private-reasoning-canary" } } },
                usage = new { prompt_tokens = reportedInput, completion_tokens = reportedOutput, total_tokens = 1700,
                    completion_tokens_details = new { reasoning_tokens = 540 } } };
            return new((HttpStatusCode)status) { Content = new StringContent(Json(completion),Encoding.UTF8,"application/json") };
        }
    }

    // Groq strict mode requires a closed object with every property required at every nesting level.
    private static void VerifySchema(JsonElement node)
    {
        if (node.ValueKind == JsonValueKind.Array) { foreach (var item in node.EnumerateArray()) VerifySchema(item); }
        if (node.ValueKind != JsonValueKind.Object) return;
        if (node.TryGetProperty("anyOf", out var branches))
        {
            Check(!node.TryGetProperty("type", out _), "Open polymorphic wrapper");
            foreach (var branch in branches.EnumerateArray())
                Check(branch.GetProperty("type").GetString() == "object" &&
                    branch.GetProperty("properties").GetProperty("tool").GetProperty("enum").GetArrayLength() == 1,
                    "Untyped tool discriminator");
        }
        if (node.TryGetProperty("properties", out var properties))
        {
            Check(!node.GetProperty("additionalProperties").GetBoolean() &&
                properties.EnumerateObject().Select(p => p.Name).ToHashSet()
                    .SetEquals(node.GetProperty("required").EnumerateArray().Select(p => p.GetString()!)), "Strict schema mismatch");
        }
        foreach (var p in node.EnumerateObject()) VerifySchema(p.Value);
    }

    private static void ToolArgumentSchema()
    {
        using var client = new HttpClient(new StubHandler());
        using var request = JsonDocument.Parse(new Groq(client, Groq.Primary).Request("Synthetic tool contract"));
        var schema = request.RootElement.GetProperty("response_format").GetProperty("json_schema").GetProperty("schema");
        var branches = schema.GetProperty("properties").GetProperty("toolRequests").GetProperty("items")
            .GetProperty("properties").GetProperty("request").GetProperty("anyOf").EnumerateArray()
            .Select(b => b.GetProperty("properties"))
            .ToDictionary(p => p.GetProperty("tool").GetProperty("enum")[0].GetString()!);
        void Allowed(string tool, string field, params string?[] values) =>
            Check(branches[tool].GetProperty(field).GetProperty("enum").EnumerateArray().Select(e => e.GetString())
                .SequenceEqual(values), $"Schema allowed values for {tool}.{field}");
        void Range(string tool, string field, int minimum, int? maximum)
        {
            var property = branches[tool].GetProperty(field);
            Check(property.GetProperty("minimum").GetInt32() == minimum &&
                (maximum == null ? !property.TryGetProperty("maximum", out _) :
                    property.GetProperty("maximum").GetInt32() == maximum), $"Schema range for {tool}.{field}");
        }

        foreach (var tool in new[] { "get_deployment", "get_service", "get_service_endpoints" })
            Allowed(tool, "name", "api", "backend");
        foreach (var tool in new[] { "get_deployment", "get_pod" })
            Allowed(tool, "section", "overview", "containers");
        Allowed("list_pods", "app", "api", "backend", null);
        Allowed("get_config_map", "name", "api-config");
        Allowed("probe_http", "target", "api", "backend", "backend-pod");
        Allowed("probe_http", "endpoint", "live", "ready", "item");
        Allowed("get_container_logs", "container", "api", "backend");
        Range("get_events", "seconds", 1, 3600);
        Range("get_container_logs", "seconds", 1, 3600);
        Range("get_container_logs", "lines", 1, 100);
        Range("get_evidence", "offset", 0, null);

        var id = Guid.NewGuid();
        foreach (var (tool, expected) in new (Tool, string?)[]
        {
            (new Pods(), null),
            (new Pods("API"), "app"),
            (new Workloads("next"), "cursor"),
            (new Config("default"), "name"),
            (new Endpoints("api"), null),
            (new Events(id.ToString(), 1), null),
            (new Events(id.ToString(), 3600), null),
            (new Events(id.ToString(), 0), "seconds"),
            (new Events(id.ToString(), 3601), "seconds"),
            (new Logs("api-a-b", id.ToString(), "api", Lines: 1), null),
            (new Logs("api-a-b", id.ToString(), "api", Lines: 100), null),
            (new Logs("api-a-b", id.ToString(), "api", Lines: 101), "lines"),
            (new Logs("api-a-b", id.ToString(), "api", RequestId: "bad/value"), "requestId"),
            (new Probe("backend", "item"), null),
            (new Probe("backend-pod", "ready", "backend-a-b", id.ToString()), null),
            (new Probe("backend-pod", "ready", "backend-a-b"), "uid"),
            (new Probe("backend", "health"), "endpoint"),
            (new Probe("default", "live"), "target"),
            (new History(id), null),
            (new History(id, -1), "offset"),
            (new History(Guid.Empty), "evidenceId")
        })
        {
            var issue = Catalogue.InvalidArguments(tool).SingleOrDefault();
            Check(issue?.Field == expected && Catalogue.Valid(tool) == (expected == null),
                $"Argument boundary for {tool.GetType().Name}.{expected}");
        }
    }

    internal static async Task TypedEvidenceRoundTrip(string directory, bool export = false)
    {
        var uid = Guid.NewGuid().ToString();
        var deployments = Json(new { metadata = new { resourceVersion = "402289" },
            items = new[] { "api", "backend" }.Select(app => new
            {
                metadata = new { name = app, @namespace = "incident-lab", uid = app == "backend" ? uid : Guid.NewGuid().ToString(),
                    resourceVersion = "402231", generation = 12, creationTimestamp = "2026-11-20T14:02:00Z",
                    labels = new { app }, annotations = new { restricted = "upstream-private-canary" } },
                spec = new { replicas = app == "backend" ? 0 : 1 }, status = new { observedGeneration = 12,
                    replicas = app == "api" ? (int?)1 : null, conditions = new[] {
                        new { type = "Available", status = "True", reason = "MinimumReplicasAvailable" },
                        new { type = "Progressing", status = "True", reason = "NewReplicaSetAvailable" } } }
            }) });
        var api = new StubHandler { Route = path => path.Contains("endpointslices") ?
            """{"metadata":{"resourceVersion":"402252"},"items":[{"metadata":{"name":"backend-abcde","namespace":"incident-lab","uid":"f2268a74-88fd-4a0f-b4bb-a50de960bd2c","resourceVersion":"402245"},"addressType":"IPv4","endpoints":null}]}""" :
            path.Contains("/services/") ?
            """{"metadata":{"name":"backend","namespace":"incident-lab","uid":"99083818-a243-4f5d-92f9-e39c05b44158","resourceVersion":"402245","labels":{"app":"backend"}},"spec":{"selector":{"app":"backend"},"ports":[{"name":"http","port":8080,"targetPort":8080}]}}""" :
            path.EndsWith("/deployments/backend", StringComparison.Ordinal) ?
            """{"metadata":{"name":"backend","namespace":"incident-lab","resourceVersion":"402231"},"spec":{"replicas":0,"template":{"spec":{"containers":[{"name":"backend"}]}}}}""" :
            deployments };
        using var kubernetes = new Kubernetes(new KubernetesClientConfiguration { Host = "https://fixture.invalid" },
            new ResponseLimit(), api);
        using var probes = new HttpClient(new StubHandler());
        var session = new EvidenceSession(directory, new KubernetesEvidence(kubernetes, probes));
        var transport = new Transport((attempt, ctx) =>
        {
            if (attempt == 1)
            {
                Tool third = export ? new Deployment("backend", Section: "containers") : new Service("backend");
                return (Json(Inspect(Inventory, Tool(new Endpoints("backend")), Tool(third))), "stop");
            }
            Check(ctx.GetProperty("views").GetArrayLength() == 3,"Free profile lost a batch member");
            var views = ctx.GetProperty("views");
            if (export)
            {
                var details = views[2];
                Check(details.GetProperty("viewId").GetString()!.EndsWith("/1", StringComparison.Ordinal) &&
                    details.GetProperty("rows")[0].GetProperty("name").GetString() == "backend", "Container fixture boundary");
            }
            var view = views[0];
            var row = view.GetProperty("rows")[1];
            Check(view.GetProperty("status").GetString() == "Success" && row.GetProperty("desired").GetInt32() == 0 &&
                row.GetProperty("actual").ValueKind == JsonValueKind.Null, "Deployment projection changed");
            var candidate = Diagnose(view.GetProperty("viewId").GetString()!);
            var entity = candidate.Diagnosis!.RootCauseEntity with { Uid = row.GetProperty("identity").GetProperty("uid").GetString() };
            return (Json(candidate with { Diagnosis = candidate.Diagnosis with { RootCauseEntity = entity } }), "stop");
        }, Groq.Primary, 200);
        using var http = new HttpClient(transport);
        var result = await new Investigation(session, new Groq(http, Groq.Primary), 4500).Run(Input, default);
        Check(result.Outcome == "Diagnosed" && result.RootCauseEntity?.Uid == uid && api.Calls == 3 &&
            api.Last!.Contains(export ? "/namespaces/incident-lab/deployments/backend" : "/namespaces/incident-lab/services/backend")
            && transport.Calls == 2, "Typed evidence round trip");
        var lastRequest = File.ReadLines(Path.Combine(directory, session.Id + ".jsonl"))
            .Select(l => JsonDocument.Parse(l).RootElement)
            .Last(r => r.TryGetProperty("type", out var t) && t.GetString() == "request");
        var oldEstimate = 64 + (Encoding.UTF8.GetByteCount(lastRequest.GetProperty("body").GetString()!) + 1) / 2;
        var estimate = lastRequest.GetProperty("estimate").GetInt32();
        Check(estimate <= 4500 && (export || oldEstimate > 4500), "Free-profile representative boundary");
        Console.Error.WriteLine($"Free-profile three-tool request: old {oldEstimate}, current {estimate} estimated input tokens.");
        Check(!File.ReadAllText(Path.Combine(directory, $"{session.Id}.jsonl")).Contains("upstream-private-canary"),
            "Unapproved Kubernetes annotation entered the journal or model prompt");
        if (export)
            Console.WriteLine(Json(new { incident = Input, result,
                journal = Convert.ToBase64String(File.ReadAllBytes(Path.Combine(directory, session.Id + ".jsonl"))) }));
    }

    private sealed class CollectorFault : IEvidenceSource
    {
        public Task<Collection> Read(Tool tool, string? cursor, EventSubjects subjects, CancellationToken token) =>
            tool is Service ? throw new InvalidOperationException("sensitive exception detail") :
                Task.FromResult(new Collection(["ok"]));
    }

    private sealed class FullOverview : IEvidenceSource
    {
        public Task<Collection> Read(Tool tool, string? continuation, EventSubjects subjects, CancellationToken token)
        {
            // 64 fragments at the individual row bound exhaust the 250 KiB store limit.
            var overview = new Dictionary<string, string>();
            for (int i = 0; i < 64; i++)
            {
                var name = $"field{i:D2}";
                var overhead = Json(new { row = 0, path = "/" + name, value = "" }).Length;
                overview.Add(name, new string('a', 4000 - overhead));
            }
            return Task.FromResult(new Collection([overview, new { name = "backend" }]));
        }
    }

    private static async Task ReviewFailures(string directory)
    {
        var session = new EvidenceSession(directory, new CollectorFault());
        var provider = new Transport((_,_) => (Json(Inspect(Inventory,Tool(new Service("backend")),Inventory)), "stop"),
            Groq.Primary, 200);
        using var client = new HttpClient(provider);
        var failed = await new Investigation(session,new Groq(client,Groq.Primary),4500).Run(Input,default);
        Check(failed is { Outcome: "ExecutionFailed", TraceComplete: false, AdmittedTools: 3, StartedTools: 2,
            RecordedTools: 1 }, "Partial execution counters or trace completeness");
        var log = File.ReadAllLines(Path.Combine(directory, session.Id + ".jsonl")).Select(l => JsonDocument.Parse(l).RootElement).ToArray();
        Check(log.Count(r => r.TryGetProperty("execution", out _)) == 1 &&
            log.Count(r => r.TryGetProperty("type", out var t) && t.GetString() == "toolStart") == 2 &&
            log[^1].GetProperty("executedTools").GetInt32() == 2, "Partial execution journal linkage");

        var uid = Guid.NewGuid().ToString();
        var name = "api-ab-cd";
        var row = JsonSerializer.SerializeToElement(new { identity = new { name, uid, app = "api" } });
        var execution = new ToolExecution(Guid.NewGuid(),new Pods(),DateTimeOffset.UtcNow,DateTimeOffset.UtcNow,1);
        var view = new EvidenceView(session.Id,Guid.NewGuid(),"view",execution.CallId,new Pods(),"incident-lab",
            execution.Started,execution.Ended,1,"Success",null,null,null,null,new(),execution,1,null,[row]);
        foreach (var bad in new Tool[] { new Probe("backend-pod","ready",name,uid), new Logs(name,uid,"backend") })
        {
            try { Inspect(Inventory,Tool(bad)).Validate([view]); }
            catch (DecisionFailure e) when (e.Code == "PodWorkloadMismatch") { continue; }
            throw new Exception("Known Pod contradiction accepted");
        }
        Check(Inspect(Inventory,Tool(new Logs(name,uid,"api"))).Validate([view]).Length == 2,"Valid Pod target rejected");
        var wire = new StubHandler { Body = """{"model":"qwen/qwen3.8-27b","id":"chatcmpl-fixture","x_groq":{"id":"req_fixture"},"choices":[{"finish_reason":"stop","message":{"role":"assistant","content":"{}","tool_calls":[]}}],"usage":{"prompt_tokens":10,"completion_tokens":5,"total_tokens":15,"prompt_tokens_details":{"cached_tokens":11},"completion_tokens_details":{"reasoning_tokens":6}}}""" };
        using var http = new HttpClient(wire);
        var reply = await new Groq(http,Groq.Alternative).Send("{}",default);
        Check(reply.Usage is { Inconsistent:true, Cached:11, Reasoning:6 } && reply.Content == "{}" &&
            reply.CompletionId == "chatcmpl-fixture" && reply.RequestId == "req_fixture","Usage or provider identity");
        Check(InvestigationCli.ValidateSmoke(reply with {Content = Json(Abstain)}) == (true,"Passed","Abstain") &&
            InvestigationCli.ValidateSmoke(reply with {Content = Json(Inspect(Inventory))}) == (false,"UnexpectedIntent","Investigate") &&
            InvestigationCli.ValidateSmoke(reply).Validation == "DecisionSchemaMismatch" &&
            InvestigationCli.ValidateSmoke(reply with { Content = "{" }).Validation == "MalformedDecisionJson" &&
            InvestigationCli.ValidateSmoke(reply with { Finish = "model_mismatch" }).Validation == "UnexpectedModel" &&
            InvestigationCli.ValidateSmoke(reply with { Status = 429 }).Validation == "ProviderHttpError", "Smoke diagnostics");
        Check(!new Usage(10,5,15,10,5).Inconsistent && !new Usage().Inconsistent, "Valid or missing usage marked inconsistent");
    }

    internal static async Task Run(string directory)
    {
        var fullOverview = new EvidenceSession(directory, new FullOverview());
        var detail = (await fullOverview.Execute([new Deployment("backend", Section: "containers")],
            default, requireKnownEventSubject: true)).Single();
        Check(detail.TotalStoredRows == 64 && detail.Status == "Partial" && detail.Rows.Count == 1
            && detail.ViewId.EndsWith("/0", StringComparison.Ordinal), "Omitted container detail must retain the overview");
        await SmokeReceipts();
        await ReviewFailures(directory);
        ToolArgumentSchema();
        await ToolArgumentCorrections(directory);
        await TypedEvidenceRoundTrip(directory);
        async Task Test(Func<int,JsonElement,(string,string)> steps, string outcome, int calls, int reads,
            string model = Groq.Primary, int status = 200, CancellationTokenSource? stop = null, int? reportedInput = 1100, int? reportedOutput = 600, string? reason = null)
        {
            var transport = new Transport(steps, model, status, stop == null ? null : stop.Cancel, reportedInput, reportedOutput);
            using var http = new HttpClient(transport);
            var source = new FakeSource();
            var session = new EvidenceSession(directory,source);
            var result = await new Investigation(session,new Groq(http,model),4500).Run(Input,stop?.Token ?? default);
            var journal = File.ReadAllText(Path.Combine(directory,$"{session.Id}.jsonl"));
            Check(result.Outcome == outcome && result.TraceComplete && transport.Calls == calls && source.Calls == reads,
                $"Expected {outcome}/{calls}/{reads}, got {result.Outcome}/{result.TerminationReason}/{transport.Calls}/{source.Calls}: {journal[^Math.Min(600,journal.Length)..]}");
            if (outcome == "InvalidModelResponse")
                Check(File.ReadLines(Path.Combine(directory, session.Id + ".jsonl"))
                    .Select(line => JsonDocument.Parse(line).RootElement)
                    .Count(r => r.TryGetProperty("type", out var type) && type.GetString() == "rejected"
                        && !string.IsNullOrWhiteSpace(r.GetProperty("reason").GetString())) == 2, "Missing rejection reasons");
            if (reason != null) Check(result.TerminationReason == reason, "Incorrect termination: " + result.TerminationReason);
            Check(!journal.Contains("private-reasoning-canary"), "Private reasoning persisted");
            if (outcome == "Diagnosed") Check(journal.Contains("\"reasoning\":540") && journal.Contains("\"cached\":null"),
                "Missing vs measured token breakdown lost");
        }
        foreach (var model in new[] { Groq.Primary, Groq.Alternative })
            await Test((i,ctx) => (Json(i == 1 ? Inspect(Inventory) :
                Diagnose(ctx.GetProperty("views")[0].GetProperty("viewId").GetString()!)), "stop"),"Diagnosed",2,1,model);
        foreach (var invalid in new[] { "{}", Json(Inspect(Inventory,Tool(new Service("api")))).Replace("get_service","get_secret"),
            Json(Inspect(Inventory, Tool(new Service("other")))),
            Json(Inspect(Inventory,Tool(new Events(Guid.NewGuid().ToString())))),
            Json(Inspect(Inventory,Tool(new History(Guid.NewGuid())))),
            Json(Diagnose("unexposed-view")),Json(Abstain).Replace("\"intent\":","\"intent\":\"Investigate\",\"intent\":"),
            Json(Abstain with { ToolRequests = [Inventory] }) })
            await Test((_,_) => (invalid,"stop"), "InvalidModelResponse",2,0);
        await Test((i,_) => (Json(i == 1 ? Inspect(Inventory) : Abstain), i == 1 ? "length" : "stop"),"Inconclusive",2,0);
        foreach (var status in new[] {400,401,403,429,503}) await Test((_,_) => ("",""),"ProviderFailed",1,0,status:status);
        using var stop = new CancellationTokenSource();
        await Test((_,_) => (Json(Inspect(Inventory)),"stop"), "Cancelled",1,0,stop:stop);
        await Test((_,_) => (Json(Inspect(Inventory)), "stop"), "BudgetExceeded", 1, 0,
            reportedInput: 61000, reason: "ReportedTokenOverrun");
        await Test((_,_) => (Json(Inspect(Inventory)), "stop"), "BudgetExceeded", 1, 0,
            reportedOutput: 2001, reason: "ReportedCompletionOverrun");
        await Test((_,_) => (Json(Inspect(Inventory)), "stop"), "BudgetExceeded", 8, 8, Groq.Alternative,
            reportedOutput: null, reason: "TokenBudgetExhausted");
        await Test((i,ctx) =>
        {
            if (i == 1) return (Json(Inspect(Inventory, Tool(new Deployment("api")))), "stop");
            var views = ctx.GetProperty("views");
            Check(views[0].GetProperty("status").GetString() == "Success" &&
                views[1].GetProperty("status").GetString() == "Timeout", "Partial batch lost per-tool outcomes");
            return (Json(Abstain), "stop");
        }, "Inconclusive", 2, 2, Groq.Alternative);
        var failedStorage = Path.Combine(directory, "not-a-directory");
        File.WriteAllText(failedStorage, "fixture");
        using var unused = new HttpClient(new Transport((_,_) => throw new Exception(), Groq.Primary, 200));
        var failed = await new Investigation(new(failedStorage, new FakeSource()), new(unused, Groq.Primary), 4500).Run(Input, default);
        Check(!failed.TraceComplete && failed.TerminationReason == "ArtifactsUnavailable", "Persistence failure");
        var transport = new StubHandler();
        using var boundary = new HttpClient(new ResponseLimit { InnerHandler = transport });
        var budget = new OperationBudget();
        for (int i=0;i<60;i++) budget.Consume();
        OperationBudget.Current.Value = budget;
        OperationCounts.Current.Value = new();
        try
        {
            await boundary.GetAsync("https://fixture.invalid");
            throw new Exception("Underlying operation limit exceeded");
        }
        catch (InvestigationLimit) { Check(transport.Calls == 0, "Over-budget request reached the wire"); }
        finally { OperationBudget.Current.Value = null; OperationCounts.Current.Value = null; }
    }

    private static async Task ToolArgumentCorrections(string directory)
    {
        const string privateValue = "private-argument-canary";
        var invalid = Inspect(Inventory, Tool(new Deployment(privateValue, "default")),
            Tool(new Probe("api", "ready", privateValue, privateValue)));
        foreach (var model in new[] { Groq.Primary, Groq.Alternative })
        {
            var source = new FakeSource();
            var session = new EvidenceSession(directory, source);
            var transport = new Transport((attempt, context) =>
            {
                if (attempt == 1) return (Json(invalid), "stop");
                if (attempt == 2)
                {
                    Check(source.Calls == 0 && context.GetProperty("views").GetArrayLength() == 0 &&
                        context.GetProperty("iteration").GetInt32() == 1, "Rejected batch executed or advanced iteration");
                    var feedback = context.GetProperty("feedback").GetString()!;
                    Check(feedback.Contains("toolRequests[1].request.name") && feedback.Contains("api or backend") &&
                        feedback.Contains("toolRequests[1].request.section") && feedback.Contains("overview or containers") &&
                        feedback.Contains("toolRequests[2].request.name") && feedback.Contains("toolRequests[2].request.uid") &&
                        !feedback.Contains(privateValue), "Correction lacks sanitized argument conditions");
                    return (Json(Inspect(Inventory)), "stop");
                }
                Check(context.GetProperty("feedback").ValueKind == JsonValueKind.Null &&
                    context.GetProperty("iteration").GetInt32() == 2, "Correction leaked into the next iteration");
                return (Json(Diagnose(context.GetProperty("views")[0].GetProperty("viewId").GetString()!)), "stop");
            }, model, 200);
            using var client = new HttpClient(transport);
            var result = await new Investigation(session, new Groq(client, model), 4500).Run(Input, default);
            Check(result.Outcome == "Diagnosed" && source.Calls == 1 && transport.Calls == 3,
                "Corrected batch did not produce evidence");
            var journal = File.ReadAllText(Path.Combine(directory, session.Id + ".jsonl"));
            var rejection = journal.Split('\n', StringSplitOptions.RemoveEmptyEntries)
                .Select(line => JsonSerializer.Deserialize<JsonElement>(line))
                .Single(r => r.TryGetProperty("type", out var type) && type.GetString() == "rejected");
            Check(rejection.GetProperty("reason").GetString() == "ToolArguments" &&
                rejection.GetProperty("argumentErrors").EnumerateArray().Select(e =>
                    (e.GetProperty("requestIndex").GetInt32(), e.GetProperty("tool").GetString(),
                     e.GetProperty("field").GetString())).SequenceEqual(
                        [(1, "get_deployment", "name"), (1, "get_deployment", "section"),
                         (2, "probe_http", "name"), (2, "probe_http", "uid")]) &&
                !journal.Contains(privateValue) && !journal.Contains("private-reasoning-canary"),
                "Rejection journal lacks bounded argument diagnostics or retained private data");
        }
    }

    private static async Task SmokeReceipts()
    {
        async Task<JsonElement> RunSmoke(Func<HttpClient> connect, int expectedExit)
        {
            using var output = new StringWriter();
            var exit = await InvestigationCli.Smoke(Groq.Primary, connect, output);
            var receipt = JsonSerializer.Deserialize<JsonElement>(output.ToString());
            Check(exit == expectedExit && receipt.GetProperty("exitStatus").GetInt32() == exit &&
                !output.ToString().Contains("private-canary"), "Sanitized smoke receipt");
            return receipt;
        }

        var missing = await RunSmoke(() => throw new FileNotFoundException("private-canary"), 1);
        Check(missing.GetProperty("stage").GetString() == "credential" &&
            missing.GetProperty("failure").GetString() == "CredentialFileMissing", "Credential failure stage");
        var dns = await RunSmoke(() => new HttpClient(new StubHandler
        {
            Respond = _ => throw new HttpRequestException(HttpRequestError.NameResolutionError, "private-canary")
        }), 1);
        Check(dns.GetProperty("stage").GetString() == "providerRequest" &&
            dns.GetProperty("failure").GetString() == "NameResolutionError", "Provider failure stage");
        var initialization = await RunSmoke(() => throw new TypeInitializationException("fixture", new Exception("private-canary")), 1);
        Check(initialization.GetProperty("failure").GetString() == "TypeInitializationFailed", "Initialization diagnostics");
        var envelope = await RunSmoke(() => new HttpClient(new StubHandler { Body = "private-canary" }), 1);
        Check(envelope.GetProperty("status").GetInt32() == 200 &&
            envelope.GetProperty("validation").GetString() == "MalformedProviderEnvelope", "Provider envelope diagnostics");

        foreach (var tokens in new[] { 2000, 2001 })
        {
            var valid = tokens == 2000;
            var body = Json(new { model = Groq.Primary,
                choices = new[] { new { finish_reason = "stop", message = new { role = "assistant", content = Json(Abstain) } } },
                usage = new { prompt_tokens = 20, completion_tokens = tokens, total_tokens = 20 + tokens } });
            var receipt = await RunSmoke(() => new HttpClient(new StubHandler { Body = body }), valid ? 0 : 1);
            Check(receipt.GetProperty("validDecision").GetBoolean() &&
                receipt.GetProperty("usageValidation").GetString() == (valid ? "Passed" : "CompletionLimitExceeded"),
                "Smoke completion cap");
        }
        foreach (var (message, finish, reason) in new[]
        {
            (new { role = "assistant", content = (string?)null, refusal = (string?)null }, "stop", "MissingDecisionContent"),
            (new { role = "assistant", content = (string?)null, refusal = (string?)"private-canary" }, "stop", "ProviderRefusal"),
            (new { role = "assistant", content = (string?)"{", refusal = (string?)null }, "length", "Truncated")
        })
        {
            var body = Json(new { model = Groq.Primary, choices = new[] { new { finish_reason = finish, message } } });
            var receipt = await RunSmoke(() => new HttpClient(new StubHandler { Body = body }), 1);
            Check(receipt.GetProperty("validation").GetString() == reason, "Distinct provider rejection");
        }
    }
}
