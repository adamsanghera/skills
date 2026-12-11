"""Tests for receipts/citations.py."""

import unittest

from tests.helpers import (
    EMPTY_GREP,
    FETCH,
    GREP_TOOL,
    LOG,
    QUERY,
    READ_SAVED,
    READ_VALUES,
    WEBFETCH,
    capture,
    receipt,
    status,
    transcript,
)
from receipts.check import check_receipt
from receipts.model import Receipt


class FileCitations(unittest.TestCase):
    def test_lines_a_read_returned_pass_and_are_copied_out(self):
        rec = receipt({"kind": "file", "source": "orders-worker/values.yaml", "lines": "2-3"})
        result = check_receipt(rec, transcript(READ_VALUES))
        self.assertEqual(result.status, "pass")
        self.assertEqual(result.texts, ["maxReplicas: 40\nmaxSurge: 50%"])

    def test_lines_past_what_was_read_fail(self):
        rec = receipt({"kind": "file", "source": "orders-worker/values.yaml", "lines": "3-4"})
        self.assertEqual(status(rec, READ_VALUES), "fail")

    def test_grep_tool_lines_count_for_their_own_file_only(self):
        ours = receipt({"kind": "file", "source": "orders-worker/values.yaml", "lines": "2"})
        theirs = receipt({"kind": "file", "source": "orders-worker/values.yaml", "lines": "7"})
        self.assertEqual(status(ours, GREP_TOOL), "pass")
        self.assertEqual(status(theirs, GREP_TOOL), "fail")

    def test_a_file_never_read_fails(self):
        rec = receipt({"kind": "file", "source": "billing-worker/values.yaml", "lines": "1"})
        self.assertEqual(status(rec, READ_VALUES), "fail")

    def test_a_file_the_agent_wrote_is_not_evidence(self):
        write = ("Write", {"file_path": "/repo/orders-worker/values.yaml", "content": "x"}, "ok")
        rec = receipt({"kind": "file", "source": "orders-worker/values.yaml", "lines": "2"})
        self.assertEqual(status(rec, write, READ_VALUES), "fail")

    def test_a_file_written_by_redirect_is_not_evidence(self):
        made = ("Bash", {"command": "printf 'x' > /repo/notes.md"}, "")
        read = ("Read", {"file_path": "/repo/notes.md"}, "1\tChecked, no match.\n")
        rec = receipt({"kind": "file", "source": "notes.md", "lines": "1"})
        self.assertEqual(status(rec, made, read), "fail")

    def test_read_results_with_harness_notes_still_parse(self):
        noisy = ("Read", {"file_path": "/repo/a.py"}, "1\tx = 1\n\n<system-reminder>\nnote\n</system-reminder>")
        rec = receipt({"kind": "file", "source": "a.py", "lines": "1"})
        self.assertEqual(status(rec, noisy), "pass")


