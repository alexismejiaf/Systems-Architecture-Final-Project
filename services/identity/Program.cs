using Microsoft.AspNetCore.Identity;
using Microsoft.IdentityModel.JsonWebTokens;
using Microsoft.IdentityModel.Tokens;
using System.Security.Claims;
using static HttpSecurity;

var builder = Create(args);
var app = builder.Build();
app.Secure("secunitec-identity");
await using var db = Database.Open();
var hasher = new PasswordHasher<string>(Microsoft.Extensions.Options.Options.Create(
    new PasswordHasherOptions { IterationCount = 220000 }));
foreach (var role in new[] { "Admin", "Cliente", "Facturador", "Auditor" })
{
    var name = role.ToLowerInvariant() + "_demo";
    await using var seed = db.CreateCommand("""
        INSERT INTO accounts VALUES ($1,$2,$3,'HN-01')
        ON CONFLICT (username) DO UPDATE SET hash=excluded.hash
        """);
    seed.Parameters.AddWithValue(name);
    seed.Parameters.AddWithValue(hasher.HashPassword(name, Env(role == "Facturador" ? "TEST_PASS" : role.ToUpperInvariant() + "_PASS")));
    seed.Parameters.AddWithValue(role);
    await seed.ExecuteNonQueryAsync();
}
var dummy = hasher.HashPassword("", Guid.NewGuid().ToString());
app.MapPost("/auth/login", async (Login login, HttpContext ctx) =>
{
    if (login.username is not { Length: > 0 and <= 64 } || login.password is not { Length: > 0 and <= 256 })
        return Results.Unauthorized();
    await using var cmd = db.CreateCommand("SELECT hash,role,tenant FROM accounts WHERE username=$1");
    cmd.Parameters.AddWithValue(login.username);
    await using var row = await cmd.ExecuteReaderAsync();
    var found = await row.ReadAsync();
    var hash = found ? row.GetString(0) : dummy;
    if (hasher.VerifyHashedPassword(login.username, hash, login.password) == PasswordVerificationResult.Failed || !found)
        return Results.Unauthorized();
    var claims = new ClaimsIdentity([new Claim("sub", login.username), new Claim("role", row.GetString(1)),
        new Claim("tenant_id", row.GetString(2))], "login");
    ctx.User = new ClaimsPrincipal(claims);
    var token = new JsonWebTokenHandler().CreateToken(new SecurityTokenDescriptor
    {
        Subject = claims, Issuer = Jwt.Issuer, Audience = Jwt.Audience,
        Expires = DateTime.UtcNow.AddMinutes(int.Parse(Env("JWT_EXPIRATION_MINUTES"))),
        SigningCredentials = new SigningCredentials(Jwt.Key, SecurityAlgorithms.HmacSha256)
    });
    return Results.Ok(new { access_token = token, token_type = "Bearer", role = row.GetString(1) });
});
app.Run();

record Login(string username, string password);
