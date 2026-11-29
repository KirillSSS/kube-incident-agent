using System.Net.Sockets;
using k8s.Autorest;

namespace IncidentAgent;

internal sealed class EvidencePersistenceException(Exception inner) : IOException("Evidence journal write failed", inner);

internal static class ReaderFailure
{
    // Exception messages, URLs and API response bodies may contain private values.
    internal static string Describe(string stage, Exception error)
    {
        string cause = error switch
        {
            EvidencePersistenceException => "Check evidence volume permissions, space and session budget",
            HttpOperationException api when api.Response != null => $"Kubernetes HTTP {(int)api.Response.StatusCode}",
            HttpRequestException { HttpRequestError: HttpRequestError.SecureConnectionError } => "TLS handshake or certificate validation failed",
            HttpRequestException transport when transport.GetBaseException() is SocketException socket =>
                $"Kubernetes transport failed ({socket.SocketErrorCode})",
            HttpRequestException transport => $"Kubernetes transport failed ({transport.HttpRequestError})",
            OperationCanceledException => "Request timed out or was cancelled",
            InvalidDataException when stage == "identity verification" => "Authenticated identity differs from required reader",
            InvalidDataException or System.Text.Json.JsonException when stage == "configuration" =>
                "Check scoped reader configuration schema, context and HTTPS endpoint",
            UnauthorizedAccessException or IOException when stage == "configuration" =>
                "Check credential file mount and read permissions",
            _ => error.GetType().Name
        };
        return $"Reader {stage} failed. {cause}.";
    }
}