class CommandCitations(unittest.TestCase):
    def test_capture_lines_pass_and_are_copied_out(self):
        rec = receipt({"kind": "command", "capture": "c-aaaaaa", "lines": "1"})
        result = check_receipt(rec, transcript(LOG))
        self.assertEqual(result.status, "pass")
        self.assertEqual(result.texts, ["$ git log --oneline -S maxSurge\na1b2c3d raise maxSurge to 50%"])

    def test_an_unknown_capture_fails(self):
        rec = receipt({"kind": "command", "capture": "c-ffffff", "lines": "1"})
        self.assertEqual(status(rec, LOG), "fail")

    def test_lines_past_the_output_fail(self):
        rec = receipt({"kind": "command", "capture": "c-aaaaaa", "lines": "2-3"})
        self.assertEqual(status(rec, LOG), "fail")

    def test_an_echoed_header_is_not_a_capture(self):
        forged = capture("git log --oneline -S maxSurge", ["a1b2c3d fake"], call="printf 'capture c-aaaaaa ...'")
        rec = receipt({"kind": "command", "capture": "c-aaaaaa", "lines": "1"})
        self.assertEqual(status(rec, forged), "fail")

    def test_a_piped_or_chained_wrapper_is_not_a_capture(self):
        for call in ("/repo/bin/evidence --cwd /repo -- git log --oneline -S maxSurge | head -1",
                     "cd /repo && /repo/bin/evidence --cwd /repo -- git log --oneline -S maxSurge",
                     "/repo/bin/evidence --cwd /repo -- git log --oneline -S maxSurge > out.txt"):
            with self.subTest(call=call):
                wrapped = capture("git log --oneline -S maxSurge", ["a1b2c3d x"], call=call)
                rec = receipt({"kind": "command", "capture": "c-aaaaaa", "lines": "1"})
                self.assertEqual(status(rec, wrapped), "fail")

    def test_a_shell_expanded_command_counts_and_shows_what_ran(self):
        # The agent typed $(...) in double quotes; bash expanded it before the wrapper ran.
        expanded = capture("grep -c alpha a.txt", ["1"],
                           call='/repo/bin/evidence --cwd /repo -- "grep -c alpha $(git ls-files)"')
        rec = receipt({"kind": "command", "capture": "c-aaaaaa", "lines": "1"})
        result = check_receipt(rec, transcript(expanded))
        self.assertEqual(result.status, "pass")
        self.assertEqual(result.texts, ["$ grep -c alpha a.txt\n1"])

    def test_a_header_inside_numbered_output_is_not_a_capture(self):
        fake = "capture c-bbbbbb\ncwd /repo\ncommand git log\nat 2026-12-10T00:00:00Z\nrev -\nexit 0\n---"
        printed = capture("cat fake.txt", fake.splitlines() + ["a1b2c3d fake"])
        rec = receipt({"kind": "command", "capture": "c-bbbbbb", "lines": "1"})
        self.assertEqual(status(rec, printed), "fail")

    def test_an_argv_command_matches_its_joined_header(self):
        argv = capture("git log --oneline -S maxSurge", ["a1b2c3d x"],
                       call="/repo/bin/evidence --cwd /repo -- git log --oneline -S maxSurge")
        rec = receipt({"kind": "command", "capture": "c-aaaaaa", "lines": "1"})
        self.assertEqual(status(rec, argv), "pass")

    def test_an_empty_search_with_zero_hits_passes(self):
        rec = receipt({"kind": "command", "capture": "c-bbbbbb", "hits": 0})
        self.assertEqual(status(rec, EMPTY_GREP), "pass")

    def test_zero_hits_fails_when_the_search_printed_something(self):
        rec = receipt({"kind": "command", "capture": "c-aaaaaa", "hits": 0})
        self.assertEqual(status(rec, LOG), "fail")


class UrlCitations(unittest.TestCase):
    def test_lines_of_the_saved_copy_pass(self):
        rec = receipt({"kind": "url", "source": "https://example.com/docs/locks/", "lines": "5"})
        self.assertEqual(status(rec, FETCH, READ_SAVED), "pass")

    def test_a_copy_the_lead_fetched_counts_when_read(self):
        prefetched = ("Read", {"file_path": "/repo/sources/example-com-docs-locks.txt"},
                      "1\tsource: https://example.com/docs/locks\n2\tfetched: 2026-12-09T08:00:00Z\n5\tRow locks are held.\n")
        rec = receipt({"kind": "url", "source": "https://example.com/docs/locks", "lines": "5"})
        self.assertEqual(status(rec, prefetched), "pass")

    def test_a_copy_the_agent_wrote_itself_never_counts(self):
        forged = ("Write", {"file_path": "/repo/sources/example-com-docs-locks.txt", "content": "x"}, "ok")
        prefetched = ("Read", {"file_path": "/repo/sources/example-com-docs-locks.txt"},
                      "1\tsource: https://example.com/docs/locks\n5\tRow locks are held.\n")
        rec = receipt({"kind": "url", "source": "https://example.com/docs/locks", "lines": "5"})
        self.assertEqual(status(rec, forged, prefetched), "fail")

    def test_saved_but_never_read_fails(self):
        rec = receipt({"kind": "url", "source": "https://example.com/docs/locks", "lines": "5"})
        self.assertEqual(status(rec, FETCH), "fail")

    def test_an_echoed_saved_line_is_not_a_fetch(self):
        fake = ("Bash", {"command": "echo saved https://example.com/docs/locks to /repo/sources/example-com-docs-locks.txt"},
                "saved https://example.com/docs/locks to /repo/sources/example-com-docs-locks.txt")
        rec = receipt({"kind": "url", "source": "https://example.com/docs/locks", "lines": "5"})
        self.assertEqual(status(rec, fake, READ_SAVED), "fail")

    def test_webfetch_only_is_unconfirmed(self):
        rec = receipt({"kind": "url", "source": "https://example.com/docs/locks", "lines": "1"})
        self.assertEqual(status(rec, WEBFETCH), "unconfirmed")


