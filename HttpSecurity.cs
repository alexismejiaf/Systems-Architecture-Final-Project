using Microsoft.AspNetCore.DataProtection;
using System.Diagnostics;
using System.Text.Json;
using System.Text.Json.Serialization;

static class HttpSecurity
{
    public static string Env(string key) => Environment.GetEnvironmentVariable(key) is { Length: > 0 } value
        ? value : throw new InvalidOperationException(key);

    public static WebApplicationBuilder Create(string[] args)
    {
        var builder = WebApplication.CreateBuilder(args);
        builder.Services.AddDataProtection().UseEphemeralDataProtectionProvider();
        builder.Logging.ClearProviders();
        builder.Logging.AddJsonConsole();
        builder.Logging.SetMinimumLevel(LogLevel.Warning);
        // El prototipo usa JWT sin cookies y claves efímeras para Data Protection.
        builder.Logging.AddFilter("Microsoft.AspNetCore.DataProtection", LogLevel.Error);
        builder.WebHost.ConfigureKestrel(k =>
        {
            k.AddServerHeader = false;
            k.Limits.MaxRequestBodySize = 16384;
        });
        builder.Services.ConfigureHttpJsonOptions(o =>
            o.SerializerOptions.UnmappedMemberHandling = JsonUnmappedMemberHandling.Disallow);
        return builder;
    }

    public static void Secure(this WebApplication app, string service, string connect = "'self'")
    {
        app.Use(async (ctx, next) =>
        {
            var start = Stopwatch.GetTimestamp();
            var headers = ctx.Response.Headers;
            headers.XContentTypeOptions = "nosniff";
            headers.XFrameOptions = "DENY";
            headers.ContentSecurityPolicy = $"default-src 'self'; connect-src {connect}; frame-ancestors 'none'; base-uri 'none'; object-src 'none'";
            headers.CacheControl = "no-store";
            headers["X-Trace-Id"] = Activity.Current?.TraceId.ToString();
            try { await next(); }
            catch (Exception ex) when (!ctx.Response.HasStarted)
            {
                ctx.Items["error"] = ex.GetType().Name;
                ctx.Response.StatusCode = ex is BadHttpRequestException bad ? bad.StatusCode : 503;
            }
            finally
            {
                var entry = new
                {
                    timestamp = DateTime.UtcNow, service, trace_id = Activity.Current?.TraceId.ToString(),
                    user_sub = ctx.User.FindFirst("sub")?.Value ?? "anonymous",
                    role = ctx.User.FindFirst("role")?.Value ?? "anonymous",
                    method = ctx.Request.Method, endpoint = ctx.Request.Path.Value,
                    opa_decision = ctx.Items["decision"] ?? "N/A", opa_reason = ctx.Items["reason"] ?? "N/A",
                    status_code = ctx.Response.StatusCode, latency_ms = Stopwatch.GetElapsedTime(start).TotalMilliseconds,
                    factura_id = ctx.Items["id"], monto_lps = ctx.Items["amount"], error = ctx.Items["error"]
                };
                Console.WriteLine(JsonSerializer.Serialize(entry));
            }
        });
    }
}
