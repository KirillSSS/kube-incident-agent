using System.Net;
using System.Text;
using System.Text.Json;
using IncidentAgent;
using k8s;

// Exercise the CLI's cold-start order before any other serializer has initialized options.
using (var coldClient = new HttpClient(new StubHandler()))
    _ = new ChatCompletions(coldClient, ChatCompletions.Primary).Request("Synthetic cold start");
var temp = Directory.CreateTempSubdirectory();
try
{
    if (args is ["--decision-probe", var arm, var cap, var probeMode])
        return await DecisionProbe.Run(arm, cap, probeMode);
    if (args.FirstOrDefault() == "--provider-replay")
        return args is [_, var model, var mode, var inputLimit, var dispatchLimit]
            ? await ProviderReplay.Run(temp.FullName, model, mode, inputLimit, dispatchLimit) : 2;
    if (args is ["--reliability-review-fixture"])
    {
        await ReliabilityReviewContracts.Export(temp.FullName);
        return 0;
    }
    if (args is ["--tool-binding-fixture"])
    {
        await ToolBindingContracts.Export(temp.FullName);
        return 0;
    }
    if (args is ["--transport-observation-fixture"])
    {
        await TransportObservationContracts.Run(temp.FullName, true);
        return 0;
    }
    if (args is ["--development-fixture"])
    {
        await TreatmentContracts.Run(temp.FullName, true, development: true);
        return 0;
    }
    if (args is ["--qwen-final-fixture"])
    {
        await TreatmentContracts.Run(temp.FullName, true, qwenHigh: true, qwenFinal: true);
        return 0;
    }
    if (args is ["--qwen-high-fixture"])
    {
        await TreatmentContracts.Run(temp.FullName, true, qwenHigh: true);
        return 0;
    }
    if (args is ["--sol-20k-fixture"] or ["--sol-20k-fixture", "--progress"])
    {
        await TreatmentContracts.Run(temp.FullName, true, sol: true, sol20k: true, showProgress: args.Length == 2);
        return 0;
    }
    if (args is ["--sol-fixture"])
    {
        await TreatmentContracts.Run(temp.FullName, true, sol: true);
        return 0;
    }
    if (args is ["--treatment-fixture"])
    {
        await TreatmentContracts.Run(temp.FullName, true);
        return 0;
    }
    if (args is ["--shared-fixture"])
    {
        await SharedReliabilityContracts.Run(temp.FullName, true);
        return 0;
    }
    if (args is ["--trace-fixture"])
    {
        await InvestigationContracts.TypedEvidenceRoundTrip(temp.FullName, export: true);
        return 0;
    }
    if (args is ["--foundation-fixture"])
    {
        await FoundationContracts.Export(temp.FullName);
        return 0;
    }
    await FailureDiagnostics(temp.FullName);
    await Contracts(temp.FullName);
    await Provider(temp.FullName);
    await ProviderSelection();
    await ResourceContracts(temp.FullName);
    await ConfigurationProjectionContracts(temp.FullName);
    await ReviewContracts.Run(temp.FullName);
    await EvidenceAssertionContracts.Run(temp.FullName);
    await FoundationContracts.Run(temp.FullName);
    await InvestigationContracts.Run(temp.FullName);
    await SharedReliabilityContracts.Run(temp.FullName, false);
    await TreatmentContracts.Run(temp.FullName, false);
    await TreatmentContracts.Run(temp.FullName, false, sol: true);
    await TransportObservationContracts.Run(temp.FullName, false);
    await ReplayTransportContracts.Run();
    Console.WriteLine("T05.1 offline investigation contracts passed.");
    Console.WriteLine("T04 contract and typed-client boundary tests passed.");
    return 0;
}
finally { temp.Delete(true); }

static void Check(bool condition, string message)
{
    if (!condition) throw new Exception(message);
}

