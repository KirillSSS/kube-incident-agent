using System.Diagnostics;
using System.Net;
using System.Text;
using System.Text.Json;
using k8s;
using k8s.Models;

namespace IncidentAgent;

public sealed class KubernetesEvidence(IKubernetes client, HttpClient probes, bool includeControllerChain = false) : IEvidenceSource
{
    private const string Ns = "incident-lab";
    private const int Limit = 50;
    public static HttpClient CreateProbeClient() => new(new SocketsHttpHandler
    {
        AllowAutoRedirect = false, UseProxy = false, UseCookies = false, PooledConnectionLifetime = TimeSpan.Zero
    }) { Timeout = Timeout.InfiniteTimeSpan };

    private static Collection Page(IEnumerable<object> rows, V1ListMeta metadata) =>
        new(rows.ToArray(), Next: metadata.ContinueProperty, ResourceVersion: metadata.ResourceVersion);

    private static EvidenceFailure Incomplete() => new(Status.Partial, "Required Kubernetes response fields missing");

    private static EvidenceFailure Missing(string path) => new(Status.Partial, $"Missing required Kubernetes field: {path}");

    private static void RequireIdentity(V1ObjectMeta metadata, string name)
    {
        if (metadata.NamespaceProperty != Ns || metadata.Name != name) throw Forbidden();
    }

    private static Collection WithContainers(object overview, IEnumerable<V1Container> containers, string? version)
    {
        var projected = containers.Select(Projection.Container).ToArray();
        return new([overview, .. projected.Select(c => c.Row)],
            projected.Any(c => c.Restricted) ? "Operational environment values or references restricted by projection policy" : null,
            ResourceVersion: version);
    }

