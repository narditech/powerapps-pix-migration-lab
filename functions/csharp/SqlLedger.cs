// The payment transaction on Azure SQL / SQL Server: the same tables, the same
// locks and the same order as functions/python/sql_ledger.py, so both functions
// can serve one database.

using System.Text.Json;
using System.Text.Json.Serialization;
using Microsoft.Data.SqlClient;

namespace PowerAppsPixMigrationLab;

public record Payment(
    [property: JsonPropertyName("payment_id")] string PaymentId,
    [property: JsonPropertyName("status")] string Status,
    [property: JsonPropertyName("payer")] string Payer,
    [property: JsonPropertyName("payee")] string Payee,
    [property: JsonPropertyName("amount")] string Amount,
    [property: JsonPropertyName("currency")] string Currency,
    [property: JsonPropertyName("description")] string Description,
    [property: JsonPropertyName("idempotency_key")] string IdempotencyKey,
    [property: JsonPropertyName("replayed")] bool Replayed);

public class SqlLedger(string connectionString)
{
    private const string EventType = "pix.payment.committed";
    private const int Attempts = 4;

    public Task<Payment> SendPix(PaymentIntention request) =>
        Run((connection, transaction) => SendOnce(connection, transaction, request));

    // All of it or nothing, tried again after a deadlock, a lost race on the
    // UNIQUE key or a dropped connection. Every attempt starts by looking the
    // key up, so that is safe even when the connection was lost after the commit.
    private async Task<T> Run<T>(Func<SqlConnection, SqlTransaction, Task<T>> work)
    {
        for (var attempt = 1; ; attempt++)
        {
            try
            {
                await using var connection = new SqlConnection(connectionString);
                await connection.OpenAsync();
                await using var transaction = (SqlTransaction)await connection.BeginTransactionAsync();
                var result = await work(connection, transaction);
                await transaction.CommitAsync();
                return result;
            }
            catch (SqlException exc) when (attempt < Attempts &&
                                           (exc.IsTransient || exc.Number is 1205 or 2601 or 2627 or -2 ||
                                            exc.Class >= 20))
            {
                await Task.Delay(200 * attempt);
            }
        }
    }

    private static async Task<Payment> SendOnce(SqlConnection connection, SqlTransaction transaction,
                                                PaymentIntention request)
    {
        SqlCommand Command(string sql, params (string Name, object Value)[] parameters)
        {
            var command = new SqlCommand(sql, connection, transaction);
            foreach (var (name, value) in parameters)
                command.Parameters.AddWithValue(name, value);
            return command;
        }

        // UPDLOCK + HOLDLOCK also locks a key that is not there yet, so copies
        // of one request queue here instead of racing to the insert.
        await using (var find = Command("""
            SELECT payment_id, request_fingerprint, payer, payee, amount, description
            FROM dbo.payments WITH (UPDLOCK, HOLDLOCK) WHERE idempotency_key = @key
            """, ("@key", request.IdempotencyKey)))
        await using (var row = await find.ExecuteReaderAsync())
        {
            if (await row.ReadAsync())
            {
                if (row.GetString(1) != request.Fingerprint)
                    throw PixException.KeyReuse();
                return new(row.GetGuid(0).ToString(), "COMMITTED", row.GetString(2), row.GetString(3),
                           PixValidation.Money(row.GetDecimal(4)), "BRL", row.GetString(5),
                           request.IdempotencyKey, Replayed: true);
            }
        }

        // Slug order, whoever pays: A->B and B->A then queue, never deadlock.
        var balances = new Dictionary<string, decimal>(StringComparer.Ordinal);
        await using (var accounts = Command("""
            SELECT slug, balance FROM dbo.accounts WITH (UPDLOCK, ROWLOCK)
            WHERE slug IN (@payer, @payee) ORDER BY slug
            """, ("@payer", request.Payer), ("@payee", request.Payee)))
        await using (var row = await accounts.ExecuteReaderAsync())
            while (await row.ReadAsync())
                balances[row.GetString(0)] = row.GetDecimal(1);
        if (!balances.TryGetValue(request.Payer, out var funds) || !balances.ContainsKey(request.Payee))
            throw PixException.Invalid("unknown account");
        if (funds < request.Amount)
            throw PixException.InsufficientFunds(); // nothing written: the key is still free

        var id = Guid.NewGuid();
        var payment = new Payment(id.ToString(), "COMMITTED", request.Payer, request.Payee,
                                  PixValidation.Money(request.Amount), "BRL", request.Description,
                                  request.IdempotencyKey, Replayed: false);
        await using var write = Command("""
            UPDATE dbo.accounts SET balance = balance - @amount WHERE slug = @payer;
            UPDATE dbo.accounts SET balance = balance + @amount WHERE slug = @payee;
            INSERT INTO dbo.payments (payment_id, idempotency_key, request_fingerprint,
                                      payer, payee, amount, description)
            VALUES (@id, @key, @fingerprint, @payer, @payee, @amount, @description);
            INSERT INTO dbo.outbox (event_id, event_type, aggregate_id, payload)
            VALUES (@event, @type, @id, @payload);
            """,
            ("@amount", request.Amount), ("@payer", request.Payer), ("@payee", request.Payee),
            ("@id", id), ("@key", request.IdempotencyKey), ("@fingerprint", request.Fingerprint),
            ("@description", request.Description), ("@event", Guid.NewGuid()), ("@type", EventType),
            ("@payload", JsonSerializer.Serialize(payment)));
        await write.ExecuteNonQueryAsync();
        return payment;
    }