static async Task ProviderSelection()
{
    Check(InvestigationCli.SelectProvider(null, "development-qwen-high", null) == (false, "development-qwen-high") &&
        InvestigationCli.SelectProvider("groq", null, null) == (false, null) &&
        InvestigationCli.SelectProvider("openai", null, "development-sol-medium") == (true, "development-sol-medium") &&
        InvestigationCli.SelectProvider("openai", null, "development-sol-medium-20k") == (true, "development-sol-medium-20k"),
        "Unexpected provider selection");
    foreach (var selection in new (string?, string?, string?)[] {
        (null, null, "development-sol-medium"), ("openai", null, null),
        ("openai", "free", "development-sol-medium"), ("groq", null, "development-sol-medium"),
        ("unknown", null, null) })
    {
        try { InvestigationCli.SelectProvider(selection.Item1, selection.Item2, selection.Item3); }
        catch (InvalidDataException) { continue; }
        throw new Exception("Incompatible provider settings fell back");
    }
    foreach (var (endpoint, other) in new[] {
        (ChatCompletions.GroqEndpoint, ChatCompletions.OpenAiEndpoint),
        (ChatCompletions.OpenAiEndpoint, ChatCompletions.GroqEndpoint) })
    {
        using var http = new HttpClient(new SingleRequest(endpoint));
        try { await http.PostAsync(other, new StringContent("{}")); }
        catch (HttpRequestException error) when (error.Message.Contains("forbids", StringComparison.Ordinal)) { continue; }
        throw new Exception("Credential transport allowed a cross-provider request");
    }
}

static async Task FailureDiagnostics(string dir)
{
    const string secret = "private-canary";
    var denied = new HttpRequestException(HttpRequestError.SecureConnectionError, secret);
    var refused = new HttpRequestException(secret, new System.Net.Sockets.SocketException(
        (int)System.Net.Sockets.SocketError.ConnectionRefused));
    foreach (var (error, reason) in new (Exception, string)[] {
        (denied, "TLS"), (refused, "ConnectionRefused"), (new OperationCanceledException(secret), "timed out"),
        (new InvalidDataException(secret), "Authenticated identity") })
    {
        var message = ReaderFailure.Describe("identity verification", error);
        Check(message.Contains(reason) && !message.Contains(secret), "Unsafe or ambiguous identity diagnostic");
    }
    var file = Path.Combine(dir, secret);
    File.WriteAllText(file, "");
    var session = new EvidenceSession(file, new FakeSource());
    try { await session.Execute([new Workloads()], default); }
    catch (EvidencePersistenceException failure)
    {
        var message = ReaderFailure.Describe("evidence collection", failure);
        Check(message.Contains("evidence volume") && !message.Contains(secret), "Unsafe persistence diagnostic");
        return;
    }
    throw new Exception("Journal failure returned a successful view");
}

static async Task Reject(Func<Task> run, Status status)
{
    try { await run(); }
    catch (EvidenceFailure ex) when (ex.Status == status) { return; }
    throw new Exception("Expected rejection " + status);
}

static async Task Contracts(string dir)
{
    var source = new FakeSource();
    var session = new EvidenceSession(dir, source);
    var invalid = new Tool[] { new Config("other"), new Probe("127.0.0.1", "item"),
        new Probe("backend", "/anything"), new Pod("../pod"), new Logs("api-ab-cd", Guid.NewGuid().ToString(), "api", Lines: 101) };
    foreach (var tool in invalid)
        await Reject(() => session.Execute([new Workloads(), tool], default), Status.InvalidArguments);
    Check(source.Calls == 0, "Invalid batch executed");
    foreach (var json in new[] { """{"tool":"delete_pod"}""", """{"tool":"list_pods","namespace":"default"}""",
        """{"tool":"list_pods","app":"api","app":"backend"}""" })
    {
        try { JsonSerializer.Deserialize<Tool>(json, Catalogue.Json); }
        catch (JsonException) { continue; }
        throw new Exception("Unsafe JSON accepted");
    }

    var first = (await session.Execute([new Pods()], default))[0];
    Check(first.Status == "Partial" && first.NextOffset == 5 && first.TotalStoredRows == 8, "Incomplete view bounds");
    var detail = (await session.Execute([new History(first.EvidenceId, 5)], default))[0];
    Check(detail.Rows[^1].GetString() == "rare" && detail.Started == first.Started &&
        detail.EvidenceId == first.EvidenceId && source.Calls == 1, "Historical detail lost");
    await Reject(() => new EvidenceSession(dir, source).Execute([new History(first.EvidenceId)], default), Status.Unavailable);
    await Reject(() => session.Execute([new Workloads(first.Cursor)], default), Status.Unavailable);
    var next = (await session.Execute([new Pods(Cursor: first.Cursor)], default))[0];
    Check(source.Continuation == "opaque" && next.EvidenceId != first.EvidenceId, "Invalid page binding");
    var repeated = (await session.Execute([new Pods()], default))[0];
    Check(repeated.EvidenceId != first.EvidenceId && repeated.Started >= first.Ended, "Stale live read");
    var results = await session.Execute([new Deployment("api"), new Service("backend")], default);
    Check(results[0].Status == "Timeout" && results[1].Status == "Success", "Independent failure erased success");
    using var cancel = new CancellationTokenSource();
    source.Cancel = cancel;
    results = await session.Execute([new Deployment("api"), new Pods()], cancel.Token);
    Check(results.Count == 1 && results[0].Status == "Cancelled", "Cancelled batch continued");
}