    public async Task<Collection> Read(Tool tool, string? continuation, EventSubjects subjects, CancellationToken token)
    {
        if (!Catalogue.Valid(tool)) throw new EvidenceFailure(Status.InvalidArguments, "Invalid tool arguments");
        switch (tool)
        {
            case Workloads:
                var deployments = await client.AppsV1.ListNamespacedDeploymentAsync(Ns, limit: Limit,
                    continueParameter: continuation, cancellationToken: token);
                if (deployments?.Metadata == null || deployments.Items == null || deployments.Items.Any(d => d?.Metadata == null || d.Spec == null)) throw Incomplete();
                var scoped = deployments.Items.Where(d => Catalogue.App(d.Metadata.Name)).ToArray();
                if (scoped.Any(d => d.Metadata.NamespaceProperty != Ns)) throw Forbidden();
                return Page(scoped.Select(Projection.Deployment), deployments.Metadata);
            case Deployment d:
                var deployment = await client.AppsV1.ReadNamespacedDeploymentAsync(d.Name, Ns, cancellationToken: token);
                if (deployment?.Metadata == null || deployment.Spec?.Template?.Spec?.Containers == null) throw Incomplete();
                RequireIdentity(deployment.Metadata, d.Name);
                return WithContainers(Projection.Deployment(deployment), deployment.Spec.Template.Spec.Containers
                    .Where(c => c.Name == d.Name), deployment.Metadata.ResourceVersion);
            case Pods p:
                var pods = await client.CoreV1.ListNamespacedPodAsync(Ns, limit: Limit, continueParameter: continuation,
                    labelSelector: p.App == null ? "app in (api,backend)" : $"app={p.App}", cancellationToken: token);
                if (pods?.Metadata == null || pods.Items == null || pods.Items.Any(pod => pod?.Metadata == null || pod.Spec == null)) throw Incomplete();
                var inventory = new List<object>();
                string? limitation = null;
                foreach (var member in pods.Items)
                {
                    if (!Catalogue.PodName(member.Metadata.Name) || member.Metadata.NamespaceProperty != Ns ||
                        p.App != null && member.Metadata.Labels?.GetValueOrDefaultSafe("app") != p.App)
                    {
                        limitation = "Out-of-scope inventory members omitted";
                        continue;
                    }
                    var (issue, chain) = await CheckOwnership(member, subjects, token);
                    if (issue != null)
                    {
                        if (issue.Outcome != Status.Forbidden) inventory.AddRange(issue.Rows);
                        limitation = "Pod ownership could not be confirmed for every inventory member";
                        if (token.IsCancellationRequested) break;
                    }
                    else inventory.Add(Projection.Pod(member, includeControllerChain ? chain : null));
                }
                return Page(inventory, pods.Metadata) with { Limitation = limitation };
            case Pod or Logs or Probe { Target: "backend-pod" }:
                return await ReadPodTool(tool, subjects, token);
            case Service s:
                var svc = await client.CoreV1.ReadNamespacedServiceAsync(s.Name, Ns, cancellationToken: token);
                if (svc?.Metadata == null || svc.Spec == null) throw Incomplete();
                RequireIdentity(svc.Metadata, s.Name);
                var selectors = svc.Spec.Selector;
                var permitted = selectors?.Where(k => k.Key is "app" or "tier" or "component" or "pod-template-hash"
                    or "app.kubernetes.io/name" or "app.kubernetes.io/component").ToArray() ?? [];
                int excluded = (selectors?.Count ?? 0) - permitted.Length;
                var appSelector = selectors?.GetValueOrDefaultSafe("app");
                if (appSelector == null && selectors?.ContainsKey("app") == true) throw Incomplete();
                var summary = new { kind = "Service", identity = Projection.Identity(svc.Metadata), appSelector,
                    selectorKeyCount = selectors?.Count, excludedSelectorCount = excluded,
                    ports = svc.Spec.Ports?.Select(p => new { p.Name, p.Port, targetPort = p.TargetPort?.ToString() }) };
                return new([summary, .. permitted.Where(k => k.Key != "app").Select(k => new { selectorKey = k.Key, selectorValue = k.Value })],
                    excluded == 0 ? null : "Selector conditions excluded by projection policy", ResourceVersion: svc.Metadata.ResourceVersion);
            case Endpoints e:
                var slices = await client.DiscoveryV1.ListNamespacedEndpointSliceAsync(Ns,
                    labelSelector: $"kubernetes.io/service-name={e.Name}", limit: Limit, continueParameter: continuation, cancellationToken: token);
                if (string.IsNullOrEmpty(slices?.Metadata?.ResourceVersion)) throw Missing("EndpointSliceList.metadata.resourceVersion");
                if (slices.Items == null) throw Missing("EndpointSliceList.items");
                var rows = new List<object>();
                foreach (var slice in slices.Items)
                {
                    if (string.IsNullOrEmpty(slice?.Metadata?.Name)) throw Missing("EndpointSlice.metadata.name");
                    if (string.IsNullOrEmpty(slice.Metadata.Uid)) throw Missing("EndpointSlice.metadata.uid");
                    if (slice.Metadata.NamespaceProperty != Ns) throw Forbidden();
                    if (string.IsNullOrEmpty(slice.AddressType)) throw Missing("EndpointSlice.addressType");
                    // discovery/v1 allows a controller placeholder with a nil endpoints slice.
                    var endpoints = slice.Endpoints ?? [];
                    if (endpoints.Any(ep => ep?.Addresses is not { Count: > 0 }))
                        throw Missing("EndpointSlice.endpoints[].addresses");
                    rows.Add(new { kind = "EndpointSlice", identity = Projection.Identity(slice.Metadata), endpointCount = endpoints.Count,
                        endpointsWereNil = slice.Endpoints == null });
                    rows.AddRange(endpoints.Select(ep => new { sliceUid = slice.Metadata.Uid, ep.Conditions,
                        addresses = ep.Addresses.Where(a => IPAddress.TryParse(a, out _)),
                        target = ep.TargetRef == null ? null : new { ep.TargetRef.Kind, ep.TargetRef.Name, ep.TargetRef.Uid,
                            ep.TargetRef.NamespaceProperty } }));
                }
                return Page(rows, slices.Metadata);
            case Config c:
                var config = await client.CoreV1.ReadNamespacedConfigMapAsync(c.Name, Ns, cancellationToken: token);
                if (config?.Metadata == null) throw Incomplete();
                RequireIdentity(config.Metadata, c.Name);
                var settings = config.Data?.Where(k => Projection.OperationalSetting(k.Key))
                    .ToDictionary(k => k.Key, k => Projection.Setting(k.Key, k.Value));
                var restrictedSettings = settings?.Where(k => k.Value == null).Select(k => k.Key).ToArray() ?? [];
                return new([new { identity = Projection.Identity(config.Metadata), settings, restrictedSettings,
                    excludedSettingCount = (config.Data?.Count ?? 0) - (settings?.Count ?? 0) + restrictedSettings.Length }],
                    restrictedSettings.Length > 0 ? "Operational ConfigMap values restricted by projection policy" : null,
                    ResourceVersion: config.Metadata.ResourceVersion);
            case Events e:
                var subjectName = subjects.Name(e.PodUid) ?? throw Forbidden();
                var events = await client.CoreV1.ListNamespacedEventAsync(Ns, fieldSelector: $"involvedObject.kind=Pod,involvedObject.uid={e.PodUid}",
                    limit: Limit, continueParameter: continuation, cancellationToken: token);
                if (events?.Metadata == null || events.Items == null || events.Items.Any(ev => ev?.Metadata == null || ev.InvolvedObject == null)) throw Incomplete();
                var end = DateTime.UtcNow;
                var cutoff = end.AddSeconds(-e.Seconds);
                var eventRows = new List<object>();
                foreach (var ev in events.Items)
                {
                    var subject = ev.InvolvedObject;
                    if (subject.Kind != "Pod" || subject.NamespaceProperty != Ns || subject.Name != subjectName || subject.Uid != e.PodUid)
                        continue;
                    var observedAt = ev.Series?.LastObservedTime ?? ev.LastTimestamp ?? ev.EventTime ?? ev.Metadata.CreationTimestamp;
                    if (observedAt == null || observedAt < cutoff || observedAt > end) continue;
                    var reporter = string.IsNullOrEmpty(ev.ReportingComponent) ? ev.Source?.Component : ev.ReportingComponent;
                    string? projectedReporter = reporter is "kubelet" or "default-scheduler" or "deployment-controller"
                        or "replicaset-controller" ? reporter : null;
                    var message = Projection.EventMessage(ev.Message);
                    eventRows.Add(new { identity = Projection.Identity(ev.Metadata), involvedUid = subject.Uid, involvedName = subject.Name,
                        involvedNamespace = subject.NamespaceProperty, involvedKind = subject.Kind, subjectBasis = "previouslyVerifiedPod",
                        reporter = projectedReporter, reporterExcluded = reporter != null && projectedReporter == null,
                        observedAt, reason = Projection.Reason(ev.Reason), message, messageExcluded = ev.Message != null && message == null, ev.FirstTimestamp, ev.LastTimestamp, ev.EventTime, ev.Count, ev.Series });
                }
                return Page(eventRows, events.Metadata);
            case Probe p: return await ReadProbe(p, null, token);
            default: throw new EvidenceFailure(Status.InvalidArguments, "Unknown live tool");
        }
    }

