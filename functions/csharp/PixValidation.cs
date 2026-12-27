// The rules of src/pix_rules.py in C#, for teams whose engineered services
// are .NET. Both have to give the same answer to every line of
// tests/shared_vectors.json.

using System.Globalization;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace PowerAppsPixMigrationLab;

public class PixException(int status, string code, string message) : Exception(message)
{
    public int Status { get; } = status;
    public string Code { get; } = code;

    public static PixException Invalid(string message) =>
        new(400, "validation_error", message);
    public static PixException InsufficientFunds() =>
        new(422, "insufficient_funds", "insufficient funds");
    public static PixException KeyReuse() =>
        new(422, "idempotency_key_reuse", "same Idempotency-Key with a different payload");
}

/// <summary>A request that passed every check that needs no stored state.</summary>
public record PaymentIntention(string IdempotencyKey, string Payer, string Payee,
                               decimal Amount, string Description, string Fingerprint);

public static partial class PixValidation
{
    public const int MinKeyLength = 8;
    public const int MaxKeyLength = 128;
    public const int MaxDescriptionLength = 140;

    // Plain digits and a dot, up to 12 integer digits: decimal(14, 2) in the
    // database. decimal.TryParse alone depends on the host's culture and reads
    // "12,34" as 1234.
    [GeneratedRegex(@"\A[0-9]{1,12}(\.[0-9]+)?\z")]
    private static partial Regex Amount();

    /// <summary>Amounts travel as strings, so money never passes through a double.</summary>
    public static decimal ParseAmount(JsonElement raw)
    {
        if (raw.ValueKind != JsonValueKind.String)
            throw PixException.Invalid("amount must be a string, never a number");
        var text = Text("amount", raw);
        if (!Amount().IsMatch(text))
            throw PixException.Invalid($"invalid amount: '{text}'");
        // Checked on the text: decimal keeps 28 digits and would round the rest away.
        var cents = text.Contains('.') ? text[(text.IndexOf('.') + 1)..].TrimEnd('0') : "";
        if (cents.Length > 2)
            throw PixException.Invalid(text.All(c => c is '0' or '.')
                ? "amount must be positive" : "amount must have at most two decimal places");
        var amount = decimal.Parse(text, NumberStyles.AllowDecimalPoint, CultureInfo.InvariantCulture);
        if (amount <= 0)
            throw PixException.Invalid("amount must be positive");
        return decimal.Round(amount, 2);
    }

    public static string Money(decimal amount) =>
        amount.ToString("0.00", CultureInfo.InvariantCulture);

    /// <summary>
    /// Has to equal the Python fingerprint byte for byte, or a key first used on
    /// one function would come back as "reused" on the other. JsonSerializer does
    /// not: it writes \u00E7 where Python writes \u00e7, and escapes &amp;, ' and +.
    /// </summary>
    public static string Fingerprint(string payer, string payee, decimal amount, string description)
    {
        var canonical = $"{{\"amount\":{Quote(Money(amount))},\"description\":{Quote(description)}," +
                        $"\"payee\":{Quote(payee)},\"payer\":{Quote(payer)}}}";
        return Convert.ToHexStringLower(SHA256.HashData(Encoding.ASCII.GetBytes(canonical)));
    }

    // A JSON string the way Python's json.dumps writes it.
    private static string Quote(string text)
    {
        var json = new StringBuilder("\"");
        foreach (var c in text)
            json.Append(c switch
            {
                '"' => "\\\"",
                '\\' => "\\\\",
                '\n' => "\\n",
                '\r' => "\\r",
                '\t' => "\\t",
                '\b' => "\\b",
                '\f' => "\\f",
                < ' ' or > '~' => $"\\u{(int)c:x4}",
                _ => c.ToString(),
            });
        return json.Append('"').ToString();
    }

    public static PaymentIntention Validate(string? idempotencyKey, JsonElement body)
    {
        if (body.ValueKind != JsonValueKind.Object)
            throw PixException.Invalid("the body must be a JSON object");
        if (idempotencyKey is null || idempotencyKey.Length < MinKeyLength)
            throw PixException.Invalid($"Idempotency-Key is required (min {MinKeyLength} chars)");
        if (idempotencyKey.Length > MaxKeyLength)
            throw PixException.Invalid($"Idempotency-Key is too long (max {MaxKeyLength} chars)");
        var amount = ParseAmount(body.TryGetProperty("amount", out var raw) ? raw : default);
        var payer = Optional(body, "payer");
        var payee = Optional(body, "payee");
        var description = Optional(body, "description");
        // Characters, not UTF-16 units: an emoji counts once, as in Python.
        if (description.EnumerateRunes().Count() > MaxDescriptionLength)
            throw PixException.Invalid($"description is too long (max {MaxDescriptionLength} chars)");
        if (payer == payee)
            throw PixException.Invalid("payer and payee must differ");
        return new(idempotencyKey, payer, payee, amount, description,
                   Fingerprint(payer, payee, amount, description));
    }

    private static string Optional(JsonElement body, string name) =>
        body.TryGetProperty(name, out var value) ? Text(name, value) : "";

    private static string Text(string name, JsonElement value)
    {
        if (value.ValueKind != JsonValueKind.String)
            throw PixException.Invalid($"{name} must be a string");
        try
        {
            return value.GetString()!;
        }
        catch (InvalidOperationException) // half of a surrogate pair is not text
        {
            throw PixException.Invalid($"{name} is not valid text");
        }
    }
}
