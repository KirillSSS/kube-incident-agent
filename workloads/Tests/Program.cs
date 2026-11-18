using System.Collections.Concurrent;
using System.Diagnostics;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Text.Json;

using var http = new HttpClient { Timeout = TimeSpan.FromSeconds(10) };
var checks = 0;
void Check(bool ok, string message)
{
    if (!ok) throw new Exception(message);
    checks++;
}
async Task<JsonElement> Json(HttpResponseMessage response) =>
    JsonDocument.Parse(await response.Content.ReadAsStringAsync()).RootElement;
async Task Error(string url, int status, string code)
{
    using var response = await http.GetAsync(url);
    var body = await Json(response);
    Check((int)response.StatusCode == status, $"{url}: expected {status}, got {response.StatusCode}");
    Check(body.GetProperty("code").GetString() == code, $"Incorrect error code for {url}");
    Check(body.GetProperty("requestId").GetString() == response.Headers.GetValues("X-Request-ID").Single(), "Error correlation");
    Check(body.EnumerateObject().Count() == 2, "Errors must not leak implementation details");
}
async Task Health(App app)
{
    foreach (var path in new[] { "/health/live", "/health/ready" })
        Check((await http.GetAsync(app.Url + path)).StatusCode == HttpStatusCode.OK, "Local health failed");
}
async Task CheckUpstreamConnectionLifetime(App backend)
{
    // Withdraw the listening socket while forwarding the already accepted stream to real Kestrel.
    using var listener = new TcpListener(IPAddress.Loopback, 0);
    listener.Start();
    using var api = await App.Start("api", ("BACKEND_BASE_URL", $"http://{listener.LocalEndpoint}"));
    var url = api.Url + "/v1/items/item-1";
    var firstRequest = http.GetAsync(url);
    using var pooled = await listener.AcceptTcpClientAsync().WaitAsync(TimeSpan.FromSeconds(5));
    using var destination = new TcpClient();
    await destination.ConnectAsync(IPAddress.Loopback, new Uri(backend.Url).Port);
    using var stop = new CancellationTokenSource();
    var outbound = pooled.GetStream().CopyToAsync(destination.GetStream(), stop.Token);
    var inbound = destination.GetStream().CopyToAsync(pooled.GetStream(), stop.Token);
    try
    {
        using var first = await firstRequest;
        Check(first.StatusCode == HttpStatusCode.OK, "Failed to establish upstream connection");
        listener.Stop();
        using var reused = await http.GetAsync(url);
        Check(reused.StatusCode == HttpStatusCode.OK, "A warm upstream connection should be reused");

        // Frequent successful lookups keep the stream busy enough to rule out idle eviction.
        var timer = Stopwatch.StartNew();
        while (true)
        {
            await Task.Delay(250);
            using var lookup = await http.GetAsync(url);
            if (lookup.StatusCode == HttpStatusCode.BadGateway)
            {
                Check((await Json(lookup)).GetProperty("code").GetString() == "UPSTREAM_UNAVAILABLE",
                    "Reconnecting to the withdrawn listener should report a connection failure");
                break;
            }
            if (lookup.StatusCode != HttpStatusCode.OK)
                throw new Exception($"Unexpected status on the established stream: {lookup.StatusCode}");
            if (timer.Elapsed > TimeSpan.FromSeconds(15))
                throw new Exception("API kept reusing the withdrawn upstream route beyond the connection lifetime");
        }
        await Health(api);
    }
    finally
    {
        stop.Cancel();
        try { await Task.WhenAll(outbound, inbound); }
        catch (OperationCanceledException) when (stop.IsCancellationRequested) { }
    }
}
try
{
    using var backend = await App.Start("backend");
    using var api = await App.Start("api", ("BACKEND_BASE_URL", backend.Url));
    await Health(backend);
    await Health(api);
    foreach (var fixture in new[] { ("item-1", "Item One", 1250, true), ("item-2", "Item Two", 2500, false) })
    {
        using var direct = await http.GetAsync(backend.Url + "/internal/v1/items/" + fixture.Item1);
        var item = await Json(direct);
        Check(item.GetProperty("id").GetString() == fixture.Item1 && item.GetProperty("name").GetString() == fixture.Item2 &&
            item.GetProperty("priceCents").GetInt32() == fixture.Item3 && item.GetProperty("available").GetBoolean() == fixture.Item4,
            "Backend fixture mismatch");
        using var request = new HttpRequestMessage(HttpMethod.Get, api.Url + "/v1/items/" + fixture.Item1);
        request.Headers.Add("X-Request-ID", "contract-test-" + fixture.Item1);
        using var response = await http.SendAsync(request);
        var result = await Json(response);
        Check(response.StatusCode == HttpStatusCode.OK && result.GetProperty("itemId").GetString() == fixture.Item1 &&
            result.GetProperty("displayName").GetString() == fixture.Item2 && result.GetProperty("priceCents").GetInt32() == fixture.Item3 &&
            result.GetProperty("available").GetBoolean() == fixture.Item4, "API fixture mismatch");
        Check(response.Headers.GetValues("X-Request-ID").Single() == "contract-test-" + fixture.Item1, "Response correlation");
    }
    await Error(api.Url + "/v1/items/item-999", 404, "ITEM_NOT_FOUND");
    await Error(backend.Url + "/internal/v1/items/item-999", 404, "ITEM_NOT_FOUND");
    await Error(api.Url + "/v1/items/invalid", 400, "INVALID_ITEM_ID");
    await Error(backend.Url + "/internal/v1/items/invalid", 400, "INVALID_ITEM_ID");
    await Error(api.Url + "/v1/items/item-1%0A", 400, "INVALID_ITEM_ID");
    await Error(backend.Url + "/internal/v1/items/item-1%0A", 400, "INVALID_ITEM_ID");
    foreach (var invalid in new[] { new string('a', 65), "unsafe value", "unsafe/value" })
    {
        using var request = new HttpRequestMessage(HttpMethod.Get, api.Url + "/v1/items/item-1");
        request.Headers.TryAddWithoutValidation("X-Request-ID", invalid);
        using var response = await http.SendAsync(request);
        Check(Guid.TryParseExact(response.Headers.GetValues("X-Request-ID").Single(), "N", out _), "Invalid ID not replaced");
    }
    await Error(backend.Url + "/internal/v1/storage/checkpoint", 404, "NOT_FOUND");
    using (var disabledPut = await http.PutAsync(backend.Url + "/internal/v1/storage/checkpoint", null))
        Check(disabledPut.StatusCode == HttpStatusCode.NotFound, "Disabled storage PUT exposed");

    using var fake = new FakeBackend();
    using var facade = await App.Start("api", ("BACKEND_BASE_URL", fake.Url), ("UPSTREAM_TIMEOUT_MS", "200"));
    await Health(facade);
    foreach (var status in new[] { 400, 401, 403, 429, 500, 503, 302 })
    {
        fake.Status = status;
        var before = fake.Calls;
        await Error(facade.Url + "/v1/items/item-1", 502, "UPSTREAM_ERROR");
        Check(fake.Calls == before + 1, "Lookup retried or redirected");
    }
    fake.Status = 200;
    foreach (var payload in new[] { "not-json", "null", "{}", "{\"id\":\"item-1\"}",
        "{\"id\":\"item-2\",\"name\":\"Other\",\"priceCents\":1,\"available\":true}", new string('x', 5000) })
    {
        fake.Body = payload;
        var before = fake.Calls;
        await Error(facade.Url + "/v1/items/item-1", 502, "UPSTREAM_BAD_PAYLOAD");
        Check(fake.Calls == before + 1, "Bad-payload lookup retried");
    }
    fake.DelayMs = 600;
    await Error(facade.Url + "/v1/items/item-1", 504, "UPSTREAM_TIMEOUT");
    await Health(facade);
    fake.DelayMs = 0;
    const string validBody = "{\"id\":\"item-1\",\"name\":\"Item One\",\"priceCents\":1250,\"available\":true}";
    foreach (var size in new[] { 4095, 4096, 4097 })
    {
        fake.Body = validBody + new string(' ', size - Encoding.UTF8.GetByteCount(validBody));
        if (size > 4096) await Error(facade.Url + "/v1/items/item-1", 502, "UPSTREAM_BAD_PAYLOAD");
        else Check((await http.GetAsync(facade.Url + "/v1/items/item-1")).StatusCode == HttpStatusCode.OK,
            "Valid response at size boundary rejected");
    }
    fake.Body = validBody;
    fake.BodyDelayMs = 600;
    var headersBefore = fake.HeadersSent;
    await Error(facade.Url + "/v1/items/item-1", 504, "UPSTREAM_TIMEOUT");
    Check(fake.HeadersSent > headersBefore, "Slow-body test did not send headers before timeout");
    using (var cancellable = await App.Start("api", ("BACKEND_BASE_URL", fake.Url), ("UPSTREAM_TIMEOUT_MS", "3000")))
    using (var cancellation = new CancellationTokenSource())
    {
        headersBefore = fake.HeadersSent;
        var pending = http.GetAsync(cancellable.Url + "/v1/items/item-1", cancellation.Token);
        await Poll.UntilAsync(() => fake.HeadersSent > headersBefore, "Upstream request did not reach response body");
        cancellation.Cancel();
        try { using var unexpected = await pending; Check(false, "Client cancellation was ignored"); }
        catch (OperationCanceledException) { Check(cancellation.IsCancellationRequested, "Unexpected cancellation"); }
        fake.BodyDelayMs = 0;
        Check((await http.GetAsync(cancellable.Url + "/v1/items/item-1")).StatusCode == HttpStatusCode.OK,
            "Request following cancellation failed");
        await Health(cancellable);
    }
    using var unavailable = await App.Start("api", ("BACKEND_BASE_URL", $"http://127.0.0.1:{App.Port()}"));
    await Health(unavailable);
    await Error(unavailable.Url + "/v1/items/item-1", 502, "UPSTREAM_UNAVAILABLE");
    await Health(unavailable);
    using var badDns = await App.Start("api", ("BACKEND_BASE_URL", "http://does-not-exist.invalid:8080"));
    await Health(badDns);
    await Error(badDns.Url + "/v1/items/item-1", 502, "UPSTREAM_UNAVAILABLE");
    await Health(badDns);
    using (var malformed = App.Launch("api", ("BACKEND_BASE_URL", "not a URI")))
    {
        Check(malformed.Process.WaitForExit(10000) && malformed.Process.ExitCode != 0, "Malformed config accepted");
    }

    var directory = Path.Combine(Path.GetTempPath(), Guid.NewGuid().ToString("N"));
    Directory.CreateDirectory(directory);
    try
    {
        using (var storage = await App.Start("backend", ("STORAGE_DIR", directory)))
        {
            await Error(storage.Url + "/internal/v1/storage/checkpoint", 404, "CHECKPOINT_NOT_FOUND");
            for (var i = 0; i < 2; i++)
                Check((await http.PutAsync(storage.Url + "/internal/v1/storage/checkpoint", null)).StatusCode == HttpStatusCode.NoContent,
                    "Checkpoint PUT not idempotent");
            Check(await File.ReadAllTextAsync(Path.Combine(directory, "checkpoint.txt")) == "checkpoint-v1", "Marker not exact");
        }
        using (var replacement = await App.Start("backend", ("STORAGE_DIR", directory)))
        {
            var value = await Json(await http.GetAsync(replacement.Url + "/internal/v1/storage/checkpoint"));
            Check(value.GetProperty("value").GetString() == "checkpoint-v1", "Checkpoint did not survive process replacement");
            if (OperatingSystem.IsLinux())
            {
                var path = Path.Combine(directory, "checkpoint.txt");
                File.SetUnixFileMode(path, UnixFileMode.None);
                try
                {
                    await Error(replacement.Url + "/internal/v1/storage/checkpoint", 500, "STORAGE_IO_ERROR");
                    Check((await http.PutAsync(replacement.Url + "/internal/v1/storage/checkpoint", null)).StatusCode == HttpStatusCode.InternalServerError,
                        "Actual write denial not handled");
                    await Health(replacement);
                    Check((await http.GetAsync(replacement.Url + "/internal/v1/items/item-1")).StatusCode == HttpStatusCode.OK,
                        "Storage access failure changed catalog");
                }
                finally { File.SetUnixFileMode(path, UnixFileMode.UserRead | UnixFileMode.UserWrite); }
                Check((await http.PutAsync(replacement.Url + "/internal/v1/storage/checkpoint", null)).StatusCode == HttpStatusCode.NoContent,
                    "Storage did not recover after restoring permissions");
                Check((await Json(await http.GetAsync(replacement.Url + "/internal/v1/storage/checkpoint")))
                    .GetProperty("value").GetString() == "checkpoint-v1", "Recovered checkpoint mismatch");
            }
        }
    }
    finally { Directory.Delete(directory, true); }
    // Exercise eventual arrival and timeout without assuming a scheduler delay.
    var polls = 0;
    await Poll.UntilAsync(() => ++polls >= 3, "Polling did not observe eventual condition");
    Check(polls == 3, "Polling ignored its condition");
    try
    {
        await Poll.UntilAsync(() => false, "Expected timeout", TimeSpan.FromMilliseconds(40));
        Check(false, "Polling never timed out");
    }
    catch (TimeoutException) { Check(true, "Polling timeout"); }
    await Poll.UntilAsync(() =>
        api.Logs.Any(x => x.Contains("contract-test-item-1")) && backend.Logs.Any(x => x.Contains("contract-test-item-1")) &&
        badDns.Logs.Any(x => x.Contains("\"errorCategory\":\"dns\"")) &&
        unavailable.Logs.Any(x => x.Contains("\"errorCategory\":\"connection\"")) &&
        facade.Logs.Any(x => x.Contains("\"errorCategory\":\"timeout\"")),
        "Expected correlated/category log records did not arrive");
    Check(api.Logs.Any(x => x.Contains("contract-test-item-1")) && backend.Logs.Any(x => x.Contains("contract-test-item-1")),
        "Cross-service correlation logs missing");
    Check(badDns.Logs.Any(x => x.Contains("\"errorCategory\":\"dns\"")), "DNS category not logged");
    Check(unavailable.Logs.Any(x => x.Contains("\"errorCategory\":\"connection\"")), "Connection category not logged");
    Check(facade.Logs.Any(x => x.Contains("\"errorCategory\":\"timeout\"")), "Timeout category not logged");
    foreach (var line in api.Logs.Concat(backend.Logs))
    {
        var record = JsonDocument.Parse(line).RootElement;
        Check(record.TryGetProperty("timestamp", out _) && record.TryGetProperty("requestId", out _) &&
            record.TryGetProperty("service", out _) && record.TryGetProperty("durationMs", out _), "Log schema");
        Check(!line.Contains("/health/"), "Health requests flooded logs");
    }
    await CheckUpstreamConnectionLifetime(backend);
    Console.WriteLine($"PASS: {checks} application contract assertions.");
}
catch (Exception ex)
{
    Console.Error.WriteLine(ex);
    Environment.ExitCode = 1;
}

