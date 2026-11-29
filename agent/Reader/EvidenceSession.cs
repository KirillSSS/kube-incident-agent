using System.Diagnostics;
using System.Net;
using System.Text.Json;
using k8s.Autorest;

namespace IncidentAgent;

public sealed record ToolExecution(Guid CallId, Tool Tool, DateTimeOffset Started, DateTimeOffset Ended, double DurationMs);

public sealed record Observation(Guid SessionId, Guid CallId, Guid EvidenceId, string Namespace, Tool Source,
    DateTimeOffset Started, DateTimeOffset Ended, double DurationMs, string Status, string? Limitation,
    string? ResourceVersion, string? Cursor, OperationCounts Operations, ToolExecution Execution, JsonElement[] Rows);

public sealed record EvidenceView(Guid SessionId, Guid EvidenceId, string ViewId, Guid CallId, Tool Source,
    string Namespace, DateTimeOffset Started, DateTimeOffset Ended, double DurationMs, string Status,
    string? Limitation, string? ResourceVersion, string? Cursor, JsonElement? TargetIdentity, OperationCounts Operations, ToolExecution Execution, int TotalStoredRows, int? NextOffset,
    IReadOnlyList<JsonElement> Rows);

// One instance per investigation. The journal is committed before a view becomes addressable.
public sealed class EvidenceSession(string directory, IEvidenceSource source)
{
    public Guid Id { get; } = Guid.NewGuid();
    private readonly Dictionary<Guid, Observation> records = [];
    private readonly Dictionary<string, (Tool Query, string Token)> cursors = [];
    private readonly SemaphoreSlim gate = new(1);
    private readonly EventSubjects subjects = new();
    private long bytes;

