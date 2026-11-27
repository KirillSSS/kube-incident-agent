using System.Diagnostics;
using System.Net;
using System.Net.Sockets;
using System.Text.Json;
using Workloads;

var builder = WebApplication.CreateBuilder(args);
builder.Logging.ClearProviders();
builder.WebHost.ConfigureKestrel(options => options.Limits.MaxRequestBodySize = 1024);
var baseUrl = Environment.GetEnvironmentVariable("BACKEND_BASE_URL");
if (!Uri.TryCreate(baseUrl, UriKind.Absolute, out var backend) ||
    (backend.Scheme != "http" && backend.Scheme != "https") || backend.Host.Length > 253 ||
    backend.UserInfo.Length != 0 || backend.Query.Length != 0 || backend.Fragment.Length != 0 || backend.AbsolutePath != "/")
    throw new InvalidOperationException("BACKEND_BASE_URL must be an absolute HTTP(S) origin without credentials.");
var timeoutValue = Environment.GetEnvironmentVariable("UPSTREAM_TIMEOUT_MS") ?? "2000";
if (!int.TryParse(timeoutValue, out var timeoutMs) || timeoutMs is < 100 or > 30000)
    throw new InvalidOperationException("UPSTREAM_TIMEOUT_MS must be between 100 and 30000.");
using var client = new HttpClient(new SocketsHttpHandler
{
    AllowAutoRedirect = false,
    UseProxy = false,
    // Periodically reselect the upstream route even under continuous keep-alive traffic.
    PooledConnectionLifetime = TimeSpan.FromSeconds(10)
})
    { BaseAddress = backend, Timeout = Timeout.InfiniteTimeSpan };
var json = new JsonSerializerOptions(JsonSerializerDefaults.Web);
var app = builder.Build();
HttpContract.Configure(app, "api");
app.MapGet("/v1/items/{id}", async (string id, HttpContext context) =>
{
    if (!HttpContract.ValidId(id)) return HttpContract.Error(context, 400, "INVALID_ITEM_ID");
    var timer = Stopwatch.StartNew();
    int? upstreamStatus = null;
    string? category = null;
    using var deadline = CancellationTokenSource.CreateLinkedTokenSource(context.RequestAborted);
    deadline.CancelAfter(timeoutMs);
    try
    {
        using var request = new HttpRequestMessage(HttpMethod.Get, $"internal/v1/items/{id}");
        request.Headers.Add("X-Request-ID", HttpContract.RequestId(context));
        using var response = await client.SendAsync(request, HttpCompletionOption.ResponseHeadersRead, deadline.Token);
        upstreamStatus = (int)response.StatusCode;
        if (response.StatusCode == HttpStatusCode.NotFound)
            return HttpContract.Error(context, 404, "ITEM_NOT_FOUND");
        if (response.StatusCode != HttpStatusCode.OK)
        {
            category = "upstream_status";
            return HttpContract.Error(context, 502, "UPSTREAM_ERROR");
        }
        // Bound even a chunked/malicious response; do not buffer an arbitrary body.
        await using var stream = await response.Content.ReadAsStreamAsync(deadline.Token);
        var buffer = new byte[4097];
        var count = await stream.ReadAtLeastAsync(buffer, buffer.Length, false, deadline.Token);
        if (count > 4096) throw new JsonException();
        var item = JsonSerializer.Deserialize<Item>(buffer.AsSpan(0, count), json);
        if (item is null || item.Id != id || string.IsNullOrWhiteSpace(item.Name) ||
            item.Name.Length > 128 || item.PriceCents < 0) throw new JsonException();
        return Results.Json(new ApiItem(item.Id, item.Name, item.PriceCents, item.Available));
    }
    catch (OperationCanceledException) when (!context.RequestAborted.IsCancellationRequested)
    {
        category = "timeout";
        return HttpContract.Error(context, 504, "UPSTREAM_TIMEOUT");
    }
    catch (JsonException)
    {
        category = "invalid_payload";
        return HttpContract.Error(context, 502, "UPSTREAM_BAD_PAYLOAD");
    }
    catch (Exception ex) when (ex is HttpRequestException or IOException)
    {
        category = ex is HttpRequestException { HttpRequestError: HttpRequestError.NameResolutionError }
            || ex.InnerException is SocketException { SocketErrorCode: SocketError.HostNotFound }
            ? "dns" : "connection";
        return HttpContract.Error(context, 502, "UPSTREAM_UNAVAILABLE");
    }
    finally
    {
        HttpContract.Log(new { timestamp = DateTimeOffset.UtcNow, service = "api",
            requestId = HttpContract.RequestId(context), operation = "backend_lookup",
            upstreamHost = backend.IdnHost, upstreamStatus, errorCategory = category,
            durationMs = Math.Round(timer.Elapsed.TotalMilliseconds, 2) });
    }
});
app.Run();
