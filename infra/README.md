# Running the two functions on Azure

`main.bicep` creates one Azure SQL database (Basic) and two function apps on Flex Consumption, one in Python and one in C#. Both use the same managed identity, so there is no password to choose or store.

You need the Azure CLI, a .NET SDK (10 or later), Python 3 and `zip`. Azure Cloud Shell has all of them.

```bash
G=rg-pix-functions
az group create -n $G -l <region>
az deployment group create -g $G -n main -f infra/main.bicep
infra/package.sh

PY=$(az deployment group show -g $G -n main --query properties.outputs.pythonApp.value -o tsv)
CS=$(az deployment group show -g $G -n main --query properties.outputs.csharpApp.value -o tsv)
az functionapp deployment source config-zip -g $G -n $PY --src dist/python.zip --build-remote true
az functionapp deployment source config-zip -g $G -n $CS --src dist/csharp.zip
```

Then run the checks:

```bash
export PYTHON_URL=https://$PY.azurewebsites.net/api CSHARP_URL=https://$CS.azurewebsites.net/api
export PYTHON_KEY=$(az functionapp keys list -g $G -n $PY --query functionKeys.default -o tsv)
export CSHARP_KEY=$(az functionapp keys list -g $G -n $CS --query functionKeys.default -o tsv)
python3 infra/end_to_end.py
az functionapp restart -g $G -n $PY && az functionapp restart -g $G -n $CS
python3 infra/end_to_end.py again
```

And delete everything:

```bash
az group delete -n $G
```

**Regions.** A student or trial subscription accepts only a few regions, and Azure SQL is refused in some of those. If the SQL server is refused, pass `-p sqlLocation=<another region>`. On December 27, 2026, everything ran in Belgium Central. The results are in [docs/azure-validation-2026-12-27](../docs/azure-validation-2026-12-27/README.md).

## What to change before real use

- The managed identity is the administrator of the SQL server, so that the demo can create its own tables. Use a database user that can only read and write the three tables, and create the tables in the pipeline.
- `DEMO_ENDPOINTS_ENABLED` is `1`, which lets a caller erase all the data. Remove it.
- Callers send a function key. The connector definition asks for OAuth with Microsoft Entra ID, and the functions do not check a token or decide who may pay from which account.
- The database is open to all Azure services. Use private endpoints.
- Nothing publishes the outbox yet: the events are stored and stay unpublished.
