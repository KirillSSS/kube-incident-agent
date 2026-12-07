using System.Net;
using System.Text;
using System.Text.Json;
using IncidentAgent;
using k8s;

internal static class ReviewContracts
{
    private const string Name = "backend-ab-cd";
    private const string Uid = "5431ca59-3a80-41fc-b292-c2d9a0a37731";
    private const string Ns = "incident-lab";
    private const string Service = """{"metadata":{"namespace":"incident-lab","name":"backend","uid":"svc","resourceVersion":"7"},"spec":{"type":"ClusterIP","clusterIP":"10.96.1.1","ports":[{"protocol":"TCP","port":8080}]}}""";
    private const string ReplicaSet = """{"metadata":{"name":"backend-ab","namespace":"incident-lab","uid":"rs","resourceVersion":"23","ownerReferences":[{"kind":"Deployment","name":"backend","uid":"dep","controller":true}]}}""";
    private const string Deployment = """{"metadata":{"name":"backend","namespace":"incident-lab","uid":"dep","resourceVersion":"29"}}""";
    private const string Pod = """
        {"metadata":{"name":"backend-ab-cd","namespace":"incident-lab","uid":"5431ca59-3a80-41fc-b292-c2d9a0a37731",
        "resourceVersion":"17","labels":{"app":"backend"},"ownerReferences":[{"kind":"ReplicaSet","name":"backend-ab","uid":"rs","controller":true}]},
        "spec":{"containers":[{"name":"backend"}]},"status":{"containerStatuses":[{"name":"backend","containerID":"current",
        "restartCount":1,"lastState":{"terminated":{"containerID":"prior","exitCode":1}}}]}}
        """;

    private static HttpResponseMessage Json(string body, HttpStatusCode code = HttpStatusCode.OK) =>
        new(code) { Content = new StringContent(body, Encoding.UTF8, "application/json") };

    private static void Expect(bool condition, string contract)
    {
        if (!condition) throw new Exception(contract);
    }

