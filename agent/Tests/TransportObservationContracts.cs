using System.Text.Json;
using System.Text.Json.Nodes;
using IncidentAgent;

internal static class TransportObservationContracts
{
    private const string Attempt = "HTTP probe to Service/backend /internal/v1/items/item-1 reported a transport error before receiving an HTTP response.";
    private const string ServiceUid = "c8180364-8b78-43bb-873c-567c44889bf1";
    private const string DeploymentUid = "36e71475-3d57-4655-bb8b-5356d73f71e6";

    private sealed class Source(string mode) : IEvidenceSource
    {
        public Task<Collection> Read(Tool tool, string? continuation, EventSubjects subjects, CancellationToken token)
        {
            OperationBudget.Current.Value!.Consume();
            OperationCounts.Current.Value!.KubernetesRequests++;
            if (tool is not Probe probe)
                return Task.FromResult(new Collection([new { kind = "Deployment",
                    identity = new { name = "backend", namespaceProperty = "incident-lab", uid = DeploymentUid, resourceVersion = "17" },
                    desired = 0, actual = 0, ready = 0 }], ResourceVersion: "17"));
            if (mode == "missing")
                return Task.FromResult(new Collection([], "Collection did not complete", Outcome: Status.Unavailable));
            OperationBudget.Current.Value.Consume();
            OperationCounts.Current.Value.HttpProbes++;
            var target = new
            {
                kind = "Service", identity = new { name = probe.Target, namespaceProperty = "incident-lab", uid = ServiceUid, resourceVersion = "14" },
                address = "10.96.1.1", path = Catalogue.ProbePath(probe), freshConnection = true,
                requestId = mode == "unbound" ? "" : Guid.NewGuid().ToString("N")
            };
            if (mode == "actual-status")
                return Task.FromResult(new Collection([new { target, statusCode = 503 }], ResourceVersion: "14"));
            return Task.FromResult(new Collection([new { target, statusCode = (int?)null,
                failurePhase = "beforeResponse", failureKind = "transportError" }],
                "HTTP beforeResponse: transportError", ResourceVersion: "14", Outcome: Status.Unavailable));
        }
    }

