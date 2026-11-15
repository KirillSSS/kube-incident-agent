using System.Text;
using Workloads;

var builder = WebApplication.CreateBuilder(args);
builder.Logging.ClearProviders();
builder.WebHost.ConfigureKestrel(options => options.Limits.MaxRequestBodySize = 1024);
var app = builder.Build();
HttpContract.Configure(app, "backend");

var catalog = new Dictionary<string, Item>(StringComparer.Ordinal)
{
    ["item-1"] = new("item-1", "Item One", 1250, true),
    ["item-2"] = new("item-2", "Item Two", 2500, false)
};
app.MapGet("/internal/v1/items/{id}", (string id, HttpContext context) =>
{
    if (!HttpContract.ValidId(id)) return HttpContract.Error(context, 400, "INVALID_ITEM_ID");
    return catalog.TryGetValue(id, out var item)
        ? Results.Json(item) : HttpContract.Error(context, 404, "ITEM_NOT_FOUND");
});

var storageDir = Environment.GetEnvironmentVariable("STORAGE_DIR");
if (!string.IsNullOrEmpty(storageDir))
{
    if (!Path.IsPathFullyQualified(storageDir)) throw new InvalidOperationException("STORAGE_DIR must be absolute.");
    var checkpoint = Path.Combine(storageDir, "checkpoint.txt");
    var gate = new SemaphoreSlim(1, 1);
    app.MapMethods("/internal/v1/storage/checkpoint", ["PUT", "GET"], async (HttpContext context) =>
    {
        await gate.WaitAsync(context.RequestAborted);
        try
        {
            if (context.Request.Method == "PUT")
            {
                // Fixed marker and fixed path: no client payload is processed.
                await File.WriteAllTextAsync(checkpoint, "checkpoint-v1", new UTF8Encoding(false), context.RequestAborted);
                return Results.NoContent();
            }
            await using var file = new FileStream(checkpoint, FileMode.Open, FileAccess.Read, FileShare.Read,
                64, FileOptions.Asynchronous);
            var buffer = new byte[64];
            var count = await file.ReadAtLeastAsync(buffer, buffer.Length, false, context.RequestAborted);
            if (count != 13 || Encoding.UTF8.GetString(buffer, 0, count) != "checkpoint-v1")
                throw new IOException("Invalid checkpoint.");
            return Results.Json(new { value = "checkpoint-v1" });
        }
        catch (FileNotFoundException) when (context.Request.Method == "GET")
        { return HttpContract.Error(context, 404, "CHECKPOINT_NOT_FOUND"); }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
        {
            context.Items["errorCategory"] = "storage_io";
            return HttpContract.Error(context, 500, "STORAGE_IO_ERROR");
        }
        finally { gate.Release(); }
    });
}
app.Run();
