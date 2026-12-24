import sys
import threading
import unittest
import uuid
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pix_rules import (  # noqa: E402
    InsufficientFunds, KeyReuseConflict, Ledger, ValidationError, parse_amount,
)


def fresh_ledger() -> Ledger:
    ledger = Ledger()
    ledger.seed("alice", "100.00")
    ledger.seed("bob", "0.00")
    return ledger


class TestPixRules(unittest.TestCase):
    def test_commit_moves_money_once_and_conserves_total(self):
        ledger = fresh_ledger()
        payment = ledger.send_pix(idempotency_key=str(uuid.uuid4()),
                                  payer="alice", payee="bob", amount="12.34")
        self.assertFalse(payment.replayed)
        self.assertEqual(ledger.balance("alice"), Decimal("87.66"))
        self.assertEqual(ledger.balance("bob"), Decimal("12.34"))
        self.assertEqual(ledger.total(), Decimal("100.00"))
        self.assertEqual(len(ledger.outbox), 1)

    def test_retry_same_key_replays_without_moving_money(self):
        ledger = fresh_ledger()
        key = str(uuid.uuid4())
        first = ledger.send_pix(idempotency_key=key, payer="alice",
                                payee="bob", amount="12.34")
        retry = ledger.send_pix(idempotency_key=key, payer="alice",
                                payee="bob", amount="12.34")
        self.assertTrue(retry.replayed)
        self.assertEqual(retry.payment_id, first.payment_id)
        self.assertEqual(ledger.balance("alice"), Decimal("87.66"))
        self.assertEqual(len(ledger.outbox), 1)

    def test_same_key_different_amount_is_conflict(self):
        ledger = fresh_ledger()
        key = str(uuid.uuid4())
        ledger.send_pix(idempotency_key=key, payer="alice", payee="bob",
                        amount="12.34")
        with self.assertRaises(KeyReuseConflict):
            ledger.send_pix(idempotency_key=key, payer="alice", payee="bob",
                            amount="20.00")

    def test_insufficient_funds_does_not_burn_key(self):
        ledger = fresh_ledger()
        key = str(uuid.uuid4())
        with self.assertRaises(InsufficientFunds):
            ledger.send_pix(idempotency_key=key, payer="alice", payee="bob",
                            amount="500.00")
        payment = ledger.send_pix(idempotency_key=key, payer="alice",
                                  payee="bob", amount="10.00")
        self.assertFalse(payment.replayed)
        self.assertEqual(ledger.balance("bob"), Decimal("10.00"))

    def test_float_amount_rejected(self):
        with self.assertRaises(ValidationError):
            parse_amount(12.34)

    def test_non_money_values_are_validation_errors(self):
        for raw in ("NaN", "Infinity", "-Infinity", "1e30", "", "12,34"):
            with self.subTest(raw=raw), self.assertRaises(ValidationError):
                parse_amount(raw)

    def test_trailing_zero_is_the_same_intention(self):
        ledger = fresh_ledger()
        key = str(uuid.uuid4())
        ledger.send_pix(idempotency_key=key, payer="alice", payee="bob",
                        amount="12.3")
        retry = ledger.send_pix(idempotency_key=key, payer="alice",
                                payee="bob", amount="12.30")
        self.assertTrue(retry.replayed)
        self.assertEqual(retry.as_dict()["amount"], "12.30")

    def test_concurrent_duplicates_commit_once(self):
        ledger = fresh_ledger()
        key = str(uuid.uuid4())
        results, errors = [], []

        def attempt():
            try:
                results.append(ledger.send_pix(
                    idempotency_key=key, payer="alice", payee="bob",
                    amount="12.34"))
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)

        threads = [threading.Thread(target=attempt) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        self.assertEqual(sum(1 for r in results if not r.replayed), 1)
        self.assertEqual(len({r.payment_id for r in results}), 1)
        self.assertEqual(ledger.balance("alice"), Decimal("87.66"))


if __name__ == "__main__":
    unittest.main()
