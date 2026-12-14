"""Tests for receipts/absence.py."""

import unittest

from tests.helpers import capture, receipt, status
from receipts.absence import absence_problem
from receipts.model import JsonObject


class Absence(unittest.TestCase):
    """hits: 0 must come from a search that hides nothing."""

    def test_search_commands_are_accepted(self):
        for command in ("grep -rn foo python/", "rg -n foo", "git grep -n foo --", "git -C /repo grep foo",
                        "git log --oneline -S foo", "git log --grep=abc1234", "find python -name '*foo*'",
                        "grep -rn foo python/ | grep -v _test", "psql -tAc 'select count(*) from t'",
                        "git branch -r --contains abc1234 | grep origin/main"):
            with self.subTest(command=command):
                self.assertIsNone(absence_problem(command))

    def test_non_searches_are_rejected(self):
        for command in ("test -f python/foo.py", "ls python/foo.py", "cat python/foo.py",
                        "git log --oneline -5", "git show abc1234", "psql -c 'select * from t'",
                        "ls python/ | wc -l"):
            with self.subTest(command=command):
                self.assertIsNotNone(absence_problem(command))

    def test_suppressed_output_is_rejected(self):
        for command in ("grep -rn foo python/ 2>/dev/null", "grep -rn foo python/ >/dev/null",
                        "grep -rn foo python/ || true", "grep -q foo python/x.py", "rg --quiet foo"):
            with self.subTest(command=command):
                self.assertIsNotNone(absence_problem(command))

    def test_test_f_absence_fails(self):
        test_f = capture("test -f python/foo.py", [], cid="c-cccccc")
        rec = receipt({"kind": "command", "capture": "c-cccccc", "hits": 0})
        self.assertEqual(status(rec, test_f), "fail")

    def test_a_count_of_zero_is_nothing_found(self):
        count = capture("grep -rn foo python/ | wc -l", ["0"], cid="c-dddddd")
        rec = receipt({"kind": "command", "capture": "c-dddddd", "hits": 0})
        self.assertEqual(status(rec, count), "pass")

    def test_a_zero_from_a_non_count_is_output(self):
        zero = capture("grep -rn foo python/", ["0"], cid="c-dddddd")
        rec = receipt({"kind": "command", "capture": "c-dddddd", "hits": 0})
        self.assertEqual(status(rec, zero), "fail")

    def test_high_stakes_absence_needs_two_searches(self):
        one = capture("grep -rn foo python/", [], cid="c-111111")
        two = capture("rg -n 'fo+' python/", [], cid="c-222222")
        first: JsonObject = {"kind": "command", "capture": "c-111111", "hits": 0}
        second: JsonObject = {"kind": "command", "capture": "c-222222", "hits": 0}
        self.assertEqual(status(receipt(first, stakes="high"), one, two), "fail")
        self.assertEqual(status(receipt(first, second, stakes="high"), one, two), "pass")
        self.assertEqual(status(receipt(first, stakes="normal"), one), "pass")


if __name__ == "__main__":
    unittest.main()
