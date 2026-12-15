using MongoDB.Driver;
using Npgsql;
using System.Transactions;
using System.Diagnostics;
using System.Text.Json;
using System.Text.RegularExpressions;
using static HttpSecurity;

var builder = Create(args);
builder.Protect();
await using var db = Database.Open();
using var mongo = new MongoClient(new MongoClientSettings
{
    Server = new MongoServerAddress("mongo"),
    Credential = MongoCredential.CreateCredential("audit", "billing", Env("NOSQL_PASSWORD")),
    ServerSelectionTimeout = TimeSpan.FromSeconds(3)
});
var events = mongo.GetDatabase("audit").GetCollection<Audit>("events");
using var opa = new HttpClient { Timeout = TimeSpan.FromSeconds(2) };

builder.Services.AddSingleton(db);
builder.Services.AddSingleton(events);
builder.Services.AddSingleton<AuditOutbox>();
builder.Services.AddHostedService(sp => sp.GetRequiredService<AuditOutbox>());
var app = builder.Build();
app.Secure("secunitec-billing-api");
app.UseAuthentication();
app.UseAuthorization();
var outbox = app.Services.GetRequiredService<AuditOutbox>();
var api = app.MapGroup("/api").RequireAuthorization();
api.MapPost("/facturas", async (Issue body, HttpContext ctx) =>
{
    if (!await Authorized(ctx)) return Results.StatusCode(403);
    if (body.monto_lps is <= 0 or > 999999999999.99m || decimal.Round(body.monto_lps, 2) != body.monto_lps ||
        !Regex.IsMatch(body.rtn ?? "", @"\A[0-9]{14}\z")) return Results.BadRequest();

    var user = Actor(ctx);
    await using var cmd = db.CreateCommand("""
        INSERT INTO invoices(tenant,owner_id,rtn,monto_lps)
        SELECT $1,$2,rtn,$3 FROM taxpayers WHERE rtn=$4 RETURNING id
        """);
    cmd.Parameters.AddWithValue(user.tenant_id);
    cmd.Parameters.AddWithValue(user.sub);
    cmd.Parameters.AddWithValue(body.monto_lps);
    cmd.Parameters.AddWithValue(body.rtn!);
    if (await cmd.ExecuteScalarAsync() is not int id) return Results.BadRequest();
    ctx.Items["id"] = id;
    ctx.Items["amount"] = body.monto_lps;
    return Results.Ok(new Invoice(id, user.tenant_id, user.sub, body.rtn!, body.monto_lps, false));
});

api.MapGet("/facturas/{id:int:min(1)}", HandleInvoice);
api.MapDelete("/facturas/{id:int:min(1)}/anular", HandleInvoice);
api.MapGet("/auditoria", async (HttpContext ctx) =>
{
    if (!await Authorized(ctx)) return Results.StatusCode(403);
    var tenant = Actor(ctx).tenant_id;
    return Results.Ok(await events.Find(e => e.tenant_id == tenant).SortByDescending(e => e.timestamp).Limit(100).ToListAsync());
});

api.AddEndpointFilter(async (context, next) =>
{
    var ctx = context.HttpContext;
    object? result;
    Audit entry;
    // Npgsql incorpora las operaciones SQL de la petición a la misma transacción.
    using (var scope = new TransactionScope(TransactionScopeOption.Required,
        new System.Transactions.TransactionOptions { IsolationLevel = IsolationLevel.ReadCommitted },
        TransactionScopeAsyncFlowOption.Enabled))
    {
        result = await next(context);
        var user = Actor(ctx);
        entry = new Audit(MongoDB.Bson.ObjectId.GenerateNewId().ToString(), DateTime.UtcNow,
            Activity.Current!.TraceId.ToString(), user.tenant_id, user.sub, user.role, ctx.Request.Method,
            ctx.Request.Path.Value!, (string?)ctx.Items["decision"] ?? "N/A", (string?)ctx.Items["reason"] ?? "N/A",
            (result as IStatusCodeHttpResult)?.StatusCode ?? 200, (int?)ctx.Items["id"], (decimal?)ctx.Items["amount"]);
        await outbox.Enqueue(entry);
        scope.Complete();
    }
    try { await outbox.Deliver(entry); }
    catch (Exception ex) when (ex is MongoException or TimeoutException or NpgsqlException)
    {
        ctx.Items["error"] = ex.GetType().Name;
    }
    return result;
});
app.Run();

async Task<IResult> HandleInvoice(int id, HttpContext ctx)
{
    ctx.Items["id"] = id;
    await using var cmd = db.CreateCommand("""
        SELECT tenant,owner_id,rtn,monto_lps,anulada FROM invoices WHERE id=$1 AND tenant=$2
        """);
    cmd.Parameters.AddWithValue(id);
    cmd.Parameters.AddWithValue(Actor(ctx).tenant_id);
    Invoice invoice;
    await using (var row = await cmd.ExecuteReaderAsync())
    {
        if (!await row.ReadAsync()) return Results.NotFound();
        invoice = new(id, row.GetString(0), row.GetString(1), row.GetString(2), row.GetDecimal(3), row.GetBoolean(4));
    }
    if (!await Authorized(ctx, invoice)) return Results.StatusCode(403);
    ctx.Items["amount"] = invoice.monto_lps;
    if (HttpMethods.IsGet(ctx.Request.Method)) return Results.Ok(invoice);
    // Los atributos autorizados son inmutables. Solo una anulación concurrente puede tener éxito.
    cmd.CommandText = "UPDATE invoices SET anulada=true WHERE id=$1 AND tenant=$2 AND NOT anulada";
    if (await cmd.ExecuteNonQueryAsync() != 1) return Results.Conflict();
    return Results.Ok(invoice with { anulada = true });
}

async Task<bool> Authorized(HttpContext ctx, Invoice? resource = null)
{
    ctx.Items["decision"] = "DENY";
    ctx.Items["reason"] = "opa_no_disponible";
    var input = new { method = ctx.Request.Method, path = ctx.Request.Path.Value!.Trim('/').Split('/'), user = Actor(ctx), resource };
    try
    {
        using var response = await opa.PostAsJsonAsync("http://opa:8181/v1/data/secunitec/authz", new { input });
        response.EnsureSuccessStatusCode();
        var decision = (await response.Content.ReadFromJsonAsync<Policy>())?.result;
        if (decision?.reason is not { Length: > 0 }) return false;
        ctx.Items["decision"] = decision.allow ? "ALLOW" : "DENY";
        ctx.Items["reason"] = decision.reason;
        return decision.allow;
    }
    catch (Exception ex) when (ex is HttpRequestException or OperationCanceledException or JsonException or NotSupportedException)
    {
        return false;
    }
}

static User Actor(HttpContext ctx) => new(ctx.User.FindFirst("sub")!.Value,
    ctx.User.FindFirst("role")!.Value, ctx.User.FindFirst("tenant_id")!.Value);

record User(string sub, string role, string tenant_id);
record Issue(string rtn, decimal monto_lps);
record Invoice(int id, string tenant_id, string owner_id, string rtn, decimal monto_lps, bool anulada);
record Policy(Decision result);
record Decision(bool allow, string reason);
record Audit([property: MongoDB.Bson.Serialization.Attributes.BsonId] string Id, DateTime timestamp,
    string trace_id, string tenant_id, string user_sub, string role, string method, string endpoint,
    string opa_decision, string opa_reason, int status_code, int? factura_id, decimal? monto_lps);
