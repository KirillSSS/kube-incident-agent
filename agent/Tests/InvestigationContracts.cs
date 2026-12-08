using System.Net;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;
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

    private static string Wrap(string content) => "{\"decision\":" + content + "}";

    private static void Check(bool ok, string description)
    { if (!ok) throw new Exception(description); }

    private sealed class Transport(Func<int,JsonElement,(string content,string finish)> reply, string model,
        int status, Action? after = null, int? reportedInput = 1100, int? reportedOutput = 600,
        Func<int, HttpResponseMessage?>? overrideResponse = null) : HttpMessageHandler
    {
        public int Calls;
        protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken token)
        {
            var body = JsonDocument.Parse(await request.Content!.ReadAsByteArrayAsync(token)).RootElement;
            var strict = model == ChatCompletions.Primary;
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
            if (overrideResponse?.Invoke(Calls) is { } response) return response;
            var completion = new { model, choices = new[] { new { index = 0, finish_reason = finish,
                message = new { role = "assistant", content = Wrap(content), reasoning = "private-reasoning-canary" } } },
                usage = new { prompt_tokens = reportedInput, completion_tokens = reportedOutput, total_tokens = 1700,
                    completion_tokens_details = new { reasoning_tokens = 540 } } };
            return new((HttpStatusCode)status) { Content = new StringContent(Json(completion),Encoding.UTF8,"application/json") };
        }
    }

    private static HttpResponseMessage GenerationFailure(string? generation, string code = "json_validate_failed",
        string type = "invalid_request_error", string message = "private-provider-canary", object? usage = null)
    {
        var response = new HttpResponseMessage(HttpStatusCode.BadRequest)
        {
            Content = new StringContent(Json(new { error = new { type, code, message, failed_generation = generation }, usage }))
        };
        response.Headers.Add("x-request-id", "req_generation_fixture");
        return response;
    }

    // Groq strict mode requires a closed object with every property required at every nesting level.
    internal static void VerifySchema(JsonElement node, bool sol = false)
    {
        if (node.ValueKind == JsonValueKind.Array) { foreach (var item in node.EnumerateArray()) VerifySchema(item, sol); }
        if (node.ValueKind != JsonValueKind.Object) return;
        if (node.TryGetProperty("anyOf", out var branches))
        {
            Check(!node.TryGetProperty("type", out _), "Open polymorphic wrapper");
            foreach (var branch in branches.EnumerateArray())
            {
                if (sol && branch.GetProperty("type").GetString() is "integer" or "string") continue;
                Check(branch.GetProperty("type").GetString() == "object" &&
                    branch.GetProperty("properties").EnumerateObject().Any(p => p.Name is "tool" or "intent" &&
                        p.Value.GetProperty("enum").GetArrayLength() == 1),
                    "Untyped tool discriminator");
            }
        }
        if (node.TryGetProperty("properties", out var properties))
        {
            Check(!node.GetProperty("additionalProperties").GetBoolean() &&
                properties.EnumerateObject().Select(p => p.Name).ToHashSet()
                    .SetEquals(node.GetProperty("required").EnumerateArray().Select(p => p.GetString()!)), "Strict schema mismatch");
        }
        foreach (var p in node.EnumerateObject()) VerifySchema(p.Value, sol);
    }

    private static void DecisionMatrix()
    {
        using var http = new HttpClient(new StubHandler());
        using var strict = JsonDocument.Parse(new ChatCompletions(http, ChatCompletions.Primary).Request("{}"));
        using var qwen = JsonDocument.Parse(new ChatCompletions(http, ChatCompletions.Alternative).Request("{}"));
        var schema = strict.RootElement.GetProperty("response_format").GetProperty("json_schema").GetProperty("schema");
        var qwenPrompt = qwen.RootElement.GetProperty("messages")[0].GetProperty("content").GetString()!;
        Check(qwenPrompt.Contains("only a decision field") && qwenPrompt.Contains("at least 1 limitation") &&
            qwenPrompt.Contains("Investigate requires 1-3") && !qwenPrompt.Contains("Arrays may be empty") &&
            qwen.RootElement.GetProperty("response_format").GetProperty("type").GetString() == "json_object", "Qwen variant contract");
        var qwenExample = qwenPrompt.Split('\n').Single(line => line.StartsWith("{\"decision\":", StringComparison.Ordinal));
        Check(Decision.Parse(qwenExample).Validate([]) is [Workloads { Cursor: null }], "Qwen envelope example");
        int acceptedCombinations = 0;
        var candidate = Diagnose("synthetic").Diagnosis! with { FactualClaims = [] };
        var strictPrompt = strict.RootElement.GetProperty("messages")[0].GetProperty("content").GetString()!;
        Check(strictPrompt.Contains("both decision.limitations and decision.diagnosis.limitations"),
            "Missing nested and enclosing Finalize requirements in GPT-OSS instructions");
        foreach (bool nested in new[] { false, true })
        {
            var envelope = System.Text.Json.Nodes.JsonNode.Parse(Wrap(Json(Diagnose("synthetic"))))!;
            var decision = envelope["decision"]!;
            (nested ? decision["diagnosis"]! : decision).AsObject().Remove("limitations");
            var incomplete = envelope.ToJsonString();
            using var invalid = JsonDocument.Parse(incomplete);
            Check(!MatchesSchema(schema, invalid.RootElement), "Strict schema accepted missing limitations");
            try { Decision.Parse(incomplete); throw new Exception("Parser accepted missing limitations"); }
            catch (DecisionFailure error) when (error.Rule ==
                (nested ? "$.decision.diagnosis.limitations is required." : "$.decision.limitations is required.")) { }
        }
        foreach (var intent in new[] { "Investigate", "Finalize", "Abstain", "private-intent-canary" })
        foreach (var count in new[] { 0, 1, 3, 4 })
        foreach (bool hasDiagnosis in new[] { false, true })
        foreach (bool limited in new[] { false, true })
        {
            var decision = new Decision(1, intent, Enumerable.Repeat(Inventory, count).ToArray(),
                hasDiagnosis ? candidate : null, limited ? ["Unknown"] : []);
            var expected = intent switch
            {
                "Investigate" => count is 1 or 3 && !hasDiagnosis,
                "Finalize" => count == 0 && hasDiagnosis,
                "Abstain" => count == 0 && !hasDiagnosis && limited,
                _ => false
            };
            var content = Wrap(Json(decision));
            using var wire = JsonDocument.Parse(content);
            Check(MatchesSchema(schema, wire.RootElement) == expected, "Generated strict schema variant mismatch");
            bool accepted = true;
            try { Decision.Parse(content).Validate([]); }
            catch (DecisionFailure error)
            {
                accepted = false;
                Check(error.Rule != null && !error.Rule.Contains("canary"), "Missing safe variant rule");
            }
            Check(accepted == expected, "Variant payload mismatch in matrix");
            if (accepted) acceptedCombinations++;
        }
        Check(acceptedCombinations == 7, "Unexpected number of valid decision variants");
        var flat = Json(Abstain);
        foreach (var malformed in new[] { flat, "{\"decision\":null}", "{\"extra\":0,\"decision\":" + flat + "}" })
        {
            using var invalidEnvelope = JsonDocument.Parse(malformed);
            Check(!MatchesSchema(schema, invalidEnvelope.RootElement), "Strict schema accepted an invalid envelope");
            try
            {
                Decision.Parse(malformed);
                throw new Exception("Parser accepted an invalid envelope");
            }
            catch (DecisionFailure error) when (error.Code == "DecisionSchemaMismatch") { }
        }
        void Reject(string content, string rule)
        {
            try { Decision.Parse(Wrap(content)).Validate([]); }
            catch (DecisionFailure error) when (error.Rule?.Contains(rule) == true && !error.Rule.Contains("canary")) { return; }
            throw new Exception("Missing rejection for " + rule);
        }
        Reject(Json(Inspect(Inventory)).Replace(",\"cursor\":null", ""), ".cursor is required. Tool: list_workloads.");
        var deploymentBatch = Json(Inspect(Inventory, Tool(new Deployment("backend", "overview"))));
        foreach (var extra in new[] { "cursor", "private-canary" })
            Reject(deploymentBatch.Replace("\"section\":\"overview\"", $"\"section\":\"overview\",\"{extra}\":null"),
                "toolRequests[1].request permits only tool, name, section. Tool: get_deployment.");
        Reject(Json(Inspect(Tool(new Probe("api", "item")))).Replace(",\"name\":null", ""),
            ".name is required. Tool: probe_http.");
        Reject(Json(Inspect(Inventory)).Replace("list_workloads", "private-canary"), ".tool");
        foreach (var version in new[] { 0, 2 })
        {
            var invalid = Json(Abstain with { SchemaVersion = version });
            using var invalidVersion = JsonDocument.Parse(Wrap(invalid));
            Check(MatchesSchema(schema, invalidVersion.RootElement), "Expected local version validation");
            Reject(invalid, "schemaVersion");
        }
        Reject(Json(Abstain with { Limitations = [new string('x', 801)] }), "limitations");
        foreach (var (bad, rule) in new (Candidate, string)[]
        {
            (candidate with { ObservedSymptom = "" }, "observedSymptom"),
            (candidate with { FaultCategory = "private-canary" }, "faultCategory"),
            (candidate with { RootCauseEntity = candidate.RootCauseEntity with { Namespace = "other" } }, "rootCauseEntity"),
            (candidate with { FactualClaims = [new("ok", ["private-canary"])] }, "viewId"),
            (candidate with { AlternativeHypotheses = Enumerable.Repeat("x", 13).ToArray() }, "alternativeHypotheses"),
            (candidate with { FactualClaims = Enumerable.Repeat(new Claim("ok", []), 17).ToArray() }, "factualClaims")
        }) Reject(Json(new Decision(1, "Finalize", [], bad, [])), rule);
    }

    // Evaluate the vocabulary emitted by the actual response_format schema.
    private static bool MatchesSchema(JsonElement schema, JsonElement value)
    {
        foreach (var keyword in schema.EnumerateObject())
        {
            bool valid = keyword.Name switch
            {
                "type" => keyword.Value.ValueKind == JsonValueKind.Array
                    ? keyword.Value.EnumerateArray().Any(t => MatchesType(t, value))
                    : MatchesType(keyword.Value, value),
                "enum" => keyword.Value.EnumerateArray().Any(item => JsonElement.DeepEquals(item, value)),
                "anyOf" => keyword.Value.EnumerateArray().Any(branch => MatchesSchema(branch, value)),
                "properties" => value.ValueKind != JsonValueKind.Object || keyword.Value.EnumerateObject()
                    .All(p => !value.TryGetProperty(p.Name, out var item) || MatchesSchema(p.Value, item)),
                "required" => value.ValueKind != JsonValueKind.Object || keyword.Value.EnumerateArray()
                    .All(p => value.TryGetProperty(p.GetString()!, out _)),
                "additionalProperties" => value.ValueKind != JsonValueKind.Object || keyword.Value.GetBoolean() ||
                    value.EnumerateObject().All(p => schema.GetProperty("properties").TryGetProperty(p.Name, out _)),
                "items" => value.ValueKind != JsonValueKind.Array ||
                    value.EnumerateArray().All(item => MatchesSchema(keyword.Value, item)),
                "minItems" => value.ValueKind != JsonValueKind.Array || value.GetArrayLength() >= keyword.Value.GetInt32(),
                "maxItems" => value.ValueKind != JsonValueKind.Array || value.GetArrayLength() <= keyword.Value.GetInt32(),
                "minimum" => value.ValueKind != JsonValueKind.Number || value.GetDouble() >= keyword.Value.GetDouble(),
                "maximum" => value.ValueKind != JsonValueKind.Number || value.GetDouble() <= keyword.Value.GetDouble(),
                _ => throw new Exception($"Unsupported test schema keyword {keyword.Name}")
            };
            if (!valid) return false;
        }
        return true;
    }

    private static bool MatchesType(JsonElement type, JsonElement value) => type.GetString() switch
    {
        "integer" => value.ValueKind == JsonValueKind.Number && double.IsInteger(value.GetDouble()),
        "boolean" => value.ValueKind is JsonValueKind.True or JsonValueKind.False,
        var name => string.Equals(name, value.ValueKind.ToString(), StringComparison.OrdinalIgnoreCase)
    };

    private static void ToolArgumentSchema()
    {
        using var client = new HttpClient(new StubHandler());
        using var request = JsonDocument.Parse(new ChatCompletions(client, ChatCompletions.Primary).Request("Synthetic tool contract"));
        var schema = request.RootElement.GetProperty("response_format").GetProperty("json_schema").GetProperty("schema");
        var intents = schema.GetProperty("properties").GetProperty("decision").GetProperty("anyOf")
            .EnumerateArray().Select(b => b.GetProperty("properties")).ToArray();
        Check(intents.Select(f => f.GetProperty("intent").GetProperty("enum")[0].GetString())
            .SequenceEqual(["Investigate", "Finalize", "Abstain"]), "Wire intent domain");
        Check(intents.All(f => f.EnumerateObject()
            .Where(p => p.Value.TryGetProperty("enum", out var choices) && choices.GetArrayLength() == 1)
            .Select(p => p.Name).SequenceEqual(["intent"])), "Groq requires one decision discriminator");
        using var integer = JsonDocument.Parse("""{"type":"integer"}""");
        Check(intents.All(f => JsonElement.DeepEquals(f.GetProperty("schemaVersion"), integer.RootElement)),
            "Groq version must not be a discriminator");
        var branches = intents[0].GetProperty("toolRequests").GetProperty("items")
            .GetProperty("properties").GetProperty("request").GetProperty("anyOf").EnumerateArray()
            .Select(b => b.GetProperty("properties"))
            .ToDictionary(p => p.GetProperty("tool").GetProperty("enum")[0].GetString()!);
        using var qwen = JsonDocument.Parse(new ChatCompletions(client, ChatCompletions.Alternative).Request("{}"));
        var lines = qwen.RootElement.GetProperty("messages")[0].GetProperty("content").GetString()!.Split('\n');
        foreach (var (tool, properties) in branches)
        {
            var line = lines.Single(l => l.StartsWith(tool + " ", StringComparison.Ordinal));
            Check(line.Split(' ').Skip(1).ToHashSet().SetEquals(properties.EnumerateObject()
                .Select(p => p.Name).Where(name => name != "tool")), $"Required Qwen arguments for {tool}");
        }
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
            if (export && attempt == 3)
                Check(ctx.GetProperty("feedback").GetString()!.Contains("sole top-level decision field"), "Fixture correction");
            var candidate = Diagnose(view.GetProperty("viewId").GetString()!);
            var entity = candidate.Diagnosis!.RootCauseEntity with { Uid = row.GetProperty("identity").GetProperty("uid").GetString() };
            return (Json(candidate with { Diagnosis = candidate.Diagnosis with { RootCauseEntity = entity } }), "stop");
        }, ChatCompletions.Primary, 200, overrideResponse: attempt => export && attempt == 2
            ? GenerationFailure(Json(Abstain), usage: new { prompt_tokens = 1400 }) : null);
        using var http = new HttpClient(transport);
        var result = await new Investigation(session, new ChatCompletions(http, ChatCompletions.Primary), 4500).Run(Input, default);
        Check(result.Outcome == "Diagnosed" && result.RootCauseEntity?.Uid == uid && api.Calls == 3 &&
            api.Last!.Contains(export ? "/namespaces/incident-lab/deployments/backend" : "/namespaces/incident-lab/services/backend")
            && transport.Calls == (export ? 3 : 2), $"Typed evidence round trip: {result.TerminationReason}, {transport.Calls} calls");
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
            ChatCompletions.Primary, 200);
        using var client = new HttpClient(provider);
        var failed = await new Investigation(session,new ChatCompletions(client,ChatCompletions.Primary),4500).Run(Input,default);
        Check(failed is { Outcome: "ExecutionFailed", TraceComplete: false, AdmittedTools: 3, StartedTools: 2,
            RecordedTools: 1 }, "Partial execution counters or trace completeness");
        var log = File.ReadAllLines(Path.Combine(directory, session.Id + ".jsonl")).Select(l => JsonDocument.Parse(l).RootElement).ToArray();
        Check(log.Count(r => r.TryGetProperty("execution", out _)) == 1 &&
            log.Count(r => r.TryGetProperty("type", out var t) && t.GetString() == "toolStart") == 2 &&
            log[^1].GetProperty("executedTools").GetInt32() == 2, "Partial execution journal linkage");

        var uid = Guid.NewGuid().ToString();
        var name = "api-ab-cd";
        var row = JsonSerializer.SerializeToElement(new { identity = new { name, uid, app = "api", namespaceProperty = "incident-lab" } });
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
        Check(Inspect(Tool(new Pod(name))).Validate([view]).Length == 1, "Exposed Pod name rejected");
        foreach (var (request, tool, fields) in new (Tool, string, string)[]
        {
            (new Pod(name), "get_pod", "name"),
            (new Events(uid), "get_events", "podUid"),
            (new Logs(name, uid, "api"), "get_container_logs", "name and uid"),
            (new Probe("backend-pod", "ready", "backend-ab-cd", uid), "probe_http", "name and uid")
        })
        foreach (var evidence in new EvidenceView[][] { [], [view with { Source = new Service("api") }] })
        {
            try { Inspect(Inventory, Tool(request)).Validate(evidence); }
            catch (DecisionFailure error) when (error.Code == "UnseenPodIdentity")
            {
                Check(error.Rule!.Contains($"{tool} toolRequests[1].request fields {fields}: No Pod identity") &&
                    !error.Rule.Contains(name) && !error.Rule.Contains(uid) && !error.Rule.Contains("backend-ab-cd"),
                    "Unseen Pod rejection lost tool or field attribution, or disclosed a rejected identity");
                continue;
            }
            throw new Exception("Unobserved well-formed Pod target passed");
        }
        try
        {
            Inspect(Tool(new Logs(name, Guid.NewGuid().ToString(), "api"))).Validate([view]);
            throw new Exception("Log target accepted with an exposed name and a different UID");
        }
        catch (DecisionFailure error) when (error.Code == "UnseenPodIdentity")
        {
            Check(error.Rule!.Contains("get_container_logs toolRequests[0].request fields name and uid: Copy the matching exposed Pod identity"),
                "Unseen Pod pair should require a matching exposed identity");
        }
        var wire = new StubHandler { Body = """{"model":"qwen/qwen3.8-27b","id":"chatcmpl-fixture","x_groq":{"id":"req_fixture"},"choices":[{"finish_reason":"stop","message":{"role":"assistant","content":"{}","tool_calls":[]}}],"usage":{"prompt_tokens":10,"completion_tokens":5,"total_tokens":15,"prompt_tokens_details":{"cached_tokens":11},"completion_tokens_details":{"reasoning_tokens":6}}}""" };
        using var http = new HttpClient(wire);
        var reply = await new ChatCompletions(http,ChatCompletions.Alternative).Send("{}",default);
        Check(reply.Usage is { Inconsistent:true, Cached:11, Reasoning:6 } && reply.Content == "{}" &&
            reply.CompletionId == "chatcmpl-fixture" && reply.RequestId == "req_fixture","Usage or provider identity");
        Check(InvestigationCli.ValidateSmoke(reply with {Content = Wrap(Json(Abstain))}) == (true,"Passed","Abstain") &&
            InvestigationCli.ValidateSmoke(reply with {Content = Wrap(Json(Inspect(Inventory)))}) == (false,"UnexpectedIntent","Investigate") &&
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
        DecisionMatrix();
        ToolArgumentSchema();
        await ToolArgumentCorrections(directory);
        await CorrectionContextLimit(directory);
        await GroundedRecovery(directory);
        await ProviderGenerationRecovery(directory);
        await PaidContextLimit(directory);
        await TypedEvidenceRoundTrip(directory);
        async Task Test(Func<int,JsonElement,(string,string)> steps, string outcome, int calls, int reads,
            string model = ChatCompletions.Primary, int status = 200, CancellationTokenSource? stop = null, int? reportedInput = 1100, int? reportedOutput = 600, string? reason = null)
        {
            var transport = new Transport(steps, model, status, stop == null ? null : stop.Cancel, reportedInput, reportedOutput);
            using var http = new HttpClient(transport);
            var source = new FakeSource();
            var session = new EvidenceSession(directory,source);
            var result = await new Investigation(session,new ChatCompletions(http,model),4500).Run(Input,stop?.Token ?? default);
            var journal = File.ReadAllText(Path.Combine(directory,$"{session.Id}.jsonl"));
            Check(result.Outcome == outcome && result.TraceComplete && transport.Calls == calls && source.Calls == reads,
                $"Expected {outcome}/{calls}/{reads}, got {result.Outcome}/{result.TerminationReason}/{transport.Calls}/{source.Calls}: {journal[^Math.Min(600,journal.Length)..]}");
            if (outcome == "InvalidModelResponse")
                Check(File.ReadLines(Path.Combine(directory, session.Id + ".jsonl"))
                    .Select(line => JsonDocument.Parse(line).RootElement)
                    .Count(r => r.TryGetProperty("type", out var type) && type.GetString() == "rejected"
                        && !string.IsNullOrWhiteSpace(r.GetProperty("reason").GetString())) == calls - reads, "Missing rejection reasons");
            if (reason != null) Check(result.TerminationReason == reason, "Incorrect termination: " + result.TerminationReason);
            Check(!journal.Contains("private-reasoning-canary"), "Private reasoning persisted");
            if (outcome == "Diagnosed") Check(journal.Contains("\"reasoning\":540") && journal.Contains("\"cached\":null"),
                "Missing vs measured token breakdown lost");
        }
        foreach (var model in new[] { ChatCompletions.Primary, ChatCompletions.Alternative })
            await Test((i,ctx) => (Json(i == 1 ? Inspect(Inventory) :
                Diagnose(ctx.GetProperty("views")[0].GetProperty("viewId").GetString()!)), "stop"),"Diagnosed",2,1,model);
        foreach (var model in new[] { ChatCompletions.Primary, ChatCompletions.Alternative })
        {
            await Test((attempt, ctx) =>
            {
                if (attempt == 1) return (Json(Inspect(Inventory)), "stop");
                if (attempt == 2) return (Json(Diagnose("private-citation-canary")), "stop");
                var feedback = ctx.GetProperty("feedback").GetString()!;
                Check(feedback.Contains("factualClaims[0].evidenceViews[0]") && !feedback.Contains("private-citation-canary"),
                    "Correction must identify the invalid citation without echoing it");
                return (Json(Diagnose(ctx.GetProperty("views")[0].GetProperty("viewId").GetString()!)), "stop");
            }, "Diagnosed", 3, 1, model);
            await Test((attempt, ctx) =>
            {
                if (attempt == 1) return ("{}", "length");
                Check(ctx.GetProperty("feedback").GetString()!.Contains("Completion limit"), "Truncation feedback");
                return (Json(Abstain), "stop");
            }, "Inconclusive", 2, 0, model);
            await Test((_, _) => (Json(Abstain), "stop"), "Inconclusive", 1, 0, model);
            await Test((attempt, ctx) =>
            {
                if (attempt == 1) return (Json(Inspect(Inventory)), "stop");
                if (attempt == 2) return (Json(Abstain with { Intent = "Finalize" }), "stop");
                Check(ctx.GetProperty("feedback").GetString()!.Contains("Finalize requires"), "Missing payload correction");
                return (Json(Diagnose(ctx.GetProperty("views")[0].GetProperty("viewId").GetString()!)), "stop");
            }, "Diagnosed", 3, 1, model);
            await Test((attempt, _) => (Json(attempt % 2 == 1 ? Abstain with { Intent = "invalid" } : Inspect(Inventory)),
                "stop"), "InvalidModelResponse", 5, 2, model, reason: "CorrectionLimit");
            await Test((attempt, ctx) => (Json(attempt == 1 ? Abstain with { Intent = "private-intent-canary" } :
                ctx.GetProperty("feedback").GetString()!.Contains("Investigate, Finalize, Abstain") ? Abstain :
                throw new Exception("Missing intent correction")), "stop"), "Inconclusive", 2, 0, model);
        }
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
        await Test((_,_) => (Json(Inspect(Inventory)), "stop"), "BudgetExceeded", 8, 8, ChatCompletions.Alternative,
            reportedOutput: null, reason: "TokenBudgetExhausted");
        await Test((i,ctx) =>
        {
            if (i == 1) return (Json(Inspect(Inventory, Tool(new Deployment("api")))), "stop");
            var views = ctx.GetProperty("views");
            Check(views[0].GetProperty("status").GetString() == "Success" &&
                views[1].GetProperty("status").GetString() == "Timeout", "Partial batch lost per-tool outcomes");
            return (Json(Abstain), "stop");
        }, "Inconclusive", 2, 2, ChatCompletions.Alternative);
        var failedStorage = Path.Combine(directory, "not-a-directory");
        File.WriteAllText(failedStorage, "fixture");
        using var unused = new HttpClient(new Transport((_,_) => throw new Exception(), ChatCompletions.Primary, 200));
        var failed = await new Investigation(new(failedStorage, new FakeSource()), new(unused, ChatCompletions.Primary), 4500).Run(Input, default);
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

    private static async Task ProviderGenerationRecovery(string directory)
    {
        const string privateValue = "private-generation-canary";
        const string rule = "The decision fields are at the root. Place them inside the sole top-level decision field.";
        var bareDecision = Json(Inspect(new ToolRequest(privateValue, new Workloads())));
        foreach (var model in new[] { ChatCompletions.Primary, ChatCompletions.Alternative })
        {
            async Task<JsonElement[]> Trial(Func<int, JsonElement, Decision> decisions,
                Func<int, HttpResponseMessage?> failures, string outcome, string reason, int calls, int reads,
                CancellationToken token = default, bool reserveOutput = false)
            {
                var transport = new Transport((n, ctx) => (Json(decisions(n, ctx)), "stop"), model, 200,
                    reportedOutput: reserveOutput ? null : 600, overrideResponse: failures);
                using var http = new HttpClient(transport);
                var source = new FakeSource();
                var session = new EvidenceSession(directory, source);
                var result = await new Investigation(session, new ChatCompletions(http, model), InvestigationLimits.PilotInput).Run(Input, token);
                Check(result.Outcome == outcome && result.TerminationReason == reason && result.TraceComplete &&
                    transport.Calls == calls && source.Calls == reads && result.AdmittedTools == reads &&
                    result.StartedTools == reads && result.RecordedTools == reads,
                    $"Generation correction {model}: {result.Outcome}/{result.TerminationReason}, {transport.Calls} calls, {source.Calls} reads");
                var journal = File.ReadAllText(Path.Combine(directory, session.Id + ".jsonl"));
                Check(!journal.Contains(privateValue) && !journal.Contains("private-provider-canary") &&
                    !journal.Contains("private-reasoning-canary"), "Provider error data leaked");
                return journal.Split('\n', StringSplitOptions.RemoveEmptyEntries)
                    .Select(line => JsonSerializer.Deserialize<JsonElement>(line)).ToArray();
            }

            JsonElement priorViews = default;
            var records = await Trial((n, ctx) =>
            {
                if (n == 1) return Inspect(Inventory);
                var views = ctx.GetProperty("views");
                Check(views.GetArrayLength() == 1 && ctx.GetProperty("iteration").GetInt32() == 2,
                    "Provider correction lost evidence or advanced the decision iteration");
                if (n == 2) priorViews = views;
                else Check(JsonElement.DeepEquals(views, priorViews) && ctx.GetProperty("feedback").GetString() == rule,
                    "Provider correction changed evidence or lost its sanitized feedback");
                return Diagnose(views[0].GetProperty("viewId").GetString()!);
            }, n => n == 2 ? GenerationFailure(bareDecision) : null, "Diagnosed", "ModelFinalized", 3, 1);
            var responses = records.Where(r => r.TryGetProperty("type", out var type) && type.GetString() == "response").ToArray();
            var failed = responses[1];
            var estimate = records.Single(r => r.TryGetProperty("type", out var type) && type.GetString() == "request" &&
                r.GetProperty("attempt").GetInt32() == 2).GetProperty("estimate").GetInt32();
            Check(failed.GetProperty("rejection").GetString() == ChatCompletions.GenerationRejected &&
                failed.GetProperty("requestId").GetString() == "req_generation_fixture" &&
                failed.GetProperty("usage").GetProperty("output").ValueKind == JsonValueKind.Null &&
                failed.GetProperty("accountedInput").GetInt32() == 1100 + estimate &&
                failed.GetProperty("accountedOutput").GetInt32() == 2600 &&
                responses[2].GetProperty("accountedOutput").GetInt32() == 3200,
                "Provider rejection did not reserve unknown usage or preserve provenance");

            await Trial((_, _) => Inspect(Inventory), _ => GenerationFailure(bareDecision),
                "InvalidModelResponse", "CorrectionLimit", 2, 0);
            await Trial((_, _) => Inspect(Inventory, Tool(new Service(privateValue))),
                n => n == 1 ? GenerationFailure(bareDecision) : null,
                "InvalidModelResponse", "CorrectionLimit", 2, 0);
            await Trial((n, _) => n == 3 ? Abstain with { Intent = "invalid" } : Inspect(Inventory),
                n => n is 1 or 5 ? GenerationFailure(bareDecision) : null,
                "InvalidModelResponse", "CorrectionLimit", 5, 2);
            await Trial((_, _) => Inspect(Inventory), n => n == 8 ? GenerationFailure(bareDecision) : null,
                "BudgetExceeded", "TokenBudgetExhausted", 8, 7, reserveOutput: true);
            await Trial((_, _) => Inspect(Inventory),
                _ => GenerationFailure(bareDecision, usage: new { prompt_tokens = 60000 }),
                "BudgetExceeded", "TokenBudgetExhausted", 1, 0);
            await Trial((_, _) => Inspect(Inventory),
                _ => GenerationFailure(bareDecision, usage: new { completion_tokens = 2001 }),
                "BudgetExceeded", "ReportedCompletionOverrun", 1, 0);
            var boundary = await Trial((_, _) => Abstain,
                n => n == 1 ? GenerationFailure(bareDecision, usage: new
                {
                    prompt_tokens = 1200, completion_tokens = 2000, total_tokens = 3200,
                    prompt_tokens_details = new { cached_tokens = 100 },
                    completion_tokens_details = new { reasoning_tokens = 900 }
                }) : null, "Inconclusive", "ModelAbstained", 2, 0);
            var measured = boundary.Single(r => r.TryGetProperty("status", out var status) && status.GetInt32() == 400);
            Check(measured.GetProperty("accountedInput").GetInt32() == 1200 &&
                measured.GetProperty("accountedOutput").GetInt32() == 2000 &&
                measured.GetProperty("usage").GetProperty("cached").GetInt32() == 100 &&
                measured.GetProperty("usage").GetProperty("reasoning").GetInt32() == 900,
                "HTTP 400 usage was dropped or recategorized");

            using var cancel = new CancellationTokenSource();
            await Trial((_, _) => Inspect(Inventory), _ =>
            {
                cancel.Cancel();
                return GenerationFailure(bareDecision);
            }, "Cancelled", "Requested", 1, 0, token: cancel.Token);

            foreach (var failure in new Func<HttpResponseMessage>[]
            {
                () => GenerationFailure(null),
                () => GenerationFailure(Wrap(Json(Abstain))),
                () => GenerationFailure(new string('x', 32769)),
                () => GenerationFailure(bareDecision, code: "unsupported_parameter"),
                () => GenerationFailure(bareDecision, type: "unknown"),
                () => GenerationFailure(bareDecision, message: "invalid JSON schema for response_format: 'investigation_v1': private-provider-canary")
            })
                await Trial((_, _) => Inspect(Inventory), _ => failure(), "ProviderFailed", "ProviderHttp400", 1, 0);
        }
    }

    private sealed class PodDiscoveryFixture(string condition) : IEvidenceSource
    {
        public Task<Collection> Read(Tool tool, string? continuation, EventSubjects subjects, CancellationToken token)
        {
            Collection observation = (condition, tool) switch
            {
                ("unavailable", _) => new([], "Collection unavailable", Outcome: Status.Unavailable),
                ("partial", Pods) => new([], "Inventory members omitted", Outcome: Status.Partial),
                ("partial", Endpoints) => new([new { endpointCount = 1 }]),
                ("observed" or "ambiguous", Pods) => new([]),
                ("observed" or "ambiguous", Endpoints) => new([new { endpointCount = 0 }]),
                ("ambiguous", Workloads) => new([], "Inventory unavailable", Outcome: Status.Unavailable),
                ("observed", Workloads) => new([new { kind = "Deployment", identity = new { name = "backend" }, desired = 0 }]),
                _ => throw new Exception("Unexpected tool execution")
            };
            return Task.FromResult(observation);
        }
    }

    private static async Task GroundedRecovery(string directory)
    {
        foreach (var model in new[] { ChatCompletions.Primary, ChatCompletions.Alternative })
        foreach (var condition in new[] { "observed", "ambiguous", "unavailable", "partial" })
        {
            var transport = new Transport((attempt, ctx) =>
            {
                var views = ctx.GetProperty("views");
                if (attempt == 1) return (Json(Inspect(Tool(new Pods("backend")), Tool(new Endpoints("backend")))), "stop");
                const string unseenPod = "backend-private-canary";
                if (attempt == 2) return (Json(Inspect(Inventory, Tool(new Pod(unseenPod)))), "stop");
                if (attempt == 3)
                {
                    var feedback = ctx.GetProperty("feedback").GetString()!;
                    Check(views.GetArrayLength() == 2 &&
                        feedback.Contains("get_pod toolRequests[1].request fields name: No Pod identity") &&
                        feedback.Contains("scoped read") && !feedback.Contains(unseenPod),
                        "Correction did not identify the rejected Pod tool and field or explain the safe replan");
                    if (views[0].GetProperty("status").GetString() == "Unavailable")
                        return (Json(Abstain with { Limitations = ["Pod and endpoint inventory could not be collected."] }), "stop");
                    if (views[0].GetProperty("status").GetString() == "Partial")
                    {
                        Check(views[0].GetProperty("limitation").GetString() == "Inventory members omitted" &&
                            views[1].GetProperty("rows")[0].GetProperty("endpointCount").GetInt32() == 1,
                            "Mixed observations or limitations lost on correction");
                        return (Json(Abstain with { Limitations = ["An endpoint is present and Pod inventory is incomplete."] }), "stop");
                    }
                    return (Json(Inspect(Inventory)), "stop");
                }
                var overview = views[2];
                if (condition == "ambiguous")
                {
                    Check(views[0].GetProperty("status").GetString() == "Success" &&
                        views[0].GetProperty("rows").GetArrayLength() == 0 &&
                        views[1].GetProperty("rows")[0].GetProperty("endpointCount").GetInt32() == 0 &&
                        overview.GetProperty("status").GetString() == "Unavailable", "Ambiguous evidence changed");
                    return (Json(Abstain with { Limitations = ["No Backend Pods or endpoints were observed. Desired replica count is unknown."] }), "stop");
                }
                Check(overview.GetProperty("rows")[0].GetProperty("desired").GetInt32() == 0, "Missing decisive fact");
                var answer = Diagnose(overview.GetProperty("viewId").GetString()!);
                return (Json(answer with { Diagnosis = answer.Diagnosis! with { CausalMechanism = "Zero desired replicas leave no backend endpoints.",
                    FactualClaims = [new("Backend desired replicas are zero", [overview.GetProperty("viewId").GetString()!]),
                        new("Backend endpoint count is zero", [views[1].GetProperty("viewId").GetString()!])] } }), "stop");
            }, model, 200);
            using var client = new HttpClient(transport);
            var session = new EvidenceSession(directory, new PodDiscoveryFixture(condition));
            var result = await new Investigation(session, new ChatCompletions(client, model), InvestigationLimits.PilotInput).Run(Input, default);
            int reads = condition is "observed" or "ambiguous" ? 3 : 2;
            Check(result.Outcome == (condition == "observed" ? "Diagnosed" : "Inconclusive") && result.RecordedTools == reads
                && result.AdmittedTools == reads && result.StartedTools == reads && result.TraceComplete &&
                transport.Calls == reads + 1, "Rejected batch leaked or recovery failed");
        }
    }

    private sealed class PaddedEvidence(int padding) : IEvidenceSource
    {
        public int Reads;
        public Task<Collection> Read(Tool tool, string? continuation, EventSubjects subjects, CancellationToken token)
        {
            Reads++;
            return Task.FromResult(new Collection([new { marker = "decisive-fact", payload = new string('x', padding) }]));
        }
    }

    private static async Task PaidContextLimit(string directory)
    {
        var free = InvestigationLimits.ReducedInput;
        var paid = InvestigationLimits.InputForProfile("paid");
        Check(free == 4500 && paid == 12000 && InvestigationLimits.InputForProfile("free") == paid &&
            InvestigationLimits.InputForProfile(null) == paid,
            "Unexpected configured profile limits");
        try
        {
            InvestigationLimits.InputForProfile("12000");
            throw new Exception("Unrecognized profile was accepted");
        }
        catch (InvalidDataException) { }

        async Task Trial(int limit, int padding, string reason, int expectedCalls, int reportedInput = 1100)
        {
            var transport = new Transport((attempt, ctx) =>
            {
                if (attempt <= 2)
                    return (Json(Inspect(Inventory, Tool(new Service("api")), Tool(new Service("backend")))), "stop");
                var views = ctx.GetProperty("views");
                Check(views.GetArrayLength() == 6, "Paid context lost earlier evidence");
                return (Json(Diagnose(views[0].GetProperty("viewId").GetString()!)), "stop");
            }, ChatCompletions.Primary, 200, reportedInput: reportedInput, reportedOutput: null);
            using var http = new HttpClient(transport);
            var source = new PaddedEvidence(padding);
            var session = new EvidenceSession(directory, source);
            var result = await new Investigation(session, new ChatCompletions(http, ChatCompletions.Primary), limit).Run(Input, default);
            var start = JsonSerializer.Deserialize<JsonElement>(File.ReadLines(Path.Combine(directory, session.Id + ".jsonl")).First());
            Check(start.GetProperty("inputLimit").GetInt32() == limit, "Journal did not record the effective limit");
            Check(result.TerminationReason == reason && transport.Calls == expectedCalls && source.Reads == 3 * (expectedCalls == 3 ? 2 : expectedCalls),
                $"Unexpected context admission for {limit}: {result.TerminationReason}/{transport.Calls}/{source.Reads}");
        }

        await Trial(free, 1600, "ContextBudgetExceeded", 1);
        await Trial(paid, 1600, "ModelFinalized", 3);
        await Trial(paid, 3400, "ContextBudgetExceeded", 2);
        await Trial(paid, 1600, "TokenBudgetExhausted", 1, reportedInput: 59000);
    }

    private static async Task CorrectionContextLimit(string directory)
    {
        const string privateValue = "private-argument-canary";
        var invalid = Tool(new Logs(privateValue, privateValue, privateValue, Lines: 101, Seconds: 0, RequestId: "/"));
        foreach (var model in new[] { ChatCompletions.Primary, ChatCompletions.Alternative })
        {
            async Task<(Result result, JsonElement[] requests, JsonElement[] journal)> Trial(int padding, bool calibrate)
            {
                var source = new PaddedEvidence(padding);
                JsonElement[]? earlierViews = null;
                using var http = new HttpClient(new Transport((attempt, ctx) =>
                {
                    if (attempt == 1) return (Json(Inspect(Inventory, Tool(new Service("api")))), "stop");
                    var views = ctx.GetProperty("views");
                    Check(views.GetArrayLength() == 2 && views[0].GetProperty("rows")[0].GetProperty("marker").GetString() ==
                        "decisive-fact", "Near-limit request lost its evidence");
                    if (attempt == 2)
                    {
                        earlierViews = views.EnumerateArray().ToArray();
                        if (!calibrate) return (Json(Inspect(invalid, invalid, invalid)), "stop");
                    }
                    else
                    {
                        Check(views.EnumerateArray().Zip(earlierViews!).All(pair =>
                            JsonElement.DeepEquals(pair.First, pair.Second)), "Correction changed evidence");
                        var feedback = ctx.GetProperty("feedback").GetString()!;
                        Check(feedback.Contains("toolRequests[0].request") && feedback.Contains("name") &&
                            !feedback.Contains(privateValue), "Compact correction is not actionable or sanitized");
                    }
                    return (Json(Diagnose(views[0].GetProperty("viewId").GetString()!)), "stop");
                }, model, 200));
                var session = new EvidenceSession(directory, source);
                var result = await new Investigation(session, new ChatCompletions(http, model), 4500).Run(Input, default);
                var journal = File.ReadAllText(Path.Combine(directory, session.Id + ".jsonl"));
                Check(source.Reads == 2 && !journal.Contains(privateValue), "Rejected batch read evidence or retained private arguments");
                var records = journal.Split('\n', StringSplitOptions.RemoveEmptyEntries)
                    .Select(line => JsonSerializer.Deserialize<JsonElement>(line)).ToArray();
                var requests = records.Where(r => r.TryGetProperty("type", out var type) && type.GetString() == "request").ToArray();
                return (result, requests, records);
            }

            var calibration = await Trial(0, true);
            int baseEstimate = calibration.requests[1].GetProperty("estimate").GetInt32();
            foreach (int target in new[] { 4350, 4460, 4494 })
            {
                // Both views contain the same count of single-byte characters, two bytes per estimated input token.
                var (result, requests, journal) = await Trial(target - baseEstimate, false);
                Check(requests.Length >= 2 && Math.Abs(requests[1].GetProperty("estimate").GetInt32() - target) <= 8,
                    $"Near-limit fixture drifted for {model} at {target}");
                var rejected = journal.Single(r => r.TryGetProperty("type", out var type) && type.GetString() == "rejected");
                Check(rejected.GetProperty("argumentErrors").GetArrayLength() == 18, "Compact feedback lost journal details");

                using var request = JsonDocument.Parse(requests[1].GetProperty("body").GetString()!);
                var context = System.Text.Json.Nodes.JsonNode.Parse(request.RootElement.GetProperty("messages")[1]
                    .GetProperty("content").GetString()!)!;
                var errors = rejected.GetProperty("argumentErrors").EnumerateArray();
                context["feedback"] = "Rejected: ToolArguments." + string.Concat(errors.Select(e =>
                    $" toolRequests[{e.GetProperty("requestIndex").GetInt32()}].request.{e.GetProperty("field").GetString()} " +
                    $"({e.GetProperty("tool").GetString()}): {e.GetProperty("rule").GetString()}.")) +
                    "  Return a complete decision.";
                using var unused = new HttpClient(new StubHandler());
                var provider = new ChatCompletions(unused, model);
                var oldEstimate = provider.EstimateInput(provider.Request(context.ToJsonString(Catalogue.Json)));
                Check(oldEstimate > 4500, "Legacy full feedback should overflow");

                if (target == 4494)
                    Check(requests.Length == 2 && result.TerminationReason == "ContextBudgetExceeded",
                        "Correction must stop when even the minimal hint exceeds the limit");
                else
                {
                    Check(requests.Length == 3 && result.Outcome == "Diagnosed", "Budget-aware correction did not finish");
                    using var correction = JsonDocument.Parse(requests[2].GetProperty("body").GetString()!);
                    var corrected = JsonSerializer.Deserialize<JsonElement>(correction.RootElement.GetProperty("messages")[1]
                        .GetProperty("content").GetString()!);
                    var feedback = corrected.GetProperty("feedback").GetString()!;
                    Check(requests[2].GetProperty("estimate").GetInt32() <= 4500 &&
                        feedback.Contains("toolRequests[2]") == (target == 4350), "Unexpected correction fallback");
                    Console.Error.WriteLine($"{model} correction: {requests[1].GetProperty("estimate").GetInt32()} base, " +
                        $"{oldEstimate} legacy, {requests[2].GetProperty("estimate").GetInt32()} sent.");
                }
            }
        }
    }

    private static async Task ToolArgumentCorrections(string directory)
    {
        const string privateValue = "private-argument-canary";
        var invalid = Inspect(Inventory, Tool(new Deployment(privateValue, "default")),
            Tool(new Probe("api", "ready", privateValue, privateValue)));
        foreach (var model in new[] { ChatCompletions.Primary, ChatCompletions.Alternative })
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
                    Check(feedback.Contains("get_deployment toolRequests[1].request.name") && feedback.Contains("api or backend") &&
                        feedback.Contains("toolRequests[1].request.section") && feedback.Contains("overview or containers") &&
                        feedback.Contains("probe_http toolRequests[2].request.name") && feedback.Contains("toolRequests[2].request.uid") &&
                        !feedback.Contains(privateValue), "Correction lacks sanitized argument conditions");
                    return (Json(Inspect(Inventory)), "stop");
                }
                Check(context.GetProperty("feedback").ValueKind == JsonValueKind.Null &&
                    context.GetProperty("iteration").GetInt32() == 2, "Correction leaked into the next iteration");
                return (Json(Diagnose(context.GetProperty("views")[0].GetProperty("viewId").GetString()!)), "stop");
            }, model, 200);
            using var client = new HttpClient(transport);
            var result = await new Investigation(session, new ChatCompletions(client, model), 4500).Run(Input, default);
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
            var exit = await InvestigationCli.Smoke(ChatCompletions.Primary, connect, output);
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

        const string schemaError = "invalid JSON schema for response_format: 'investigation_v1': " +
            "/properties/decision/anyOf: anyOf disambiguation failed: anyOf: discriminator: " +
            "multiple candidate properties intent, schemaVersion [discriminator_multiple_candidates]";
        foreach (var (providerMessage, expectedMessage) in new (string, string?)[]
        {
            (schemaError, schemaError),
            (schemaError + " private-canary", "Provider rejected the investigation_v1 response schema."),
            ("Request contained private-canary", null)
        })
        {
            var receipt = await RunSmoke(() => new HttpClient(new StubHandler
            {
                Respond = _ =>
                {
                    var error = Json(new { error = new { type = "invalid_request_error", message = providerMessage } });
                    var response = new HttpResponseMessage(HttpStatusCode.BadRequest)
                    { Content = new StringContent(error, Encoding.UTF8, "application/json") };
                    response.Headers.Add("x-request-id", "req_schema_fixture");
                    return response;
                }
            }), 1);
            Check(receipt.GetProperty("status").GetInt32() == 400 &&
                receipt.GetProperty("validation").GetString() == "ProviderHttpError" &&
                receipt.GetProperty("errorType").GetString() == "invalid_request_error" &&
                receipt.GetProperty("errorMessage").GetString() == expectedMessage &&
                receipt.GetProperty("requestId").GetString() == "req_schema_fixture", "Sanitized HTTP 400 diagnostics");
        }

        var incompleteDecision = JsonSerializer.SerializeToNode(Diagnose("private-canary"), Catalogue.Json)!.AsObject();
        incompleteDecision.Remove("limitations");
        incompleteDecision["assertions"] = new JsonArray();
        var g1Abstain = JsonSerializer.SerializeToNode(Abstain, Catalogue.Json)!.AsObject();
        g1Abstain["assertions"] = new JsonArray();

        foreach (var (generation, expected) in new (string?, string)[]
        {
            (Wrap(incompleteDecision.ToJsonString()), "$.decision.limitations is required."),
            (Json(Abstain with { Limitations = ["private-canary"] }),
                "The decision fields are at the root. Place them inside the sole top-level decision field."),
            ("""{"private-canary":true}""", "The response is missing the required top-level decision field."),
            ("""{"decision":{},"private-canary":true}""", "Remove extra top-level fields. Keep only the decision field."),
            ("""["private-canary"]""", "The response root must be an object with a decision field."),
            ("private-canary", "Return one JSON object with unique fields and bounded nesting."),
            (null, "Provider omitted the rejected generation."),
            (new string('x', 32769), "Rejected generation exceeds the diagnostic inspection limit."),
            (Wrap(Json(Abstain)), "Include assertions as an array of at most 16 entries."),
            (Wrap(g1Abstain.ToJsonString()), "Rejected generation parsed locally. Provider constraint unknown.")
        })
        {
            var body = Json(new { error = new { type = "invalid_request_error", code = "json_validate_failed",
                message = "private-canary", failed_generation = generation } });
            var receipt = await RunSmoke(() => new HttpClient(new StubHandler { Respond = _ =>
                new HttpResponseMessage(HttpStatusCode.BadRequest) { Content = new StringContent(body) } }), 1);
            Check(receipt.GetProperty("validation").GetString() == "ProviderHttpError" &&
                receipt.GetProperty("errorMessage").GetString() == expected &&
                !receipt.GetRawText().Contains("private-canary"), "Unsafe or imprecise generation diagnostic");
        }

        foreach (var tokens in new[] { 3000, 3001 })
        {
            var valid = tokens == 3000;
            var body = Json(new { model = ChatCompletions.Primary,
                choices = new[] { new { finish_reason = "stop", message = new { role = "assistant", content = Wrap(g1Abstain.ToJsonString()) } } },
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
            var body = Json(new { model = ChatCompletions.Primary, choices = new[] { new { finish_reason = finish, message } } });
            var receipt = await RunSmoke(() => new HttpClient(new StubHandler { Body = body }), 1);
            Check(receipt.GetProperty("validation").GetString() == reason, "Distinct provider rejection");
        }
    }
}