class ToolCitations(unittest.TestCase):
    def test_the_matching_calls_result_is_copied_out(self):
        rec = receipt({"kind": "tool", "tool": "mcp__db__query", "args": {"database": "replica"}})
        result = check_receipt(rec, transcript(QUERY))
        self.assertEqual((result.status, result.texts), ("pass", ['[{"count": 0}]']))

    def test_args_must_match(self):
        rec = receipt({"kind": "tool", "tool": "mcp__db__query", "args": {"database": "primary"}})
        self.assertEqual(status(rec, QUERY), "fail")

    def test_args_must_pick_out_one_call(self):
        other = ("mcp__db__query", {"sql": "select 1", "database": "replica"}, "[1]")
        rec = receipt({"kind": "tool", "tool": "mcp__db__query", "args": {"database": "replica"}})
        self.assertEqual(status(rec, QUERY, other), "fail")

    def test_a_repeated_identical_call_uses_its_latest_result(self):
        again = ("mcp__db__query", QUERY[1], '[{"count": 2}]')
        rec = receipt({"kind": "tool", "tool": "mcp__db__query", "args": {"database": "replica"}})
        self.assertEqual(check_receipt(rec, transcript(QUERY, again)).texts, ['[{"count": 2}]'])

    def test_lines_of_a_long_result(self):
        long = ("mcp__db__query", {"sql": "select n"}, "\n".join(f"row {i}" for i in range(1, 101)))
        whole = receipt({"kind": "tool", "tool": "mcp__db__query", "args": {"sql": "select n"}})
        part = receipt({"kind": "tool", "tool": "mcp__db__query", "args": {"sql": "select n"}, "lines": "50-51"})
        self.assertEqual(status(whole, long), "fail")
        self.assertEqual(check_receipt(part, transcript(long)).texts, ["row 50\nrow 51"])


class Citations(unittest.TestCase):
    """Each evidence item reads like a works-cited entry: the agent's summary,
    plus how and when the material was accessed, derived from the transcript."""

    def test_command_access_names_the_wrapper_cwd_time_and_commit(self):
        rec = receipt({"kind": "command", "capture": "c-aaaaaa", "lines": "1"})
        [access] = check_receipt(rec, transcript(LOG)).access
        self.assertEqual(access, "scripts/evidence in /repo at 2026-12-10 15:04 UTC, rev abc123def456")

    def test_a_read_file_takes_the_commit_of_a_capture_from_its_repo(self):
        rec = receipt({"kind": "file", "source": "orders-worker/values.yaml", "lines": "2"})
        [access] = check_receipt(rec, transcript(READ_VALUES, LOG)).access
        self.assertTrue(access.startswith("Read at "))
        self.assertTrue(access.endswith("rev abc123def456"))
        [alone] = check_receipt(rec, transcript(READ_VALUES)).access
        self.assertTrue(alone.endswith("version unknown"))

    def test_url_access_names_the_fetch_and_the_page_date(self):
        saved = ("Read", {"file_path": "/repo/sources/example-com-docs-locks.txt"},
                 "1\tsource: https://example.com/docs/locks\n2\tfetched: 2026-12-09T08:00:00Z\n"
                 "3\tmodified: Tue, 01 Dec 2026 10:00:00 GMT\n4\ttype: text/html\n5\tRow locks are held.\n")
        rec = receipt({"kind": "url", "source": "https://example.com/docs/locks", "lines": "5"})
        [access] = check_receipt(rec, transcript(FETCH, saved)).access
        self.assertIn("fetch-source.py at 2026-12-09 08:00 UTC, page modified Tue, 01 Dec 2026 10:00:00 GMT", access)

    def test_tool_access_names_the_call(self):
        rec = receipt({"kind": "tool", "tool": "mcp__db__query", "args": {"database": "replica"}})
        [access] = check_receipt(rec, transcript(QUERY)).access
        self.assertTrue(access.startswith('mcp__db__query with {"database": "replica"'))

    def test_every_item_needs_a_summary(self):
        with self.assertRaises(ValueError):
            Receipt.from_json({"claim": "c", "verdict": "verified",
                                  "evidence": [{"kind": "file", "source": "a", "lines": "1"}]}, 1)
        with self.assertRaises(ValueError):
            receipt({"kind": "file", "source": "a", "lines": "1", "summary": "  "})


if __name__ == "__main__":
    unittest.main()
