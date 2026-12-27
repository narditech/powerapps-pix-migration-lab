"""The HTTP contract of connector/openapi.yaml, without the Functions runtime.

Every handler returns (status, body, headers), so the contract is testable
with the in-memory Ledger and no Azure package installed.
"""

from pix_rules import PixError, ValidationError


def send_pix(ledger, headers, body) -> tuple[int, dict, dict]:
    try:
        if not isinstance(body, dict):
            raise ValidationError("the body must be a JSON object")
        payment = ledger.send_pix(
            idempotency_key=headers.get("Idempotency-Key") or "",
            payer=body.get("payer", ""),
            payee=body.get("payee", ""),
            amount=body.get("amount"),
            description=body.get("description", ""),
        )
    except PixError as exc:
        return exc.status, {"error": {"code": exc.code, "message": str(exc)}}, {}
    return ((200 if payment.replayed else 201), payment.as_dict(),
            {"Idempotent-Replayed": "true" if payment.replayed else "false"})


def reset_demo(ledger, enabled: bool) -> tuple[int, dict, dict]:
    if not enabled:
        return 403, {"error": {"code": "demo_disabled",
                               "message": "Demo endpoints are disabled."}}, {}
    ledger.reset()
    return 200, {"reset": True}, {}
