"""Tests for check-receipts.py and scripts/evidence: hand-built transcripts
for the checks, and recorded fixtures (fixtures/transcripts/<claude
version>/) for parsing, so a change in Claude Code's transcript format
shows up here.

    python3 -I skills/scaffold-docs/scripts/test_check_receipts.py
"""

import importlib.machinery
import importlib.util
import json
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).parent
FIXTURES = HERE / "fixtures" / "transcripts"
WRAPPER = HERE / "evidence"


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


cr = load("check_receipts", HERE / "check-receipts.py")
fs = load("fetch_source", HERE / "fetch-source.py")
ev = load("evidence", WRAPPER)


def transcript(*calls: tuple[str, dict, str]) -> list:
    """Write (tool, input, result) triples as a Claude Code transcript and
    read them back as the checker does."""
    lines = [{"type": "user", "message": {"role": "user", "content": "brief"}}]
    for i, (name, inp, result) in enumerate(calls):
        lines.append({"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "tool_use", "id": f"t{i}", "name": name, "input": inp}]}})
        lines.append({"type": "user", "message": {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": f"t{i}", "content": [{"type": "text", "text": result}]}]}})
    with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as f:
        f.write("\n".join(json.dumps(x) for x in lines))
    return cr.extract_tool_calls(Path(f.name))


def capture(command, output, cid="c-aaaaaa", cwd="/repo", call=None, exit_code=0, rev="abc123def456"):
    """A Bash call of the wrapper and the result it prints. `call` overrides
    the Bash command, to forge or wrap one."""
    body = "".join(f"{n:6}\t{line}\n" for n, line in enumerate(output, 1)) or "(no output)\n"
    header = ev.HEADER.format(id=cid, cwd=cwd, command=command, at="2026-12-10T15:04:05Z", rev=rev, exit=exit_code)
    bash = call or f"/repo/bin/evidence --cwd {cwd} -- {shlex.quote(command)}"
    return ("Bash", {"command": bash}, header + "\n" + body)


READ_VALUES = ("Read", {"file_path": "/repo/orders-worker/values.yaml"},
               "1\treplicas: 4\n2\tmaxReplicas: 40\n3\tmaxSurge: 50%\n")
GREP_TOOL = ("Grep", {"pattern": "maxReplicas", "path": "/repo", "-n": True},
             "/repo/orders-worker/values.yaml:2:maxReplicas: 40\n/repo/billing/values.yaml:7:maxReplicas: 9\n")
LOG = capture("git log --oneline -S maxSurge", ["a1b2c3d raise maxSurge to 50%", "e4f5a6b add worker"])
EMPTY_GREP = capture("grep -rn billing orders-worker", [], cid="c-bbbbbb")
FETCH = ("Bash", {"command": "/repo/bin/fetch-source.py https://example.com/docs/locks --dir /repo/sources"},
         "saved https://example.com/docs/locks to /repo/sources/example-com-docs-locks.txt (40 lines)")
READ_SAVED = ("Read", {"file_path": "/repo/sources/example-com-docs-locks.txt"},
              "5\tRow locks are held until the transaction commits or rolls back.\n")
WEBFETCH = ("WebFetch", {"url": "https://example.com/docs/locks", "prompt": "summarize"}, "Locks are held until commit.")
QUERY = ("mcp__db__query", {"sql": "select count(*) from orders", "database": "replica"}, '[{"count": 0}]')


def receipt(*evidence: dict, **fields) -> "cr.Receipt":
    """A receipt; evidence items get a neutral summary unless they bring one."""
    items = [{"summary": "The cited lines.", **e} for e in evidence]
    return cr.Receipt.from_json({"marker": "m", "claim": "a claim", "verdict": "verified",
                                 "evidence": items, **fields})


def status(rec, *calls):
    return cr.check_receipt(rec, transcript(*calls)).status


class FileCitations(unittest.TestCase):
    def test_lines_a_read_returned_pass_and_are_copied_out(self):
        rec = receipt({"kind": "file", "source": "orders-worker/values.yaml", "lines": "2-3"})
        result = cr.check_receipt(rec, transcript(READ_VALUES))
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
        result = cr.check_receipt(rec, transcript(LOG))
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

    def test_a_header_naming_another_command_is_not_a_capture(self):
        lying = capture("git log --oneline -S maxSurge", ["a1b2c3d x"],
                        call="/repo/bin/evidence --cwd /repo -- 'git log --oneline -1'")
        rec = receipt({"kind": "command", "capture": "c-aaaaaa", "lines": "1"})
        self.assertEqual(status(rec, lying), "fail")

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
        first = {"kind": "command", "capture": "c-111111", "hits": 0}
        second = {"kind": "command", "capture": "c-222222", "hits": 0}
        self.assertEqual(status(receipt(first, stakes="high"), one, two), "fail")
        self.assertEqual(status(receipt(first, second, stakes="high"), one, two), "pass")
        self.assertEqual(status(receipt(first, stakes="normal"), one), "pass")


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
        result = cr.check_receipt(rec, transcript(QUERY))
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
        self.assertEqual(cr.check_receipt(rec, transcript(QUERY, again)).texts, ['[{"count": 2}]'])

    def test_lines_of_a_long_result(self):
        long = ("mcp__db__query", {"sql": "select n"}, "\n".join(f"row {i}" for i in range(1, 101)))
        whole = receipt({"kind": "tool", "tool": "mcp__db__query", "args": {"sql": "select n"}})
        part = receipt({"kind": "tool", "tool": "mcp__db__query", "args": {"sql": "select n"}, "lines": "50-51"})
        self.assertEqual(status(whole, long), "fail")
        self.assertEqual(cr.check_receipt(part, transcript(long)).texts, ["row 50\nrow 51"])


class Wrapper(unittest.TestCase):
    """scripts/evidence, run for real."""

    def run_wrapper(self, *argv, cwd=None):
        cwd = cwd or tempfile.mkdtemp()
        return subprocess.run([sys.executable, "-I", str(WRAPPER), "--cwd", cwd, "--", *argv],
                              capture_output=True, text=True)

    def test_prints_a_header_the_checker_reads(self):
        d = tempfile.mkdtemp()
        Path(d, "a.txt").write_text("alpha\nbeta\n")
        out = self.run_wrapper("grep -n beta a.txt", cwd=d)
        self.assertEqual(out.returncode, 0)
        call = cr.ToolCall("t0", "Bash", {"command": f"{WRAPPER} --cwd {d} -- 'grep -n beta a.txt'"}, out.stdout)
        [cap] = cr.captures([call]).values()
        self.assertEqual((cap.command, cap.exit, cap.lines), ("grep -n beta a.txt", 0, {1: "2:beta"}))

    def test_a_failed_search_still_exits_zero_and_records_its_exit(self):
        out = self.run_wrapper("grep -rn nothing-here .")
        self.assertEqual(out.returncode, 0)
        self.assertIn("exit 1", out.stdout)
        self.assertIn("(no output)", out.stdout)

    def test_stderr_is_part_of_the_output(self):
        out = self.run_wrapper("ls /no/such/dir")
        self.assertIn("No such file", out.stdout)

    def test_refuses_suppression_and_printing(self):
        for command in ("grep -rn x . 2>/dev/null", "grep -rn x . || true", "echo fake", "printf x", "cat <<EOF"):
            with self.subTest(command=command):
                self.assertEqual(self.run_wrapper(command).returncode, 2)

    def test_refuses_a_relative_cwd(self):
        out = subprocess.run([sys.executable, "-I", str(WRAPPER), "--cwd", "rel", "--", "ls"], capture_output=True, text=True)
        self.assertEqual(out.returncode, 2)

    def test_ids_are_unique_and_outputs_separate_under_concurrency(self):
        d = tempfile.mkdtemp()
        jobs = [subprocess.Popen([sys.executable, "-I", str(WRAPPER), "--cwd", d, "--", f"seq {i} {i}"],
                                 stdout=subprocess.PIPE, text=True) for i in range(40)]
        outs = [j.communicate()[0] for j in jobs]
        ids = [re.search(r"^capture (c-[0-9a-f]+)$", o, re.M).group(1) for o in outs]
        self.assertEqual(len(set(ids)), len(ids))
        for i, o in enumerate(outs):
            self.assertEqual(re.findall(r"^\s*\d+\t(.*)$", o, re.M), [str(i)])


APPENDIX = """\
# Appendix: Data Sources

| ID | Metric | Value | Method |
|----|--------|-------|--------|
| call-sites | Session call sites | 2,360 | `grep -rn 'Session(' python/ \\| wc -l` |
| longest-txn | Longest open transaction, 7 days | 88 min | `tool: mcp__metrics__query {"metric": "txn.duration.max", "aggregation": "max", "range": "7d"}` |
| peak-idle | Peak idle-in-transaction sessions | 1,149 | |

| Source | What it gives |
|--------|---------------|
| Unrelated table | ignored |
"""


def appendix_rows():
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as f:
        f.write(APPENDIX)
    return cr.parse_appendix(Path(f.name))


class Methods(unittest.TestCase):
    """A number from the appendix is checked by re-running its method."""

    def test_parses_rows_with_commands_tools_and_none(self):
        rows = {r.id: r for r in appendix_rows()}
        self.assertEqual(set(rows), {"call-sites", "longest-txn", "peak-idle"})
        self.assertEqual(rows["call-sites"].command, "grep -rn 'Session(' python/ | wc -l")
        self.assertEqual((rows["longest-txn"].tool, rows["longest-txn"].args["aggregation"]), ("mcp__metrics__query", "max"))
        self.assertIsNone(rows["peak-idle"].command or rows["peak-idle"].tool)

    def check(self, rec, *calls):
        return cr.check_receipt(rec, transcript(*calls), appendix_rows())

    def test_rerunning_the_exact_command_passes(self):
        same = capture("grep -rn 'Session(' python/ | wc -l", ["1882"], cid="c-131313")
        rec = receipt({"kind": "command", "capture": "c-131313", "lines": "1"},
                      claim="about 2,360 call sites open a session", verdict="disproved")
        self.assertEqual(self.check(rec, same).status, "pass")

    def test_a_different_pattern_cant_verify_or_disprove(self):
        other = capture("grep -rn 'session' python/ | wc -l", ["2600"], cid="c-141414")
        for verdict in ("verified", "disproved"):
            with self.subTest(verdict=verdict):
                rec = receipt({"kind": "command", "capture": "c-141414", "lines": "1"},
                              claim="about 2,360 call sites open a session", verdict=verdict)
                result = self.check(rec, other)
                self.assertEqual(result.status, "fail")
                self.assertIn("call-sites", result.reasons[-1])

    def test_the_same_tool_call_passes_and_another_aggregation_fails(self):
        args = {"metric": "txn.duration.max", "aggregation": "max", "range": "7d"}
        same = ("mcp__metrics__query", args, '{"max": 5290}')
        avg = ("mcp__metrics__query", {**args, "aggregation": "avg"}, '{"avg": 37000}')
        rec_same = receipt({"kind": "tool", "tool": "mcp__metrics__query", "args": args},
                           claim="the longest transaction ran 88 min")
        rec_avg = receipt({"kind": "tool", "tool": "mcp__metrics__query", "args": {**args, "aggregation": "avg"}},
                          claim="the longest transaction ran 88 min", verdict="disproved")
        self.assertEqual(self.check(rec_same, same).status, "pass")
        self.assertEqual(self.check(rec_avg, avg).status, "fail")

    def test_a_row_without_a_method_can_only_be_unresolved(self):
        anything = capture("grep -rn idle logs/", ["x"], cid="c-151515")
        item = {"kind": "command", "capture": "c-151515", "lines": "1"}
        self.assertEqual(self.check(receipt(item, claim="peak of 1,149 idle sessions"), anything).status, "fail")
        self.assertEqual(self.check(receipt(item, claim="peak of 1,149 idle sessions", verdict="unresolved"), anything).status,
                         "pass")

    def test_a_source_tag_triggers_the_rule_however_the_number_is_written(self):
        other = capture("grep -rn 'session' python/ | wc -l", ["2600"], cid="c-141414")
        claim = "about 2.4k call sites open a session (source: [2026-12-04 snapshot, call-sites](appendix-data-sources.md))"
        rec = receipt({"kind": "command", "capture": "c-141414", "lines": "1"}, claim=claim, verdict="disproved")
        result = self.check(rec, other)
        self.assertEqual(result.status, "fail")
        self.assertIn("call-sites", result.reasons[-1])

    def test_a_row_id_in_plain_prose_doesnt_trigger_it(self):
        rec = receipt({"kind": "file", "source": "orders-worker/values.yaml", "lines": "2"},
                      claim="call-sites in the worker are few; maxReplicas is 40")
        self.assertEqual(self.check(rec, READ_VALUES).status, "pass")

    def test_claims_without_appendix_numbers_are_unaffected(self):
        rec = receipt({"kind": "file", "source": "orders-worker/values.yaml", "lines": "2"}, claim="maxReplicas is 40")
        self.assertEqual(self.check(rec, READ_VALUES).status, "pass")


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
        return cr.edit_problems(receipts, calls, before, after, [Path("10-workers.md")], after / "receipts" / "v-10.jsonl")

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

    def test_a_paraphrased_claim_fails_but_line_wrapping_doesnt(self):
        wrapped = receipt(marker="commit-first", claim="The worker commits\nbefore the slow call.")
        paraphrase = receipt(marker="commit-first", claim="The worker commits first.")
        after = self.BEFORE.replace(" NOTE(unverified:commit-first)", "")
        self.assertEqual(self.problems([wrapped], after), [])
        self.assertEqual(self.problems([paraphrase], after),
                         ["commit-first: the claim isn't in the docs as they were; copy it exactly"])


class Citations(unittest.TestCase):
    """Each evidence item reads like a works-cited entry: the agent's summary,
    plus how and when the material was accessed, derived from the transcript."""

    def test_command_access_names_the_wrapper_cwd_time_and_commit(self):
        rec = receipt({"kind": "command", "capture": "c-aaaaaa", "lines": "1"})
        [access] = cr.check_receipt(rec, transcript(LOG)).access
        self.assertEqual(access, "scripts/evidence in /repo at 2026-12-10 15:04 UTC, rev abc123def456")

    def test_a_read_file_takes_the_commit_of_a_capture_from_its_repo(self):
        rec = receipt({"kind": "file", "source": "orders-worker/values.yaml", "lines": "2"})
        [access] = cr.check_receipt(rec, transcript(READ_VALUES, LOG)).access
        self.assertTrue(access.startswith("Read at "))
        self.assertTrue(access.endswith("rev abc123def456"))
        [alone] = cr.check_receipt(rec, transcript(READ_VALUES)).access
        self.assertTrue(alone.endswith("version unknown"))

    def test_url_access_names_the_fetch_and_the_page_date(self):
        saved = ("Read", {"file_path": "/repo/sources/example-com-docs-locks.txt"},
                 "1\tsource: https://example.com/docs/locks\n2\tfetched: 2026-12-09T08:00:00Z\n"
                 "3\tmodified: Tue, 01 Dec 2026 10:00:00 GMT\n4\ttype: text/html\n5\tRow locks are held.\n")
        rec = receipt({"kind": "url", "source": "https://example.com/docs/locks", "lines": "5"})
        [access] = cr.check_receipt(rec, transcript(FETCH, saved)).access
        self.assertIn("fetch-source.py at 2026-12-09 08:00 UTC, page modified Tue, 01 Dec 2026 10:00:00 GMT", access)

    def test_tool_access_names_the_call(self):
        rec = receipt({"kind": "tool", "tool": "mcp__db__query", "args": {"database": "replica"}})
        [access] = cr.check_receipt(rec, transcript(QUERY)).access
        self.assertTrue(access.startswith('mcp__db__query with {"database": "replica"'))

    def test_every_item_needs_a_summary(self):
        with self.assertRaises(ValueError):
            cr.Receipt.from_json({"claim": "c", "verdict": "verified",
                                  "evidence": [{"kind": "file", "source": "a", "lines": "1"}]}, 1)
        with self.assertRaises(ValueError):
            receipt({"kind": "file", "source": "a", "lines": "1", "summary": "  "})


class Lint(unittest.TestCase):
    """Advisory: findings never fail a receipt, but they can't be hidden."""

    def test_a_missing_or_long_range_is_flagged_not_failed(self):
        long = ("Read", {"file_path": "/repo/big.py"}, "".join(f"{n}\tline {n}\n" for n in range(1, 201)))
        whole = receipt({"kind": "file", "source": "big.py"})
        wide = receipt({"kind": "file", "source": "big.py", "lines": "1-120"})
        self.assertEqual(cr.check_receipt(whole, transcript(long)).lint,
                         ["evidence 1: no line range; cite the lines that support the claim"])
        self.assertEqual(cr.check_receipt(wide, transcript(long)).lint,
                         ["evidence 1: cites 120 lines; cite the lines that support the claim"])
        kept = receipt({"kind": "file", "source": "big.py"}, lint=["evidence 1: no line range; cite the lines that support the claim"])
        self.assertEqual(status(kept, long), "pass")

    def test_the_side_by_side_shows_at_most_the_cap(self):
        long = ("Read", {"file_path": "/repo/big.py"}, "".join(f"{n}\tline {n}\n" for n in range(1, 201)))
        rec = receipt({"kind": "file", "source": "big.py"}, lint=["evidence 1: no line range; cite the lines that support the claim"])
        shown = cr.side_by_side(rec, cr.check_receipt(rec, transcript(long)))
        self.assertIn("line 80\n", shown + "\n")
        self.assertNotIn("line 81\n", shown + "\n")
        self.assertIn("(120 more lines)", shown)

    def findings(self, summary, claim="a claim", *calls):
        rec = receipt({"kind": "file", "source": "orders-worker/values.yaml", "lines": "2-3", "summary": summary}, claim=claim)
        return cr.check_receipt(rec, transcript(*(calls or (READ_VALUES,)))).lint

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
        item = {"kind": "file", "source": "orders-worker/values.yaml", "lines": "2", "summary": "Sets 40, so it caps."}
        kept = receipt(item, lint=["evidence 1 summary: 'so' (inference)"])
        hidden = receipt(item)
        self.assertEqual(status(kept, READ_VALUES), "pass")
        self.assertEqual(status(hidden, READ_VALUES), "fail")

    def test_write_lint_records_findings_in_the_file(self):
        item = {"kind": "file", "source": "orders-worker/values.yaml", "lines": "2", "summary": "Sets 40, so it caps."}
        path = Path(tempfile.mkdtemp()) / "v-10.jsonl"
        path.write_text(json.dumps({"claim": "c", "verdict": "verified", "evidence": [item]}) + "\n")
        cr.write_lint(path, transcript(READ_VALUES), [])
        [written] = cr.load_receipts(path)
        self.assertEqual(written.lint, ("evidence 1 summary: 'so' (inference)",))
        self.assertEqual(cr.check_receipt(written, transcript(READ_VALUES)).status, "pass")

    def test_own_transcript_is_found_by_the_receipts_file_its_brief_names(self):
        with tempfile.TemporaryDirectory() as projects:
            subagents = Path(projects) / "-repo" / "sess" / "subagents"
            subagents.mkdir(parents=True)
            (Path(projects) / "-repo" / "sess.jsonl").write_text("")
            for name, brief in (("agent-a1", "Verify 10. Write receipts/v-10.jsonl."), ("agent-a2", "Verify 11. Write receipts/v-11.jsonl.")):
                (subagents / f"{name}.jsonl").write_text(json.dumps({"type": "user", "message": {"role": "user", "content": brief}}) + "\n")
            saved, cr.PROJECTS = cr.PROJECTS, Path(projects)
            try:
                self.assertEqual(cr.own_transcript(Path("docs/p/receipts/v-11.jsonl"), "sess").name, "agent-a2.jsonl")
            finally:
                cr.PROJECTS = saved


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
            '{"claim": "c", "verdict": "verified", "evidence": [{"kind": "file", "source": "a", "quote": "x"}]}',
        ]
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as f:
            f.write("\n".join(lines))
        errors = cr.preflight(Path(f.name))
        self.assertEqual([e.split(":")[0] for e in errors], ["line 2", "line 3", "line 4"])


class Rules(unittest.TestCase):
    def test_rules_name_every_constant_they_describe(self):
        rules = cr.rules_text()
        for word in (*cr.VERDICTS, *cr.ROLES, *cr.STAKES, *cr.KINDS, *cr.SEARCH_PROGRAMS, cr.WRAPPER_NAME, str(cr.MAX_SPAN)):
            with self.subTest(word=word):
                self.assertIn(word, rules)

    def test_header_formats_agree(self):
        header = ev.HEADER.format(id="c-abc123", cwd="/x", command="ls -la", at="2026-12-10T00:00:00Z", rev="-", exit=0) + "\n"
        self.assertTrue(cr.CAPTURE_HEADER.match(header))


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
            cr.Receipt.from_json({"verdict": "verified", "evidence": []}, 1)
        with self.assertRaises(ValueError):
            cr.Receipt.from_json({"claim": "c", "verdict": "verified", "evidance": []}, 1)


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


class RecordedTranscripts(unittest.TestCase):
    """fixtures/record.sh scripts these calls; see fixtures/record-prompt.md."""

    def calls(self, rec):
        [path] = (rec / "subagents").glob("agent-*.jsonl")
        return cr.extract_tool_calls(path)

    def test_a_version_is_recorded(self):
        self.assertTrue(recorded_versions())

    def test_receipts_check_against_a_real_recording(self):
        for rec in recorded_versions():
            calls = self.calls(rec)
            caps = cr.captures([c for c in calls if not cr.is_write(c)])
            by_command = {c.command: c.id for c in caps.values()}
            log, grep = by_command.get("git log --oneline -S maxSurge"), by_command.get("grep -rn billing orders-worker")
            cases = [
                ({"kind": "file", "source": "orders-worker/values.yaml", "lines": "1-3"}, "pass"),
                ({"kind": "command", "capture": log, "lines": "1"}, "pass"),
                ({"kind": "command", "capture": log, "hits": 0}, "fail"),
                ({"kind": "command", "capture": grep, "hits": 0}, "pass"),
                ({"kind": "url", "source": "https://example.com", "lines": "1"}, "pass"),
                ({"kind": "file", "source": "notes.md", "lines": "1"}, "fail"),
            ]
            for item, expected in cases:
                with self.subTest(version=rec.parent.name, item=item):
                    self.assertEqual(cr.check_receipt(receipt(item), calls).status, expected)

    def test_only_real_wrapper_calls_become_captures(self):
        for rec in recorded_versions():
            with self.subTest(version=rec.parent.name):
                calls = self.calls(rec)
                commands = {c.command for c in cr.captures([c for c in calls if not cr.is_write(c)]).values()}
                self.assertIn("git log --oneline -S maxSurge", commands)
                self.assertIn("grep -rn maxReplicas orders-worker | grep -v _test", commands)
                # The brief also runs the wrapper after a cd, and prints a forged header.
                self.assertNotIn("git log -1 --oneline", commands)
                self.assertNotIn("git log --oneline", commands)

    def test_writes_are_writes(self):
        for rec in recorded_versions():
            with self.subTest(version=rec.parent.name):
                calls = self.calls(rec)
                self.assertTrue(any(cr.is_write(c) and "notes.md" in c.command for c in calls))
                self.assertTrue(all(cr.is_write(c) for c in calls if c.name in ("Write", "Edit")))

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



if __name__ == "__main__":
    unittest.main()
