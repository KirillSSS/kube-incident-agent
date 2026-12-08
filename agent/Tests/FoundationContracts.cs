using System.Net;
using System.Text.Json;
using System.Text.Json.Nodes;
using IncidentAgent;
using k8s;

internal static class FoundationContracts
{
    private const string Ns = "incident-lab";
    private const string PodName = "backend-a1-b2";
    private const string PodUid = "ff5b25ee-ac0e-436f-85ae-f43c0f1f4933";
    private const string UnresolvedPodName = "backend-c3-d4";
    private const string UnresolvedUid = "b734b557-f779-4a14-9431-e4432c42ef5e";
    private const string DeploymentUid = "2eb8ca48-e765-4b2d-953b-7ec07831e508";
    private static readonly Incident Incident = new(1, Guid.NewGuid(), Ns, "Request failed upstream");
    private static readonly Candidate Diagnosis = new(Incident.Symptom, new("Deployment", Ns, "backend", DeploymentUid),
        "DependencyFailure", "The observed upstream is unavailable.", [], [], []);

    internal static async Task Run(string directory)
    {
        var registry = new EventSubjects();
        Check(registry.Remember(PodUid, PodName) && registry.Remember(PodUid, PodName) &&
            !registry.Remember(PodUid, "backend-c3-d4") && registry.Name(PodUid) == PodName &&
            registry.TakeAdditions().Count == 1 && registry.TakeAdditions().Count == 0,
            "Registration rebound or was recorded more than once");
        foreach (var model in new[] { ChatCompletions.Primary, ChatCompletions.Alternative })
        {
            await Pilot(directory, model, DecisionProtocol.Foundation);
            await Pilot(directory, model, DecisionProtocol.Compact);
            await Production(directory, model, abstain: false);
            await Production(directory, model, abstain: true);
        }
        await StaleRead(directory);
    }

    internal static async Task Export(string directory)
    {
        foreach (var model in new[] { ChatCompletions.Primary, ChatCompletions.Alternative })
        {
            await Pilot(directory, model, DecisionProtocol.Foundation, export: true);
            await Production(directory, model, abstain: false, export: true);
            await Production(directory, model, abstain: true, export: true);
            foreach (var mode in new[] { "provider-failed", "overrun", "correction-limit", "cancelled" })
                await Technical(directory, model, mode);
        }
    }

    private static async Task Technical(string directory, string model, string mode)
    {
        using var source = new Observations();
        var session = new EvidenceSession(directory, source);
        var transport = new StubHandler
        {
            Respond = _ => mode switch
            {
                "provider-failed" => new(System.Net.HttpStatusCode.ServiceUnavailable) { Content = new StringContent("{}") },
                "overrun" => Reply(model, new(1, "Abstain", [], null, ["Insufficient evidence"]), [], completion: 3001),
                "correction-limit" => Reply(model, new(1, "Abstain", [], null, ["Incomplete output"]), [], finish: "length"),
                _ => throw new Exception("Cancelled session dispatched a provider request")
            }
        };
        using var http = new HttpClient(transport);
        var result = await InvestigationCli.Investigate(model, session, http, InvestigationLimits.PilotInput, Incident,
            new CancellationToken(mode == "cancelled"));
        var (outcome, reason, calls) = mode switch
        {
            "provider-failed" => ("ProviderFailed", "ProviderHttp503", 1),
            "overrun" => ("BudgetExceeded", "ReportedCompletionOverrun", 1),
            "correction-limit" => ("InvalidModelResponse", "CorrectionLimit", 2),
            _ => ("Cancelled", "Requested", 0)
        };
        Check(result.TraceComplete && result.Outcome == outcome && result.TerminationReason == reason &&
            source.Reads.Count == 0 && transport.Calls == calls, "Unexpected technical terminal result");
        WriteFixture(mode, result, Path.Combine(directory, session.Id + ".jsonl"));
    }

