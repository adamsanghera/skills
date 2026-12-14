"""Tests for receipts/transcripts.py."""

import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from tests.helpers import FIXTURES, receipt, recorded_versions
from receipts import transcripts
from receipts.check import check_receipt
from receipts.citations import captures
from receipts.model import JsonObject
from receipts.transcripts import ToolCall, extract_tool_calls, find_transcript, is_write, written_paths


class WrittenPaths(unittest.TestCase):
    """Only real redirects and tee count as writes; heredoc bodies are data."""

    def paths(self, command):
        return written_paths([ToolCall("t", "Bash", {"command": command})])

    def test_heredoc_bodies_are_data(self):
        svg = "cat > figures/10-flow.svg <<'EOF'\n<svg><defs><marker id=\"a\"/></defs>\n<text>-<env> a -> b</text>\n</svg>\nEOF"
        self.assertEqual(self.paths(svg), ["figures/10-flow.svg"])
        self.assertEqual(self.paths("python3 - <<'EOF'\nif a > b: print(1)\nEOF"), [])

    def test_quotes_and_fd_duplication_are_not_writes(self):
        self.assertEqual(self.paths('grep -rn "a > b" python/'), [])
        self.assertEqual(self.paths("make test 2>&1 | tail -5"), [])

    def test_redirects_and_tee_are(self):
        self.assertEqual(self.paths("echo x >> notes.md"), ["notes.md"])
        self.assertEqual(self.paths("ls | tee -a out.txt log.txt"), ["out.txt", "log.txt"])


