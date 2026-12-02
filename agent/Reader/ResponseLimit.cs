namespace IncidentAgent;

// Limit the wire response before generated client code buffers/deserializes an object.
internal sealed class ResponseLimit : DelegatingHandler
{
    protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken token)
    {
        const int limit = 2 * 1024 * 1024;
        if (OperationCounts.Current.Value is { } counts)
        {
            OperationBudget.Current.Value?.Consume();
            counts.KubernetesRequests++;
        }
        var response = await base.SendAsync(request, token);
        try
        {
            using var content = response.Content;
            if (content.Headers.ContentLength > limit) throw TooLarge();
            using var stream = await content.ReadAsStreamAsync(token);
            using var output = new MemoryStream();
            var buffer = new byte[16384];
            int read;
            while ((read = await stream.ReadAsync(buffer, token)) > 0)
            {
                if (output.Length + read > limit) throw TooLarge();
                output.Write(buffer, 0, read);
            }
            response.Content = new ByteArrayContent(output.ToArray());
            response.Content.Headers.ContentType = content.Headers.ContentType;
            return response;
        }
        catch { response.Dispose(); throw; }
    }

    private static EvidenceFailure TooLarge() => new(Status.Partial, "Kubernetes response exceeded collection limit");
}
