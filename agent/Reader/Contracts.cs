using System.Text.Json;
using System.Text.Json.Serialization;
using System.Text.RegularExpressions;

namespace IncidentAgent;

[JsonPolymorphic(TypeDiscriminatorPropertyName = "tool")]
[JsonDerivedType(typeof(Workloads), "list_workloads")]
[JsonDerivedType(typeof(Deployment), "get_deployment")]
[JsonDerivedType(typeof(Pods), "list_pods")]
[JsonDerivedType(typeof(Pod), "get_pod")]
[JsonDerivedType(typeof(Service), "get_service")]
[JsonDerivedType(typeof(Endpoints), "get_service_endpoints")]
[JsonDerivedType(typeof(Events), "get_events")]
[JsonDerivedType(typeof(Logs), "get_container_logs")]
[JsonDerivedType(typeof(Config), "get_config_map")]
[JsonDerivedType(typeof(Probe), "probe_http")]
[JsonDerivedType(typeof(History), "get_evidence")]
public abstract record Tool
{
    [JsonIgnore]
    internal string? BoundPodUid { get; init; }
}
public sealed record Workloads(string? Cursor = null) : Tool;
public sealed record Deployment(string Name, string Section = "overview") : Tool;
public sealed record Pods(string? App = null, string? Cursor = null) : Tool;
public sealed record Pod(string Name, string Section = "overview") : Tool;
public sealed record Service(string Name) : Tool;
public sealed record Endpoints(string Name, string? Cursor = null) : Tool;
public sealed record Events(string PodUid, int Seconds = 600, string? Cursor = null) : Tool;
public sealed record Logs(string Name, string Uid, string Container, bool Previous = false,
    int Lines = 100, int Seconds = 600, string? RequestId = null) : Tool;
public sealed record Config(string Name) : Tool;
public sealed record Probe(string Target, string Endpoint, string? Name = null, string? Uid = null) : Tool;
public sealed record History(Guid EvidenceId, int Offset = 0) : Tool;
internal sealed record ToolArgumentViolation(string Field, string Rule);

