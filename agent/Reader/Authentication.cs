using System.Text.Json;
using k8s;
using k8s.Models;

namespace IncidentAgent;

public static class Authentication
{
    public const string Reader = "system:serviceaccount:agent-system:incident-agent-reader";
    // Accept only the self-contained JSON kubeconfig emitted by reader-config.py.
    // Parse before invoking the SDK to prevent exec plugins, file references and ambient fallbacks.
    public static KubernetesClientConfiguration External(string file)
    {
        if (!Path.IsPathFullyQualified(file) || new FileInfo(file).Length > 65536) throw Invalid();
        var bytes = File.ReadAllBytes(file);
        using var doc = JsonDocument.Parse(bytes, new JsonDocumentOptions { AllowDuplicateProperties = false });
        var root = doc.RootElement;
        Keys(root, "apiVersion", "kind", "clusters", "contexts", "current-context", "users");
        const string context = "kind-kube-incident-agent";
        if (Value(root, "apiVersion") != "v1" || Value(root, "kind") != "Config" || Value(root, "current-context") != context)
            throw Invalid();
        var cluster = Entry(root, "clusters", "cluster", context);
        Keys(cluster, "server", "certificate-authority-data");
        if (!Uri.TryCreate(Value(cluster, "server"), UriKind.Absolute, out var uri) || uri.Scheme != "https" ||
            uri.Host != "127.0.0.1" || uri.AbsolutePath != "/" || uri.Query != "" || uri.Fragment != "" ||
            uri.UserInfo != "" || Value(cluster, "certificate-authority-data").Length == 0) throw Invalid();
        var binding = Entry(root, "contexts", "context", context);
        Keys(binding, "cluster", "user", "namespace");
        if (Value(binding, "cluster") != context || Value(binding, "namespace") != "incident-lab" ||
            Value(binding, "user") != "reader") throw Invalid();
        var user = Entry(root, "users", "user", "reader");
        Keys(user, "token");
        if (string.IsNullOrWhiteSpace(Value(user, "token"))) throw Invalid();
        return KubernetesClientConfiguration.BuildConfigFromConfigFile(new MemoryStream(bytes), currentContext: context);
    }

    public static async Task Verify(IKubernetes client, CancellationToken token)
    {
        var review = await client.AuthenticationV1.CreateSelfSubjectReviewAsync(new V1SelfSubjectReview(), cancellationToken: token);
        if (review.Status?.UserInfo?.Username != Reader) throw Invalid();
    }

    private static Exception Invalid() => new InvalidDataException("Scoped reader configuration or identity rejected");
    private static string Value(JsonElement obj, string key) => obj.GetProperty(key).GetString() ?? throw Invalid();
    private static JsonElement Entry(JsonElement root, string list, string key, string name)
    {
        var array = root.GetProperty(list);
        if (array.GetArrayLength() != 1) throw Invalid();
        var entry = array[0];
        Keys(entry, "name", key);
        if (Value(entry, "name") != name) throw Invalid();
        return entry.GetProperty(key);
    }
    private static void Keys(JsonElement obj, params string[] names)
    {
        if (obj.ValueKind != JsonValueKind.Object || !obj.EnumerateObject().Select(p => p.Name).ToHashSet().SetEquals(names))
            throw Invalid();
    }
}
