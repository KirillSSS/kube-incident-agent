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
public abstract record Tool;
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

public static class Catalogue
{
    public static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web)
    {
        PropertyNameCaseInsensitive = false, UnmappedMemberHandling = JsonUnmappedMemberHandling.Disallow,
        AllowDuplicateProperties = false, AllowOutOfOrderMetadataProperties = true,
        NumberHandling = JsonNumberHandling.Strict, MaxDepth = 16
    };

    internal static bool App(string? name) => name is "api" or "backend";
    internal static bool PodName(string? name) => name is { Length: <= 63 } &&
        Regex.IsMatch(name, @"\A(api|backend)-[a-z0-9]+-[a-z0-9]+\z");
    internal static bool Id(string? value) => Guid.TryParseExact(value, "D", out _);
    internal static bool Correlation(string? value) => value is { Length: > 0 and <= 64 } &&
        value.All(c => char.IsAsciiLetterOrDigit(c) || c is '-' or '_' or '.');

    public static bool Valid(Tool tool) => tool switch
    {
        Workloads w => w.Cursor == null || Id(w.Cursor),
        Deployment d => App(d.Name) && d.Section is "overview" or "containers",
        Pods p => (p.App == null || App(p.App)) && (p.Cursor == null || Id(p.Cursor)),
        Pod p => PodName(p.Name) && p.Section is "overview" or "containers",
        Service s => App(s.Name),
        Endpoints e => App(e.Name) && (e.Cursor == null || Id(e.Cursor)),
        Events e => Id(e.PodUid) && e.Seconds is >= 1 and <= 3600 && (e.Cursor == null || Id(e.Cursor)),
        Logs l => PodName(l.Name) && Id(l.Uid) && App(l.Container) && l.Lines is >= 1 and <= 100 &&
            l.Seconds is >= 1 and <= 3600 && (l.RequestId == null || Correlation(l.RequestId)),
        Config c => c.Name == "api-config",
        Probe p => (p.Endpoint is "live" or "ready" or "item") && (p.Target switch
        {
            "api" or "backend" => p.Name == null && p.Uid == null,
            "backend-pod" => PodName(p.Name) && Id(p.Uid),
            _ => false
        }),
        History h => h.EvidenceId != Guid.Empty && h.Offset >= 0,
        _ => false
    };
}

public enum Status { Success, Partial, NotFound, Forbidden, InvalidArguments, Timeout, Unavailable, Cancelled }
public sealed record Collection(IReadOnlyList<object> Rows, string? Limitation = null, string? Next = null,
    string? ResourceVersion = null, Status Outcome = Status.Success);
// Session-local, immutable UID/name bindings established only after controller-chain verification.
public sealed class EventSubjects
{
    private readonly Dictionary<string, string> names = [];
    internal void Remember(string uid, string name) => names[uid] = name;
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