    private async Task<Collection> ReadPodTool(Tool tool, EventSubjects subjects, CancellationToken token)
    {
        var (name, uid) = tool switch
        {
            Pod p => (p.Name, p.BoundPodUid),
            Logs l => (l.Name, l.Uid),
            Probe p => (p.Name!, p.Uid),
            _ => throw Forbidden()
        };
        var pod = await client.CoreV1.ReadNamespacedPodAsync(name, Ns, cancellationToken: token);
        if (pod?.Metadata == null) throw Incomplete();
        RequireIdentity(pod.Metadata, name);
        if (uid != null && pod.Metadata.Uid != uid)
        {
            if (tool.BoundPodUid != null)
                return new([], "The Pod handle identifies a previous instance. Rediscover the Pod.", Outcome: Status.NotFound);
            throw Forbidden();
        }
        var (issue, chain) = await CheckOwnership(pod, subjects, token);
        if (issue != null) return issue;
        if (pod.Spec?.Containers == null) return PodIssue(pod, "Pod.spec", Status.Partial, "verified");
        return tool switch
        {
            Pod => WithContainers(Projection.Pod(pod, includeControllerChain ? chain : null), pod.Spec.Containers.Where(c => c.Name == pod.Metadata.Labels["app"]),
                pod.Metadata.ResourceVersion),
            Logs l => await ReadLogs(l, pod, token),
            Probe p => await ReadProbe(p, pod, token),
            _ => throw Forbidden()
        };
    }

