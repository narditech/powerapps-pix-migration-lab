// The answers both languages have to give. The Python side runs the same file
// in tests/test_shared_vectors.py.

using System.Text.Json;
using PowerAppsPixMigrationLab;
using Xunit;

public class SharedVectorsTests
{
    private static readonly JsonElement Vectors =
        JsonDocument.Parse(File.ReadAllText("shared_vectors.json")).RootElement;

    private static JsonElement Json(string text) => JsonDocument.Parse(text).RootElement;

    [Fact]
    public void Amounts() => Assert.All(Vectors.GetProperty("amounts").EnumerateArray(), row =>
    {
        var raw = row.GetProperty("raw");
        if (row.GetProperty("value").ValueKind == JsonValueKind.Null)
            Assert.Equal(400, Assert.Throws<PixException>(() => PixValidation.ParseAmount(raw)).Status);
        else
            Assert.Equal(row.GetProperty("value").GetString(),
                         PixValidation.Money(PixValidation.ParseAmount(raw)));
    });

    [Fact]
    public void Fingerprints() => Assert.All(Vectors.GetProperty("fingerprints").EnumerateArray(), row =>
        Assert.Equal(row.GetProperty("sha256").GetString(),
                     PixValidation.Fingerprint("alice", "bob", 12.34m,
                                               row.GetProperty("description").GetString()!)));

    [Theory]
    [InlineData("""[]""")]
    [InlineData("""{"payer":"alice","payee":"bob"}""")]
    [InlineData("""{"payer":"alice","payee":"alice","amount":"1.00"}""")]
    [InlineData("""{"payer":1,"payee":"bob","amount":"1.00"}""")]
    [InlineData("""{"payer":"alice","payee":"bob","amount":"1.00","description":null}""")]
    [InlineData("""{"payer":"alice","payee":"bob","amount":"1.00","description":"\ud83c"}""")]
    public void BadRequests(string body) => Assert.Equal(400, Assert.Throws<PixException>(
        () => PixValidation.Validate("key-12345678", Json(body))).Status);

    [Theory]
    [InlineData(null)]
    [InlineData("short")]
    public void KeyIsRequired(string? key) => Assert.Equal(400, Assert.Throws<PixException>(
        () => PixValidation.Validate(key, Json("""{"payer":"alice","payee":"bob","amount":"1.00"}"""))).Status);

    [Fact]
    public void DescriptionLimitCountsCharacters()
    {
        PaymentIntention With(int count) => PixValidation.Validate("key-12345678", Json(
            $$"""{"payer":"alice","payee":"bob","amount":"1.00","description":"{{string.Concat(Enumerable.Repeat("🍕", count))}}"}"""));
        Assert.Equal(280, With(140).Description.Length);
        Assert.Throws<PixException>(() => With(141));
    }
}