public static class Catalogue
{
    public static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web)
    {
        PropertyNameCaseInsensitive = false, UnmappedMemberHandling = JsonUnmappedMemberHandling.Disallow,
        AllowDuplicateProperties = false, AllowOutOfOrderMetadataProperties = true,
        NumberHandling = JsonNumberHandling.Strict, MaxDepth = 16
    };

    internal static readonly string[] WorkloadNames = ["api", "backend"];
    internal static readonly string[] Sections = ["overview", "containers"];
    internal static readonly string[] ProbeTargets = ["api", "backend", "backend-pod"];
    internal static readonly string[] ProbeEndpoints = ["live", "ready", "item"];
    internal const string ConfigName = "api-config";
    internal const int MaxLines = 100, MaxSeconds = 3600;

    internal static bool App(string? name) => WorkloadNames.Contains(name);
    internal static bool PodName(string? name) => name is { Length: <= 63 } &&
        Regex.IsMatch(name, @"\A(api|backend)-[a-z0-9]+-[a-z0-9]+\z");
    internal static bool Id(string? value) => Guid.TryParseExact(value, "D", out _);
    internal static bool Correlation(string? value) => value is { Length: > 0 and <= 64 } &&
        value.All(c => char.IsAsciiLetterOrDigit(c) || c is '-' or '_' or '.');

    internal static string ProbePath(Probe request) => request.Endpoint switch
    {
        "ready" => "/health/ready", "live" => "/health/live",
        _ => request.Target == "api" ? "/v1/items/item-1" : "/internal/v1/items/item-1"
    };

    public static bool Valid(Tool tool) => InvalidArguments(tool).Count == 0;

    internal static List<ToolArgumentViolation> InvalidArguments(Tool tool)
    {
        const string podName = "use a lab Pod name from evidence";
        const string podUid = "use the observed Pod UID in hyphenated UUID form";
        List<ToolArgumentViolation> errors = [];
        void Check(bool ok, string field, string rule)
        {
            if (!ok) errors.Add(new(field, rule));
        }
        void Cursor(string? cursor) => Check(cursor == null || Id(cursor), "cursor",
            "use null or the cursor returned for the same query");
        void Section(string section) => Check(Sections.Contains(section), "section", "use overview or containers");
        void Seconds(int seconds) => Check(seconds is >= 1 and <= MaxSeconds, "seconds",
            $"use an integer from 1 to {MaxSeconds}");
        switch (tool)
        {
            case Workloads w:
                Cursor(w.Cursor);
                break;
            case Deployment d:
                Check(App(d.Name), "name", "use api or backend");
                Section(d.Section);
                break;
            case Pods p:
                Check(p.App == null || App(p.App), "app", "use null, api or backend");
                Cursor(p.Cursor);
                break;
            case Pod p:
                Check(PodName(p.Name), "name", podName);
                Section(p.Section);
                break;
            case Service s:
                Check(App(s.Name), "name", "use api or backend");
                break;
            case Endpoints e:
                Check(App(e.Name), "name", "use api or backend");
                Cursor(e.Cursor);
                break;
            case Events e:
                Check(Id(e.PodUid), "podUid", podUid);
                Seconds(e.Seconds);
                Cursor(e.Cursor);
                break;
            case Logs l:
                Check(PodName(l.Name), "name", podName);
                Check(Id(l.Uid), "uid", podUid);
                Check(App(l.Container), "container", "use api or backend matching the observed Pod");
                Check(l.Lines is >= 1 and <= MaxLines, "lines", $"use an integer from 1 to {MaxLines}");
                Seconds(l.Seconds);
                Check(l.RequestId == null || Correlation(l.RequestId), "requestId",
                    "use null or a correlation ID of 1 to 64 ASCII letters, digits, hyphens, underscores or dots");
                break;
            case Config c:
                Check(c.Name == ConfigName, "name", $"use {ConfigName}");
                break;
            case Probe p:
                Check(ProbeTargets.Contains(p.Target), "target", "use api, backend or backend-pod");
                Check(ProbeEndpoints.Contains(p.Endpoint), "endpoint", "use live, ready or item");
                if (p.Target == "backend-pod")
                {
                    Check(PodName(p.Name), "name", podName);
                    Check(Id(p.Uid), "uid", podUid);
                }
                else if (App(p.Target))
                {
                    Check(p.Name == null, "name", "use null for a Service probe");
                    Check(p.Uid == null, "uid", "use null for a Service probe");
                }
                break;
            case History h:
                Check(h.EvidenceId != Guid.Empty, "evidenceId", "use the observation evidenceId");
                Check(h.Offset >= 0, "offset", "use zero or a returned detail offset");
                break;
            default:
                errors.Add(new("tool", "use a tool from the catalogue"));
                break;
        }
        return errors;
    }
}

public enum Status { Success, Partial, NotFound, Forbidden, InvalidArguments, Timeout, Unavailable, Cancelled }
public sealed record Collection(IReadOnlyList<object> Rows, string? Limitation = null, string? Next = null,
    string? ResourceVersion = null, Status Outcome = Status.Success);
// Session-local, immutable UID/name bindings established only after controller-chain verification.
public sealed class EventSubjects
{
    private readonly Dictionary<string, string> names = [];
    private Dictionary<string, string> additions = [];

    internal bool Remember(string uid, string name)
    {
        if (!names.TryAdd(uid, name)) return names[uid] == name;
        additions.Add(uid, name);
        return true;
    }

    internal Dictionary<string, string> TakeAdditions()
    {
        var recorded = additions;
        additions = [];
        return recorded;
    }

    internal string? Name(string uid) => names.GetValueOrDefault(uid);
}

public interface IEvidenceSource
{
    Task<Collection> Read(Tool tool, string? continuation, EventSubjects subjects, CancellationToken token);
}
public sealed class EvidenceFailure(Status status, string reason) : Exception(reason)
{
    public Status Status { get; } = status;
}