    private static Collection PodIssue(V1Pod pod, string source, Status cause, string ownership = "unresolved", string? failureTarget = null) =>
        new([new { identity = new { pod.Metadata.Name, pod.Metadata.NamespaceProperty, pod.Metadata.Uid, pod.Metadata.ResourceVersion },
            ownership, failureSource = source, failureTarget, failureStatus = cause.ToString() }],
            $"{source}: {cause}", ResourceVersion: pod.Metadata.ResourceVersion,
            Outcome: ownership == "outsideScope" ? Status.Forbidden : Status.Partial);

    private static V1OwnerReference? ControllerOf(V1ObjectMeta? metadata) =>
        metadata?.OwnerReferences?.Where(o => o.Controller == true).Take(2).ToArray() is [var owner] ? owner : null;

    // All three namespaced identities were read during this acquisition. The reads
    // are sequential snapshots and the relationship alone makes no causal claim.
    private async Task<(Collection? Issue, object? Chain)> CheckOwnership(V1Pod pod, EventSubjects subjects, CancellationToken token)
    {
        var owner = ControllerOf(pod.Metadata);
        var app = pod.Metadata.Labels?.GetValueOrDefaultSafe("app");
        if (!Catalogue.Id(pod.Metadata.Uid) || owner == null || string.IsNullOrEmpty(owner.Uid))
            return (PodIssue(pod, "Pod.ownerReferences", Status.Partial), null);
        if (!Catalogue.App(app) || owner.Kind != "ReplicaSet" || string.IsNullOrEmpty(owner.Name) ||
            !owner.Name.StartsWith(app + "-", StringComparison.Ordinal) ||
            !pod.Metadata.Name.StartsWith(owner.Name + "-", StringComparison.Ordinal))
            return (PodIssue(pod, "Pod.ownerReferences", Status.Forbidden, "outsideScope"), null);
        var source = "ReplicaSet";
        var relatedName = owner.Name;
        try
        {
            var rs = await client.AppsV1.ReadNamespacedReplicaSetAsync(owner.Name, Ns, cancellationToken: token);
            var controller = ControllerOf(rs?.Metadata);
            if (string.IsNullOrEmpty(rs?.Metadata?.Uid) || controller == null || string.IsNullOrEmpty(controller.Uid))
                return (PodIssue(pod, source, Status.Partial, failureTarget: relatedName), null);
            if (rs.Metadata.Uid != owner.Uid || rs.Metadata.Name != owner.Name || rs.Metadata.NamespaceProperty != Ns ||
                controller.Kind != "Deployment" || controller.Name != app)
                return (PodIssue(pod, source, Status.Forbidden, "outsideScope", relatedName), null);
            source = "Deployment";
            relatedName = app;
            var dep = await client.AppsV1.ReadNamespacedDeploymentAsync(app!, Ns, cancellationToken: token);
            if (string.IsNullOrEmpty(dep?.Metadata?.Uid)) return (PodIssue(pod, source, Status.Partial, failureTarget: relatedName), null);
            if (dep.Metadata.Uid != controller.Uid || dep.Metadata.Name != app || dep.Metadata.NamespaceProperty != Ns)
                return (PodIssue(pod, source, Status.Forbidden, "outsideScope", relatedName), null);
            if (!subjects.Remember(pod.Metadata.Uid, pod.Metadata.Name))
                return (PodIssue(pod, "Pod.metadata", Status.Forbidden, "outsideScope"), null);
            // The ReplicaSet name and UID are already in the Pod controller
            // reference. Include its observed version alongside the Deployment identity.
            return (null, new { replicaSetResourceVersion = rs.Metadata.ResourceVersion,
                deployment = new { dep.Metadata.Name, dep.Metadata.Uid, dep.Metadata.ResourceVersion } });
        }
        catch (Exception ex) when (EvidenceSession.FailureStatus(ex) is { } status)
        {
            return (PodIssue(pod, source, status, failureTarget: relatedName), null);
        }
    }

