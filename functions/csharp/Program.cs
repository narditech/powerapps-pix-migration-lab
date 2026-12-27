using Microsoft.Azure.Functions.Worker.Builder;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;
using PowerAppsPixMigrationLab;

var builder = FunctionsApplication.CreateBuilder(args);
builder.ConfigureFunctionsWebApplication();
builder.Services.AddSingleton(_ => new SqlLedger(
    Environment.GetEnvironmentVariable("SQL_CONNECTION")
    ?? throw new InvalidOperationException("SQL_CONNECTION is not set")));
builder.Build().Run();
