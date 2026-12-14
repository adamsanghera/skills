"""Tests for receipts/report.py."""

import unittest
from pathlib import Path

from receipts.absence import SEARCH_PROGRAMS
from receipts.formats import CAPTURE_HEADER, HEADER, WRAPPER_NAME
from receipts.model import KINDS, MAX_SPAN, ROLES, STAKES, VERDICTS
from receipts.report import rules_text


class Rules(unittest.TestCase):
    def test_rules_name_the_scripts_where_they_were_run_from(self):
        rules = rules_text(Path("/home/u/.claude/skills/gather-evidence/scripts"))
        self.assertIn("/home/u/.claude/skills/gather-evidence/scripts/evidence --cwd", rules)
        self.assertIn("/home/u/.claude/skills/gather-evidence/scripts/check-receipts.py --preflight", rules)

    def test_rules_name_every_constant_they_describe(self):
        rules = rules_text()
        for word in (*VERDICTS, *ROLES, *STAKES, *KINDS, *SEARCH_PROGRAMS, WRAPPER_NAME, str(MAX_SPAN)):
            with self.subTest(word=word):
                self.assertIn(word, rules)

    def test_header_formats_agree(self):
        header = HEADER.format(id="c-abc123", cwd="/x", command="ls -la", at="2026-12-10T00:00:00Z", rev="-", exit=0) + "\n"
        self.assertTrue(CAPTURE_HEADER.match(header))


if __name__ == "__main__":
    unittest.main()