    private static EvidenceFailure Forbidden() => new(Status.Forbidden, "Target identity or destination outside approved scope");

    private static string? LogContainerId(V1ContainerStatus? status, bool previous) =>
        previous ? status?.LastState?.Terminated?.ContainerID : status?.ContainerID;

    private async Task<Collection> ReadLogs(Logs request, V1Pod pod, CancellationToken token)
    {
        if (pod.Metadata.Labels["app"] != request.Container || !pod.Spec.Containers.Any(c => c.Name == request.Container))
            throw Forbidden();
        var before = pod.Status?.ContainerStatuses?.FirstOrDefault(c => c.Name == request.Container);
        var containerId = LogContainerId(before, request.Previous);
        var source = "Pod.containerStatuses";
        Collection Unverified(Status cause) => new([new { identity = Projection.Identity(pod.Metadata), request.Container,
            request.Previous, containerId, attribution = "unverified", failureSource = source, failureStatus = cause.ToString() }],
            $"{source}: {cause}; container log attribution unverified", ResourceVersion: pod.Metadata.ResourceVersion);
        if (string.IsNullOrEmpty(before?.ContainerID) || string.IsNullOrEmpty(containerId)) return Unverified(Status.Partial);
        source = "pods/log";
        try
        {
            using var stream = await client.CoreV1.ReadNamespacedPodLogAsync(request.Name, Ns, container: request.Container,
                previous: request.Previous, timestamps: true, sinceSeconds: request.Seconds, tailLines: request.Lines + 1,
                limitBytes: 65537, cancellationToken: token);
            var buffer = new byte[65537];
            int count = await stream.ReadAtLeastAsync(buffer, buffer.Length, false, token);
            var lines = Encoding.UTF8.GetString(buffer, 0, count).Split('\n', StringSplitOptions.RemoveEmptyEntries);
            bool partial = count >= 65536 || lines.Length > request.Lines;
            var rows = new List<object> { new { identity = Projection.Identity(pod.Metadata), request.Container,
                containerId, request.Previous, attribution = "verified" } };
            int excludedFields = 0;
            foreach (var line in lines.TakeLast(request.Lines))
            {
                int split = line.IndexOf(' ');
                if (split < 1 || !DateTimeOffset.TryParse(line[..split], out var time)) { partial = true; continue; }
                try
                {
                    using var doc = JsonDocument.Parse(line[(split + 1)..], new JsonDocumentOptions { AllowDuplicateProperties = false });
                    var fields = Projection.Structured(doc.RootElement, false, out int excluded);
                    excludedFields += excluded;
                    if (fields.Count == 0) { partial = true; continue; }
                    if (request.RequestId == null || Equals(fields.GetValueOrDefault("requestId"), request.RequestId))
                        rows.Add(new { time, fields });
                }
                catch (JsonException) { partial = true; }
            }
            source = "Pod after log read";
            var after = await client.CoreV1.ReadNamespacedPodAsync(request.Name, Ns, cancellationToken: token);
            var afterContainer = after?.Status?.ContainerStatuses?.FirstOrDefault(c => c.Name == request.Container);
            if (after?.Metadata?.Uid != request.Uid || after.Metadata.Name != request.Name || after.Metadata.NamespaceProperty != Ns ||
                after.Metadata.Labels?.GetValueOrDefaultSafe("app") != request.Container ||
                ControllerOf(after.Metadata)?.Uid != ControllerOf(pod.Metadata)?.Uid || before.ContainerID != afterContainer?.ContainerID ||
                before.RestartCount != afterContainer.RestartCount || containerId != LogContainerId(afterContainer, request.Previous))
                return Unverified(Status.Unavailable);
            var limits = new List<string>();
            if (partial) limits.Add("Log bounds reached or unprojectable lines omitted");
            if (excludedFields > 0) limits.Add($"{excludedFields} log fields excluded by projection policy");
            return new(rows, limits.Count == 0 ? null : string.Join(". ", limits), ResourceVersion: pod.Metadata.ResourceVersion);
        }
        catch (Exception ex) when (EvidenceSession.FailureStatus(ex) is { } status) { return Unverified(status); }
    }

