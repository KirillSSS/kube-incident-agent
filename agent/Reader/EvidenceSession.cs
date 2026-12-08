using System.Diagnostics;
using System.Net;
using System.Text.Json;
using System.Text.Json.Serialization;
using k8s.Autorest;

namespace IncidentAgent;

public sealed record ToolExecution(Guid CallId, Tool Tool, DateTimeOffset Started, DateTimeOffset Ended, double DurationMs);

public sealed record Observation(Guid SessionId, Guid CallId, Guid EvidenceId, string Namespace, Tool Source,
    DateTimeOffset Started, DateTimeOffset Ended, double DurationMs, string Status, string? Limitation,
    string? ResourceVersion, string? Cursor, OperationCounts Operations, ToolExecution Execution, JsonElement[] Rows,
    [property: JsonIgnore(Condition = JsonIgnoreCondition.WhenWritingDefault)] int InitialOffset = 0,
    [property: JsonIgnore(Condition = JsonIgnoreCondition.WhenWritingNull)] Dictionary<string, string>? EventSubjectsAdded = null);

public sealed record EvidenceView(Guid SessionId, Guid EvidenceId, string ViewId, Guid CallId, Tool Source,
    string Namespace, DateTimeOffset Started, DateTimeOffset Ended, double DurationMs, string Status,
    string? Limitation, string? ResourceVersion, string? Cursor, JsonElement? TargetIdentity, OperationCounts Operations, ToolExecution Execution, int TotalStoredRows, int? NextOffset,
    IReadOnlyList<JsonElement> Rows);

// One instance per investigation. The journal is committed before a view becomes addressable.
public sealed class EvidenceSession(string directory, IEvidenceSource source)
{
    internal const int ViewCharacters = 4000;
    internal bool BoundedSummaryPages { get; init; }
    internal static int ViewLimit(Tool tool, bool boundedSummaryPages) =>
        boundedSummaryPages && tool is Service or Probe ? 2000 : ViewCharacters;
    internal TextWriter? ProgressOutput { get; init; }
    public Guid Id { get; } = Guid.NewGuid();
    private readonly Dictionary<Guid, Observation> records = [];
    private readonly Dictionary<string, (Tool Query, string Token)> cursors = [];
    private readonly SemaphoreSlim gate = new(1);
    private readonly EventSubjects subjects = new();
    private long bytes;
    internal int AdmittedTools { get; private set; }
    internal int StartedTools { get; private set; }
    internal int RecordedTools { get; private set; }