static async Task Provider(string dir)
{
    var api = new StubHandler();
    using var k = new Kubernetes(new KubernetesClientConfiguration { Host = "https://test.invalid" }, api);
    var http = new StubHandler();
    using var probes = new HttpClient(http);
    var session = new EvidenceSession(dir, new KubernetesEvidence(k, probes));
    async Task<EvidenceView> Run(Tool tool) => (await session.Execute([tool], default))[0];

    api.Body = """{"metadata":{"namespace":"incident-lab","name":"api-config","uid":"a","resourceVersion":"opaque"},"data":{"password":"CANARY","BACKEND_BASE_URL":"http://alice:CANARY@host/","UPSTREAM_TIMEOUT_MS":"2000"}}""";
    var config = await Run(new Config("api-config"));
    var json = JsonSerializer.Serialize(config);
    Check(config.ResourceVersion == "opaque" && json.Contains("2000") && !json.Contains("CANARY"), "Unsafe ConfigMap");
    api.Code = HttpStatusCode.Forbidden;
    Check((await Run(new Service("api"))).Status == "Forbidden", "RBAC error lost");
    api.Code = HttpStatusCode.NotFound;
    Check((await Run(new Deployment("backend"))).Status == "NotFound", "Missing resource status lost");
    api.Code = HttpStatusCode.OK;
    api.Body = """{"metadata":{"namespace":"incident-lab","name":"backend","uid":"b"},"spec":{"type":"ClusterIP","clusterIP":"169.254.169.254","ports":[{"port":8080,"protocol":"TCP"}]}}""";
    Check((await Run(new Probe("backend","item"))).Status == "Forbidden" && http.Calls == 0, "Unsafe destination");
    api.Body = api.Body.Replace("169.254.169.254", "10.96.1.1");
    http.Body = """{"id":"item-1","name":"Item One","priceCents":1250,"available":true,"debug":"CANARY"}""";
    var response = await Run(new Probe("backend","item"));
    Check(response.Status == "Partial" && response.Rows[0].GetProperty("excludedFieldCount").GetInt32() == 1 && http.Last == "http://10.96.1.1:8080/internal/v1/items/item-1" &&
        http.RequestId?.Length == 32 && http.Close && !JsonSerializer.Serialize(response).Contains("CANARY"), "Probe contract");
    http.Body = new string('x', 4097);
    Check((await Run(new Probe("backend","live"))).Status == "Partial", "Unbounded body");

    var uid = Guid.NewGuid().ToString();
    api.Route = path => path switch
    {
        "/api/v1/namespaces/incident-lab/pods/api-ab-cd" => $$$"""
            {"metadata":{"namespace":"incident-lab","name":"api-ab-cd","uid":"{{{uid}}}","labels":{"app":"api"},
            "ownerReferences":[{"controller":true,"kind":"ReplicaSet","name":"api-ab","uid":"rs"}]},
            "spec":{"containers":[{"name":"api"}]},"status":{"phase":"Running","containerStatuses":[{"name":"api","containerID":"runtime://api"}]}}
            """,
        "/apis/apps/v1/namespaces/incident-lab/replicasets/api-ab" => """
            {"metadata":{"name":"api-ab","namespace":"incident-lab","uid":"rs","ownerReferences":[{"kind":"Deployment","name":"api","uid":"dep","controller":true}]}}
            """,
        "/apis/apps/v1/namespaces/incident-lab/deployments/api" => """{"metadata":{"name":"api","namespace":"incident-lab","uid":"dep"}}""",
        "/api/v1/namespaces/incident-lab/pods/api-ab-cd/log" => """
            2026-11-27T12:00:00Z {"requestId":"req","operation":"backend_lookup","errorCategory":"dns","upstreamHost":"absent.incident-lab.svc.cluster.local.","extra":"CANARY"}
            2026-11-27T12:00:00Z malformed CANARY
            """,
        _ => throw new Exception("Unexpected request " + path)
    };
    Check((await Run(new Logs("api-ab-cd", Guid.NewGuid().ToString(), "api"))).Status == "Forbidden", "Stale Pod accepted");
    var logs = await Run(new Logs("api-ab-cd", uid, "api", RequestId:"req"));
    json = JsonSerializer.Serialize(logs);
    Check(logs.Status == "Partial" && json.Contains("backend_lookup") && !json.Contains("CANARY"), "Unsafe or missing log detail");
    string backendUid = Guid.NewGuid().ToString();
    api.Route = path => path switch
    {
        "/api/v1/namespaces/incident-lab/pods/backend-ab-cd" => $$$"""
            {"metadata":{"name":"backend-ab-cd","namespace":"incident-lab","uid":"{{{backendUid}}}","labels":{"app":"backend"},
            "ownerReferences":[{"controller":true,"kind":"ReplicaSet","name":"backend-ab","uid":"rs"}]},
            "spec":{"containers":[{"name":"backend","ports":[{"containerPort":8080}]}]},
            "status":{"phase":"Running","podIP":"10.244.2.3"}}
            """,
        "/apis/apps/v1/namespaces/incident-lab/replicasets/backend-ab" => """
            {"metadata":{"name":"backend-ab","namespace":"incident-lab","uid":"rs","ownerReferences":[{"kind":"Deployment","name":"backend","uid":"dep","controller":true}]}}
            """,
        "/apis/apps/v1/namespaces/incident-lab/deployments/backend" => """{"metadata":{"name":"backend","namespace":"incident-lab","uid":"dep"}}""",
        _ => throw new Exception("Unexpected request " + path)
    };
    http.Body = """{"status":"ready"}""";
    var direct = await Run(new Probe("backend-pod", "ready", "backend-ab-cd", backendUid));
    Check(direct.Status == "Success" && http.Last == "http://10.244.2.3:8080/health/ready", "Direct owned Pod");
    var allowed = api.Route;
    api.Route = path => allowed(path).Replace("10.244.2.3", "127.0.0.1");
    int calls = http.Calls;
    Check((await Run(new Probe("backend-pod", "ready", "backend-ab-cd", backendUid))).Status == "Forbidden" &&
        http.Calls == calls, "Loopback Pod probe");
    Check(!File.ReadAllText(Path.Combine(dir, session.Id + ".jsonl")).Contains("CANARY"), "Secret persisted");
}

