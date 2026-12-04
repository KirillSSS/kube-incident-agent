using System.Net;
using System.Net.Http.Headers;
using System.Net.Sockets;

// Acceptance transport only. Each slot permits at most one HTTP request, even
// if the platform transport tries to reconnect after an ambiguous failure.
internal sealed class ReplayTransport(int limit, HttpMessageHandler upstream) : DelegatingHandler(upstream)
{
    private readonly object gate = new();
    private int forwarded;
    private int blocked;

    internal object Accounting => new { limit, forwarded, blocked };

    protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken token)
    {
        lock (gate)
        {
            if (forwarded >= limit)
            {
                blocked++;
                throw new HttpRequestException("Acceptance dispatch allowance exhausted.");
            }
            forwarded++;
        }
        return base.SendAsync(request, token);
    }

    internal static HttpClient Client(ReplayTransport transport, string? key = null)
    {
        var client = new HttpClient(transport)
        {
            Timeout = Timeout.InfiniteTimeSpan,
            MaxResponseContentBufferSize = 128 * 1024
        };
        if (key != null)
            client.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", key);
        return client;
    }

    internal sealed class SingleRequest : HttpMessageHandler
    {
        protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken token)
        {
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
                        throw new HttpRequestException("Acceptance transport forbids reconnecting a dispatched request.");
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
}