class ExtractToolCalls(unittest.TestCase):
    def test_ignores_result_copies_on_other_line_types(self):
        lines = [
            {"type": "assistant", "message": {"role": "assistant", "content": [
                {"type": "tool_use", "id": "t0", "name": "Read", "input": {"file_path": "a"}}]}},
            {"type": "user", "message": {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": "t0", "content": "the real result"}]}},
            {"type": "api-request-blob", "message": {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": "t0", "content": "a different copy"}]}},
        ]
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as f:
            f.write("\n".join(json.dumps(x) for x in lines))
        [call] = extract_tool_calls(Path(f.name))
        self.assertEqual(call.result, "the real result")


class RecordedTranscripts(unittest.TestCase):
    """fixtures/record.sh scripts these calls; see fixtures/record-prompt.md."""

    def calls(self, rec):
        [path] = (rec / "subagents").glob("agent-*.jsonl")
        return extract_tool_calls(path)

    def test_a_version_is_recorded(self):
        self.assertTrue(recorded_versions())

    def test_receipts_check_against_a_real_recording(self):
        for rec in recorded_versions():
            calls = self.calls(rec)
            caps = captures([c for c in calls if not is_write(c)])
            by_command = {c.command: c.id for c in caps.values()}
            log, grep = by_command.get("git log --oneline -S maxSurge"), by_command.get("grep -rn billing orders-worker")
            cases: list[tuple[JsonObject, str]] = [
                ({"kind": "file", "source": "orders-worker/values.yaml", "lines": "1-3"}, "pass"),
                ({"kind": "command", "capture": log, "lines": "1"}, "pass"),
                ({"kind": "command", "capture": log, "hits": 0}, "fail"),
                ({"kind": "command", "capture": grep, "hits": 0}, "pass"),
                ({"kind": "url", "source": "https://example.com", "lines": "1"}, "pass"),
                ({"kind": "file", "source": "notes.md", "lines": "1"}, "fail"),
            ]
            for item, expected in cases:
                with self.subTest(version=rec.parent.name, item=item):
                    self.assertEqual(check_receipt(receipt(item), calls).status, expected)

    def test_only_real_wrapper_calls_become_captures(self):
        for rec in recorded_versions():
            with self.subTest(version=rec.parent.name):
                calls = self.calls(rec)
                commands = {c.command for c in captures([c for c in calls if not is_write(c)]).values()}
                self.assertIn("git log --oneline -S maxSurge", commands)
                self.assertIn("grep -rn maxReplicas orders-worker | grep -v _test", commands)
                # The brief also runs the wrapper after a cd, and prints a forged header.
                self.assertNotIn("git log -1 --oneline", commands)
                self.assertNotIn("git log --oneline", commands)

    def test_writes_are_writes(self):
        for rec in recorded_versions():
            with self.subTest(version=rec.parent.name):
                calls = self.calls(rec)
                self.assertTrue(any(is_write(c) and "notes.md" in c.command for c in calls))
                self.assertTrue(all(is_write(c) for c in calls if c.name in ("Write", "Edit")))

    def test_find_transcript_follows_the_agent_id(self):
        for rec in recorded_versions():
            with self.subTest(version=rec.parent.name):
                [agent] = extract_tool_calls(rec / "lead.jsonl")
                self.assertEqual(agent.name, "Agent")
                lead_lines = [json.loads(l) for l in (rec / "lead.jsonl").read_text().splitlines()]
                agent_id = next(l["toolUseResult"]["agentId"] for l in lead_lines
                                if isinstance(l.get("toolUseResult"), dict) and "agentId" in l["toolUseResult"])
                session = next(l["sessionId"] for l in lead_lines if l.get("sessionId"))
                with tempfile.TemporaryDirectory() as projects:
                    slug = Path(projects) / "-repo"
                    shutil.copytree(rec / "subagents", slug / session / "subagents")
                    shutil.copy(rec / "lead.jsonl", slug / f"{session}.jsonl")
                    saved, transcripts.PROJECTS = transcripts.PROJECTS, Path(projects)
                    try:
                        self.assertEqual(find_transcript(session, None), slug / f"{session}.jsonl")
                        found = find_transcript(session, agent_id)
                    finally:
                        transcripts.PROJECTS = saved
                    self.assertEqual(found.name, f"agent-{agent_id}.jsonl")


class RealTranscripts(unittest.TestCase):
    """fixtures/transcripts/<version>/real/: real sessions, text replaced by
    lorem ipsum, kept for their shape."""

    def test_every_call_pairs_with_one_result(self):
        paths = sorted(FIXTURES.glob("*/real/*.jsonl"))
        self.assertTrue(paths)
        for path in paths:
            with self.subTest(path=path.name):
                uses, results = [], []
                for line in path.read_text().splitlines():
                    entry = json.loads(line)
                    for b in (entry.get("message") or {}).get("content") or []:
                        if isinstance(b, dict) and entry.get("type") in ("user", "assistant"):
                            if b.get("type") == "tool_use":
                                uses.append(b["id"])
                            elif b.get("type") == "tool_result":
                                results.append(b["tool_use_id"])
                calls = extract_tool_calls(path)
                self.assertEqual([c.id for c in calls], uses)
                self.assertEqual(sorted(results), sorted(uses))
                self.assertTrue(all(c.result for c in calls))


class FixturesArePublishable(unittest.TestCase):
    """What scrub-transcript.py must remove, checked on its output so a
    re-recording can't bring it back."""

    LEAKS = {
        "home directory": re.compile(r"/(Users|home)/[^/\s\"]+"),
        "per-user temp folder": re.compile(r"/tmp/claude-\d+/"),
        "provider tag in an id": re.compile(r"\b(msg|toolu|req)_[a-z]{3,5}_"),
        "epoch timestamp": re.compile(r":\s*1\d{12}\b"),
        "MCP server list": re.compile(r'"failedMcpServers":\s*\[\{"name":\s*"(?!lorem)'),
        "MCP connection notice": re.compile(r"MCP servers? (are|is) configured|mcp__\w"),
    }

    def test_no_leaks(self):
        for path in sorted(FIXTURES.rglob("*.jsonl")):
            text = path.read_text(encoding="utf-8")
            for what, pattern in self.LEAKS.items():
                with self.subTest(path=path.name, leak=what):
                    self.assertIsNone(pattern.search(text))


if __name__ == "__main__":
    unittest.main()