static async Task ResourceContracts(string dir)
{
    var api = new StubHandler();
    using var client = new Kubernetes(new KubernetesClientConfiguration { Host = "https://test.invalid" }, api);
    using var probes = KubernetesEvidence.CreateProbeClient();
    var session = new EvidenceSession(dir, new KubernetesEvidence(client, probes));
    const string deployment = """
        {"metadata":{"namespace":"incident-lab","name":"backend","uid":"dep","resourceVersion":"rv1"},
        "spec":{"replicas":0,"template":{"spec":{"containers":[{"name":"backend",
        "readinessProbe":{"httpGet":{"path":"/health/missing","port":8080}},
        "env":[{"name":"PASSWORD","value":"CANARY"},{"name":"BACKEND_BASE_URL","value":"http://absent.incident-lab.svc.cluster.local.:8080"}]}]}}},
        "status":{"replicas":0,"conditions":[{"type":"Available","status":"False","message":"CANARY"}]}}
        """;
    api.Body = deployment;
    var detail = (await session.Execute([new Deployment("backend", "containers")], default))[0];
    var json = JsonSerializer.Serialize(detail);
    Check(detail.Status == "Success" && json.Contains("absent.incident-lab.svc.cluster.local.") &&
        json.Contains("/health/missing") && !json.Contains("CANARY") && detail.TargetIdentity.HasValue, "Named configuration detail");
    api.Body = """{"metadata":{"resourceVersion":"rv2","continue":"private-cursor"},"items":[""" + deployment + "]}";
    var list = (await session.Execute([new Workloads()], default))[0];
    Check(list.Rows.Single().GetProperty("desired").GetInt32() == 0 && list.Cursor != null &&
        !JsonSerializer.Serialize(list).Contains("private-cursor"), "Workload pagination");
    api.Body = """{"metadata":{"resourceVersion":"rv"},"items":[]}""";
    foreach (var tool in new Tool[] {new Pods(), new Endpoints("backend")})
        Check((await session.Execute([tool], default))[0] is {Status: "Success", Rows.Count: 0}, "Empty scoped page");
    api.Body = """{"metadata":{"namespace":"incident-lab","name":"backend"},"spec":{"selector":{"app":"unavailable-backend"},"ports":[{"port":8080,"targetPort":8080}]}}""";
    var service = (await session.Execute([new Service("backend")], default))[0];
    Check(service.Rows.Single().GetProperty("appSelector").GetString() == "unavailable-backend", "Service selector lost");
    api.Body = """{"metadata":{"namespace":"incident-lab","name":"api"}}""";
    var incomplete = (await session.Execute([new Deployment("api")], default))[0];
    Check(incomplete.Status == "Partial" && incomplete.Rows.Count == 0, "Malformed Kubernetes object treated as complete");
    api.Body = """{"status":{"userInfo":{"username":"system:admin"}}}""";
    bool denied = false;
    try { await Authentication.Verify(client, default); }
    catch (InvalidDataException) { denied = true; }
    Check(denied, "Admin identity accepted");
    api.Body = api.Body.Replace("system:admin", Authentication.Reader);
    await Authentication.Verify(client, default);
    var path = Path.Combine(dir, "credential");
    File.WriteAllText(path, """{"apiVersion":"v1","kind":"Config","users":[{"user":{"exec":{"command":"invalid"}}}]}""");
    try { Authentication.External(path); }
    catch (InvalidDataException) { return; }
    throw new Exception("Unsupported external credential accepted");
}

