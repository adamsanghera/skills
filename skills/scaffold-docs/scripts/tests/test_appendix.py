"""Tests for receipts/appendix.py."""

import unittest

from tests.helpers import READ_VALUES, appendix_rows, capture, receipt, transcript
from receipts.check import check_receipt
from receipts.model import JsonObject


class Methods(unittest.TestCase):
    """A number from the appendix is checked by re-running its method."""

    def test_parses_rows_with_commands_tools_and_none(self):
        rows = {r.id: r for r in appendix_rows()}
        self.assertEqual(set(rows), {"call-sites", "longest-txn", "peak-idle"})
        self.assertEqual(rows["call-sites"].command, "grep -rn 'Session(' python/ | wc -l")
        self.assertEqual((rows["longest-txn"].tool, rows["longest-txn"].args["aggregation"]), ("mcp__metrics__query", "max"))
        self.assertIsNone(rows["peak-idle"].command or rows["peak-idle"].tool)

    def check(self, rec, *calls):
        return check_receipt(rec, transcript(*calls), appendix_rows())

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
        args: JsonObject = {"metric": "txn.duration.max", "aggregation": "max", "range": "7d"}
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
        item: JsonObject = {"kind": "command", "capture": "c-151515", "lines": "1"}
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


if __name__ == "__main__":
    unittest.main()
