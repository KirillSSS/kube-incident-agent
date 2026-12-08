using System.Net;
using System.Net.Sockets;
using System.Text;

internal static class ReplayTransportContracts
{
    internal static async Task Run()
    {
        await RoundTrip("200 OK", HttpStatusCode.OK);
        await RoundTrip("307 Temporary Redirect", HttpStatusCode.TemporaryRedirect);
        await RoundTrip("401 Unauthorized", HttpStatusCode.Unauthorized);
        await RoundTrip(null, null);
        Console.WriteLine("Acceptance HTTP transport contracts passed.");
    }

    private static async Task RoundTrip(string? reply, HttpStatusCode? expected)
    {
        using var stop = new CancellationTokenSource(TimeSpan.FromSeconds(5));
        using var listener = new TcpListener(IPAddress.Loopback, 0);
        listener.Start();
        int port = ((IPEndPoint)listener.LocalEndpoint).Port;
        var uri = $"http://127.0.0.1:{port}/original";
        using var transport = new ReplayTransport(1, new IncidentAgent.SingleRequest(uri));
        using var client = ReplayTransport.Client(transport, "offline-test-token");
        var serving = Serve(listener, port, reply, stop.Token);
        try
        {
            using var response = await client.PostAsync(uri, new StringContent("{}"), stop.Token);
            if (response.StatusCode != expected || await response.Content.ReadAsStringAsync(stop.Token) != "{}")
                throw new Exception("Acceptance response changed.");
        }
        catch (HttpRequestException) when (expected == null) { }
        await serving;

        try
        {
            using var response = await client.PostAsync(uri, new StringContent("{}"), stop.Token);
            throw new Exception("An exhausted allowance admitted another send.");
        }
        catch (HttpRequestException) { }
        if (listener.Pending())
            throw new Exception("The transport opened a second connection for a single allowance slot.");
    }

    private static async Task Serve(TcpListener listener, int port, string? reply, CancellationToken token)
    {
        using var peer = await listener.AcceptTcpClientAsync(token);
        await using var stream = peer.GetStream();
        using var reader = new StreamReader(stream, Encoding.ASCII, leaveOpen: true);
        if (await reader.ReadLineAsync(token) != "POST /original HTTP/1.1")
            throw new Exception("Unexpected acceptance wire request.");
        var headers = new List<string>();
        while (await reader.ReadLineAsync(token) is { Length: > 0 } line)
            headers.Add(line);
        char[] body = new char[2];
        if (await reader.ReadBlockAsync(body, token) != body.Length ||
            !headers.Contains("Connection: close", StringComparer.OrdinalIgnoreCase) || new string(body) != "{}")
            throw new Exception("Acceptance HTTP transport changed the request or allowed reuse.");
        if (reply == null) return; // Disconnect after receiving the complete body.
        await stream.WriteAsync(Encoding.ASCII.GetBytes(
            $"HTTP/1.1 {reply}\r\nContent-Length: 2\r\nLocation: http://127.0.0.1:{port}/redirect\r\n" +
            "WWW-Authenticate: Basic realm=\"test\"\r\nConnection: close\r\n\r\n{}"), token);
    }
}
