using System.Threading.RateLimiting;
using static HttpSecurity;

var builder = Create(args);
builder.Protect();
builder.Services.AddHttpForwarder();
builder.Services.AddCors(o => o.AddDefaultPolicy(p => p.WithOrigins(Env("PANEL_ORIGIN"))
    .WithMethods("GET", "POST", "DELETE").WithHeaders("Authorization", "Content-Type").WithExposedHeaders("X-Trace-Id")));
var limit = int.Parse(Env("RATE_LIMIT_PERMIT_LIMIT"));
var window = TimeSpan.FromSeconds(int.Parse(Env("RATE_LIMIT_WINDOW_SECONDS")));
builder.Services.AddRateLimiter(o =>
{
    o.RejectionStatusCode = 429;
    o.GlobalLimiter = PartitionedRateLimiter.Create<HttpContext, string>(ctx =>
    {
        var login = ctx.Request.Path.StartsWithSegments("/auth");
        return RateLimitPartition.GetFixedWindowLimiter($"{ctx.Connection.RemoteIpAddress}-{login}",
            _ => new FixedWindowRateLimiterOptions { PermitLimit = login ? Math.Min(6, limit) : limit, Window = window });
    });
});
var app = builder.Build();
app.Secure("secunitec-gateway");
app.UseCors();
app.UseRateLimiter();
app.UseAuthentication();
app.UseAuthorization();
app.MapMethods("/", ["GET", "HEAD"], () => Results.Ok());
app.MapForwarder("/auth/login", "http://identity-api:8080");
app.MapForwarder("/api/{**path}", "http://billing-api:8080").RequireAuthorization();
app.Run();
