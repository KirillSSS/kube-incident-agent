using System.Text.Json;
using IncidentAgent;
using k8s;

internal static class EvidenceAssertionContracts
{
    internal static async Task Run(string directory)
    {
        const string ns = "incident-lab";
        const string deploymentUid = "ff5b25ee-ac0e-436f-85ae-f43c0f1f4933";
        const string serviceUid = "2eb8ca48-e765-4b2d-953b-7ec07831e508";
        // A nonzero workload and a multi-key selector test field attribution without a fault oracle.
        const string deploymentJson = """
            {"metadata":{"name":"api","namespace":"incident-lab","uid":"ff5b25ee-ac0e-436f-85ae-f43c0f1f4933"},
            "spec":{"replicas":3,"template":{"spec":{"containers":[{"name":"api"}]}}},
            "status":{"replicas":2,"availableReplicas":1}}
            """;
        var api = new StubHandler
        {
            Route = path => path.EndsWith("/deployments") ? $$$"""{"items":[{{{deploymentJson}}}],"metadata":{"resourceVersion":"42"}}"""
                : path.Contains("/deployments/") ? deploymentJson : """
                    {"metadata":{"name":"api","namespace":"incident-lab","uid":"2eb8ca48-e765-4b2d-953b-7ec07831e508"},
                    "spec":{"selector":{"app":"api","tier":"edge","unprojected-key":"excluded"}}}
                    """
        };
        using var client = new Kubernetes(new KubernetesClientConfiguration { Host = "https://fixture.invalid" },
            new ResponseLimit(), api);
        var probeTransport = new StubHandler();
        using var probes = new HttpClient(probeTransport);
        var session = new EvidenceSession(directory, new KubernetesEvidence(client, probes));
        async Task<EvidenceView> Read(Tool tool) => (await session.Execute([tool], default)).Single();

        var deployment = await Read(new Workloads());
        var containerDetail = await Read(new Deployment("api", "containers"));
        var service = await Read(new Service("api"));
        var replay = await Read(new History(service.EvidenceId));
        var replicaCount = new EvidenceFieldReference(deployment.ViewId, 0,
            new Entity("Deployment", ns, "api", deploymentUid), EvidenceField.DeploymentDesiredReplicas);
        var selector = new EvidenceFieldReference(service.ViewId, 0,
            new Entity("Service", ns, "api", serviceUid), EvidenceField.ServiceAppSelector);

        void Check(EvidenceAssertionResult want, EvidenceFieldReference reference, JsonElement value,
            params EvidenceView[] views)
        {
            var actual = EvidenceAssertions.Verify(session.Id, views, reference, value);
            if (actual != want)
                throw new Exception($"Typed evidence assertion {reference.Field} expected {want}, got {actual}");
        }

        var three = JsonSerializer.SerializeToElement(3);
        var app = JsonSerializer.SerializeToElement("api");
        Check(EvidenceAssertionResult.Match, replicaCount, three, deployment);
        Check(EvidenceAssertionResult.Match, replicaCount with { Field = EvidenceField.DeploymentActualReplicas },
            JsonSerializer.SerializeToElement(2), deployment);
        Check(EvidenceAssertionResult.Match, replicaCount with { Field = EvidenceField.DeploymentAvailableReplicas },
            JsonSerializer.SerializeToElement(1), deployment);
        Check(EvidenceAssertionResult.Match, selector, app, service, replay);
        Check(EvidenceAssertionResult.ConflictingView, selector, app, service, replay with { EvidenceId = Guid.NewGuid() });
        Check(EvidenceAssertionResult.ValueMismatch, selector, JsonSerializer.SerializeToElement("backend"), service);
        Check(EvidenceAssertionResult.ValueMismatch, selector, JsonSerializer.SerializeToElement("API"), service);
        Check(EvidenceAssertionResult.InvalidValueType, replicaCount, JsonSerializer.SerializeToElement("3"), deployment);
        Check(EvidenceAssertionResult.InvalidValueType, replicaCount, JsonSerializer.SerializeToElement(-1), deployment);
        Check(EvidenceAssertionResult.InvalidValueType, replicaCount, JsonSerializer.Deserialize<JsonElement>("3.0"), deployment);
        Check(EvidenceAssertionResult.ValueMismatch, replicaCount, JsonSerializer.SerializeToElement(0), deployment);
        Check(EvidenceAssertionResult.FieldNotExposed, replicaCount with { Row = -1 }, three, deployment);
        Check(EvidenceAssertionResult.FieldNotExposed, replicaCount with { Row = 1 }, three, deployment);
        Check(EvidenceAssertionResult.ViewNotExposed, replicaCount, three, containerDetail, service);
        Check(EvidenceAssertionResult.FieldNotExposed, replicaCount with { ViewId = containerDetail.ViewId }, three, containerDetail);
        Check(EvidenceAssertionResult.ViewNotExposed, replicaCount, three, deployment with { SessionId = Guid.NewGuid() });
        Check(EvidenceAssertionResult.SubjectMismatch, selector with { Subject = selector.Subject with { Uid = null } }, app, service);
        Check(EvidenceAssertionResult.SubjectMismatch, selector with { Subject = selector.Subject with { Uid = deploymentUid } }, app, service);
        Check(EvidenceAssertionResult.SubjectMismatch, selector with { Subject = selector.Subject with { Namespace = "other" } }, app, service);
        Check(EvidenceAssertionResult.SubjectMismatch, selector, app, service with { Source = new Probe("api", "item") });
        Check(EvidenceAssertionResult.ObservationUnavailable, selector, app, service with { Status = "NotFound" });
        Check(EvidenceAssertionResult.SubjectAbsent, selector, app, service with { Status = "NotFound", Rows = [] });
        Check(EvidenceAssertionResult.ObservationUnavailable, selector, app, service with { Status = "Unavailable" });
        var omitted = service with { Rows = [Row("""{"kind":"Service","identity":IDENTITY}""", service)] };
        var unknown = service with { Rows = [Row("""{"kind":"Service","identity":IDENTITY,"appSelector":null}""", service)] };
        var contradictory = service with
        {
            Rows = [Row("""{"kind":"Service","identity":IDENTITY,"appSelector":"backend"}""", service)]
        };
        Check(EvidenceAssertionResult.FieldNotExposed, selector, app, omitted);
        Check(EvidenceAssertionResult.UnknownValue, selector, app, unknown);
        Check(EvidenceAssertionResult.ConflictingView, selector, app, service, contradictory);
        var fractionalDuplicate = deployment with { Rows = [Row(
            """{"kind":"Deployment","identity":IDENTITY,"desired":3.0,"actual":2,"ready":null,"available":1,"observedGeneration":null,"conditions":null}""",
            deployment)] };
        Check(EvidenceAssertionResult.ConflictingView, replicaCount, three, fractionalDuplicate, deployment);
        Check(EvidenceAssertionResult.UnknownValue, replicaCount with { Field = EvidenceField.DeploymentReadyReplicas },
            JsonSerializer.SerializeToElement(0), deployment);
        var laterView = contradictory with { ViewId = "later-view", EvidenceId = Guid.NewGuid(), Started = service.Ended.AddSeconds(1) };
        Check(EvidenceAssertionResult.Match, selector, app, service, laterView);
        Check(EvidenceAssertionResult.Match, selector with { ViewId = laterView.ViewId },
            JsonSerializer.SerializeToElement("backend"), service, laterView);

        const string sliceUid = "c90d52e9-c7c5-430d-8e02-b9f467ab8e68";
        const string targetUid = "b734b557-f779-4a14-9431-e4432c42ef5e";
        const string targetName = "backend-t1-x3";
        string slices = $$$$"""
            {"metadata":{"resourceVersion":"82","continue":"next"},"items":[
             {"metadata":{"name":"backend-nil","namespace":"incident-lab","uid":"{{{{sliceUid}}}}"},
             "addressType":"IPv4","endpoints":null},
             {"metadata":{"name":"backend-active","namespace":"incident-lab","uid":"{{{{serviceUid}}}}"},
             "addressType":"IPv4","endpoints":[{"addresses":["10.244.0.40"],"conditions":{"ready":false},
             "targetRef":{"kind":"Pod","namespace":"other","name":"{{{{targetName}}}}","uid":"{{{{targetUid}}}}"}}]}]}
            """;
        api.Route = null;
        api.Body = slices;
        var page = await Read(new Endpoints("backend"));
        var zero = JsonSerializer.SerializeToElement(0);
        var count = new EvidenceFieldReference(page.ViewId, 0,
            new("EndpointSlice", ns, "backend-nil", sliceUid), EvidenceField.EndpointSliceEndpointCount);
        Check(EvidenceAssertionResult.MatchApiNormalized, count, zero, page);
        Check(EvidenceAssertionResult.Match, count with { Row = 1, Subject = new("EndpointSlice", ns, "backend-active", serviceUid) },
            JsonSerializer.SerializeToElement(1), page);
        Check(EvidenceAssertionResult.SubjectMismatch, count with { Row = 1 }, zero, page);
        Check(EvidenceAssertionResult.ObservationUnavailable, count, zero, page with { Status = "Timeout" });
        Check(EvidenceAssertionResult.FieldNotExposed, count, zero, page with { Rows = [] });
        var root = new Decision(1, "Finalize", [], new("Observed symptom", new("Pod", ns, targetName, targetUid),
            "Unknown", "Candidate mechanism", [], [], []), []);
        void RejectRoot(EvidenceView view)
        {
            try { root.Validate([view]); }
            catch (DecisionFailure error) when (error.Code == "UnseenRootIdentity") { return; }
            throw new Exception("Out-of-scope endpoint or object identity accepted");
        }
        RejectRoot(page);
        api.Body = slices.Replace("\"namespace\":\"other\",", "");
        RejectRoot(await Read(new Endpoints("backend")));
        api.Body = slices.Replace("\"namespace\":\"other\"", "\"namespace\":\"incident-lab\"");
        root.Validate([await Read(new Endpoints("backend"))]);
        api.Body = slices.Replace("\"endpoints\":null", "\"endpoints\":[]");
        var explicitEmpty = await Read(new Endpoints("backend"));
        Check(EvidenceAssertionResult.Match, count with { ViewId = explicitEmpty.ViewId }, zero, explicitEmpty);

        api.Body = $$$$"""
            {"metadata":{"name":"api","namespace":"incident-lab","uid":"{{{{serviceUid}}}}"},
             "spec":{"type":"ClusterIP","clusterIP":"10.96.5.11","ports":[{"protocol":"TCP","port":8080}]}}
            """;
        var selectorless = await Read(new Service("api"));
        Check(EvidenceAssertionResult.FieldAbsent, selector with { ViewId = selectorless.ViewId }, app, selectorless);
        var wrongName = await Read(new Service("backend"));
        if (wrongName.Status != nameof(Status.Forbidden) || wrongName.Rows.Count != 0)
            throw new Exception("A named resource read accepted a different Service");
        probeTransport.Body = """{"status":"ready"}""";
        var probe = await Read(new Probe("api", "ready"));
        var status = selector with { ViewId = probe.ViewId, Field = EvidenceField.ProbeHttpStatus };
        Check(EvidenceAssertionResult.Match, status, JsonSerializer.SerializeToElement(200), probe);
        Check(EvidenceAssertionResult.SubjectMismatch, status, JsonSerializer.SerializeToElement(200),
            probe with { Source = new Probe("api", "live") });
        probeTransport.Respond = _ => throw new HttpRequestException();
        var interrupted = await Read(new Probe("api", "ready"));
        Check(EvidenceAssertionResult.ObservationUnavailable, status with { ViewId = interrupted.ViewId },
            JsonSerializer.SerializeToElement(200), interrupted);

        api.Body = $$$$"""
            {"metadata":{"name":"api-config","namespace":"incident-lab","uid":"{{{{deploymentUid}}}}"},
             "data":{"UPSTREAM_TIMEOUT_MS":"02000"}}
            """;
        var config = await Read(new Config("api-config"));
        var timeout = new EvidenceFieldReference(config.ViewId, 0, new("ConfigMap", ns, "api-config", deploymentUid),
            EvidenceField.ConfigUpstreamTimeoutMs);
        Check(EvidenceAssertionResult.MatchProjectionNormalized, timeout, JsonSerializer.SerializeToElement(2000), config);
    }

    private static JsonElement Row(string template, EvidenceView view) =>
        JsonSerializer.Deserialize<JsonElement>(template.Replace("IDENTITY",
            view.Rows[0].GetProperty("identity").GetRawText(), StringComparison.Ordinal));
}