    internal static async Task Pilot(string directory, string model, DecisionProtocol protocol, bool export = false)
    {
        using var source = new Observations();
        var session = new EvidenceSession(directory, source);
        JsonArray? priorViews = null;
        var transport = new StubHandler();
        transport.Respond = request =>
        {
            var body = JsonNode.Parse(request.Content!.ReadAsStringAsync().GetAwaiter().GetResult())!;
            var context = JsonNode.Parse(body["messages"]![1]!["content"]!.GetValue<string>())!;
            var views = context["views"]!.AsArray();
            bool foundation = protocol == DecisionProtocol.Foundation;
            if (model == ChatCompletions.Primary)
            {
                var strict = body["response_format"]!["json_schema"]!;
                var fields = foundation
                    ? strict["schema"]!["properties"]!["decision"]!["anyOf"]![1]!["properties"]!
                    : strict["schema"]!["properties"]!;
                Check(strict["strict"]!.GetValue<bool>() && fields["intent"] != null &&
                    (fields["assertions"] != null) == foundation, "Pilot schema");
            }
            else Check(body["response_format"]!["type"]!.GetValue<string>() == "json_object", "Qwen wire mode changed");
            Decision decision;
            EvidenceAssertion[] assertions = [];
            if (transport.Calls == 1)
            {
                Check(views.Count == 0, "Injected evidence");
                decision = new(1, "Investigate", [new("List candidates", new Pods()),
                    new("Read workload status", new Workloads())], null, []);
            }
            else if (foundation && transport.Calls is 2 or 3)
            {
                var pod = context["podHandles"]!.AsArray().Single()!;
                Check(pod["viewId"]!.GetValue<string>() == views[0]!["viewId"]!.GetValue<string>() &&
                    pod["uid"]!.GetValue<string>() == PodUid, "Handle mapping does not resolve to exposed evidence");
                var handle = pod["handle"]!.GetValue<string>();
                if (transport.Calls == 2)
                {
                    priorViews = (JsonArray)views.DeepClone();
                    decision = new(1, "Investigate", [new("A valid inventory read", new Workloads()),
                        new("An invalid handle", new Pod(handle + "-private-canary"))], null, []);
                }
                else
                {
                    Check(JsonNode.DeepEquals(priorViews, views) && source.Reads.Count == 2 &&
                        context["feedback"]!.GetValue<string>().Contains("toolRequests[1].request.name"),
                        "Handle rejection changed state or lost feedback");
                    decision = new(1, "Investigate", [new("Inspect the observed Pod", new Pod(handle)),
                        new("Read its container logs", new Logs(handle, "", "backend")),
                        new("Measure reachability to the same Pod", new Probe("backend-pod", "ready", handle, ""))], null, []);
                }
            }
            else
            {
                var viewId = views[1]!["viewId"]!.GetValue<string>();
                decision = new(1, "Finalize", [], Diagnosis with
                {
                    FactualClaims = [new("The workload has a configured replica count.", [viewId])]
                }, []);
                if (foundation)
                {
                    if (transport.Calls == 5)
                        Check(context["feedback"]!.GetValue<string>().Contains("ValueMismatch"), "Missing typed correction");
                    assertions = [new(viewId, 0, Diagnosis.RootCauseEntity, nameof(EvidenceField.DeploymentDesiredReplicas),
                        JsonSerializer.SerializeToElement(transport.Calls == 4 ? 0 : 2)),
                        new((string)views[4]!["viewId"]!, 0, new("Pod", Ns, PodName, PodUid), nameof(EvidenceField.ProbeHttpStatus),
                            JsonSerializer.SerializeToElement(503)),
                        new((string)views[0]!["viewId"]!, 0, new("Pod", Ns, PodName, PodUid), nameof(EvidenceField.PodPhase),
                            JsonSerializer.SerializeToElement("Running"))];
                }
            }

            return Reply(model, decision, foundation ? assertions : null);
        };
        using var http = new HttpClient(transport);
        var provider = new ChatCompletions(http, model, protocol, podHandlePilot: true);
        var result = await new Investigation(session, provider, InvestigationLimits.PilotInput).Run(Incident, default);
        bool pilot = protocol == DecisionProtocol.Foundation;
        Check(result is { Outcome: "Diagnosed", TraceComplete: true } && transport.Calls == (pilot ? 5 : 2) &&
            source.Reads.Count == (pilot ? 5 : 2), $"Pilot failed: {result.TerminationReason}");
        Check(NormalizedDiagnosis.FromCompletedResult(result) == NormalizedDiagnosis.FromCandidate(Diagnosis) &&
            NormalizedDiagnosis.FromCompletedResult(result with { TraceComplete = false }) == null &&
            NormalizedDiagnosis.FromCompletedResult(result with { Outcome = "Inconclusive" }) == null &&
            NormalizedDiagnosis.FromCompletedResult(result with { SchemaVersion = 999 }) == null &&
            NormalizedDiagnosis.FromCompletedResult(result with { TraceSha256 = "" }) == null &&
            NormalizedDiagnosis.FromCompletedResult(result with { TraceSha256 = new string('z', 64) }) == null &&
            NormalizedDiagnosis.FromCompletedResult(result with { StartedTools = result.AdmittedTools + 1 }) == null &&
            NormalizedDiagnosis.FromCompletedResult(result with { RecordedTools = 0 }) == null &&
            NormalizedDiagnosis.FromCompletedResult(result with { AdmittedTools = -1 }) == null &&
            NormalizedDiagnosis.FromCompletedResult(result with { FaultCategory = "not-a-category" }) == null,
            "Normalized terminal contract");
        var path = Path.Combine(directory, session.Id + ".jsonl");
        var journal = File.ReadAllText(path);
        Check(!journal.Contains("private-canary"), "Untrusted alias leaked");
        if (pilot)
        {
            Check(source.Reads[2] is Pod { Name: PodName, BoundPodUid: PodUid } &&
                source.Reads[3] is Logs { Name: PodName, Uid: PodUid, BoundPodUid: PodUid } &&
                source.Reads[4] is Probe { Name: PodName, Uid: PodUid, BoundPodUid: PodUid }, "Handle did not pin the live UID");
            var records = File.ReadLines(path).Select(line => JsonNode.Parse(line)!).ToArray();
            var mapping = records.Where(r => (string?)r["type"] == "proposedTools")
                .SelectMany(r => r["bindings"]!.AsArray()).Select(r => r!["pod"]!.ToJsonString()).Distinct().Single();
            var bound = JsonNode.Parse(mapping)!;
            Check((string?)bound["uid"] == PodUid && (string?)bound["viewId"] == (string?)priorViews![0]!["viewId"] &&
                records.Single(r => (string?)r["type"] == "terminalDecision")["assertions"]!.AsArray().Count == 3,
                "Journal lost resolution provenance");
        }
        if (export)
            WriteFixture("handles", result, path);
    }