    private void Append(object record)
    {
        var data = JsonSerializer.SerializeToUtf8Bytes(record, Catalogue.Json);
        try
        {
            if (bytes + data.Length + 1 > 8 * 1024 * 1024)
                throw new IOException("Session storage exhausted");
            Directory.CreateDirectory(directory);
            using var stream = new FileStream(Path.Combine(directory, $"{Id}.jsonl"), FileMode.Append,
                FileAccess.Write, FileShare.Read);
            stream.Write(data);
            stream.WriteByte(10);
            stream.Flush(true);
            bytes += data.Length + 1;
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
        {
            throw new EvidencePersistenceException(ex);
        }
    }

    private static (Tool Query, string? Cursor) Page(Tool tool) => tool switch
    {
        Workloads w => (w with { Cursor = null }, w.Cursor),
        Pods p => (p with { Cursor = null }, p.Cursor),
        Events e => (e with { Cursor = null }, e.Cursor),
        Endpoints e => (e with { Cursor = null }, e.Cursor),
        _ => (tool, null)
    };

    public async Task<IReadOnlyList<EvidenceView>> Execute(IReadOnlyList<Tool> batch, CancellationToken token)
    {
        await gate.WaitAsync(token);
        try
        {
            if (batch.Count is < 1 or > 3 || batch.Any(t => !Catalogue.Valid(t)))
                Reject(Status.InvalidArguments);
            foreach (var tool in batch)
            {
                var (query, cursor) = Page(tool);
                if (cursor != null && (!cursors.TryGetValue(cursor, out var binding) || binding.Query != query))
                    Reject(Status.Unavailable);
                if (tool is History h && (!records.TryGetValue(h.EvidenceId, out var obs) ||
                    h.Offset > 0 && h.Offset >= obs.Rows.Length))
                    Reject(Status.Unavailable);
            }

            var views = new List<EvidenceView>();
            foreach (var tool in batch)
            {
                token.ThrowIfCancellationRequested();
                var start = DateTimeOffset.UtcNow;
                var timer = Stopwatch.StartNew();
                var callId = Guid.NewGuid();
                var counts = new OperationCounts();
                ToolExecution Execution() => new(callId, tool, start, DateTimeOffset.UtcNow, timer.Elapsed.TotalMilliseconds);
                if (tool is History h)
                {
                    var original = records[h.EvidenceId];
                    counts.EvidenceRetrievals++;
                    var view = View(original, h.Offset) with { Operations = counts, Execution = Execution() };
                    Append(new { sessionId = Id, view.Execution, view.Operations, view.EvidenceId, view.ViewId,
                        originalCallId = original.CallId });
                    views.Add(view);
                    continue;
                }
                var (query, cursor) = Page(tool);
                var status = Status.Success;
                Collection collected;
                using var deadline = CancellationTokenSource.CreateLinkedTokenSource(token);
                deadline.CancelAfter(TimeSpan.FromSeconds(8));
                OperationCounts.Current.Value = counts;
                try
                {
                    collected = await source.Read(tool, cursor == null ? null : cursors[cursor].Token, subjects, deadline.Token);
                    status = collected.Outcome;
                }
                catch (Exception ex) when (FailureStatus(ex) != null)
                {
                    status = FailureStatus(ex)!.Value;
                    string failureReason = ex switch
                    {
                        EvidenceFailure failure => failure.Message,
                        HttpOperationException { Response.StatusCode: HttpStatusCode.Gone } => "Kubernetes continuation expired; start a fresh list",
                        _ => "Collection did not complete"
                    };
                    collected = new([], failureReason);
                }
                finally { OperationCounts.Current.Value = null; }
                var rows = new List<JsonElement>();
                int stored = 0;
                bool storageTruncated = false;
                int? containersOffset = null;
                string? limitation = collected.Limitation;
                for (int index = 0; index < collected.Rows.Count; index++)
                {
                    if (index == 1 && tool is Pod or Deployment) containersOffset = rows.Count;
                    var row = JsonSerializer.SerializeToElement(collected.Rows[index], Catalogue.Json);
                    foreach (var part in BoundedRows(row, index))
                    {
                        var size = System.Text.Encoding.UTF8.GetByteCount(part.GetRawText());
                        if (size > 4000 || stored + size > 250 * 1024)
                        {
                            storageTruncated = true;
                            continue;
                        }
                        stored += size;
                        rows.Add(part);
                    }
                }
                if (storageTruncated) limitation = string.Join(". ", new[] { limitation, "Collection storage bound omitted records" }
                    .Where(s => s != null));
                string? next = null;
                if (!string.IsNullOrEmpty(collected.Next))
                {
                    next = Guid.NewGuid().ToString();
                    cursors.Add(next, (query, collected.Next));
                    limitation ??= "Additional Kubernetes page available";
                }
                if (token.IsCancellationRequested) status = Status.Cancelled;
                if (status == Status.Success && limitation != null) status = Status.Partial;
                var execution = Execution();
                var observation = new Observation(Id, callId, Guid.NewGuid(), "incident-lab", tool,
                    start, execution.Ended, execution.DurationMs, status.ToString(), limitation,
                    collected.ResourceVersion, next, counts, execution, rows.ToArray());
                Append(observation);
                records.Add(observation.EvidenceId, observation);
                var offset = tool is Deployment { Section: "containers" } or Pod { Section: "containers" }
                    ? containersOffset ?? 0 : 0;
                views.Add(View(observation, offset));
                if (status == Status.Cancelled) break;
            }
            return views;
        }
        finally { gate.Release(); }
    }

    public async Task RecordMalformedRequest(CancellationToken token)
    {
        await gate.WaitAsync(token);
        try { Append(new { sessionId = Id, rejected = true, time = DateTimeOffset.UtcNow, status = "InvalidArguments" }); }
        finally { gate.Release(); }
    }

    private void Reject(Status status)
    {
        Append(new { sessionId = Id, rejected = true, time = DateTimeOffset.UtcNow, status = status.ToString() });
        throw new EvidenceFailure(status, "Request rejected before execution");
    }

    // Split oversized composite projections at field and array boundaries. The path identifies
    // the original section for a subsequent detail view. An oversized scalar is a collection limit.
    private static IEnumerable<JsonElement> BoundedRows(JsonElement value, int index, string path = "")
    {
        var part = path.Length == 0 ? value : JsonSerializer.SerializeToElement(new { row = index, path, value });
        if (part.GetRawText().Length <= 4000 || value.ValueKind is not (JsonValueKind.Object or JsonValueKind.Array))
        {
            yield return part;
            yield break;
        }
        if (value.ValueKind == JsonValueKind.Object)
        {
            foreach (var field in value.EnumerateObject())
            {
                var escaped = field.Name.Replace("~", "~0").Replace("/", "~1");
                foreach (var item in BoundedRows(field.Value, index, $"{path}/{escaped}")) yield return item;
            }
        }
        else
        {
            int ordinal = 0;
            foreach (var element in value.EnumerateArray())
                foreach (var item in BoundedRows(element, index, $"{path}/{ordinal++}")) yield return item;
        }
    }

    internal static Status? FailureStatus(Exception ex) => ex switch
    {
        EvidenceFailure failure => failure.Status,
        OperationCanceledException => Status.Timeout,
        HttpOperationException { Response.StatusCode: HttpStatusCode.NotFound } => Status.NotFound,
        HttpOperationException { Response.StatusCode: HttpStatusCode.Forbidden or HttpStatusCode.Unauthorized } => Status.Forbidden,
        HttpOperationException or HttpRequestException or IOException or JsonException => Status.Unavailable,
        _ => null
    };

    private static EvidenceView View(Observation o, int offset)
    {
        var rows = new List<JsonElement>();
        int size = 0;
        int countLimit = offset == 0 && o.Source is Deployment or Pod or Service ? 1 : 5;
        foreach (var row in o.Rows.Skip(offset))
        {
            var length = row.GetRawText().Length;
            if (size + length > 4000 || rows.Count == countLimit) break;
            rows.Add(row);
            size += length;
        }
        int end = offset + rows.Count;
        JsonElement? identity = null;
        if (o.Rows.FirstOrDefault() is { ValueKind: JsonValueKind.Object } first &&
            o.Source is Deployment or Pod or Service or Config or Logs or Probe)
        {
            if (first.TryGetProperty("target", out var target)) first = target;
            if (first.TryGetProperty("identity", out var meta)) identity = meta;
        }
        return new(o.SessionId, o.EvidenceId, $"{o.EvidenceId}/{offset}", o.CallId, o.Source, o.Namespace,
            o.Started, o.Ended, o.DurationMs, o.Status, o.Limitation, o.ResourceVersion, o.Cursor,
            identity, o.Operations, o.Execution, o.Rows.Length, end < o.Rows.Length ? end : null, rows);
    }
}
