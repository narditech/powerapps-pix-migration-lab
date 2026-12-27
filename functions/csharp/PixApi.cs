// Azure Functions (C#, isolated worker) entry point for the Pix payment API.
// Same routes, status codes and settings as functions/python/function_app.py.

using System.Text.Json;
using Microsoft.AspNetCore.Http;
using Microsoft.AspNetCore.Mvc;
using Microsoft.Azure.Functions.Worker;

namespace PowerAppsPixMigrationLab;

public class PixApi(SqlLedger ledger)
{
    // The host adds the "api/" prefix, and a trailing slash also matches.
    [Function("send_pix_payment")]
    public async Task<IActionResult> SendPix(
        [HttpTrigger(AuthorizationLevel.Function, "post", Route = "pix/payments")] HttpRequest req)
    {
        try
        {
            var request = PixValidation.Validate(req.Headers["Idempotency-Key"], await Body(req));
            var payment = await ledger.SendPix(request);
            req.HttpContext.Response.Headers["Idempotent-Replayed"] = payment.Replayed ? "true" : "false";
            return Answer(payment.Replayed ? 200 : 201, payment);
        }
        catch (PixException exc)
        {
            return Error(exc.Status, exc.Code, exc.Message);
        }
    }

    [Function("list_payments")]
    public async Task<IActionResult> Payments(
        [HttpTrigger(AuthorizationLevel.Function, "get", Route = "pix/payments/list")] HttpRequest req) =>
        Answer(200, await ledger.Payments());

    [Function("get_accounts")]
    public async Task<IActionResult> Accounts(
        [HttpTrigger(AuthorizationLevel.Function, "get", Route = "accounts")] HttpRequest req) =>
        Answer(200, await ledger.Accounts());

    [Function("get_outbox")]
    public async Task<IActionResult> Outbox(
        [HttpTrigger(AuthorizationLevel.Function, "get", Route = "outbox")] HttpRequest req) =>
        Answer(200, await ledger.Outbox());

    [Function("reset_demo")]
    public async Task<IActionResult> Reset(
        [HttpTrigger(AuthorizationLevel.Function, "post", Route = "demo/reset")] HttpRequest req)
    {
        if (Environment.GetEnvironmentVariable("DEMO_ENDPOINTS_ENABLED") != "1")
            return Error(403, "demo_disabled", "Demo endpoints are disabled.");
        await ledger.Reset();
        return Answer(200, new { reset = true });
    }

    private static async Task<JsonElement> Body(HttpRequest req)
    {
        try
        {
            return await JsonSerializer.DeserializeAsync<JsonElement>(req.Body);
        }
        catch (JsonException)
        {
            return default; // Validate answers 400
        }
    }

    private static JsonResult Answer(int status, object body) => new(body) { StatusCode = status };

    private static JsonResult Error(int status, string code, string message) =>
        Answer(status, new { error = new { code, message } });
}
