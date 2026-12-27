"""Azure Functions (Python) entry point for the Pix payment API.

Only the HTTP plumbing lives here. The contract is in pix_api.py, the
transaction in sql_ledger.py and the rules in src/pix_rules.py, which
infra/package.sh copies next to this file for the deployment.

Settings: SQL_CONNECTION (ODBC connection string, no password when it uses a
managed identity) and DEMO_ENDPOINTS_ENABLED ("1" only in a dev environment).
"""

import json
import os
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[2] / "src"))

import azure.functions as func  # noqa: E402

import pix_api  # noqa: E402
from sql_ledger import SqlLedger  # noqa: E402

app = func.FunctionApp(http_auth_level=func.AuthLevel.FUNCTION)


def ledger() -> SqlLedger:
    return SqlLedger(os.environ["SQL_CONNECTION"])


def answer(status: int, body, headers: dict | None = None) -> func.HttpResponse:
    return func.HttpResponse(json.dumps(body), status_code=status,
                             headers=headers, mimetype="application/json")


# The host adds the "api/" prefix, and a trailing slash also matches.
@app.route(route="pix/payments", methods=["POST"])
def send_pix_payment(req: func.HttpRequest) -> func.HttpResponse:
    try:
        body = req.get_json()
    except ValueError:
        body = None
    # req.headers ignores case. dict(req.headers) would not: its keys are
    # lowercase, and "Idempotency-Key" would never be found.
    return answer(*pix_api.send_pix(ledger(), req.headers, body))


@app.route(route="pix/payments/list", methods=["GET"])
def list_payments(req: func.HttpRequest) -> func.HttpResponse:
    return answer(200, ledger().payments())


@app.route(route="accounts", methods=["GET"])
def get_accounts(req: func.HttpRequest) -> func.HttpResponse:
    return answer(200, ledger().accounts())


@app.route(route="outbox", methods=["GET"])
def get_outbox(req: func.HttpRequest) -> func.HttpResponse:
    return answer(200, ledger().outbox())


@app.route(route="demo/reset", methods=["POST"])
def reset_demo(req: func.HttpRequest) -> func.HttpResponse:
    return answer(*pix_api.reset_demo(
        ledger(), os.environ.get("DEMO_ENDPOINTS_ENABLED") == "1"))