    private static async Task Production(string directory, string model, bool abstain, bool export = false)
    {
        using var source = new Observations();
        var session = new EvidenceSession(directory, source);
        var transport = new StubHandler();
        transport.Respond = request =>
        {
            var body = JsonNode.Parse(request.Content!.ReadAsStringAsync().GetAwaiter().GetResult())!;
            var context = JsonNode.Parse(body["messages"]![1]!["content"]!.GetValue<string>())!;
            var views = context["views"]!.AsArray();
            Check(context["podHandles"] == null, "Pilot handles exposed through the supported entry point");
            if (abstain) return Reply(model, new(1, "Abstain", [], null, ["Insufficient evidence"]), []);
            if (transport.Calls == 1)
            {
                if (model == ChatCompletions.Primary)
                    return new(System.Net.HttpStatusCode.BadRequest) { Content = new StringContent("""
                        {"error":{"type":"invalid_request_error","code":"json_validate_failed","failed_generation":"{}"},
                         "usage":{"prompt_tokens":1400}}
                        """) };
                return Reply(model, new(1, "Abstain", [], null, ["Incomplete output"]), [], finish: "length");
            }
            if (transport.Calls == 2)
            {
                Check(views.Count == 0 && source.Reads.Count == 0 &&
                    (string?)context["feedback"] == (model == ChatCompletions.Primary
                        ? "The response is missing the required top-level decision field."
                        : "Completion limit reached. Return one concise, complete decision. Keep claims and alternatives brief."),
                    "Provider recovery changed state or lost actionable feedback");
                return Reply(model, new(1, "Investigate",
                    [new("Inspect observed workload and Pod inventory", new Workloads()), new("List Pods", new Pods())], null, []), []);
            }
            string viewId = (string)views[0]!["viewId"]!;
            if (transport.Calls == 3)
            {
                return Reply(model, new(1, "Investigate", [new("Read workload inventory", new Workloads()),
                    new("Read events for the visible Pod", new Events(UnresolvedUid))], null, []), []);
            }
            if (transport.Calls == 4)
            {
                Check((string?)context["feedback"] == "Use an observed Pod UID registered for events." && source.Reads.Count == 2,
                    "Unregistered event subject admitted part of the batch");
                var tools = new[] { new ToolRequest("Reopen the inventory", new History(Guid.Parse((string)views[0]!["evidenceId"]!))),
                    new ToolRequest("Read logs for the explicitly identified Pod", new Logs(UnresolvedPodName, UnresolvedUid, "backend")),
                    new ToolRequest("Read events for the registered Pod", new Events(PodUid)) };
                return Reply(model, new(1, "Investigate", tools, null, []), []);
            }
            if (transport.Calls == 5)
            {
                Check(JsonNode.DeepEquals(views[0], views[2]) && source.Reads.Count == 4 &&
                    source.Reads[2] is Logs { Name: UnresolvedPodName, Uid: UnresolvedUid, BoundPodUid: null } &&
                    source.Reads[3] is Events { PodUid: PodUid } && (string?)views[3]!["status"] == "Partial",
                    "History or ownership-confirmed log failure changed");
                return Reply(model, new(1, "Investigate", [new("Read events for the newly registered Pod", new Events(UnresolvedUid))],
                    null, []), []);
            }
            Check(source.Reads[4] is Events { PodUid: UnresolvedUid }, "A post-ownership log failure lost its registration");
            return Reply(model, new(1, "Finalize", [], Diagnosis, []),
                [new(viewId, 0, Diagnosis.RootCauseEntity, nameof(EvidenceField.DeploymentDesiredReplicas),
                    JsonSerializer.SerializeToElement(2))]);
        };
        using var http = new HttpClient(transport);
        var inputLimit = abstain ? InvestigationLimits.ReducedInput : InvestigationLimits.PilotInput;
        var result = await InvestigationCli.Investigate(model, session, http, inputLimit, Incident, default);
        Check(result.TraceComplete && result.Outcome == (abstain ? "Inconclusive" : "Diagnosed") &&
            (NormalizedDiagnosis.FromCompletedResult(result) != null) == !abstain && transport.Calls == (abstain ? 1 : 6),
            $"Supported G1 path failed: {result.TerminationReason}");
        if (export) WriteFixture(abstain ? "abstain" : "history", result, Path.Combine(directory, session.Id + ".jsonl"));
    }

