using MongoDB.Driver;
using Npgsql;
using System.Text.Json;

sealed class AuditOutbox(NpgsqlDataSource db, IMongoCollection<Audit> events, ILogger<AuditOutbox> logger)
    : BackgroundService
{
    public event Action<Audit>? Delivered;

    public async Task Enqueue(Audit entry)
    {
        await using var cmd = db.CreateCommand("INSERT INTO audit_outbox(id,payload) VALUES ($1,$2::jsonb)");
        cmd.Parameters.AddWithValue(entry.Id);
        cmd.Parameters.AddWithValue(JsonSerializer.Serialize(entry));
        await cmd.ExecuteNonQueryAsync();
    }

    public async Task Deliver(Audit entry, CancellationToken cancellation = default)
    {
        try { await events.InsertOneAsync(entry, cancellationToken: cancellation); }
        catch (MongoWriteException ex) when (ex.WriteError.Category == ServerErrorCategory.DuplicateKey)
        {
            // MongoDB ya confirmó este identificador antes de una interrupción o un reintento concurrente.
        }
        Delivered?.Invoke(entry);
        await using var cmd = db.CreateCommand("DELETE FROM audit_outbox WHERE id=$1");
        cmd.Parameters.AddWithValue(entry.Id);
        await cmd.ExecuteNonQueryAsync(cancellation);
    }

    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        using var timer = new PeriodicTimer(TimeSpan.FromSeconds(10));
        while (await timer.WaitForNextTickAsync(stoppingToken))
        {
            try
            {
                await using var cmd = db.CreateCommand("SELECT payload FROM audit_outbox ORDER BY created_at LIMIT 100");
                await using var rows = await cmd.ExecuteReaderAsync(stoppingToken);
                while (await rows.ReadAsync(stoppingToken))
                    await Deliver(JsonSerializer.Deserialize<Audit>(rows.GetString(0))!, stoppingToken);
            }
            catch (Exception ex) when (ex is MongoException or TimeoutException or NpgsqlException)
            {
                logger.LogWarning("Auditoría pendiente de reintento por {Error}", ex.GetType().Name);
            }
        }
    }
}
