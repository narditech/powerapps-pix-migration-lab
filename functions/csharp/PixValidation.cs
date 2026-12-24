// Azure Functions (C#) reference sketch — same contract as the Python
// rules and the Django API, for teams whose engineered services are .NET.
// Production: Azure SQL with UNIQUE(IdempotencyKey), row locks via
// UPDLOCK/HOLDLOCK or EF Core transactions, transactional outbox table.

using System.Globalization;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace PowerAppsPixMigrationLab;

public record PaymentRequest(string Payer, string Payee, string Amount,
                             string Description = "");

public static class PixValidation
{
    // Amounts travel as strings; a JSON number (double) is rejected so
    // money never passes through binary floating point.
    public static decimal ParseAmount(JsonElement raw)
    {
        if (raw.ValueKind != JsonValueKind.String)
            throw new ArgumentException("amount must be a string, never a float");
        // Only digits and a dot: the default style accepts thousands separators,
        // which reads "12,34" as 1234, and the default culture varies by host.
        if (!decimal.TryParse(raw.GetString(), NumberStyles.AllowDecimalPoint,
                              CultureInfo.InvariantCulture, out var amount) || amount <= 0)
            throw new ArgumentException("invalid amount");
        if (decimal.Round(amount, 2) != amount)
            throw new ArgumentException("at most two decimal places");
        return amount;
    }

    public static string Fingerprint(PaymentRequest req, decimal amount)
    {
        var canonical = JsonSerializer.Serialize(new
        {
            amount = amount.ToString("0.00", CultureInfo.InvariantCulture),
            description = req.Description,
            payee = req.Payee,
            payer = req.Payer,
        });
        return Convert.ToHexString(
            SHA256.HashData(Encoding.UTF8.GetBytes(canonical))).ToLowerInvariant();
    }

    // SendPix flow (pseudocode for the transactional core):
    //   BEGIN TRANSACTION
    //   SELECT payment, fingerprint FROM IdempotencyKeys
    //     WHERE [Key] = @key            -- UNIQUE constraint is the arbiter
    //   if found and fingerprint differs -> 422 key reuse
    //   if found -> return stored response, replayed = true
    //   lock payer/payee rows in slug order; check funds
    //     (insufficient -> 422, key NOT stored)
    //   debit, credit, insert payment + idempotency record + outbox event
    //   COMMIT -> 201; publisher later sends outbox event to Service Bus
    //     with message_id = event id (duplicate detection on the queue)
}
