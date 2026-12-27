"""The answers both languages have to give. The C# side runs the same file in
tests/csharp/SharedVectorsTests.cs."""

import json
import sys
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pix_rules import ValidationError, fingerprint, parse_amount  # noqa: E402

VECTORS = json.loads((ROOT / "tests" / "shared_vectors.json").read_text(encoding="utf-8"))


class TestSharedVectors(unittest.TestCase):
    def test_amounts(self):
        for case in VECTORS["amounts"]:
            with self.subTest(raw=case["raw"]):
                if case["value"] is None:
                    with self.assertRaises(ValidationError):
                        parse_amount(case["raw"])
                else:
                    self.assertEqual(str(parse_amount(case["raw"])), case["value"])

    def test_fingerprints(self):
        for case in VECTORS["fingerprints"]:
            with self.subTest(description=case["description"]):
                self.assertEqual(
                    fingerprint("alice", "bob", Decimal("12.34"), case["description"]),
                    case["sha256"])


if __name__ == "__main__":
    unittest.main()
