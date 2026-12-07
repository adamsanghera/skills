"""Tests for check-receipts.py on a small made-up transcript.

    python3 -I skills/scaffold-docs/scripts/test_check_receipts.py
"""

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).parent
_spec = importlib.util.spec_from_file_location("check_receipts", HERE / "check-receipts.py")
cr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cr)


def transcript(*calls: tuple[str, dict, str]) -> list[dict]:
    """Write (tool, input, result) triples as a Claude Code transcript and
    read them back, minus writes, the way main() does."""
    lines = [{"message": {"role": "user", "content": "brief"}}]
    for i, (name, inp, result) in enumerate(calls):
        lines.append({"message": {"role": "assistant", "content": [
            {"type": "tool_use", "id": f"t{i}", "name": name, "input": inp}]}})
        lines.append({"message": {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": f"t{i}", "content": [{"type": "text", "text": result}]}]}})
    with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as f:
        f.write("\n".join(json.dumps(x) for x in lines))
    return [c for c in cr.read_calls(Path(f.name)) if not cr.is_write(c)]


READ_VALUES = ("Read", {"file_path": "/repo/orders-worker/values.yaml"}, "replicas: 4\nmaxReplicas: 40\n")
GREP_RUN = ("Bash", {"command": "git log --all --oneline --grep=abc1234"}, "")
NOTES_HEREDOC = ("Bash", {"command": "cat >> notes.md <<'EOF'\nChecked: git log --all --oneline --grep=abc1234, no match.\nmaxReplicas: 40\nEOF"}, "")
WEBFETCH = ("WebFetch", {"url": "https://example.com/docs/locks", "prompt": "summarize"}, "Locks are held until commit.")


def receipt(*evidence: dict) -> dict:
    return {"marker": "m", "claim": "a claim", "evidence": list(evidence)}


class CheckReceipt(unittest.TestCase):
    def status(self, rec, *calls):
        return cr.check_receipt(rec, transcript(*calls))[0]

    def test_file_with_quote_from_its_result_passes(self):
        rec = receipt({"kind": "file", "source": "orders-worker/values.yaml", "quote": "maxReplicas:  40"})
        self.assertEqual(self.status(rec, READ_VALUES), "pass")

    def test_quote_from_another_calls_result_fails(self):
        rec = receipt({"kind": "file", "source": "orders-worker/values.yaml", "quote": "Locks are held"})
        self.assertEqual(self.status(rec, READ_VALUES, WEBFETCH), "fail")

    def test_file_never_read_fails(self):
        rec = receipt({"kind": "file", "source": "billing-worker/values.yaml"})
        self.assertEqual(self.status(rec, READ_VALUES), "fail")

    def test_command_that_ran_passes(self):
        rec = receipt({"kind": "command", "source": "git log --all --oneline --grep=abc1234"})
        self.assertEqual(self.status(rec, GREP_RUN), "pass")

    def test_command_only_in_written_notes_fails(self):
        rec = receipt({"kind": "command", "source": "git log --all --oneline --grep=abc1234"})
        self.assertEqual(self.status(rec, NOTES_HEREDOC), "fail")

    def test_quote_only_in_written_notes_fails(self):
        rec = receipt({"kind": "file", "source": "notes.md", "quote": "maxReplicas: 40"})
        self.assertEqual(self.status(rec, NOTES_HEREDOC), "fail")

    def test_edit_and_write_never_count(self):
        write = ("Write", {"file_path": "/repo/orders-worker/values.yaml", "content": "x"}, "ok")
        rec = receipt({"kind": "file", "source": "orders-worker/values.yaml"})
        self.assertEqual(self.status(rec, write), "fail")

    def test_interpreter_heredoc_is_a_read(self):
        script = ("Bash", {"command": "python3 - <<'EOF'\nprint(open('orders-worker/values.yaml').read())\nEOF"}, "maxReplicas: 40")
        rec = receipt({"kind": "file", "source": "orders-worker/values.yaml", "quote": "maxReplicas: 40"})
        self.assertEqual(self.status(rec, script), "pass")

    def test_webfetch_quote_is_unconfirmed_even_when_present(self):
        rec = receipt({"kind": "url", "source": "https://example.com/docs/locks/", "quote": "held until commit"})
        self.assertEqual(self.status(rec, WEBFETCH), "unconfirmed")

    def test_webfetch_without_quote_passes(self):
        rec = receipt({"kind": "url", "source": "https://example.com/docs/locks"})
        self.assertEqual(self.status(rec, WEBFETCH), "pass")

    def test_no_evidence_fails(self):
        self.assertEqual(self.status(receipt(), READ_VALUES), "fail")

    def test_worst_item_wins(self):
        rec = receipt({"kind": "file", "source": "orders-worker/values.yaml"},
                      {"kind": "url", "source": "https://example.com/docs/locks", "quote": "held"},
                      {"kind": "command", "source": "git grep never-ran"})
        self.assertEqual(self.status(rec, READ_VALUES, WEBFETCH), "fail")


class Validate(unittest.TestCase):
    def test_rejects_unknown_kind(self):
        with self.assertRaises(ValueError):
            cr.validate(receipt({"kind": "quote", "source": "x"}), 1)

    def test_rejects_missing_source(self):
        with self.assertRaises(ValueError):
            cr.validate(receipt({"kind": "file"}), 1)

    def test_rejects_missing_claim(self):
        with self.assertRaises(ValueError):
            cr.validate({"evidence": []}, 1)


if __name__ == "__main__":
    unittest.main()
