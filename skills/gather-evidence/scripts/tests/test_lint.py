"""Tests for receipts/lint.py."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from tests.helpers import READ_VALUES, receipt, status, transcript
from receipts import transcripts
from receipts.check import check_receipt, load_receipts
from receipts.model import JsonObject
from receipts.report import side_by_side, write_lint
from receipts.transcripts import own_transcript


class Lint(unittest.TestCase):
    """Advisory: findings never fail a receipt, but they can't be hidden."""

    def test_a_missing_or_long_range_is_flagged_not_failed(self):
        long = ("Read", {"file_path": "/repo/big.py"}, "".join(f"{n}\tline {n}\n" for n in range(1, 201)))
        whole = receipt({"kind": "file", "source": "big.py"})
        wide = receipt({"kind": "file", "source": "big.py", "lines": "1-120"})
        self.assertEqual(check_receipt(whole, transcript(long)).lint,
                         ["evidence 1: no line range; cite the lines that support the claim"])
        self.assertEqual(check_receipt(wide, transcript(long)).lint,
                         ["evidence 1: cites 120 lines; cite the lines that support the claim"])
        kept = receipt({"kind": "file", "source": "big.py"}, lint=["evidence 1: no line range; cite the lines that support the claim"])
        self.assertEqual(status(kept, long), "pass")

    def test_the_side_by_side_shows_at_most_the_cap(self):
        long = ("Read", {"file_path": "/repo/big.py"}, "".join(f"{n}\tline {n}\n" for n in range(1, 201)))
        rec = receipt({"kind": "file", "source": "big.py"}, lint=["evidence 1: no line range; cite the lines that support the claim"])
        shown = side_by_side(rec, check_receipt(rec, transcript(long)))
        self.assertIn("line 80\n", shown + "\n")
        self.assertNotIn("line 81\n", shown + "\n")
        self.assertIn("(120 more lines)", shown)

    def findings(self, summary, claim="a claim", *calls):
        rec = receipt({"kind": "file", "source": "orders-worker/values.yaml", "lines": "2-3", "summary": summary}, claim=claim)
        return check_receipt(rec, transcript(*(calls or (READ_VALUES,)))).lint

    def test_a_neutral_summary_with_real_quotes_is_clean(self):
        self.assertEqual(self.findings('Sets "maxReplicas: 40", then `maxSurge: 50%`.'), [])

    def test_analysis_words_are_flagged_outside_quotes_only(self):
        self.assertEqual(self.findings("Sets the cap to 40, so peaks are capped."),
                         ["evidence 1 summary: 'so' (inference)"])
        self.assertEqual(self.findings('Quotes "so it goes" nowhere.'),
                         ["evidence 1 summary: quote 'so it goes' isn't in the cited lines"])
        self.assertIn("evidence 1 summary: 'confirms' (verdict)", self.findings("This confirms the cap."))

    def test_a_quote_not_in_the_cited_lines_is_flagged(self):
        self.assertEqual(self.findings('Sets "maxReplicas: 50".'),
                         ["evidence 1 summary: quote 'maxReplicas: 50' isn't in the cited lines"])

    def test_backticks_in_a_claim_are_names_not_quotes(self):
        self.assertEqual(self.findings("Two settings.", claim="`values.yaml` caps replicas."), [])

    def test_a_quote_in_the_claim_must_be_in_some_cited_lines(self):
        self.assertEqual(self.findings("Two settings.", claim='The file says "maxReplicas: 40".'), [])
        self.assertEqual(self.findings("Two settings.", claim='The file says "replicas: 99".'),
                         ["claim: quote 'replicas: 99' isn't in any cited lines"])

    def test_findings_kept_in_the_receipt_pass_and_hidden_ones_fail(self):
        item: JsonObject = {"kind": "file", "source": "orders-worker/values.yaml", "lines": "2", "summary": "Sets 40, so it caps."}
        kept = receipt(item, lint=["evidence 1 summary: 'so' (inference)"])
        hidden = receipt(item)
        self.assertEqual(status(kept, READ_VALUES), "pass")
        self.assertEqual(status(hidden, READ_VALUES), "fail")

    def test_write_lint_records_findings_in_the_file(self):
        item: JsonObject = {"kind": "file", "source": "orders-worker/values.yaml", "lines": "2", "summary": "Sets 40, so it caps."}
        path = Path(tempfile.mkdtemp()) / "v-10.jsonl"
        path.write_text(json.dumps({"claim": "c", "verdict": "verified", "evidence": [item]}) + "\n")
        write_lint(path, transcript(READ_VALUES), [])
        [written] = load_receipts(path)
        self.assertEqual(written.lint, ("evidence 1 summary: 'so' (inference)",))
        self.assertEqual(check_receipt(written, transcript(READ_VALUES)).status, "pass")

    def test_own_transcript_falls_back_to_the_agent_that_wrote_the_file(self):
        def line(kind, content):
            return json.dumps({"type": kind, "message": {"role": kind, "content": content}}) + "\n"
        write = [{"type": "tool_use", "id": "w", "name": "Write",
                  "input": {"file_path": "/docs/p/receipts/r-3x.jsonl", "content": "{}"}}]
        with tempfile.TemporaryDirectory() as projects:
            subagents = Path(projects) / "-repo" / "sess" / "subagents"
            subagents.mkdir(parents=True)
            (Path(projects) / "-repo" / "sess.jsonl").write_text("")
            (subagents / "agent-a1.jsonl").write_text(line("user", "Refute the 3x claims.") + line("assistant", write))
            (subagents / "agent-a2.jsonl").write_text(line("user", "Verify 11."))
            saved, transcripts.PROJECTS = transcripts.PROJECTS, Path(projects)
            try:
                self.assertEqual(own_transcript(Path("receipts/r-3x.jsonl"), "sess").name, "agent-a1.jsonl")
            finally:
                transcripts.PROJECTS = saved

    def test_write_lint_reports_receipts_that_will_fail(self):
        item: JsonObject = {"kind": "file", "source": "never-read.md", "lines": "1", "summary": "A line."}
        path = Path(tempfile.mkdtemp()) / "v-10.jsonl"
        path.write_text(json.dumps({"claim": "c", "verdict": "verified", "marker": "m", "evidence": [item]}) + "\n")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            write_lint(path, transcript(READ_VALUES), [])
        self.assertIn("WILL FAIL: no Read or Grep call returned lines of never-read.md", out.getvalue())
        self.assertIn("1 receipts will fail", out.getvalue())

    def test_own_transcript_is_found_by_the_receipts_file_its_brief_names(self):
        with tempfile.TemporaryDirectory() as projects:
            subagents = Path(projects) / "-repo" / "sess" / "subagents"
            subagents.mkdir(parents=True)
            (Path(projects) / "-repo" / "sess.jsonl").write_text("")
            for name, brief in (("agent-a1", "Verify 10. Write receipts/v-10.jsonl."), ("agent-a2", "Verify 11. Write receipts/v-11.jsonl.")):
                (subagents / f"{name}.jsonl").write_text(json.dumps({"type": "user", "message": {"role": "user", "content": brief}}) + "\n")
            saved, transcripts.PROJECTS = transcripts.PROJECTS, Path(projects)
            try:
                self.assertEqual(own_transcript(Path("docs/p/receipts/v-11.jsonl"), "sess").name, "agent-a2.jsonl")
            finally:
                transcripts.PROJECTS = saved


if __name__ == "__main__":
    unittest.main()