sealed class App : IDisposable
{
    public Process Process { get; }
    public ConcurrentQueue<string> Logs { get; } = new();
    public string Url { get; }
    public static int Port()
    {
        using var listener = new TcpListener(IPAddress.Loopback, 0);
        listener.Start();
        return ((IPEndPoint)listener.LocalEndpoint).Port;
    }
    private App(string service, (string, string)[] variables)
    {
        Url = $"http://127.0.0.1:{Port()}";
        var start = new ProcessStartInfo("dotnet", $"/apps/{service}/{(service == "api" ? "Api" : "Backend")}.dll")
            { RedirectStandardOutput = true, RedirectStandardError = true, UseShellExecute = false };
        start.Environment["ASPNETCORE_URLS"] = Url;
        foreach (var (key, value) in variables) start.Environment[key] = value;
        Process = new Process { StartInfo = start };
        Process.OutputDataReceived += (_, e) => { if (e.Data is not null) Logs.Enqueue(e.Data); };
        Process.ErrorDataReceived += (_, e) => { if (e.Data is not null) Logs.Enqueue(e.Data); };
        Process.Start();
        Process.BeginOutputReadLine();
        Process.BeginErrorReadLine();
    }
    public static App Launch(string service, params (string, string)[] variables) => new(service, variables);
    public static async Task<App> Start(string service, params (string, string)[] variables)
    {
        var app = Launch(service, variables);
        using var http = new HttpClient { Timeout = TimeSpan.FromSeconds(1) };
        for (var i = 0; i < 100 && !app.Process.HasExited; i++)
        {
            try { if ((await http.GetAsync(app.Url + "/health/ready")).IsSuccessStatusCode) return app; }
            catch (HttpRequestException) { }
            await Task.Delay(100);
        }
        var logs = string.Join('\n', app.Logs);
        app.Dispose();
        throw new Exception($"{service} failed to start: {logs}");
    }
    public void Dispose()
    {
        if (!Process.HasExited) Process.Kill(true);
        Process.WaitForExit();
        Process.Dispose();
    }
}