    private async Task<Collection> ReadProbe(Probe request, V1Pod? pod, CancellationToken token)
    {
        string? address;
        V1ObjectMeta metadata;
        if (pod != null)
        {
            address = pod.Status?.PodIP;
            metadata = pod.Metadata;
            if (metadata.Labels["app"] != "backend" || metadata.DeletionTimestamp != null ||
                pod.Spec.HostNetwork == true || pod.Status?.Phase != "Running" ||
                !pod.Spec.Containers.Any(c => c.Name == "backend" && c.Ports?.Any(p => p.ContainerPort == 8080) == true))
                throw Forbidden();
        }
        else
        {
            var service = await client.CoreV1.ReadNamespacedServiceAsync(request.Target, Ns, cancellationToken: token);
            if (service?.Metadata == null || service.Spec == null) throw Incomplete();
            metadata = service.Metadata;
            RequireIdentity(metadata, request.Target);
            address = service.Spec.ClusterIP;
            if (service.Spec.Type != "ClusterIP" || service.Spec.Ports?.Any(p => p.Port == 8080 && p.Protocol == "TCP") != true)
                throw Forbidden();
        }
        if (!IPAddress.TryParse(address, out var ip) || ip.GetAddressBytes() is not [10, var subnet, _, _] ||
            (request.Target == "backend-pod" ? subnet != 244 : subnet is < 96 or > 111)) throw Forbidden();
        string path = Catalogue.ProbePath(request);
        string requestId = Guid.NewGuid().ToString("N");
        using var message = new HttpRequestMessage(HttpMethod.Get, $"http://{ip}:8080{path}");
        message.Headers.Add("X-Request-ID", requestId);
        message.Headers.ConnectionClose = true;
        var timer = Stopwatch.StartNew();
        var target = new { kind = request.Target == "backend-pod" ? "Pod" : "Service", identity = Projection.Identity(metadata), address, path, requestId, freshConnection = true };
        int? statusCode = null;
        try
        {
            if (OperationCounts.Current.Value is { } counts)
            {
                OperationBudget.Current.Value?.Consume();
                counts.HttpProbes++;
            }
            using var response = await probes.SendAsync(message, HttpCompletionOption.ResponseHeadersRead, token);
            statusCode = (int)response.StatusCode;
            using var stream = await response.Content.ReadAsStreamAsync(token);
            var buffer = new byte[4097];
            var length = await stream.ReadAtLeastAsync(buffer, buffer.Length, false, token);
            Dictionary<string, object?>? body = null;
            int excluded = 0;
            string? limitation = null;
            if (length > 4096) limitation = "HTTP body exceeded collection limit";
            else
            {
                try
                {
                    using var doc = JsonDocument.Parse(buffer.AsMemory(0, length), new JsonDocumentOptions { AllowDuplicateProperties = false });
                    body = Projection.Structured(doc.RootElement, true, out excluded);
                    if (excluded > 0 || body.Count == 0) limitation = "HTTP body restricted by projection policy";
                }
                catch (JsonException) { limitation = "HTTP body unavailable as structured JSON"; }
            }
            return new([new { target, statusCode, body, excludedFieldCount = excluded, elapsedMs = timer.ElapsedMilliseconds }],
                limitation, ResourceVersion: metadata.ResourceVersion);
        }
        catch (Exception ex) when (ex is OperationCanceledException or HttpRequestException or IOException)
        {
            var cause = ex is OperationCanceledException ? Status.Timeout : Status.Unavailable;
            var failurePhase = statusCode.HasValue ? "responseBody" : "beforeResponse";
            var failureKind = ex is OperationCanceledException ? "interrupted" : "transportError";
            return new([new { target, statusCode, failurePhase, failureKind, elapsedMs = timer.ElapsedMilliseconds }],
                $"HTTP {failurePhase}: {failureKind}", ResourceVersion: metadata.ResourceVersion,
                Outcome: statusCode.HasValue ? Status.Partial : cause);
        }
    }
}