    public Task<List<object>> Accounts() => Read(
        "SELECT slug, name, balance, currency FROM dbo.accounts ORDER BY slug",
        row => new
        {
            slug = row.GetString(0), name = row.GetString(1),
            balance = PixValidation.Money(row.GetDecimal(2)), currency = row.GetString(3),
        });

    public Task<List<object>> Payments() => Read(
        """
        SELECT TOP 50 payment_id, status, payer, payee, amount, description, idempotency_key
        FROM dbo.payments ORDER BY created_at DESC
        """,
        row => new
        {
            payment_id = row.GetGuid(0).ToString(), status = row.GetString(1),
            payer = row.GetString(2), payee = row.GetString(3),
            amount = PixValidation.Money(row.GetDecimal(4)), currency = "BRL",
            description = row.GetString(5), idempotency_key = row.GetString(6),
        });

    public Task<List<object>> Outbox() => Read(
        "SELECT TOP 50 event_type, aggregate_id, published, attempts FROM dbo.outbox ORDER BY created_at DESC",
        row => new
        {
            event_type = row.GetString(0), aggregate_id = row.GetGuid(1).ToString(),
            published = row.GetBoolean(2), attempts = row.GetInt32(3),
        });

    private Task<List<object>> Read(string sql, Func<SqlDataReader, object> shape) =>
        Run(async (connection, transaction) =>
        {
            await using var command = new SqlCommand(sql, connection, transaction);
            await using var row = await command.ExecuteReaderAsync();
            var rows = new List<object>();
            while (await row.ReadAsync())
                rows.Add(shape(row));
            return rows;
        });

    /// <summary>Demo only: create the tables if needed, Alice 100.00, Bob 0.00.</summary>
    public Task<int> Reset() => Run(async (connection, transaction) =>
    {
        using var schema = new StreamReader(
            typeof(SqlLedger).Assembly.GetManifestResourceStream("schema.sql")!);
        foreach (var sql in new[]
        {
            await schema.ReadToEndAsync(),
            """
            DELETE FROM dbo.outbox; DELETE FROM dbo.payments; DELETE FROM dbo.accounts;
            INSERT INTO dbo.accounts (slug, name, balance)
            VALUES (N'alice', N'Alice', 100.00), (N'bob', N'Bob', 0.00);
            """,
        })
        {
            await using var command = new SqlCommand(sql, connection, transaction);
            await command.ExecuteNonQueryAsync();
        }
        return 0;
    });
}
