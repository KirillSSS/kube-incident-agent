using System.Text.Json;
using System.Text.Json.Nodes;
using IncidentAgent;

internal static class TreatmentContracts
{
    private sealed class Source(string mode) : IEvidenceSource
    {
        private int reads;
        public Task<Collection> Read(Tool tool, string? continuation, EventSubjects subjects, CancellationToken token)
        {
            reads++;
            if (mode == "packed")
            {
                var (kind, name) = tool switch
                {
                    Deployment deployment => ("Deployment", deployment.Name),
                    Service service => ("Service", service.Name),
                    Config config => ("ConfigMap", config.Name),
                    _ => throw new InvalidOperationException()
                };
                return Task.FromResult(new Collection([new { kind, identity = new { name, namespaceProperty = "incident-lab",
                    uid = Guid.NewGuid().ToString() }, detail = new string('a', 3500) }]));
            }
            if (mode is "packed-unavailable" or "packed-equivalent")
                return Task.FromResult(tool is Config ? new Collection([], "Read unavailable", Outcome: Status.Unavailable) :
                    new Collection([new { kind = "Deployment", ready = reads % 2, detail = new string('a', 2800) }]));
            if (mode == "stall" || mode == "replan" && tool is Workloads) return Task.FromResult(new Collection([], "Read unavailable", Outcome: Status.Unavailable));
            return Task.FromResult(new Collection([new { kind = "Deployment", identity = new { name = "api",
                namespaceProperty = "incident-lab", uid = mode == "revise" && reads >= 4 ? "7eed20e6-181d-4c22-8d0b-aeee4bdbc12d" :
                    "36e71475-3d57-4655-bb8b-5356d73f71e6", resourceVersion = reads.ToString() },
                desired = reads >= 3 ? 0 : 2, ready = reads >= 3 ? 0 : 1 }], "Limited projection", Outcome: Status.Partial));
        }
    }

