using System.Text;
using System.Text.Json;
using IncidentAgent;
using k8s;

var stage = "configuration";
try
{
    if (args is ["provider-smoke", ..])
    {
        if (InvestigationCli.ProviderConfiguration().OpenAi) return 2;
        return await InvestigationCli.Smoke(args.Length == 2 ? args[1] : "", ChatCompletions.Connect, Console.Out);
    }
    if (args is ["provider-credential-check"])
    {
        stage = "provider credential";
        using var provider = ChatCompletions.Connect(InvestigationCli.ProviderConfiguration().OpenAi);
        Console.WriteLine("""{"credentialLoaded":true,"physicalDispatches":0}""");
        return 0;
    }
    bool progress = args is ["investigate", .., "--progress"];
    if (progress) args = args[..^1];
    bool investigation = args is ["investigate", _] or ["investigate", _, "--reader-config", _];
    bool cli = args is ["collect"] or ["collect", "--reader-config", _];
    if (!cli && !investigation && args.Length != 0) return 2;
    var config = args.Length >= 3 ? Authentication.External(args[^1]) : KubernetesClientConfiguration.InClusterConfig();
    config.HttpClientTimeout = TimeSpan.FromSeconds(8);
    stage = "Kubernetes client setup";
    using var client = new Kubernetes(config, new ResponseLimit());
    stage = "identity verification";
    await Authentication.Verify(client, CancellationToken.None);

    if (!cli && !investigation)
    {
        stage = "readiness server";
        var app = WebApplication.CreateSlimBuilder().Build();
        app.MapGet("/health/ready", () => Results.Ok());
        await app.RunAsync();
        return 0;
    }
    stage = "evidence collection";
    using var probes = KubernetesEvidence.CreateProbeClient();
    var session = new EvidenceSession("/evidence", new KubernetesEvidence(client, probes, includeControllerChain: investigation))
        { BoundedSummaryPages = investigation, ProgressOutput = progress ? Console.Error : null };
    if (investigation) return await InvestigationCli.Run(args[1], session);
    var line = new StringBuilder();
    while (Console.In.Read() is int ch && ch >= 0)
    {
        if (ch != '\n')
        {
            if (line.Length >= 8192) return 2;
            line.Append((char)ch);
            continue;
        }
        try
        {
            var batch = JsonSerializer.Deserialize<Tool[]>(line.ToString(), Catalogue.Json) ?? [];
            var result = await session.Execute(batch, CancellationToken.None);
            Console.WriteLine(JsonSerializer.Serialize(result, Catalogue.Json));
        }
        catch (Exception ex) when (ex is JsonException or EvidenceFailure or NotSupportedException)
        {
            if (ex is not EvidenceFailure) await session.RecordMalformedRequest(CancellationToken.None);
            Console.WriteLine(JsonSerializer.Serialize(new { rejected = true,
                status = ex is EvidenceFailure e ? e.Status.ToString() : "InvalidArguments" }));
        }
        line.Clear();
    }
    return line.Length == 0 ? 0 : 2;
}
catch (Exception ex)
{
    Console.Error.WriteLine(ReaderFailure.Describe(stage, ex));
    return 1;
}
