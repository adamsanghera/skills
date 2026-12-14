"""Tests for receipts/check.py."""

import tempfile
import unittest
from pathlib import Path

from tests.helpers import READ_VALUES, receipt, status
from receipts.check import preflight, uncovered
from receipts.model import Receipt


class Unresolved(unittest.TestCase):
    def test_unresolved_receipt_needs_no_evidence(self):
        self.assertEqual(status(receipt(verdict="unresolved"), READ_VALUES), "unresolved")

    def test_verified_receipt_still_needs_evidence(self):
        self.assertEqual(status(receipt(), READ_VALUES), "fail")

    def test_unresolved_with_evidence_is_checked(self):
        rec = receipt({"kind": "file", "source": "nowhere.md", "lines": "1"}, verdict="unresolved")
        self.assertEqual(status(rec, READ_VALUES), "fail")


class Coverage(unittest.TestCase):
    def test_lists_high_stakes_claims_no_refuter_attacked(self):
        receipts = [
            receipt(marker="a", stakes="high"),
            receipt(marker="b", stakes="high", verdict="disproved"),
            receipt(marker="c", stakes="normal"),
            receipt(marker="d", stakes="high", verdict="unresolved"),
            receipt(marker="a", stakes="high", role="refuter"),
        ]
        self.assertEqual([r.marker for r in uncovered(receipts)], ["b"])

    def test_a_refuter_receipt_names_its_marker(self):
        with self.assertRaises(ValueError):
            Receipt.from_json({"claim": "c", "verdict": "verified", "role": "refuter"}, 1)


class Preflight(unittest.TestCase):
    def test_lists_every_format_error(self):
        lines = [
            '{"claim": "ok", "verdict": "verified"}',
            '{"claim": "c", "verdict": "probably"}',
            'not json',
            '{"claim": "c", "verdict": "verified", "evidence": [{"kind": "file", "source": "a", "quote": "x"}]}',
        ]
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as f:
            f.write("\n".join(lines))
        errors = preflight(Path(f.name))
        self.assertEqual([e.split(":")[0] for e in errors], ["line 2", "line 3", "line 4"])


if __name__ == "__main__":
    unittest.main()
