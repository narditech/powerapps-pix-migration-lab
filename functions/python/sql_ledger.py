"""The rules of src/pix_rules.py on a real database (Azure SQL / SQL Server).

Same send_pix() as the in-memory Ledger. What changes is who guarantees it: one
transaction holds the payment, both balances and the outbox event, and a
UNIQUE constraint on the idempotency key has the last word.
"""

import json
import time
import uuid
from pathlib import Path

import pyodbc

from pix_rules import InsufficientFunds, KeyReuseConflict, Payment, ValidationError, validate

EVENT_TYPE = "pix.payment.committed"
SCHEMA = "schema.sql"

# Deadlock victim, lost race on the UNIQUE key, dropped or refused connection.
# Every attempt starts by looking the key up, so trying again is always safe,
# even when the connection was lost after the commit.
RETRYABLE = {"40001", "23000", "08S01", "08001", "HYT00", "HYT01"}
ATTEMPTS = 4


class SqlLedger:
    def __init__(self, connection_string: str):
        self.connection_string = connection_string

    def _run(self, work):
        """Run work(cursor) in one transaction: all of it or nothing."""
        for attempt in range(1, ATTEMPTS + 1):
            try:
                connection = pyodbc.connect(self.connection_string, timeout=30)
                try:
                    result = work(connection.cursor())
                    connection.commit()
                    return result
                finally:
                    connection.close()  # rolls back what was not committed
            except pyodbc.Error as exc:
                if exc.args[0] not in RETRYABLE or attempt == ATTEMPTS:
                    raise
                time.sleep(0.2 * attempt)

    def send_pix(self, *, idempotency_key, payer, payee, amount,
                 description="") -> Payment:
        request = validate(idempotency_key=idempotency_key, payer=payer,
                           payee=payee, amount=amount, description=description)
        return self._run(lambda cursor: self._send_once(cursor, request))

    @staticmethod
    def _send_once(cursor, request) -> Payment:
        # UPDLOCK + HOLDLOCK also locks a key that is not there yet, so copies
        # of one request queue here instead of racing to the insert.
        existing = cursor.execute(
            "SELECT payment_id, request_fingerprint, payer, payee, amount, description"
            " FROM dbo.payments WITH (UPDLOCK, HOLDLOCK) WHERE idempotency_key = ?",
            request.idempotency_key).fetchone()
        if existing is not None:
            if existing.request_fingerprint != request.fingerprint:
                raise KeyReuseConflict(
                    "same Idempotency-Key with a different payload")
            return Payment(str(existing.payment_id).lower(), existing.payer,
                           existing.payee, existing.amount, existing.description,
                           request.idempotency_key, replayed=True)

        # Slug order, whoever pays: A->B and B->A then queue, never deadlock.
        balances = {row.slug: row.balance for row in cursor.execute(
            "SELECT slug, balance FROM dbo.accounts WITH (UPDLOCK, ROWLOCK)"
            " WHERE slug IN (?, ?) ORDER BY slug",
            request.payer, request.payee).fetchall()}
        if request.payer not in balances or request.payee not in balances:
            raise ValidationError("unknown account")
        if balances[request.payer] < request.amount:
            # Nothing was written, so the key is still free.
            raise InsufficientFunds("insufficient funds")

        payment = Payment(str(uuid.uuid4()), request.payer, request.payee,
                          request.amount, request.description,
                          request.idempotency_key)
        cursor.execute("UPDATE dbo.accounts SET balance = balance - ? WHERE slug = ?",
                       request.amount, request.payer)
        cursor.execute("UPDATE dbo.accounts SET balance = balance + ? WHERE slug = ?",
                       request.amount, request.payee)
        cursor.execute(
            "INSERT INTO dbo.payments (payment_id, idempotency_key, request_fingerprint,"
            " payer, payee, amount, description) VALUES (?, ?, ?, ?, ?, ?, ?)",
            payment.payment_id, request.idempotency_key, request.fingerprint,
            request.payer, request.payee, request.amount, request.description)
        cursor.execute(
            "INSERT INTO dbo.outbox (event_id, event_type, aggregate_id, payload)"
            " VALUES (?, ?, ?, ?)",
            str(uuid.uuid4()), EVENT_TYPE, payment.payment_id,
            json.dumps(payment.as_dict()))
        return payment

    def accounts(self) -> list[dict]:
        rows = self._run(lambda cursor: cursor.execute(
            "SELECT slug, name, balance, currency FROM dbo.accounts ORDER BY slug").fetchall())
        return [{"slug": r.slug, "name": r.name, "balance": str(r.balance),
                 "currency": r.currency} for r in rows]

    def payments(self) -> list[dict]:
        rows = self._run(lambda cursor: cursor.execute(
            "SELECT TOP 50 payment_id, status, payer, payee, amount, description,"
            " idempotency_key FROM dbo.payments ORDER BY created_at DESC").fetchall())
        return [{"payment_id": str(r.payment_id).lower(), "status": r.status,
                 "payer": r.payer, "payee": r.payee, "amount": str(r.amount),
                 "currency": "BRL", "description": r.description,
                 "idempotency_key": r.idempotency_key} for r in rows]

    def outbox(self) -> list[dict]:
        rows = self._run(lambda cursor: cursor.execute(
            "SELECT TOP 50 event_type, aggregate_id, published, attempts"
            " FROM dbo.outbox ORDER BY created_at DESC").fetchall())
        return [{"event_type": r.event_type,
                 "aggregate_id": str(r.aggregate_id).lower(),
                 "published": r.published, "attempts": r.attempts} for r in rows]

    def reset(self) -> None:
        """Demo only: create the tables if needed, Alice 100.00, Bob 0.00."""
        def work(cursor):
            cursor.execute(_schema())
            cursor.execute(
                "DELETE FROM dbo.outbox; DELETE FROM dbo.payments; DELETE FROM dbo.accounts;"
                " INSERT INTO dbo.accounts (slug, name, balance)"
                " VALUES (N'alice', N'Alice', 100.00), (N'bob', N'Bob', 0.00);")
        self._run(work)


def _schema() -> str:
    here = Path(__file__).resolve().parent
    # Next to this file once packaged (infra/package.sh), in ../sql in the repo.
    for folder in (here, here.parent / "sql"):
        if (folder / SCHEMA).exists():
            return (folder / SCHEMA).read_text(encoding="utf-8")
    raise FileNotFoundError(SCHEMA)
