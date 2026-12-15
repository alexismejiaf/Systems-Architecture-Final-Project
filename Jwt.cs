using Microsoft.IdentityModel.Tokens;

static class Jwt
{
    public static readonly string Issuer = HttpSecurity.Env("JWT_ISSUER");
    public static readonly string Audience = HttpSecurity.Env("JWT_AUDIENCE");
    public static readonly SymmetricSecurityKey Key = new(Convert.FromHexString(HttpSecurity.Env("JWT_SIGNING_KEY")));

    public static void Protect(this WebApplicationBuilder builder)
    {
        builder.Services.AddAuthentication("Bearer").AddJwtBearer(o =>
        {
            o.MapInboundClaims = false;
            o.IncludeErrorDetails = false;
            o.TokenValidationParameters = new()
            {
                ValidIssuer = Issuer, ValidAudience = Audience, IssuerSigningKey = Key,
                ValidAlgorithms = [SecurityAlgorithms.HmacSha256], ClockSkew = TimeSpan.Zero,
                ValidateIssuerSigningKey = true, ValidateLifetime = true
            };
        });
        builder.Services.AddAuthorizationBuilder().AddDefaultPolicy("internal", policy =>
            policy.RequireAuthenticatedUser().RequireClaim("sub").RequireClaim("tenant_id").RequireClaim("role"));
    }
}
