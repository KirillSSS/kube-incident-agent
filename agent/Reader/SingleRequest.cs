using System.Net;
using System.Net.Sockets;

namespace IncidentAgent;

internal sealed class SingleRequest(string endpoint) : HttpMessageHandler
{
    protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken token)
    {
        if (request.Method != HttpMethod.Post || request.RequestUri?.AbsoluteUri != endpoint)
            throw new HttpRequestException("Credential transport forbids a different operation or endpoint.");
        request.Version = HttpVersion.Version11;
        request.VersionPolicy = HttpVersionPolicy.RequestVersionExact;
        request.Headers.ConnectionClose = true;
        int connected = 0;
        using var wire = new HttpMessageInvoker(new SocketsHttpHandler
        {
            AllowAutoRedirect = false,
            UseCookies = false,
            UseProxy = false,
            ConnectCallback = async (context, cancellation) =>
            {
                if (Interlocked.Exchange(ref connected, 1) != 0)
                    throw new HttpRequestException("Transport forbids reconnecting a dispatched request.");
                var socket = new Socket(SocketType.Stream, ProtocolType.Tcp);
                try
                {
                    await socket.ConnectAsync(context.DnsEndPoint, cancellation);
                    return new NetworkStream(socket, ownsSocket: true);
                }
                catch
                {
                    socket.Dispose();
                    throw;
                }
            }
        });
        var response = await wire.SendAsync(request, token);
        try
        {
            await response.Content.LoadIntoBufferAsync(128 * 1024, token);
            return response;
        }
        catch
        {
            response.Dispose();
            throw;
        }
    }
}