    public static async Task Run(string directory)
    {
        var api = new StubHandler();
        var http = new StubHandler();
        using var k = new Kubernetes(new KubernetesClientConfiguration { Host = "https://test.invalid" }, new ResponseLimit(), api);
        using var probes = new HttpClient(http);
        var provider = new KubernetesEvidence(k, probes, includeControllerChain: true);
        var session = new EvidenceSession(directory, provider);
        async Task<EvidenceView> Read(Tool tool) => (await session.Execute([tool], default)).Single();

        api.Body = Service;
        http.Body = """{"status":"live"}""";
        var live = await Read(new Probe("backend", "live"));
        var history = await Read(new History(live.EvidenceId));
        var target = history.Rows.Single().GetProperty("target");
        Expect(target.GetProperty("kind").GetString() == "Service" &&
            target.GetProperty("path").GetString() == "/health/live" && history.Source is Probe,
            "An agent HTTP path belongs to its probed target");
        Expect(live.Operations is { KubernetesRequests: 1, HttpProbes: 1, EvidenceRetrievals: 0 } &&
            history.Operations is { KubernetesRequests: 0, HttpProbes: 0, EvidenceRetrievals: 1 } &&
            history.CallId == live.CallId && history.Execution.CallId != history.CallId &&
            history.Source == live.Source && history.Execution.Tool is History && history.Execution.Started >= live.Ended &&
            history.Started == live.Started && history.ViewId == live.ViewId, "Historical operation accounting");
        var journal = File.ReadAllLines(Path.Combine(directory, session.Id + ".jsonl"))
            .Select(line => JsonSerializer.Deserialize<JsonElement>(line)).ToArray();
        Expect(journal.Length == 2 && journal[1].GetProperty("originalCallId").GetGuid() == live.CallId &&
            journal[1].GetProperty("execution").GetProperty("callId").GetGuid() == history.Execution.CallId &&
            journal.Sum(r => r.GetProperty("operations").GetProperty("kubernetesRequests").GetInt32()) == 1 &&
            journal.Sum(r => r.GetProperty("operations").GetProperty("httpProbes").GetInt32()) == 1 &&
            journal.Sum(r => r.GetProperty("operations").GetProperty("evidenceRetrievals").GetInt32()) == 1, "Journal aggregation");

        foreach (bool body in new[] { false, true })
        foreach (string failure in new[] { "timeout", "cancel", "transport" })
        {
            using var cancel = new CancellationTokenSource();
            Exception Fail()
            {
                if (failure == "cancel") cancel.Cancel();
                return failure == "transport" ? new IOException("CANARY") : new OperationCanceledException();
            }
            http.Respond = _ => body
                ? new(HttpStatusCode.OK) { Content = new StreamContent(failure == "timeout" ? new DeadlineStream() : new FailingStream(Fail)) }
                : throw Fail();
            var batch = await session.Execute([new Probe("backend", "ready"), new IncidentAgent.Service("backend")], cancel.Token);
            var view = batch[0];
            var row = view.Rows.Single();
            Expect(view.Status == (failure == "cancel" ? "Cancelled" : body ? "Partial" : failure == "timeout" ? "Timeout" : "Unavailable") &&
                row.GetProperty("failurePhase").GetString() == (body ? "responseBody" : "beforeResponse") &&
                (body ? row.GetProperty("statusCode").GetInt32() == 200 : row.GetProperty("statusCode").ValueKind == JsonValueKind.Null) &&
                (failure != "cancel" || batch.Count == 1), $"Probe {failure} at response body={body}");
        }

        string pod = Pod, after = Pod, deployment = Deployment;
        string? missing = null;
        bool interruptLogs = false;
        string? logQuery = null;
        string events = "";
        int podReads = 0;
        api.Respond = req =>
        {
            var uri = req.RequestUri!;
            string last = uri.Segments.Last();
            if (last == missing) return Json("{}", HttpStatusCode.NotFound);
            if (last == "log")
            {
                if (interruptLogs) throw new OperationCanceledException();
                logQuery = uri.Query;
                return Json("2026-11-27T12:00:00Z {\"requestId\":\"req\",\"service\":\"backend\"}\n");
            }
            return last switch
            {
                Name => Json(++podReads == 1 ? pod : after),
                "backend-ab" => Json(ReplicaSet),
                "backend" => Json(deployment),
                "pods" => Json("""{"metadata":{"resourceVersion":"1"},"items":[""" + pod + "]}"),
                "events" => Json(events),
                _ => throw new Exception("Unexpected route: " + last)
            };
        };

        foreach (var (absent, source) in new[] { ("backend-ab", "ReplicaSet"), ("backend", "Deployment") })
        {
            missing = absent;
            foreach (var tool in new Tool[] { new IncidentAgent.Pod(Name), new Pods("backend"), new Logs(Name, Uid, "backend"), new Probe("backend-pod", "ready", Name, Uid) })
            {
                var view = await Read(tool);
                var row = view.Rows.Single();
                Expect(view.Status == "Partial" && row.GetProperty("identity").GetProperty("uid").GetString() == Uid &&
                    row.GetProperty("ownership").GetString() == "unresolved" && row.GetProperty("failureSource").GetString() == source &&
                    row.GetProperty("failureTarget").GetString() == absent && row.GetProperty("failureStatus").GetString() == "NotFound" && view.Operations.HttpProbes == 0 &&
                    !row.TryGetProperty("containers", out _) && !row.TryGetProperty("controllerChain", out _),
                    "Related 404 erased Pod or granted access");
            }
        }
        missing = Name;
        Expect((await Read(new IncidentAgent.Pod(Name))).Status == "NotFound", "Primary Pod absence");
        Expect((await Read(new Events(Uid))).Operations.KubernetesRequests == 0, "Unresolved Pod authorized Events");

        missing = null;
        deployment = Deployment.Replace("\"dep\"", "\"replacement\"", StringComparison.Ordinal);
        var mismatch = await Read(new IncidentAgent.Pod(Name));
        Expect(mismatch.Status == "Forbidden" && mismatch.Operations.KubernetesRequests == 3 &&
            !mismatch.Rows.Single().TryGetProperty("controllerChain", out _), "Recreated Deployment exposed a chain");
        deployment = Deployment;
        var inventory = await Read(new Pods("backend"));
        Expect(inventory.Status == "Success" && inventory.Rows.Single().GetProperty("ownership").GetString() == "verified",
            "Owned inventory");
        var owned = inventory.Rows.Single();
        var chain = owned.GetProperty("controllerChain");
        var parent = chain.GetProperty("deployment");
        Expect(owned.GetProperty("identity").GetProperty("owner").GetProperty("uid").GetString() == "rs" &&
            chain.GetProperty("replicaSetResourceVersion").GetString() == "23" &&
            parent.GetProperty("name").GetString() == "backend" && parent.GetProperty("uid").GetString() == "dep" &&
            parent.GetProperty("resourceVersion").GetString() == "29" && inventory.Operations.KubernetesRequests == 3,
            "Verified controller chain lost identity, version or accounting");
        var time = DateTime.UtcNow.AddSeconds(-1);
        object Event(string uid, string name, DateTime stamp, string reporter) => new
        {
            metadata = new { uid = "event" }, involvedObject = new { uid, name, kind = "Pod", @namespace = Ns },
            reason = "Unhealthy", message = "Readiness probe failed: HTTP probe failed with statuscode: 404",
            reportingComponent = reporter, source = new { component = "kubelet" }, lastTimestamp = stamp
        };
        events = JsonSerializer.Serialize(new { metadata = new { resourceVersion = "3" }, items = new[] {
            Event(Uid, Name, time, ""), Event(Uid, Name, time, "other"), Event(Uid, Name, time.AddHours(-2), "kubelet"),
            Event(Uid, Name, time.AddHours(2), "kubelet"), Event(Uid, "api-ab-cd", time, "kubelet"),
            Event(Guid.NewGuid().ToString(), Name, time, "kubelet") } });
        missing = Name; // A verified subject may have disappeared before Events are read.
        var result = await Read(new Events(Uid));
        Expect(result.Rows.Count == 2 && result.Rows[0].GetProperty("reporter").GetString() == "kubelet" &&
            result.Rows[1].GetProperty("reporter").ValueKind == JsonValueKind.Null &&
            result.Rows[0].GetProperty("subjectBasis").GetString() == "previouslyVerifiedPod" &&
            result.Rows[0].GetProperty("involvedUid").GetString() == Uid && api.Last!.Contains("fieldSelector="),
            "Event attribution, reporter precedence and time window");
        var otherSession = new EvidenceSession(directory, provider);
        var denied = (await otherSession.Execute([new Events(Uid)], default)).Single();
        Expect(denied.Status == "Forbidden" && denied.Operations.KubernetesRequests == 0, "Event authorization leaked across sessions");

        missing = null;
        foreach (bool previous in new[] { false, true })
        {
            podReads = 0;
            var logs = await Read(new Logs(Name, Uid, "backend", previous, 4, 37));
            var query = System.Web.HttpUtility.ParseQueryString(logQuery!);
            Expect(logs.Status == "Success" && logs.Rows.Count == 2 && logs.Operations.KubernetesRequests == 5 &&
                logs.Rows[0].GetProperty("containerId").GetString() == (previous ? "prior" : "current") &&
                query["previous"] == previous.ToString().ToLowerInvariant() && query["container"] == "backend" &&
                query["sinceSeconds"] == "37" && query["tailLines"] == "5" && query["timestamps"] == "true" &&
                query["limitBytes"] == "65537", "Log identity or actual query parameters");
        }
        foreach (var change in new[] { ("prior", "replacement"), ("current", "replacement"), (Uid, Guid.NewGuid().ToString()), ("containerStatuses", "missing") })
        {
            after = Pod.Replace(change.Item1, change.Item2);
            podReads = 0;
            var logs = await Read(new Logs(Name, Uid, "backend", true));
            Expect(logs.Status == "Partial" && logs.Operations.KubernetesRequests == 5 &&
                logs.Rows.Single().GetProperty("attribution").GetString() == "unverified", "Log replacement");
        }
        pod = after = Pod.Replace("containerStatuses", "missing");
        logQuery = null;
        var unknown = await Read(new Logs(Name, Uid, "backend"));
        Expect(unknown.Status == "Partial" && unknown.Operations.KubernetesRequests == 3 &&
            unknown.Rows.Single().GetProperty("attribution").GetString() == "unverified" &&
            logQuery == null, "Missing container identity");
        pod = after = Pod;
        missing = "log";
        var nested = await Read(new Logs(Name, Uid, "backend"));
        Expect(nested.Status == "Partial" && nested.TargetIdentity?.GetProperty("uid").GetString() == Uid &&
            nested.Rows[0].GetProperty("failureSource").GetString() == "pods/log", "Nested log failure");

        var registrationSession = new EvidenceSession(directory, provider);
        async Task<EvidenceView> RegistrationRead(Tool tool) =>
            (await registrationSession.Execute([tool], default, journalRegistrations: true)).Single();
        missing = Name;
        var missingPod = await RegistrationRead(new Logs(Name, Uid, "backend"));
        missing = "log";
        var missingLogs = await RegistrationRead(new Logs(Name, Uid, "backend"));
        var registrations = File.ReadLines(Path.Combine(directory, registrationSession.Id + ".jsonl"))
            .Select(line => JsonSerializer.Deserialize<JsonElement>(line).GetProperty("eventSubjectsAdded")).ToArray();
        Expect(missingPod.Status == "NotFound" && missingPod.Rows.Count == 0 &&
            missingPod.Operations.KubernetesRequests == 1 && !registrations[0].EnumerateObject().Any() &&
            missingLogs.Status == "Partial" && missingLogs.Operations.KubernetesRequests == 4 &&
            missingLogs.Rows.Single().GetProperty("failureStatus").GetString() == "NotFound" &&
            registrations[1].GetProperty(Uid).GetString() == Name,
            "Pre-ownership Pod failure and post-ownership log failure registered the same way");

        // The pinned client can cancel before it enters the accounting handler.
        var cancelledCalls = new OperationCounts();
        int dispatches = api.Calls;
        OperationCounts.Current.Value = cancelledCalls;
        var cancelled = new CancellationToken(canceled: true);
        try
        {
            foreach (var dispatch in new Func<Task>[] {
                () => k.CoreV1.ReadNamespacedPodLogAsync(Name, Ns, cancellationToken: cancelled),
                () => k.CoreV1.ReadNamespacedPodAsync(Name, Ns, cancellationToken: cancelled) })
            {
                try { await dispatch(); throw new Exception("Cancelled Kubernetes call returned a response"); }
                catch (OperationCanceledException) { }
            }
        }
        finally { OperationCounts.Current.Value = null; }
        Expect(cancelledCalls.KubernetesRequests == 0 && api.Calls == dispatches,
            "A cancellation before dispatch was charged as a Kubernetes request");
        missing = null;
        interruptLogs = true;
        var interruptedLogs = await RegistrationRead(new Logs(Name, Uid, "backend"));
        Expect(interruptedLogs.Status == "Partial" && interruptedLogs.Operations.KubernetesRequests == 4 &&
            interruptedLogs.Rows.Single().GetProperty("failureSource").GetString() == "pods/log" &&
            interruptedLogs.Rows.Single().GetProperty("failureStatus").GetString() == "Timeout",
            "A cancellation after dispatch did not retain the Kubernetes request charge");

        api.Respond = null;
        api.Body = """{"metadata":{"namespace":"incident-lab","name":"backend"},"spec":{"selector":{"app":"backend","tier":"database","private-CANARY":"CANARY"}}}""";
        var service = await Read(new IncidentAgent.Service("backend"));
        var selector = await Read(new History(service.EvidenceId, service.NextOffset!.Value));
        Expect(service.Status == "Partial" && service.Rows.Single().GetProperty("kind").GetString() == "Service" &&
            service.Rows.Single().GetProperty("excludedSelectorCount").GetInt32() == 1 &&
            selector.Rows.Single().GetProperty("selectorValue").GetString() == "database", "Safe selector detail");
        api.Body = """
            {"metadata":{"resourceVersion":"10","continue":"opaque-value"},"items":[{"metadata":{"namespace":"incident-lab","uid":"slice","name":"backend-page"},"addressType":"IPv4",
            "endpoints":[{"addresses":["10.244.1.7"],"conditions":{},"targetRef":{"name":"backend-ab-cd","kind":"Pod","uid":"pod"}}]}]}
            """;
        var page = await Read(new Endpoints("backend"));
        Expect(page.Status == "Partial" && page.Cursor != null && page.Rows[1].GetProperty("target").GetProperty("uid").GetString() == "pod",
            "Nonempty EndpointSlice page");
        api.Body = api.Body.Replace(",\"continue\":\"opaque-value\"", "").Replace("10.244.1.7", "10.244.2.3");
        var next = await Read(new Endpoints("backend", page.Cursor));
        Expect(next.Status == "Success" && next.Cursor == null && next.Rows[1].GetProperty("addresses")[0].GetString() == "10.244.2.3" &&
            api.Last!.Contains("continue=opaque-value") && Uri.UnescapeDataString(api.Last).Contains("kubernetes.io/service-name=backend"),
            "EndpointSlice continuation lost or changed scope");

        await EndpointSliceContracts(api, session);

        foreach (bool declared in new[] { true, false })
        {
            byte[] bytes = new byte[2 * 1024 * 1024 + 1];
            api.Respond = _ => new(HttpStatusCode.OK) { Content = declared ? new ByteArrayContent(bytes)
                : new StreamContent(new NonSeekableStream(bytes)) };
            var limited = await Read(new IncidentAgent.Service("backend"));
            Expect(limited.Status == "Partial" && limited.Rows.Count == 0 && limited.Limitation!.Contains("response exceeded") &&
                limited.Operations.KubernetesRequests == 1, "Production Kubernetes response limit");
        }
        Expect(!File.ReadAllText(Path.Combine(directory, session.Id + ".jsonl")).Contains("CANARY"), "Restricted data in journal");
    }