    internal static HttpResponseMessage Reply(string model, Decision decision, EvidenceAssertion[]? assertions,
        string finish = "stop", int completion = 400, string[]? retention = null, Control? control = null)
    {
        var fields = JsonSerializer.SerializeToNode(decision, Catalogue.Json)!.AsObject();
        if (retention != null) fields["retainViews"] = JsonSerializer.SerializeToNode(retention);
        if (retention != null) fields["control"] = JsonSerializer.SerializeToNode(control, Catalogue.Json);
        JsonNode answer = fields;
        if (assertions != null)
        {
            fields["assertions"] = JsonSerializer.SerializeToNode(assertions, Catalogue.Json);
            answer = new JsonObject { ["decision"] = fields };
        }
        var reply = JsonSerializer.Serialize(new
        {
            model, choices = new[] { new { finish_reason = finish, message = new { role = "assistant", content = answer.ToJsonString() } } },
            usage = new { prompt_tokens = 1200, completion_tokens = completion, total_tokens = 1200 + completion }
        });
        return new(System.Net.HttpStatusCode.OK) { Content = new StringContent(reply) };
    }

    private static void WriteFixture(string mode, Result result, string path) =>
        Console.WriteLine(JsonSerializer.Serialize(new { mode, incident = Incident, result,
            journal = Convert.ToBase64String(File.ReadAllBytes(path)) }, Catalogue.Json));

    private static async Task StaleRead(string directory)
    {
        using var source = new Observations();
        var session = new EvidenceSession(directory, source);
        var view = (await session.Execute([new Pods()], default)).Single();
        var handle = PodHandles.Exposed(session.Id, [view]).Single();
        Check(PodHandles.Exposed(Guid.NewGuid(), [view]).Length == 0 &&
            PodHandles.Exposed(session.Id, [view with { Source = new Endpoints("backend") }]).Length == 0,
            "Foreign or non-Pod view could mint a handle");
        var replacement = Guid.NewGuid();
        var transport = new StubHandler
        {
            Body = $$"""{"metadata":{"name":"{{PodName}}","namespace":"{{Ns}}","uid":"{{replacement}}"} }"""
        };
        using var client = new Kubernetes(new KubernetesClientConfiguration { Host = "https://fixture.invalid" },
            new ResponseLimit(), transport);
        var probeTransport = new StubHandler();
        using var probes = new HttpClient(probeTransport);
        var reader = new KubernetesEvidence(client, probes);
        var decision = new Decision(1, "Investigate", [new("Read Pod", new Pod(handle.Handle)),
            new("Read logs", new Logs(handle.Handle, "", "backend")),
            new("Probe Pod", new Probe("backend-pod", "ready", handle.Handle, ""))], null, []);
        var (resolved, _) = PodHandles.Resolve(decision, [handle]);
        var tools = resolved.Validate([view]);
        foreach (var tool in tools)
        {
            var result = await reader.Read(tool, null, new EventSubjects(), default);
            Check(result.Outcome == Status.NotFound && result.Rows.Count == 0, "Stale handle accepted a replacement");
        }
        Check(transport.Calls == 3 && probeTransport.Calls == 0, "Stale handle performed follow-on reads");
    }

