"""Tests for scripts/evidence."""

import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.helpers import WRAPPER
from receipts.citations import captures
from receipts.transcripts import ToolCall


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
        call = ToolCall("t0", "Bash", {"command": f"{WRAPPER} --cwd {d} -- 'grep -n beta a.txt'"}, out.stdout)
        [cap] = captures([call]).values()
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
        found = [re.search(r"^capture (c-[0-9a-f]+)$", o, re.M) for o in outs]
        ids = [m.group(1) for m in found if m]
        self.assertEqual(len(ids), len(outs))
        self.assertEqual(len(set(ids)), len(ids))
        for i, o in enumerate(outs):
            self.assertEqual(re.findall(r"^\s*\d+\t(.*)$", o, re.M), [str(i)])


if __name__ == "__main__":
    unittest.main()