static async Task ConfigurationProjectionContracts(string dir)
{
    const string allowedOrigin = "http://backend.incident-lab.svc.cluster.local:8080";
    const string restrictedOrigin = "https://review.invalid";
    var api = new StubHandler();
    using var client = new Kubernetes(new KubernetesClientConfiguration { Host = "https://test.invalid" }, api);
    using var probes = KubernetesEvidence.CreateProbeClient();
    var session = new EvidenceSession(dir, new KubernetesEvidence(client, probes));
    async Task<EvidenceView> Read(Tool tool) => (await session.Execute([tool], default)).Single();

    api.Body = $$$"""{"metadata":{"namespace":"incident-lab","name":"api-config"},"data":{"BACKEND_BASE_URL":"{{{allowedOrigin}}}","UPSTREAM_TIMEOUT_MS":"2000"}}""";
    var config = await Read(new Config("api-config"));
    var row = config.Rows.Single();
    Check(config.Status == "Success" && row.GetProperty("restrictedSettings").GetArrayLength() == 0 &&
        row.GetProperty("settings").GetProperty("BACKEND_BASE_URL").GetString() == allowedOrigin &&
        row.GetProperty("settings").GetProperty("UPSTREAM_TIMEOUT_MS").GetInt32() == 2000, "Allowed ConfigMap values");
    api.Body = api.Body.Replace(allowedOrigin, restrictedOrigin).Replace("2000", "90000");
    config = await Read(new Config("api-config"));
    row = config.Rows.Single();
    var restricted = row.GetProperty("restrictedSettings").EnumerateArray().Select(e => e.GetString()).ToHashSet();
    Check(config.Status == "Partial" && config.Limitation != null && row.GetProperty("excludedSettingCount").GetInt32() == 2 &&
        restricted.SetEquals(["BACKEND_BASE_URL", "UPSTREAM_TIMEOUT_MS"]) &&
        row.GetProperty("settings").EnumerateObject().All(e => e.Value.ValueKind == JsonValueKind.Null),
        "Restricted ConfigMap values must be identified");
    api.Body = """{"metadata":{"namespace":"incident-lab","name":"api-config"},"data":{}}""";
    config = await Read(new Config("api-config"));
    Check(config.Status == "Success" && !config.Rows.Single().GetProperty("settings").EnumerateObject().Any() &&
        config.Rows.Single().GetProperty("restrictedSettings").GetArrayLength() == 0, "Absent ConfigMap values");

    var environment = $$$"""
        {"metadata":{"namespace":"incident-lab","name":"api"},"spec":{"template":{"spec":{"containers":[{"name":"api","env":[
            {"name":"BACKEND_BASE_URL","value":"{{{allowedOrigin}}}"},
            {"name":"UPSTREAM_TIMEOUT_MS","value":"2000"}
        ]}]}} }}
        """;
    api.Body = environment;
    var tool = new Deployment("api", "containers");
    var detail = await Read(tool);
    var entries = detail.Rows.Single().GetProperty("environment");
    Check(detail.Status == "Success" && entries[0].GetProperty("value").GetString() == allowedOrigin &&
        entries[1].GetProperty("value").GetInt32() == 2000 &&
        entries.EnumerateArray().All(e => e.GetProperty("valueStatus").GetString() == "included"),
        "Allowed literal environment values");
    api.Body = environment.Replace(allowedOrigin, restrictedOrigin).Replace("2000", "90000");
    detail = await Read(tool);
    row = detail.Rows.Single();
    Check(detail.Status == "Partial" && detail.Limitation != null && row.GetProperty("excludedEnvironmentCount").GetInt32() == 2 &&
        row.GetProperty("environment").EnumerateArray().All(e => e.GetProperty("valueStatus").GetString() == "restricted" &&
            e.GetProperty("value").ValueKind == JsonValueKind.Null), "Restricted literal environment values");
    api.Body = """
        {"metadata":{"namespace":"incident-lab","name":"api"},"spec":{"template":{"spec":{"containers":[{"name":"api","env":[
            {"name":"BACKEND_BASE_URL","valueFrom":{"configMapKeyRef":{"name":"api-config","key":"BACKEND_BASE_URL"}}},
            {"name":"UPSTREAM_TIMEOUT_MS"}
        ]}]}}}}
        """;
    detail = await Read(tool);
    entries = detail.Rows.Single().GetProperty("environment");
    Check(detail.Status == "Success" && entries[0].GetProperty("valueStatus").GetString() == "reference" &&
        entries[0].GetProperty("reference").GetProperty("name").GetString() == "api-config" &&
        entries[1].GetProperty("valueStatus").GetString() == "absent", "Allowed reference and absent literal");
    var journal = File.ReadAllText(Path.Combine(dir, session.Id + ".jsonl"));
    Check(!journal.Contains(restrictedOrigin) && !journal.Contains("90000"), "Restricted values persisted");
}