    private static async Task EndpointSliceContracts(StubHandler api, EvidenceSession session)
    {
        // Reduced Kubernetes v1.36.4 response from the zero-backend diagnostic run.
        const string placeholder = """
            {"kind":"EndpointSliceList","apiVersion":"discovery.k8s.io/v1","metadata":{"resourceVersion":"20"},
             "items":[{"metadata":{"name":"backend-placeholder","namespace":"incident-lab","uid":"slice-uid","resourceVersion":"19",
             "labels":{"kubernetes.io/service-name":"backend","endpointslice.kubernetes.io/managed-by":"endpointslice-controller.k8s.io"}},
             "addressType":"IPv4","endpoints":null,"ports":null}]}
            """;
        async Task<EvidenceView> Read(string body)
        {
            api.Body = body;
            return (await session.Execute([new Endpoints("backend")], default)).Single();
        }
        foreach (string endpoints in new[] { "\"endpoints\":null,", "\"endpoints\":[],", "" })
        {
            var view = await Read(placeholder.Replace("\"endpoints\":null,", endpoints));
            var summary = view.Rows.Single();
            Expect(view.Status == "Success" && view.Cursor == null && view.Limitation == null &&
                summary.GetProperty("kind").GetString() == "EndpointSlice" &&
                view.ResourceVersion == "20" && summary.GetProperty("endpointCount").GetInt32() == 0 &&
                summary.GetProperty("identity").GetProperty("uid").GetString() == "slice-uid" &&
                view.Operations.KubernetesRequests == 1, "Complete empty EndpointSlice observation");
        }
        foreach (var (body, path) in new[]
        {
            ("""{"items":[]}""", "EndpointSliceList.metadata.resourceVersion"),
            ("""{"metadata":{"resourceVersion":"20"}}""", "EndpointSliceList.items"),
            ("""{"metadata":{"resourceVersion":"20"},"items":[null]}""", "EndpointSlice.metadata.name"),
            (placeholder.Replace("slice-uid", ""), "EndpointSlice.metadata.uid"),
            (placeholder.Replace("\"addressType\":\"IPv4\",", ""), "EndpointSlice.addressType"),
            (placeholder.Replace("\"endpoints\":null", "\"endpoints\":[{}]"), "EndpointSlice.endpoints[].addresses")
        })
        {
            var view = await Read(body);
            Expect(view.Status == "Partial" && view.Rows.Count == 0 && view.Limitation?.EndsWith(path) == true,
                $"Incomplete EndpointSlice response: {path}");
        }
    }

    private sealed class FailingStream(Func<Exception> fail) : MemoryStream
    {
        public override ValueTask<int> ReadAsync(Memory<byte> buffer, CancellationToken token = default) => throw fail();
        public override Task<int> ReadAsync(byte[] buffer, int offset, int count, CancellationToken token) => throw fail();
    }

    private sealed class DeadlineStream : MemoryStream
    {
        public override async ValueTask<int> ReadAsync(Memory<byte> buffer, CancellationToken token = default)
        {
            await Task.Delay(Timeout.Infinite, token);
            return 0;
        }
    }

    private sealed class NonSeekableStream(byte[] bytes) : MemoryStream(bytes)
    {
        public override bool CanSeek => false;
    }
}
