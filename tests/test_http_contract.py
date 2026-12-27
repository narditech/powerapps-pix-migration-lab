"""connector/openapi.yaml against the framework-free handlers. No account and
no Azure package needed: the store is the in-memory Ledger."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "functions" / "python")]

import pix_api  # noqa: E402
from pix_rules import Ledger  # noqa: E402

BODY = {"payer": "alice", "payee": "bob", "amount": "12.34"}


class TestHttpContract(unittest.TestCase):
    def setUp(self):
        self.ledger = Ledger()
        self.ledger.seed("alice", "100.00")
        self.ledger.seed("bob", "0.00")

    def send(self, body, key="key-12345678"):
        headers = {"Idempotency-Key": key} if key else {}
        return pix_api.send_pix(self.ledger, headers, body)

    def test_commit_then_replay(self):
        status, first, headers = self.send(BODY)
        self.assertEqual((status, headers), (201, {"Idempotent-Replayed": "false"}))
        status, again, headers = self.send(BODY)
        self.assertEqual((status, headers), (200, {"Idempotent-Replayed": "true"}))
        self.assertEqual(again, {**first, "replayed": True})

    def test_business_rejections_are_422(self):
        self.send(BODY)
        status, body, _ = self.send({**BODY, "amount": "20.00"})
        self.assertEqual((status, body["error"]["code"]), (422, "idempotency_key_reuse"))
        status, body, _ = self.send({**BODY, "amount": "500.00"}, key="key-87654321")
        self.assertEqual((status, body["error"]["code"]), (422, "insufficient_funds"))

    def test_bad_requests_are_400(self):
        bad = [None, [], {}, {**BODY, "amount": 12.34}, {**BODY, "amount": 12},
               {**BODY, "payee": "alice"}, {**BODY, "payee": "carol"},
               {**BODY, "payer": 1}, {**BODY, "description": None},
               {**BODY, "description": "\ud83c"}, {**BODY, "description": "x" * 141}]
        for body in bad:
            with self.subTest(body=body):
                self.assertEqual(self.send(body)[0], 400)
        for key in (None, "short", "x" * 129):
            with self.subTest(key=key):
                self.assertEqual(self.send(BODY, key=key)[0], 400)

    def test_reset_is_refused_outside_the_demo(self):
        self.assertEqual(pix_api.reset_demo(self.ledger, enabled=False)[0], 403)


if __name__ == "__main__":
    unittest.main()