    internal static async Task Run(string directory, bool export, bool development = false, bool qwenHigh = false, bool sol = false, bool sol20k = false, bool showProgress = false, bool qwenFinal = false)
    {
        foreach (var model in sol ? new[] { ChatCompletions.Sol } :
            qwenHigh ? new[] { ChatCompletions.Alternative } : new[] { ChatCompletions.Primary, ChatCompletions.Alternative })
        foreach (var treatment in new[] { "B1", "C1" })
        foreach (var mode in sol20k ? new[] { "revise", "sol-repair" } : sol ? new[] { "revise", "sol-repair", "sol-refused", "sol-filtered", "sol-rate", "sol-malformed",
            "sol-model", "sol-ambiguous", "sol-cancelled", "sol-timeout", "sol-quota", "sol-stale-quota",
            "sol-inconsistent-usage", "high-overrun" } :
            qwenFinal ? new[] { "revise", "high-correction", "high-input-cutoff", "expanded-early", "expanded-invalid" } :
            qwenHigh ? new[] { "revise", "high-correction", "high-input", "high-input-cutoff",
            "high-overrun", "high-quota" } :
            development ? new[] { "development" } : new[] { "revise", "premature", "last", "stall", "recover", "packed", "invalid", "replan", "withheld",
            "packed-unavailable", "packed-equivalent", "control-last", "control-correction",
            "finalization-only", "finalization-control", "finalization-envelope", "binding", "truncated" })
        {
            var incident = new Incident(1, Guid.NewGuid(), "incident-lab", "The workload reports no ready replicas");
            using var progressLog = new StringWriter();
            var session = new EvidenceSession(directory, new Source(mode)) { ProgressOutput = showProgress ? progressLog : null };
            var handler = new StubHandler();
            using var http = new HttpClient(handler);
            var sizing = new ChatCompletions(http, model, DecisionProtocol.Foundation, treatment: treatment, openAi: sol);
            using var cancel = new CancellationTokenSource();
            var clock = new ReliabilityReviewContracts.AttemptClock();
            bool c1 = treatment == "C1";
            Guid recovered = Guid.Empty;
            int unavailableReads = 0;
            handler.Respond = request =>
            {
                var wire = request.Content!.ReadAsStringAsync().Result;
                var body = JsonNode.Parse(wire)!;
                var ctx = JsonNode.Parse((string)body["messages"]![1]!["content"]!)!;
                var views = ctx["views"]!.AsArray();
                var last = views.LastOrDefault();
                string[] refs = last == null ? [] : [(string)last["viewId"]!];
                var reads = handler.Calls;
                bool protectedRequest = (string?)ctx["allowedIntents"] == "Finalize or Abstain";
                bool highTruncation = mode == "high-correction" && reads == 3;
                if (sol)
                {
                    if (request.RequestUri?.AbsoluteUri != ChatCompletions.OpenAiEndpoint ||
                        (string?)body["model"] != ChatCompletions.Sol || (int?)body["max_completion_tokens"] != 6900 ||
                        (string?)body["reasoning_effort"] != "medium" || (bool?)body["stream"] != false ||
                        (string?)body["service_tier"] != "default" || (bool?)body["store"] != false ||
                        !body.AsObject().Select(field => field.Key).ToHashSet().SetEquals(
                            ["model", "reasoning_effort", "max_completion_tokens", "stream", "messages", "response_format", "service_tier", "store"]) ||
                        (string?)body["response_format"]?["type"] != "json_schema")
                        throw new Exception("Invalid Sol wire configuration");
                    var schema = body["response_format"]!["json_schema"]!;
                    if ((bool?)schema["strict"] != true ||
                        (string?)schema["name"] != $"investigation_v4_{treatment}_openai_v1")
                        throw new Exception("Invalid Sol schema configuration");
                    InvestigationContracts.VerifySchema(JsonSerializer.SerializeToElement(schema["schema"]), sol: true);
                    if (mode == "revise" && ((string?)ctx["allowedIntents"] == "Finalize or Abstain") != (reads == 5))
                        throw new Exception("Incorrect Sol finalization reserve");
                    if (mode == "sol-ambiguous") throw new HttpRequestException("private transport canary");
                    if (mode == "sol-timeout")
                    {
                        clock.Expire();
                        throw new OperationCanceledException();
                    }
                    if (mode == "sol-cancelled")
                    {
                        cancel.Cancel();
                        throw new OperationCanceledException();
                    }
                    if (mode == "sol-malformed")
                        return new(System.Net.HttpStatusCode.OK) { Content = new StringContent("{[") };
                    if (mode == "sol-rate")
                    {
                        var limited = new HttpResponseMessage(System.Net.HttpStatusCode.TooManyRequests)
                        {
                            Content = new StringContent("""
                                {"error":{"type":"rate_limit_error","code":"rate_limit_exceeded","message":"private error canary"}}
                                """)
                        };
                        limited.Headers.RetryAfter = new(TimeSpan.FromSeconds(7));
                        return limited;
                    }
                }
                if (qwenHigh)
                {
                    if ((string?)body["model"] != ChatCompletions.Alternative || (int?)body["max_completion_tokens"] != (qwenFinal && protectedRequest ? 16000 : 6900) ||
                        (string?)body["reasoning_effort"] != "high" || (string?)body["reasoning_format"] != "hidden" ||
                        (string?)body["response_format"]?["type"] != "json_object" || (bool?)body["stream"] != false)
                        throw new Exception("Invalid Qwen High wire configuration");
                    bool expectedProtected = reads == 5 || mode == "high-input" && reads == 2 ||
                        (mode is "expanded-early" or "expanded-invalid") && reads == 2;
                    if (protectedRequest != expectedProtected)
                        throw new Exception("Incorrect Qwen High final reserve");
                }
                if (ctx.AsObject().ContainsKey("state") != c1 || ctx.AsObject().ContainsKey("replan") != c1)
                    throw new Exception("Treatment state isolation");
                if ((mode is "stall" or "replan") && c1 && (bool)ctx["replan"]! != (reads == 3))
                    throw new Exception("Incorrect replan timing");
                var hypothesis = new Hypothesis(1, "Requested replicas may be failing to become ready", "Plausible", refs, []);
                var control = new Control([hypothesis], 1, "Has the available capacity changed?", null);
                Decision decision = new(1, "Investigate", [new("Check capacity after reconciliation", new Workloads())], null, []);
                if (mode == "high-correction" && reads == 5 || (mode is "high-input" or "sol-repair") && reads == 2)
                {
                    decision = new(1, "Abstain", [], null, ["Current observations cannot distinguish causes"]);
                    control = new([], null, null, null);
                }
                if (mode == "sol-inconsistent-usage")
                {
                    decision = new(1, "Abstain", [], null, ["Incomplete evidence"]);
                    control = new([], null, null, null);
                }
                if (mode == "expanded-early" && protectedRequest)
                {
                    decision = new(1, "Abstain", [], null, ["Current observations cannot distinguish causes"]);
                    control = new([], null, null, null);
                }
                if (mode == "development")
                {
                    if (reads == 1)
                        decision = decision with { ToolRequests = [new("Inspect routing", new Service("api")),
                            new("Inspect endpoints", new Endpoints("api")), new("Inspect workload", new Deployment("api"))] };
                    else
                    {
                        if (views.Count != 3) throw new Exception("Development batch withheld");
                        decision = new(1, "Abstain", [], null, ["Missing request evidence"]);
                        control = new([], null, null, null);
                    }
                }
                if (mode == "replan" && reads == 3)
                    decision = decision with { ToolRequests = [new("Inspect the named workload", new Deployment("api"))] };
                if (mode == "invalid")
                {
                    decision = decision with { ToolRequests = [new("Read scoped inventory", new Deployment("unknown"))] };
                    control = control with { Question = null };
                }
                if (mode is "finalization-only" or "finalization-control" or "binding")
                    decision = decision with { ToolRequests = [new("Locate prior evidence", new History(Guid.NewGuid()))] };
                if (mode is "finalization-control" or "finalization-envelope")
                    control = control with { Question = null };
                if (mode == "finalization-envelope")
                    decision = decision with { ToolRequests = [] };
                if (mode is "packed" or "packed-unavailable" or "packed-equivalent")
                {
                    var index = ctx["evidenceIndex"]!.AsArray();
                    control = control with { Updates = [], Leading = null };
                    if (recovered != Guid.Empty)
                    {
                        if (mode == "packed" && !views.Any(v => (string?)v!["evidenceId"] == recovered.ToString() &&
                            (string?)v["rows"]![0]!["detail"] == new string('a', 3500))) throw new Exception("Recovery not exposed");
                        decision = new(1, "Abstain", [], null, ["Recovered page does not identify a cause"]);
                        control = new([], null, null, null);
                    }
                    else
                    {
                        var entry = mode switch
                        {
                            "packed" => index.FirstOrDefault(e => (string?)e!["recoverWith"] == "get_evidence"),
                            "packed-equivalent" => index.FirstOrDefault(e => e!["sameProjectionAs"] != null),
                            _ when unavailableReads >= 2 => index.FirstOrDefault(e => views.Any(v =>
                                (string?)v!["viewId"] == (string?)e!["sameProjectionAs"] && (string?)v["status"] == "Unavailable")),
                            _ => null
                        };
                        Tool tool = new Workloads();
                        if (entry != null)
                        {
                            recovered = Guid.Parse((string)entry["evidenceId"]!);
                            tool = new History(recovered);
                        }
                        else if (mode == "packed")
                            tool = reads switch
                            {
                                1 => new Service("api"), 2 => new Deployment("api"), 3 => new Deployment("backend"),
                                4 => new Service("backend"), _ => new Config("api-config")
                            };
                        else if (mode == "packed-unavailable" && index.Count != 0)
                        {
                            tool = new Config("api-config");
                            unavailableReads++;
                        }
                        decision = decision with { ToolRequests = [new("Inspect or recover scoped evidence", tool)] };
                    }
                }
                if (mode == "recover" && reads >= 2 && reads < 5)
                    decision = decision with { ToolRequests = [new("Recover the original page", new History(Guid.Parse((string)views[0]!["evidenceId"]!)))] };
                if (mode is "last" or "premature" or "control-last" || mode == "revise" && reads == 5)
                {
                    var candidate = new Candidate(incident.Symptom, new("Deployment", incident.Namespace, "api", null),
                        "WorkloadAvailability", "The desired replica count is zero, so the controller has no requested replicas to make ready.",
                        [new("The observed desired replica count is zero", refs)], [], ["Only a partial workload projection is available"]);
                    decision = new(1, "Finalize", [], candidate, []);
                    control = new([hypothesis with { Status = refs.Length == 0 ? "Plausible" : "Contradicted", Support = [], Refute = refs },
                        new(2, "The desired replica count is zero", refs.Length == 0 ? "Plausible" : "Supported", refs, [])], 2, null,
                        new(refs, refs, "Failure to reconcile requested replicas was considered", "The latest desired count contradicts a current shortfall against desired",
                            "Other factors are unmeasured", true, "The current capacity observation supports the proposed explanation"));
                }
                if (mode == "premature" && reads == 2 || (mode is "stall" or "replan") && reads == 4 || mode == "withheld" && reads == 2 || mode == "recover" && reads == 5)
                {
                    decision = new(1, "Abstain", [], null, ["Current observations cannot distinguish causes"]);
                    control = new([], null, null, null);
                }
                Control? submittedControl = c1 || mode == "premature" ? control : null;
                if (mode == "control-last")
                    submittedControl = c1 ? control with { Leading = 3 } : null;
                if (mode == "control-correction")
                    submittedControl = control with { Question = reads == 1 ? null : control.Question };
                if (mode == "control-correction" && reads == 3 || (mode is "binding" or "truncated") && reads == 2)
                {
                    decision = new(1, "Abstain", [], null, ["Current observations cannot distinguish causes"]);
                    submittedControl = new([], null, null, null);
                }
                if (mode == "withheld" && reads == 2 && ((string?)ctx["allowedIntents"] != "Finalize or Abstain" ||
                    views.Count != 0 || c1 && ctx["state"]!["hypotheses"]!.AsArray().Count != 0))
                    throw new Exception("Withheld batch committed state or consumed reserve");
                EvidenceAssertion[] assertions = mode == "revise" && decision.Intent == "Finalize" ?
                    [new(refs[0], 0, new("Deployment", incident.Namespace, "api", (string)last!["rows"]![0]!["identity"]!["uid"]!), nameof(EvidenceField.DeploymentReadyReplicas), JsonSerializer.SerializeToElement(0))] : [];
                if (mode == "high-correction" && reads == 1)
                    return new(System.Net.HttpStatusCode.BadRequest) { Content = new StringContent("""
                        {"error":{"type":"invalid_request_error","code":"json_validate_failed","failed_generation":"{}"}}
                        """) };
                bool solTruncation = mode == "sol-repair" && reads == 1;
                var reply = FoundationContracts.Reply(model, decision, assertions,
                    finish: mode == "sol-filtered" ? "content_filter" :
                        highTruncation || solTruncation || mode == "expanded-invalid" && protectedRequest || mode == "sol-stale-quota" ||
                        (mode is "truncated" or "high-quota" or "sol-quota" && reads == 1) ? "length" : "stop",
                    completion: mode == "high-overrun" ? 6901 : qwenFinal && protectedRequest ? 16000 : qwenHigh || mode == "revise" && sol ? 6900 : 400,
                    retention: mode == "revise" ? refs : [],
                    control: submittedControl);
                if (sol)
                {
                    var envelope = JsonNode.Parse(reply.Content.ReadAsStringAsync().Result)!.AsObject();
                    envelope["id"] = "chatcmpl-sol-mock";
                    envelope["object"] = "chat.completion";
                    envelope["choices"]![0]!["index"] = 0;
                    if (mode == "sol-model") envelope["model"] = "gpt-6.2-astra";
                    if (mode == "sol-refused") envelope["choices"]![0]!["message"]!["refusal"] = "private refusal canary";
                    if (solTruncation) envelope.Remove("usage");
                    else
                    {
                        envelope["usage"]!["prompt_tokens_details"] = new JsonObject
                            { ["cached_tokens"] = 200, ["cache_write_tokens"] = mode == "sol-inconsistent-usage" ? 1100 : 100 };
                        envelope["usage"]!["completion_tokens_details"] = new JsonObject { ["reasoning_tokens"] = 300 };
                    }
                    reply.Content = new StringContent(envelope.ToJsonString());
                    reply.Headers.Add("x-request-id", "req_sol_mock");
                    reply.Headers.Add("x-ratelimit-remaining-requests", "100");
                    reply.Headers.Add("x-ratelimit-remaining-tokens", "200000");
                    if (mode != "sol-stale-quota" || reads == 1)
                        reply.Headers.Add("x-ratelimit-remaining-project-tokens", mode switch
                        {
                            "sol-quota" => "6900", "sol-stale-quota" => "20000", _ => "200000"
                        });
                    reply.Headers.Add("x-ratelimit-reset-requests", "12ms");
                    reply.Headers.Add("x-ratelimit-reset-tokens", "2s");
                    reply.Headers.Add("x-ratelimit-reset-project-tokens", "3s");
                }
                if (highTruncation || mode is "high-input" or "high-input-cutoff")
                {
                    var envelope = JsonNode.Parse(reply.Content.ReadAsStringAsync().Result)!.AsObject();
                    if (highTruncation) envelope.Remove("usage");
                    else
                    {
                        int reportedInput = mode == "high-input-cutoff" ? 59000 : reads == 1 ? 54000 : 6001;
                        envelope["usage"]!["prompt_tokens"] = reportedInput;
                        envelope["usage"]!["total_tokens"] = reportedInput + 6900;
                    }
                    reply.Content = new StringContent(envelope.ToJsonString());
                }
                if (mode is "expanded-early" or "expanded-invalid" && reads == 1)
                    reply.Headers.Add("x-ratelimit-remaining-tokens", "24000");
                if (mode == "high-quota" && reads == 1)
                    reply.Headers.Add("x-ratelimit-remaining-tokens", "6900");
                if (mode == "withheld" && reads == 1)
                    reply.Headers.Add("x-ratelimit-remaining-tokens",
                        (sizing.EstimateInput(wire) + sizing.CompletionLimit + 128).ToString(System.Globalization.CultureInfo.InvariantCulture));
                return reply;
            };
            var result = mode == "sol-timeout"
                ? await new Investigation(session, sizing, InvestigationLimits.DevelopmentInput, 5, clock).Run(incident, cancel.Token)
                : await InvestigationCli.Investigate(model, session, http,
                sol20k || qwenFinal ? InvestigationLimits.Sol20kInput : sol ? InvestigationLimits.DevelopmentInput :
                    InvestigationLimits.InputForProfile(qwenHigh ? InvestigationLimits.QwenHighProfile : development ? "development-16k" : null),
                incident, cancel.Token, development || qwenHigh || sol ? 5 :
                    mode is "last" or "control-last" or "finalization-only" or "finalization-control" or "finalization-envelope" ? 1 : 12,
                treatment: treatment, qwenHigh: qwenHigh, openAi: sol, qwenFinal: qwenFinal);
            string expected = mode switch
            {
                "revise" => "ModelFinalized",
                "expanded-invalid" => "InvalidFinalDecision",
                "high-input" => "ReportedTokenOverrun",
                "high-input-cutoff" => "TokenBudgetExhausted",
                "high-overrun" => "ReportedCompletionOverrun",
                "high-quota" => "ProviderQuotaInsufficient",
                "sol-quota" => "ProviderQuotaInsufficient",
                "sol-stale-quota" => "ProviderQuotaInsufficient",
                "sol-refused" => "ProviderRefusal",
                "sol-filtered" => "ProviderContentFiltered",
                "sol-rate" => "ProviderHttp429",
                "sol-malformed" => "CorrectionLimit",
                "sol-model" => "UnexpectedModel",
                "sol-ambiguous" => "ProviderTransportOrEnvelope",
                "sol-cancelled" => "Requested",
                "sol-timeout" => "ProviderTimeout",
                "sol-inconsistent-usage" => "InconsistentProviderUsage",
                "invalid" => "CorrectionLimit",
                "finalization-only" or "finalization-control" or "finalization-envelope" => "InvalidFinalDecision",
                "last" or "control-last" => c1 ? "InvalidFinalDecision" : "ModelFinalized",
                "premature" => c1 ? "ModelAbstained" : "ModelFinalized",
                "recover" or "stall" or "packed-unavailable" when c1 => "NoProgress",
                _ => "ModelAbstained"
            };
            if (mode.StartsWith("packed", StringComparison.Ordinal) && recovered == Guid.Empty)
                throw new Exception($"{model} {treatment} {mode}: fixture never recovered a page");
            if (result.TerminationReason != expected)
                throw new Exception($"{model} {treatment} {mode}: {result.TerminationReason}, expected {expected}");
            if (showProgress)
            {
                string log = progressLog.ToString();
                if (!log.Contains("[INFO] Investigation started | OpenAI", StringComparison.Ordinal) ||
                    !log.Contains($"[RESULT] {result.Outcome} | {expected}", StringComparison.Ordinal) ||
                    !log.Contains("[PROVIDER]", StringComparison.Ordinal) ||
                    mode == "revise" && !log.Contains("[TOOL] list_workloads", StringComparison.Ordinal) ||
                    log.Contains(incident.Symptom, StringComparison.Ordinal) ||
                    log.Contains("\"messages\"", StringComparison.Ordinal))
                    throw new Exception("Investigation progress format or isolation mismatch");
                Console.Error.Write(log);
            }
            if (export) Console.WriteLine(JsonSerializer.Serialize(new { mode, incident, result,
                journal = Convert.ToBase64String(File.ReadAllBytes(Path.Combine(directory, session.Id + ".jsonl"))) }, Catalogue.Json));
        }
    }
}