    internal static async Task Run(string directory, bool export)
    {
        foreach (var mode in new[] { "narrow", "corrected", "abstain", "repeat", "missing", "unbound", "false-status",
            "absence", "cause", "wrong-reference", "wrong-endpoint", "wrong-observation", "mechanism", "actual-status", "baseline" })
        {
            bool baseline = mode == "baseline";
            var incident = new Incident(1, Guid.NewGuid(), "incident-lab", "Item lookup request failed");
            var session = new EvidenceSession(directory, new Source(mode))
                { BoundedSummaryPages = mode is "baseline" or "narrow" };
            var handler = new StubHandler();
            using var http = new HttpClient(handler);
            int corrected = 0;
            handler.Respond = request =>
            {
                var body = JsonNode.Parse(request.Content!.ReadAsStringAsync().Result)!;
                var context = JsonNode.Parse((string)body["messages"]![1]!["content"]!)!;
                var views = context["views"]!.AsArray();
                var probe = views.FirstOrDefault(v => (string?)v!["source"]!["tool"] == "probe_http");
                var workload = views.FirstOrDefault(v => (string?)v!["source"]!["tool"] == "get_deployment");
                Decision decision = new(1, "Abstain", [], null, ["The current evidence does not establish a cause."]);
                Control control = new([], null, null, null);
                var feedback = (string?)context["feedback"];
                if (handler.Calls == 1)
                {
                    decision = new(1, "Investigate", [new("Observe the affected path", new Probe("backend", "item"))], null, []);
                    control = control with { Question = "Does the path return an HTTP response?" };
                }
                else if (probe is not null)
                {
                    var probeId = (string)probe["viewId"]!;
                    if (feedback != null)
                    {
                        corrected++;
                        var field = mode switch
                        {
                            "mechanism" => "control.assessment.mechanismViews",
                            "wrong-observation" => "factualClaims[0].evidenceViews",
                            _ => "control.updates[0].support"
                        };
                        if (!feedback.Contains(field, StringComparison.Ordinal))
                            throw new Exception($"Correction lost the rejected field for {mode}");
                        var rejectedView = mode == "wrong-observation" ? (string)workload!["viewId"]! : probeId;
                        if (mode != "wrong-reference" && !feedback.Contains(rejectedView, StringComparison.Ordinal))
                            throw new Exception($"Correction lost the rejected view for {mode}");
                        if (mode == "corrected" && (!feedback.Contains(Attempt, StringComparison.Ordinal) ||
                            !feedback.Contains("no status, resource absence or cause", StringComparison.Ordinal)))
                            throw new Exception("Correction lost the permitted scope");
                    }
                    var assertion = mode switch
                    {
                        "false-status" or "actual-status" => "Backend returned HTTP 503.",
                        "wrong-endpoint" => Attempt.Replace("/internal/v1/items/item-1", "/health/ready", StringComparison.Ordinal),
                        "absence" => "The Backend Service does not exist.",
                        "corrected" when feedback == null => "The probe proves missing replicas.",
                        "repeat" or "cause" or "baseline" or "abstain" => "The probe proves missing replicas.",
                        _ => Attempt
                    };
                    var observation = new Hypothesis(1, assertion, "Supported",
                        [mode == "wrong-reference" ? probeId + "0" : probeId], []);
                    if (feedback == null || mode is "corrected" or "repeat")
                    {
                        if (workload == null)
                        {
                            decision = new(1, "Investigate", [new("Compare the path with workload capacity", new Deployment("backend"))], null, []);
                            control = new([observation], 1, "Is the workload requesting capacity?", null);
                        }
                        else if (!baseline)
                        {
                            var mechanism = (string)workload["viewId"]!;
                            var candidate = new Candidate(incident.Symptom, new("Deployment", incident.Namespace, "backend", DeploymentUid),
                                "WorkloadAvailability", "Zero desired replicas prevents the Deployment from providing ready capacity.",
                                [new(assertion == "The probe proves missing replicas." ? Attempt : assertion,
                                     [mode == "wrong-observation" ? mechanism : probeId]),
                                 new("The Deployment desired count is zero.", [mechanism])], [], []);
                            decision = new(1, "Finalize", [], candidate, []);
                            control = new([new(2, "The Deployment requests no capacity", "Supported", [mechanism], [])], 2, null,
                                new([probeId], [mode == "mechanism" ? probeId : mechanism], "Inspected desired replica count",
                                    "No ready instances were observed", "Probe does not identify a cause alone", true, "The named Deployment requests zero replicas"));
                        }
                    }
                }
                var reply = FoundationContracts.Reply(ChatCompletions.Sol, decision, [], retention: [], control: control);
                var envelope = JsonNode.Parse(reply.Content.ReadAsStringAsync().Result)!.AsObject();
                envelope["id"] = "chatcmpl-transport-mock";
                envelope["object"] = "chat.completion";
                envelope["choices"]![0]!["index"] = 0;
                reply.Content = new StringContent(envelope.ToJsonString());
                return reply;
            };
            var provider = new ChatCompletions(http, ChatCompletions.Sol, DecisionProtocol.Foundation,
                treatment: baseline ? "B1" : "C1", openAi: true);
            var result = await new Investigation(session, provider, InvestigationLimits.Sol20kInput, 5).Run(incident, default);
            var expected = mode switch
            {
                "narrow" or "corrected" or "actual-status" => "ModelFinalized",
                "repeat" => "CorrectionLimit",
                _ => "ModelAbstained"
            };
            bool needsCorrection = mode is not ("narrow" or "actual-status" or "baseline");
            if (result.TerminationReason != expected || corrected != (needsCorrection ? 1 : 0) || handler.Calls > 5)
                throw new Exception($"Transport fixture {mode} returned {result.TerminationReason} with {corrected} corrections");
            if (export)
                Console.WriteLine(JsonSerializer.Serialize(new { mode, incident, result,
                    journal = Convert.ToBase64String(File.ReadAllBytes(Path.Combine(directory, session.Id + ".jsonl"))) }, Catalogue.Json));
        }
    }
}
