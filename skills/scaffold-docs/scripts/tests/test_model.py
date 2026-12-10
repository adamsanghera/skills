"""Tests for receipts/model.py."""

import unittest

from tests.helpers import receipt
from receipts.model import Receipt


class Validate(unittest.TestCase):
    def bad(self, *evidence, **fields):
        with self.assertRaises(ValueError) as e:
            receipt(*evidence, **fields)
        return str(e.exception)

    def test_v1_quotes_are_rejected_with_the_replacement(self):
        self.assertIn("lines", self.bad({"kind": "file", "source": "a", "quote": "x"}))
        self.assertIn("capture", self.bad({"kind": "command", "source": "git log", "quote": "x"}))

    def test_command_items_give_lines_or_zero_hits_not_both(self):
        receipt({"kind": "command", "capture": "c-1"})
        self.bad({"kind": "command", "capture": "c-1", "lines": "1", "hits": 0})
        self.bad({"kind": "command", "capture": "c-1", "hits": 3})

    def test_lines_must_be_a_range(self):
        for lines in ("0", "5-3", "a-b"):
            with self.subTest(lines=lines):
                self.bad({"kind": "file", "source": "a", "lines": lines})
        receipt({"kind": "file", "source": "a", "lines": "1-500"})
        receipt({"kind": "file", "source": "a"})

    def test_rejects_unknown_kind_keys_and_fields(self):
        self.bad({"kind": "quote", "source": "x"})
        self.bad({"kind": "file", "source": "x", "lines": "1", "qoute": "typo"})
        self.bad({"kind": "file", "lines": "1"})
        self.bad({"kind": "tool", "tool": "t", "quote": "q"})
        self.bad({"kind": "tool", "tool": "t", "args": "not a dict"})

    def test_rejects_unknown_verdict_role_and_stakes(self):
        self.bad(verdict="probably")
        self.bad(role="judge")
        self.bad(stakes="medium")

    def test_rejects_missing_claim_and_unknown_receipt_keys(self):
        with self.assertRaises(ValueError):
            Receipt.from_json({"verdict": "verified", "evidence": []}, 1)
        with self.assertRaises(ValueError):
            Receipt.from_json({"claim": "c", "verdict": "verified", "evidance": []}, 1)


if __name__ == "__main__":
    unittest.main()