sealed class FakeBackend : IDisposable
{
    readonly HttpListener listener = new();
    readonly Task loop;
    int calls;
    int headersSent;
    public volatile int Status = 200;
    public volatile int DelayMs;
    public volatile int BodyDelayMs;
    public string Body = "{}";
    public int Calls => Volatile.Read(ref calls);
    public int HeadersSent => Volatile.Read(ref headersSent);
    public string Url { get; } = $"http://127.0.0.1:{App.Port()}";
    public FakeBackend()
    {
        listener.Prefixes.Add(Url + "/");
        listener.Start();
        loop = Task.Run(async () =>
        {
            while (listener.IsListening)
            {
                HttpListenerContext context;
                try { context = await listener.GetContextAsync(); }
                catch (Exception ex) when (ex is HttpListenerException or ObjectDisposedException) { break; }
                Interlocked.Increment(ref calls);
                var status = Status;
                var body = Body;
                var delay = DelayMs;
                var bodyDelay = BodyDelayMs;
                _ = Task.Run(async () =>
                {
                    try
                    {
                        await Task.Delay(delay);
                        context.Response.StatusCode = status;
                        var bytes = Encoding.UTF8.GetBytes(body);
                        context.Response.ContentLength64 = bytes.Length;
                        if (bodyDelay > 0 && bytes.Length > 0)
                        {
                            await context.Response.OutputStream.WriteAsync(bytes.AsMemory(0, 1));
                            await context.Response.OutputStream.FlushAsync();
                            Interlocked.Increment(ref headersSent);
                            await Task.Delay(bodyDelay);
                            await context.Response.OutputStream.WriteAsync(bytes.AsMemory(1));
                        }
                        else await context.Response.OutputStream.WriteAsync(bytes);
                        context.Response.Close();
                    }
                    catch (Exception ex) when (ex is IOException or HttpListenerException or ObjectDisposedException) { }
                });
            }
        });
    }
    public void Dispose() { listener.Close(); loop.GetAwaiter().GetResult(); }
}

static class Poll
{
    public static async Task UntilAsync(Func<bool> condition, string failure, TimeSpan? timeout = null)
    {
        var timer = Stopwatch.StartNew();
        var limit = timeout ?? TimeSpan.FromSeconds(5);
        while (!condition())
        {
            var remaining = limit - timer.Elapsed;
            if (remaining <= TimeSpan.Zero) throw new TimeoutException(failure);
            await Task.Delay(remaining < TimeSpan.FromMilliseconds(20) ? remaining : TimeSpan.FromMilliseconds(20));
        }
    }
}