    internal string Digest()
    {
        try
        {
            using var stream = File.OpenRead(Path.Combine(directory, $"{Id}.jsonl"));
            return Convert.ToHexStringLower(System.Security.Cryptography.SHA256.HashData(stream));
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
        {
            throw new EvidencePersistenceException(ex);
        }
    }

    internal void Append(object record, bool timestamp = false)
    {
        if (timestamp)
        {
            var entry = JsonSerializer.SerializeToNode(record, Catalogue.Json)!.AsObject();
            entry["time"] = JsonSerializer.SerializeToNode(DateTimeOffset.UtcNow, Catalogue.Json);
            record = entry;
        }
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
        if (ProgressOutput is { } output)
            InvestigationProgressOutput.Write(output, data);
    }

    private static (Tool Query, string? Cursor) Page(Tool tool) => tool switch
    {
        Workloads w => (w with { Cursor = null }, w.Cursor),
        Pods p => (p with { Cursor = null }, p.Cursor),
        Events e => (e with { Cursor = null }, e.Cursor),
        Endpoints e => (e with { Cursor = null }, e.Cursor),
        _ => (tool, null)
    };

    private void ValidateBatch(IReadOnlyList<Tool> batch, bool requireKnownEventSubject, bool investigation)
    {
        void Invalid(Status status, string rule)
        {
            if (investigation) throw new DecisionFailure("SessionBinding", rule: rule);
            Reject(status);
        }
        if (batch.Count is < 1 or > 3 || batch.Any(t => !Catalogue.Valid(t)))
            Invalid(Status.InvalidArguments, "Use a bounded batch of valid typed tools.");
        foreach (var tool in batch)
        {
            if (requireKnownEventSubject && tool is Events events && subjects.Name(events.PodUid) == null)
                Invalid(Status.InvalidArguments, "Use an observed Pod UID registered for events.");
            var (query, cursor) = Page(tool);
            if (cursor != null && (!cursors.TryGetValue(cursor, out var binding) || binding.Query != query))
                Invalid(Status.Unavailable, "Use the cursor returned for this exact query.");
            if (tool is History h && (!records.TryGetValue(h.EvidenceId, out var obs) ||
                h.Offset > 0 && h.Offset >= obs.Rows.Length))
                Invalid(Status.Unavailable, "Use an existing session evidenceId and an in-range offset.");
        }
    }

    internal EvidenceView Recover(History request, bool wireBound) => View(records[request.EvidenceId], request.Offset, wireBound);

    internal void ValidateInvestigationBatch(IReadOnlyList<Tool> batch) => ValidateBatch(batch, true, true);

    public async Task<IReadOnlyList<EvidenceView>> Execute(IReadOnlyList<Tool> batch, CancellationToken token,
        bool requireKnownEventSubject = false, Action? onAdmission = null, bool journalRegistrations = false, bool wireBound = false)
    {
        await gate.WaitAsync(token);
        try
        {
            ValidateBatch(batch, requireKnownEventSubject, onAdmission != null);
            onAdmission?.Invoke();
            AdmittedTools += batch.Count;

            var views = new List<EvidenceView>();
            foreach (var tool in batch)
            {
                token.ThrowIfCancellationRequested();
                var start = DateTimeOffset.UtcNow;
                var timer = Stopwatch.StartNew();
                var callId = Guid.NewGuid();
                if (requireKnownEventSubject)
                    Append(new { type = "toolStart", sessionId = Id, callId, tool, started = start });
                StartedTools++;
                var counts = new OperationCounts();
                ToolExecution Execution() => new(callId, tool, start, DateTimeOffset.UtcNow, timer.Elapsed.TotalMilliseconds);
                if (tool is History h)
                {
                    var original = records[h.EvidenceId];
                    counts.EvidenceRetrievals++;
                    var view = Recover(h, wireBound) with { Operations = counts, Execution = Execution() };
                    Append(new { sessionId = Id, view.Execution, view.Operations, view.EvidenceId, view.ViewId,
                        originalCallId = original.CallId });
                    RecordedTools++;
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
                catch (InvestigationLimit limit)
                {
                    status = Status.Partial;
                    collected = new([], limit.Message);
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
                catch (Exception) when (requireKnownEventSubject)
                {
                    Append(new { type = "collectorFailure", sessionId = Id, callId, operations = counts,
                        durationMs = timer.Elapsed.TotalMilliseconds });
                    throw;
                }
                finally { OperationCounts.Current.Value = null; }
                var rows = new List<JsonElement>();
                int pageLimit = ViewLimit(tool, BoundedSummaryPages);
                int stored = 0;
                bool storageTruncated = false;
                int? containersOffset = null;
                string? limitation = collected.Limitation;
                for (int index = 0; index < collected.Rows.Count; index++)
                {
                    if (index == 1 && tool is Pod or Deployment) containersOffset = rows.Count;
                    var row = JsonSerializer.SerializeToElement(collected.Rows[index], Catalogue.Json);
                    foreach (var part in BoundedRows(row, index, wireBound, pageLimit))
                    {
                        var size = System.Text.Encoding.UTF8.GetByteCount(part.GetRawText());
                        if (size > pageLimit || wireBound && RowWireBytes(part) > pageLimit || stored + size > 250 * 1024)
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
                // Keep the overview when no container rows survived projection or storage limits.
                var offset = (tool is Deployment { Section: "containers" } or Pod { Section: "containers" })
                    && containersOffset is int boundary && boundary < rows.Count ? boundary : 0;
                var additions = subjects.TakeAdditions();
                var observation = new Observation(Id, callId, Guid.NewGuid(), "incident-lab", tool,
                    start, execution.Ended, execution.DurationMs, status.ToString(), limitation, collected.ResourceVersion,
                    next, counts, execution, rows.ToArray(), requireKnownEventSubject ? offset : 0,
                    journalRegistrations ? additions : null);
                Append(observation);
                RecordedTools++;
                records.Add(observation.EvidenceId, observation);
                views.Add(View(observation, offset, wireBound));
                if (status == Status.Cancelled || OperationBudget.Current.Value?.Remaining == 0) break;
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
    private static IEnumerable<JsonElement> BoundedRows(JsonElement value, int index, bool wireBound, int pageLimit, string path = "")
    {
        var part = path.Length == 0 ? value : JsonSerializer.SerializeToElement(new { row = index, path, value });
        if (part.GetRawText().Length <= pageLimit && (!wireBound || RowWireBytes(part) <= pageLimit) || value.ValueKind is not (JsonValueKind.Object or JsonValueKind.Array))
        {
            yield return part;
            yield break;
        }
        if (value.ValueKind == JsonValueKind.Object)
        {
            foreach (var field in value.EnumerateObject())
            {
                var escaped = field.Name.Replace("~", "~0").Replace("/", "~1");
                foreach (var item in BoundedRows(field.Value, index, wireBound, pageLimit, $"{path}/{escaped}")) yield return item;
            }
        }
        else
        {
            int ordinal = 0;
            foreach (var element in value.EnumerateArray())
                foreach (var item in BoundedRows(element, index, wireBound, pageLimit, $"{path}/{ordinal++}")) yield return item;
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

    private static int RowWireBytes(JsonElement row) => ChatCompletions.ContextWireBytes(JsonSerializer.Serialize(row, Catalogue.Json));

    private EvidenceView View(Observation o, int offset, bool wireBound)
    {
        var rows = new List<JsonElement>();
        int size = 0, wireSize = 0;
        int pageLimit = ViewLimit(o.Source, BoundedSummaryPages);
        int countLimit = offset == 0 && o.Source is Deployment or Pod or Service ? 1 : 5;
        foreach (var row in o.Rows.Skip(offset))
        {
            var length = row.GetRawText().Length;
            int wireLength = wireBound ? RowWireBytes(row) + (rows.Count == 0 ? 0 : 1) : 0;
            if (size + length > pageLimit || wireSize + wireLength > pageLimit || rows.Count == countLimit) break;
            rows.Add(row);
            size += length;
            wireSize += wireLength;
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
