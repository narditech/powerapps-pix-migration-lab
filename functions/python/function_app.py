"""Azure Functions (Python) wrapper for the Pix reference rules.

Reference sketch: in production the Ledger is replaced by Azure SQL with
a UNIQUE constraint on the idempotency key, row locks and a transactional
outbox; the HTTP contract stays identical, so the Power Apps custom
connector does not change.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pix_rules import Ledger, PixError  # noqa: E402

ledger = Ledger()
ledger.seed("alice", "100.00")
ledger.seed("bob", "0.00")


def send_pix(headers: dict, body: dict) -> tuple[int, dict]:
    """Framework-free core, unit-testable without the Functions runtime."""
    try:
        payment = ledger.send_pix(
            idempotency_key=headers.get("Idempotency-Key", ""),
            payer=body.get("payer", ""),
            payee=body.get("payee", ""),
            amount=body.get("amount"),
            description=body.get("description", ""),
        )
    except PixError as exc:
        return exc.status, {"error": {"code": exc.code, "message": str(exc)}}
    return (200 if payment.replayed else 201), payment.as_dict()


# Azure Functions entry point (requires azure-functions package in tenant):
#
# import azure.functions as func
# app = func.FunctionApp()
#
# @app.route(route="api/pix/payments", methods=["POST"])
# def pix_payments(req: func.HttpRequest) -> func.HttpResponse:
#     status, payload = send_pix(dict(req.headers), req.get_json())
#     return func.HttpResponse(json.dumps(payload), status_code=status,
#                              mimetype="application/json")
