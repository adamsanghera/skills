"""Tests for receipts/edits.py."""

import tempfile
import unittest
from pathlib import Path

from tests.helpers import receipt, transcript
from receipts.edits import edit_problems


class Edits(unittest.TestCase):
    """An agent's edits to the tree, against its receipts and the files it owns."""

    BEFORE = ("# Workers\n\nThe worker commits before the slow call. NOTE(unverified:commit-first)\n\n"
              "It retries three times. NOTE(unverified:retries)\n\nPeaks hit 40 replicas. NOTE(unverified:peak)\n")

    def tree(self, after_text, other_edit=False):
        before, after = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
        for root, text in ((before, self.BEFORE), (after, after_text)):
            (root / "receipts").mkdir()
            (root / "10-workers.md").write_text(text)
            (root / "appendix-data-sources.md").write_text("| ID | Value | Method |\n")
        calls = [("Edit", {"file_path": str(after / "10-workers.md"), "old_string": "x", "new_string": "y"}, "ok")]
        if other_edit:
            calls.append(("Edit", {"file_path": str(after / "appendix-data-sources.md"), "old_string": "x", "new_string": "y"}, "ok"))
        return before, after, transcript(*calls)

    def problems(self, receipts, after_text, other_edit=False):
        before, after, calls = self.tree(after_text, other_edit)
        return edit_problems(receipts, calls, before, after, [Path("10-workers.md")], after / "receipts" / "v-10.jsonl")

    def test_matching_edits_and_receipts_pass(self):
        after = ("# Workers\n\nThe worker commits before the slow call.\n\n"
                 "It retries five times.\n\nPeaks hit 40 replicas. NOTE(unverified:peak)\n")
        receipts = [receipt(marker="commit-first", claim="The worker commits before the slow call."),
                    receipt(marker="retries", claim="It retries three times.", verdict="disproved"),
                    receipt(marker="peak", claim="Peaks hit 40 replicas.", verdict="unresolved")]
        self.assertEqual(self.problems(receipts, after), [])

    def test_an_edit_outside_the_owned_files_fails(self):
        problems = self.problems([], self.BEFORE, other_edit=True)
        self.assertEqual(problems, ["edited appendix-data-sources.md, which it doesn't own"])

    def test_a_marker_removed_without_a_receipt_fails(self):
        after = self.BEFORE.replace(" NOTE(unverified:retries)", "")
        self.assertIn("removed marker retries with no verified or disproved receipt", self.problems([], after))

    def test_verdicts_must_match_the_doc(self):
        receipts = [receipt(marker="commit-first", claim="The worker commits before the slow call."),
                    receipt(marker="retries", claim="It retries three times.", verdict="disproved"),
                    receipt(marker="peak", claim="Peaks hit 40 replicas.", verdict="unresolved")]
        after = self.BEFORE.replace(" NOTE(unverified:peak)", "")
        problems = self.problems(receipts, after)
        self.assertIn("commit-first: verified, but the marker is still in the doc", problems)
        self.assertIn("retries: disproved, but the claim still reads the same", problems)
        self.assertIn("peak: unresolved, but the marker was removed", problems)

    def test_a_sentence_added_while_correcting_can_have_a_receipt(self):
        after = self.BEFORE.replace("It retries three times.", "It retries five times, then gives up.")
        new = receipt(marker="retries", claim="It retries five times, then gives up.")
        old = receipt(marker="retries", claim="It retries three times.", verdict="disproved")
        self.assertEqual(self.problems([old, new], after), [])
        wrong = receipt(marker="retries", claim="It retries five times, then gives up.", verdict="disproved")
        self.assertIn("retries: the claim is a sentence the agent added, so it can't be disproved",
                      self.problems([old, wrong], after))

    def test_a_paraphrased_claim_fails_but_line_wrapping_doesnt(self):
        wrapped = receipt(marker="commit-first", claim="The worker commits\nbefore the slow call.")
        paraphrase = receipt(marker="commit-first", claim="The worker commits first.")
        after = self.BEFORE.replace(" NOTE(unverified:commit-first)", "")
        self.assertEqual(self.problems([wrapped], after), [])
        self.assertEqual(self.problems([paraphrase], after),
                         ["commit-first: the claim isn't in the docs, as they were or as they are; copy it exactly"])


if __name__ == "__main__":
    unittest.main()
