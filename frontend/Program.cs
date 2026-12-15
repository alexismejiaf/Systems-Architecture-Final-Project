var app = HttpSecurity.Create(args).Build();
var gateway = HttpSecurity.Env("GATEWAY_ORIGIN");
app.Secure("secunitec-panel", $"'self' {gateway}");
app.UseDefaultFiles();
app.UseStaticFiles();
app.MapGet("/config", () => new { gateway });
app.Run();