sealed class FakeSource : IEvidenceSource
{
    public int Calls;
    public string? Continuation;
    public CancellationTokenSource? Cancel;
    public Task<Collection> Read(Tool tool, string? continuation, EventSubjects subjects, CancellationToken token)
    {
        Calls++;
        Continuation = continuation;
        if (tool is Deployment)
        {
            Cancel?.Cancel();
            throw new OperationCanceledException();
        }
        return Task.FromResult(tool is Pods
            ? new Collection(["1","2","3","4","5","6","7",new string('z', 5000),"rare"], Next:"opaque")
            : new Collection(["ok"]));
    }
}

sealed class StubHandler : DelegatingHandler
{
    public string Body = "{}";
    public Func<string,string>? Route;
    public Func<HttpRequestMessage,HttpResponseMessage>? Respond;
    public HttpStatusCode Code = HttpStatusCode.OK;
    public string? Last, RequestId;
    public bool Close;
    public int Calls;
    protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken token)
    {
        Calls++;
        Last = request.RequestUri!.ToString();
        Close = request.Headers.ConnectionClose == true;
        RequestId = request.Headers.TryGetValues("X-Request-ID", out var ids) ? ids.Single() : null;
        if (Respond != null)
        {
            var response = Respond(request);
            response.RequestMessage = request;
            return Task.FromResult(response);
        }
        return Task.FromResult(new HttpResponseMessage(Code) { RequestMessage = request,
            Content = new StringContent(Route?.Invoke(request.RequestUri.AbsolutePath) ?? Body, Encoding.UTF8, "application/json") });
    }
}
