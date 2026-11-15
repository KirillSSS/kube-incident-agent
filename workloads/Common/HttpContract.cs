using System.Diagnostics;
using System.Text.Json;
using System.Text.Json.Serialization;
using System.Text.RegularExpressions;
using Microsoft.AspNetCore.Routing;

namespace Workloads;

public record Item(
    [property: JsonRequired] string Id,
    [property: JsonRequired] string Name,
    [property: JsonRequired] int PriceCents,
    [property: JsonRequired] bool Available);

public record ApiItem(string ItemId, string DisplayName, int PriceCents, bool Available);

public static partial class HttpContract
{
    [GeneratedRegex(@"\Aitem-[1-9][0-9]{0,5}\z", RegexOptions.CultureInvariant)]
    private static partial Regex ItemIdPattern();
    public static bool ValidId(string id) => ItemIdPattern().IsMatch(id);
    public static string RequestId(HttpContext context) => (string)context.Items["requestId"]!;
    public static IResult Error(HttpContext context, int status, string code) =>
        Results.Json(new { code, requestId = RequestId(context) }, statusCode: status);

    public static void Log(object value) => Console.WriteLine(JsonSerializer.Serialize(value));

    public static void Configure(WebApplication app, string service)
    {
        app.Use(async (context, next) =>
        {
            var header = context.Request.Headers["X-Request-ID"];
            var candidate = header.Count == 1 ? header[0] : null;
            // Conservative printable subset prevents control characters/log injection.
            var id = candidate is { Length: > 0 and <= 64 } &&
                candidate.All(c => char.IsAsciiLetterOrDigit(c) || c is '-' or '_' or '.')
                ? candidate : Guid.NewGuid().ToString("N");
            context.Items["requestId"] = id;
            context.Response.Headers["X-Request-ID"] = id;
            var timer = Stopwatch.StartNew();
            try { await next(context); }
            catch (OperationCanceledException) when (context.RequestAborted.IsCancellationRequested)
            {
                context.Response.StatusCode = 499;
            }
            catch (Exception)
            {
                context.Items["errorCategory"] = "internal_error";
                if (!context.Response.HasStarted)
                {
                    context.Response.Clear();
                    context.Response.Headers["X-Request-ID"] = id;
                    await Error(context, 500, "INTERNAL_ERROR").ExecuteAsync(context);
                }
                else context.Abort();
            }
            finally
            {
                if (!context.Request.Path.StartsWithSegments("/health"))
                    Log(new { timestamp = DateTimeOffset.UtcNow, service, requestId = id,
                        operation = (context.GetEndpoint() as RouteEndpoint)?.RoutePattern.RawText ?? "unmatched",
                        method = context.Request.Method, status = context.Response.StatusCode,
                        durationMs = Math.Round(timer.Elapsed.TotalMilliseconds, 2),
                        errorCategory = context.Items["errorCategory"] });
            }
        });
        app.MapGet("/health/live", () => Results.Json(new { status = "live" }));
        app.MapGet("/health/ready", () => Results.Json(new { status = "ready" }));
        app.MapFallback((HttpContext context) => Error(context, 404, "NOT_FOUND"));
    }
}
