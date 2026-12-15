using Npgsql;
using static HttpSecurity;

static class Database
{
    public static NpgsqlDataSource Open() => NpgsqlDataSource.Create(new NpgsqlConnectionStringBuilder
    {
        Host = "sql", Database = "billing", Username = Env("SQL_USER"), Password = Env("SQL_PASSWORD"),
        GssEncryptionMode = GssEncryptionMode.Disable, Timeout = 3, CommandTimeout = 5
    }.ConnectionString);
}
