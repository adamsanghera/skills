"""Tests for check-receipts.py: hand-built transcripts for the checks, and
recorded fixtures (fixtures/transcripts/<claude version>/) for parsing, so
a change in Claude Code's transcript format shows up here.

    python3 -I skills/scaffold-docs/scripts/test_check_receipts.py
"""

import importlib.util
import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).parent
FIXTURES = HERE / "fixtures" / "transcripts"
_spec = importlib.util.spec_from_file_location("check_receipts", HERE / "check-receipts.py")
cr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cr)
_spec = importlib.util.spec_from_file_location("fetch_source", HERE / "fetch-source.py")
fs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fs)


def transcript(*calls: tuple[str, dict, str]) -> list[dict]:
    """Write (tool, input, result) triples as a Claude Code transcript and
    read them back, minus writes, the way main() does."""
    lines = [{"type": "user", "message": {"role": "user", "content": "brief"}}]
    for i, (name, inp, result) in enumerate(calls):
        lines.append({"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "tool_use", "id": f"t{i}", "name": name, "input": inp}]}})
        lines.append({"type": "user", "message": {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": f"t{i}", "content": [{"type": "text", "text": result}]}]}})
    with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as f:
        f.write("\n".join(json.dumps(x) for x in lines))
    return [c for c in cr.extract_tool_calls(Path(f.name)) if not cr.is_write(c)]


READ_VALUES = ("Read", {"file_path": "/repo/orders-worker/values.yaml"}, "     1\treplicas: 4\n     2\tmaxReplicas: 40\n")
GREP_RUN = ("Bash", {"command": "EVIDENCE=1 git log --all --oneline --grep=abc1234"}, "(Bash completed with no output)\n\n<system-reminder>\nnote\n</system-reminder>")
LOG_RUN = ("Bash", {"command": "EVIDENCE=1 git log --oneline -S maxSurge"}, "a1b2c3d raise maxSurge to 50%")
UNMARKED_LOG = ("Bash", {"command": "git log --oneline -S maxSurge"}, "a1b2c3d raise maxSurge to 50%")
# A script that writes a note repeating the claim: no redirect on its first
# line, so only the missing marker keeps it from counting.
NOTE_SCRIPT = ("Bash", {"command": "python3 - <<'END'\nopen('notes.md', 'w').write('Checked: git log --oneline -S maxSurge')\nEND"}, "")
NOTES_HEREDOC = ("Bash", {"command": "cat >> notes.md <<'EOF'\nChecked: git log --all --oneline --grep=abc1234, no match.\nmaxReplicas: 40\nEOF"}, "")
FETCH = ("Bash", {"command": "scripts/fetch-source.py https://example.com/docs/locks"},
         "saved https://example.com/docs/locks to sources/example-com-docs-locks.txt (40 lines)")
READ_SAVED = ("Read", {"file_path": "/repo/sources/example-com-docs-locks.txt"},
              "     5\tRow locks are held until the transaction commits or rolls back.\n")
WEBFETCH = ("WebFetch", {"url": "https://example.com/docs/locks", "prompt": "summarize"}, "Locks are held until commit.")


def receipt(*evidence: dict, **fields) -> "cr.Receipt":
    return cr.Receipt.from_json({"marker": "m", "claim": "a claim", "verdict": "verified",
                                 "evidence": list(evidence), **fields})


class CheckReceipt(unittest.TestCase):
    def status(self, rec, *calls):
        return cr.check_receipt(rec, transcript(*calls))[0]

    def test_file_with_quote_from_its_result_passes(self):
        rec = receipt({"kind": "file", "source": "orders-worker/values.yaml", "quote": "maxReplicas: 40"})
        self.assertEqual(self.status(rec, READ_VALUES), "pass")

    def test_quote_with_different_whitespace_fails(self):
        rec = receipt({"kind": "file", "source": "orders-worker/values.yaml", "quote": "maxReplicas:  40"})
        self.assertEqual(self.status(rec, READ_VALUES), "fail")

    def test_quote_with_different_case_fails(self):
        rec = receipt({"kind": "file", "source": "orders-worker/values.yaml", "quote": "maxreplicas: 40"})
        self.assertEqual(self.status(rec, READ_VALUES), "fail")

    def test_quote_from_another_calls_result_fails(self):
        rec = receipt({"kind": "file", "source": "orders-worker/values.yaml", "quote": "Locks are held"})
        self.assertEqual(self.status(rec, READ_VALUES, WEBFETCH), "fail")

    def test_file_never_read_fails(self):
        rec = receipt({"kind": "file", "source": "billing-worker/values.yaml"})
        self.assertEqual(self.status(rec, READ_VALUES), "fail")

    def test_multiline_quote_from_read_matches_without_line_numbers(self):
        rec = receipt({"kind": "file", "source": "orders-worker/values.yaml", "quote": "replicas: 4\nmaxReplicas: 40"})
        self.assertEqual(self.status(rec, READ_VALUES), "pass")

    def test_file_without_quote_fails(self):
        rec = receipt({"kind": "file", "source": "orders-worker/values.yaml"})
        self.assertEqual(self.status(rec, READ_VALUES), "fail")

    def test_quotes_optional_when_not_required(self):
        rec = receipt({"kind": "file", "source": "orders-worker/values.yaml"})
        self.assertEqual(cr.check_receipt(rec, transcript(READ_VALUES), require_quotes=False)[0], "pass")

    def test_command_with_quote_passes(self):
        rec = receipt({"kind": "command", "source": "git log --oneline -S maxSurge", "quote": "a1b2c3d raise maxSurge to 50%"})
        self.assertEqual(self.status(rec, LOG_RUN), "pass")

    def test_unmarked_command_never_matches(self):
        rec = receipt({"kind": "command", "source": "git log --oneline -S maxSurge", "quote": "raise maxSurge"})
        self.assertEqual(self.status(rec, UNMARKED_LOG), "fail")

    def test_unmarked_bash_never_matches_a_file(self):
        cat = ("Bash", {"command": "cat orders-worker/values.yaml"}, "maxReplicas: 40")
        rec = receipt({"kind": "file", "source": "orders-worker/values.yaml", "quote": "maxReplicas: 40"})
        self.assertEqual(self.status(rec, cat), "fail")

    def test_command_must_match_exactly(self):
        rec = receipt({"kind": "command", "source": "git log -S maxSurge --oneline", "quote": "raise maxSurge"})
        self.assertEqual(self.status(rec, LOG_RUN), "fail")

    def test_note_script_cannot_verify_an_empty_search(self):
        rec = receipt({"kind": "command", "source": "git log --oneline -S maxSurge", "hits": 0})
        self.assertEqual(self.status(rec, NOTE_SCRIPT), "fail")

    def test_empty_search_with_zero_hits_passes(self):
        rec = receipt({"kind": "command", "source": "git log --all --oneline --grep=abc1234", "hits": 0})
        self.assertEqual(self.status(rec, GREP_RUN), "pass")

    def test_zero_hits_fails_when_search_found_something(self):
        rec = receipt({"kind": "command", "source": "git log --oneline -S maxSurge", "hits": 0})
        self.assertEqual(self.status(rec, LOG_RUN), "fail")

    def test_command_only_in_written_notes_fails(self):
        rec = receipt({"kind": "command", "source": "git log --all --oneline --grep=abc1234", "hits": 0})
        self.assertEqual(self.status(rec, NOTES_HEREDOC), "fail")

    def test_quote_only_in_written_notes_fails(self):
        rec = receipt({"kind": "file", "source": "notes.md", "quote": "maxReplicas: 40"})
        self.assertEqual(self.status(rec, NOTES_HEREDOC), "fail")

    def test_edit_and_write_never_count(self):
        write = ("Write", {"file_path": "/repo/orders-worker/values.yaml", "content": "x"}, "ok")
        rec = receipt({"kind": "file", "source": "orders-worker/values.yaml", "quote": "x"})
        self.assertEqual(self.status(rec, write), "fail")

    def test_interpreter_heredoc_is_a_read(self):
        script = ("Bash", {"command": "EVIDENCE=1 python3 - <<'EOF'\nprint(open('orders-worker/values.yaml').read())\nEOF"}, "maxReplicas: 40")
        rec = receipt({"kind": "file", "source": "orders-worker/values.yaml", "quote": "maxReplicas: 40"})
        self.assertEqual(self.status(rec, script), "pass")

    def test_webfetch_quote_is_unconfirmed_even_when_present(self):
        rec = receipt({"kind": "url", "source": "https://example.com/docs/locks/", "quote": "held until commit"})
        self.assertEqual(self.status(rec, WEBFETCH), "unconfirmed")

    def test_webfetch_without_quote_is_unconfirmed(self):
        rec = receipt({"kind": "url", "source": "https://example.com/docs/locks"})
        self.assertEqual(self.status(rec, WEBFETCH), "unconfirmed")

    def test_url_quoted_from_the_saved_copy_passes(self):
        rec = receipt({"kind": "url", "source": "https://example.com/docs/locks/",
                       "quote": "Row locks are held until the transaction commits or rolls back."})
        self.assertEqual(self.status(rec, FETCH, READ_SAVED), "pass")

    def test_url_saved_but_never_read_fails(self):
        rec = receipt({"kind": "url", "source": "https://example.com/docs/locks", "quote": "Row locks"})
        self.assertEqual(self.status(rec, FETCH), "fail")

    def test_url_quote_missing_from_the_saved_copy_fails(self):
        rec = receipt({"kind": "url", "source": "https://example.com/docs/locks", "quote": "Locks are held until commit."})
        self.assertEqual(self.status(rec, FETCH, READ_SAVED, WEBFETCH), "fail")

    def test_url_never_fetched_fails(self):
        rec = receipt({"kind": "url", "source": "https://example.com/other", "quote": "Row locks"})
        self.assertEqual(self.status(rec, FETCH, READ_SAVED), "fail")

    def test_no_evidence_fails(self):
        self.assertEqual(self.status(receipt(), READ_VALUES), "fail")

    def test_worst_item_wins(self):
        rec = receipt({"kind": "file", "source": "orders-worker/values.yaml", "quote": "maxReplicas: 40"},
                      {"kind": "url", "source": "https://example.com/docs/locks", "quote": "held"},
                      {"kind": "command", "source": "git grep never-ran", "hits": 0})
        self.assertEqual(self.status(rec, READ_VALUES, WEBFETCH), "fail")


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
        [call] = cr.extract_tool_calls(Path(f.name))
        self.assertEqual(call.result, "the real result")


def recorded_versions() -> list[Path]:
    return sorted(FIXTURES.glob("*/recorded"))


def find(calls: list[dict], name: str, prefix: str) -> dict:
    """The one call named `name` whose path, command or URL starts with
    `prefix` (after any /repo/ root)."""
    def target(c):
        i = c.input
        return (i.get("file_path") or i.get("command") or i.get("url") or "").removeprefix("/repo/")
    hits = [c for c in calls if c.name == name and target(c).startswith(prefix)]
    if len(hits) != 1:
        raise AssertionError(f"{len(hits)} {name} calls start with {prefix!r}")
    return hits[0]


class RecordedTranscripts(unittest.TestCase):
    """fixtures/record.sh scripts these calls; see fixtures/record-prompt.md."""

    def test_a_version_is_recorded(self):
        self.assertTrue(recorded_versions())

    def test_subagent_calls_and_results(self):
        for rec in recorded_versions():
            with self.subTest(version=rec.parent.name):
                [path] = (rec / "subagents").glob("agent-*.jsonl")
                calls = cr.extract_tool_calls(path)
                reads = [
                    (find(calls, "Read", "orders-worker/values.yaml"), "maxReplicas: 40"),
                    (find(calls, "Bash", "EVIDENCE=1 git log --oneline -S maxSurge"), "raise maxSurge"),
                    (find(calls, "Bash", "EVIDENCE=1 python3 - <<"), "session.commit()"),
                    (find(calls, "WebFetch", "https://example.com"), "Example Domain"),
                ]
                for call, expected in reads:
                    self.assertFalse(cr.is_write(call), call.input)
                    self.assertIn(expected, call.result)
                self.assertTrue(cr.is_write(find(calls, "Bash", "cat > ")))
                for name in ("Write", "Edit"):
                    self.assertTrue(all(cr.is_write(c) for c in calls if c.name == name))
                    self.assertTrue(any(c.name == name for c in calls), name)
                # ToolSearch returns tool references, not text.
                self.assertTrue(all(c.result for c in calls if c.name != "ToolSearch"), "a call has no result")

    def test_receipts_check_against_a_real_recording(self):
        for rec in recorded_versions():
            [path] = (rec / "subagents").glob("agent-*.jsonl")
            calls = [c for c in cr.extract_tool_calls(path) if not cr.is_write(c)]
            # Cite commands as the recording ran them: the agent may have
            # rewritten relative paths, and matching is exact.
            log = cr.evidence_command(find(calls, "Bash", "EVIDENCE=1 git log --oneline -S maxSurge"))
            grep = cr.evidence_command(find(calls, "Bash", "EVIDENCE=1 grep -rn billing"))
            cases = [
                ({"kind": "file", "source": "orders-worker/values.yaml",
                  "quote": "replicas: 4\nmaxReplicas: 40\nmaxSurge: 50%"}, "pass"),
                ({"kind": "command", "source": grep, "hits": 0}, "pass"),
                ({"kind": "command", "source": log, "hits": 0}, "fail"),
                ({"kind": "command", "source": log, "quote": "raise maxSurge to 50%"}, "pass"),
                ({"kind": "file", "source": "notes.md", "quote": "Checked: git log"}, "fail"),
            ]
            # The unmarked git log at the end of the brief ran too, but can't count.
            self.assertIsNone(cr.evidence_command(find(calls, "Bash", "git log --oneline -S maxSurge")))
            for item, expected in cases:
                with self.subTest(version=rec.parent.name, item=item):
                    self.assertEqual(cr.check_receipt(receipt(item), calls)[0], expected)

    def test_find_transcript_follows_the_agent_id(self):
        for rec in recorded_versions():
            with self.subTest(version=rec.parent.name):
                [agent] = cr.extract_tool_calls(rec / "lead.jsonl")
                self.assertEqual(agent.name, "Agent")
                lead_lines = [json.loads(l) for l in (rec / "lead.jsonl").read_text().splitlines()]
                agent_id = next(l["toolUseResult"]["agentId"] for l in lead_lines
                                if isinstance(l.get("toolUseResult"), dict) and "agentId" in l["toolUseResult"])
                session = next(l["sessionId"] for l in lead_lines if l.get("sessionId"))
                with tempfile.TemporaryDirectory() as projects:
                    slug = Path(projects) / "-repo"
                    shutil.copytree(rec / "subagents", slug / session / "subagents")
                    shutil.copy(rec / "lead.jsonl", slug / f"{session}.jsonl")
                    saved, cr.PROJECTS = cr.PROJECTS, Path(projects)
                    try:
                        self.assertEqual(cr.find_transcript(session, None), slug / f"{session}.jsonl")
                        found = cr.find_transcript(session, agent_id)
                    finally:
                        cr.PROJECTS = saved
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
                calls = cr.extract_tool_calls(path)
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


class FetchSource(unittest.TestCase):
    def test_html_becomes_one_line_per_block(self):
        html = ("<html><head><style>p{}</style><script>var x=1</script></head><body>"
                "<h1>Locks</h1><p>Row locks are   held\nuntil <b>commit</b>.</p><ul><li>one</li><li>two</li></ul></body></html>")
        self.assertEqual(fs.html_to_text(html), "Locks\nRow locks are held\nuntil commit.\none\ntwo\n")

    def test_slug_is_filename_safe(self):
        self.assertEqual(fs.slug_for("https://example.com/docs/a b?x=1"), "example-com-docs-a-b-x-1")

    def test_saved_line_matches_what_the_checker_parses(self):
        line = fs.SAVED_LINE.format(url="https://example.com/a", path="sources/example-com-a.txt")
        self.assertEqual(cr.SAVED_LINE.findall(line), [("https://example.com/a", "sources/example-com-a.txt")])


class Absence(unittest.TestCase):
    """hits: 0 must come from a search that hides nothing."""

    def test_search_commands_are_accepted(self):
        for command in ("grep -rn foo python/", "rg -n foo", "git grep -n foo --", "git -C /repo grep foo",
                        "git log --oneline -S foo", "git log --grep=abc1234", "find python -name '*foo*'",
                        "grep -rn foo python/ | grep -v _test", "psql -tAc 'select count(*) from t'",
                        "git branch -r --contains abc1234 | grep origin/main"):
            with self.subTest(command=command):
                self.assertIsNone(cr.absence_problem(command))

    def test_non_searches_are_rejected(self):
        for command in ("test -f python/foo.py", "ls python/foo.py", "cat python/foo.py",
                        "git log --oneline -5", "git show abc1234", "psql -c 'select * from t'",
                        "ls python/ | wc -l"):
            with self.subTest(command=command):
                self.assertIsNotNone(cr.absence_problem(command))

    def test_suppressed_output_is_rejected(self):
        for command in ("grep -rn foo python/ 2>/dev/null", "grep -rn foo python/ >/dev/null",
                        "grep -rn foo python/ || true", "grep -q foo python/x.py", "rg --quiet foo"):
            with self.subTest(command=command):
                self.assertIsNotNone(cr.absence_problem(command))

    def test_test_f_absence_is_rejected_when_parsed(self):
        with self.assertRaises(ValueError):
            receipt({"kind": "command", "source": "test -f python/foo.py", "hits": 0})

    def test_a_count_of_zero_is_nothing_found(self):
        count = ("Bash", {"command": "EVIDENCE=1 grep -rn foo python/ | wc -l"}, "0\n")
        rec = receipt({"kind": "command", "source": "grep -rn foo python/ | wc -l", "hits": 0})
        self.assertEqual(cr.check_receipt(rec, transcript(count))[0], "pass")

    def test_a_zero_from_a_non_count_is_output(self):
        zero = ("Bash", {"command": "EVIDENCE=1 grep -rn foo python/"}, "0\n")
        rec = receipt({"kind": "command", "source": "grep -rn foo python/", "hits": 0})
        self.assertEqual(cr.check_receipt(rec, transcript(zero))[0], "fail")

    def test_high_stakes_absence_needs_two_searches(self):
        one = ("Bash", {"command": "EVIDENCE=1 grep -rn foo python/"}, "")
        two = ("Bash", {"command": "EVIDENCE=1 rg -n 'fo+' python/"}, "")
        item = {"kind": "command", "source": "grep -rn foo python/", "hits": 0}
        other = {"kind": "command", "source": "rg -n 'fo+' python/", "hits": 0}
        self.assertEqual(cr.check_receipt(receipt(item, stakes="high"), transcript(one, two))[0], "fail")
        self.assertEqual(cr.check_receipt(receipt(item, other, stakes="high"), transcript(one, two))[0], "pass")
        self.assertEqual(cr.check_receipt(receipt(item, stakes="normal"), transcript(one))[0], "pass")


class Unresolved(unittest.TestCase):
    def test_unresolved_receipt_needs_no_evidence(self):
        rec = receipt(verdict="unresolved")
        self.assertEqual(cr.check_receipt(rec, transcript(READ_VALUES))[0], "unresolved")

    def test_verified_receipt_still_needs_evidence(self):
        self.assertEqual(cr.check_receipt(receipt(), transcript(READ_VALUES))[0], "fail")

    def test_unresolved_with_evidence_is_checked(self):
        rec = receipt({"kind": "file", "source": "nowhere.md", "quote": "x"}, verdict="unresolved")
        self.assertEqual(cr.check_receipt(rec, transcript(READ_VALUES))[0], "fail")


class Coverage(unittest.TestCase):
    def test_lists_high_stakes_claims_no_refuter_attacked(self):
        receipts = [
            receipt(marker="a", stakes="high"),
            receipt(marker="b", stakes="high", verdict="disproved"),
            receipt(marker="c", stakes="normal"),
            receipt(marker="d", stakes="high", verdict="unresolved"),
            receipt(marker="a", stakes="high", role="refuter"),
        ]
        self.assertEqual([r.marker for r in cr.uncovered(receipts)], ["b"])

    def test_a_refuter_receipt_names_its_marker(self):
        with self.assertRaises(ValueError):
            cr.Receipt.from_json({"claim": "c", "verdict": "verified", "role": "refuter"}, 1)


class Preflight(unittest.TestCase):
    def test_lists_every_format_error(self):
        lines = [
            '{"claim": "ok", "verdict": "verified"}',
            '{"claim": "c", "verdict": "probably"}',
            'not json',
            '{"claim": "c", "verdict": "verified", "evidence": [{"kind": "command", "source": "test -f x", "hits": 0}]}',
        ]
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as f:
            f.write("\n".join(lines))
        errors = cr.preflight(Path(f.name))
        self.assertEqual([e.split(":")[0] for e in errors], ["line 2", "line 3", "line 4"])


class Rules(unittest.TestCase):
    def test_rules_name_every_constant_they_describe(self):
        rules = cr.rules_text()
        for word in (*cr.VERDICTS, *cr.ROLES, *cr.STAKES, *cr.KINDS, *cr.SEARCH_PROGRAMS, cr.EVIDENCE_PREFIX.strip()):
            with self.subTest(word=word):
                self.assertIn(word, rules)


class Validate(unittest.TestCase):
    def test_rejects_unknown_verdict(self):
        with self.assertRaises(ValueError):
            receipt(verdict="probably")

    def test_rejects_unknown_role_and_stakes(self):
        with self.assertRaises(ValueError):
            receipt(role="judge")
        with self.assertRaises(ValueError):
            receipt(stakes="medium")

    def test_rejects_unknown_kind(self):
        with self.assertRaises(ValueError):
            receipt({"kind": "quote", "source": "x"})

    def test_rejects_missing_source(self):
        with self.assertRaises(ValueError):
            receipt({"kind": "file"})

    def test_rejects_hits_on_a_file(self):
        with self.assertRaises(ValueError):
            receipt({"kind": "file", "source": "x", "hits": 0})

    def test_rejects_nonzero_hits(self):
        with self.assertRaises(ValueError):
            receipt({"kind": "command", "source": "x", "hits": 3})

    def test_rejects_missing_claim(self):
        with self.assertRaises(ValueError):
            cr.Receipt.from_json({"verdict": "verified", "evidence": []}, 1)

    def test_rejects_unknown_keys(self):
        with self.assertRaises(ValueError):
            receipt({"kind": "file", "source": "x", "qoute": "typo"})
        with self.assertRaises(ValueError):
            cr.Receipt.from_json({"claim": "c", "verdict": "verified", "evidance": []}, 1)


if __name__ == "__main__":
    unittest.main()