    private sealed class Observations : IEvidenceSource, IDisposable
    {
        public readonly List<Tool> Reads = [];
        private readonly Kubernetes client;
        private readonly HttpClient probes;
        private readonly KubernetesEvidence collector;
        private bool missingSecondOwner = true;

        internal Observations()
        {
            var api = new StubHandler { Respond = Respond };
            client = new Kubernetes(new KubernetesClientConfiguration { Host = "https://fixture.invalid" },
                new ResponseLimit(), api);
            probes = new HttpClient(new StubHandler { Code = HttpStatusCode.ServiceUnavailable });
            collector = new KubernetesEvidence(client, probes);
        }

        public Task<Collection> Read(Tool tool, string? cursor, EventSubjects subjects, CancellationToken token)
        {
            Reads.Add(tool);
            return collector.Read(tool, cursor, subjects, token);
        }

        private HttpResponseMessage Respond(HttpRequestMessage request)
        {
            var uri = request.RequestUri!;
            var target = uri.Segments.Last();
            if (target == "log")
                return uri.AbsolutePath.EndsWith($"/{UnresolvedPodName}/log", StringComparison.Ordinal)
                    ? new(HttpStatusCode.NotFound) { Content = new StringContent("{}") }
                    : new(HttpStatusCode.OK) { Content = new StringContent(
                        "2026-11-27T12:00:00Z {\"requestId\":\"fixture\",\"service\":\"backend\"}\n") };

            if (target == "backend-c3" && missingSecondOwner)
            {
                missingSecondOwner = false;
                return new(HttpStatusCode.NotFound) { Content = new StringContent("{}") };
            }
            var uid = uri.Query.Contains(UnresolvedUid, StringComparison.Ordinal) ? UnresolvedUid : PodUid;
            var name = uid == PodUid ? PodName : UnresolvedPodName;
            var deployment = new { metadata = new { name = "backend", @namespace = Ns, uid = DeploymentUid }, spec = new { replicas = 2 } };
            var listMeta = new { resourceVersion = "17" };
            object response = target switch
            {
                "deployments" => new { metadata = listMeta, items = new[] { deployment } },
                "backend" => deployment,
                "pods" => new { metadata = listMeta, items = new[] { PodFixture(PodName, PodUid), PodFixture(UnresolvedPodName, UnresolvedUid) } },
                PodName => PodFixture(PodName, PodUid),
                UnresolvedPodName => PodFixture(UnresolvedPodName, UnresolvedUid),
                "backend-a1" or "backend-c3" => new { metadata = new { name = target, @namespace = Ns, uid = target,
                    ownerReferences = new[] { new { kind = "Deployment", name = "backend", uid = DeploymentUid, controller = true } } } },
                "events" => new { metadata = listMeta, items = new[] { new
                {
                    metadata = new { name = "backend-event", @namespace = Ns },
                    involvedObject = new { name, uid, kind = "Pod", @namespace = Ns },
                    lastTimestamp = DateTime.UtcNow.AddSeconds(-1), reason = "Started"
                } } },
                _ => throw new InvalidOperationException("Unexpected Kubernetes fixture request")
            };
            return new(HttpStatusCode.OK) { Content = new StringContent(JsonSerializer.Serialize(response)) };
        }

        private static object PodFixture(string name, string uid)
        {
            var owner = uid == PodUid ? "backend-a1" : "backend-c3";
            return new
            {
                metadata = new { name, uid, @namespace = Ns, labels = new { app = "backend" }, resourceVersion = "11",
                    ownerReferences = new[] { new { kind = "ReplicaSet", name = owner, uid = owner, controller = true } } },
                spec = new { containers = new[] { new { name = "backend", ports = new[] { new { containerPort = 8080 } } } } },
                status = new { phase = "Running", podIP = "10.244.0.4", containerStatuses = new[] {
                    new { name = "backend", containerID = "containerd://test", ready = true, restartCount = 0 } } }
            };
        }

        public void Dispose()
        {
            client.Dispose();
            probes.Dispose();
        }
    }

    private static void Check(bool condition, string message)
    {
        if (!condition) throw new Exception(message);
    }
}
