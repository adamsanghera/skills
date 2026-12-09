"""Tests for ctl, run end to end against the Acme example adapter in a throwaway repo.

    python3 -I skills/close-the-loop/scripts/test_ctl.py
"""

import importlib.machinery
import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

HERE = Path(__file__).parent
CTL = HERE / "ctl"
ACME = HERE.parent / "examples" / "acme"
_loader = importlib.machinery.SourceFileLoader("ctl", str(CTL))
_spec = importlib.util.spec_from_loader("ctl", _loader)
ctl = importlib.util.module_from_spec(_spec)
_loader.exec_module(ctl)

ROLLOUT = textwrap.dedent("""\
    #!/bin/sh
    case "$1" in
      describe) echo "create write create <template>"; echo "check read check <template>"; echo "noisy read noisy" ;;
      create) echo "created https://dash.example.com/n/1" ;;
      check) echo "healthy"; exit 0 ;;
      noisy) seq 1 100 ;;
    esac
""")


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


class NormalizeOriginTest(unittest.TestCase):
    def test_forms(self):
        for url in ("git@github.com:acme/app.git", "https://github.com/acme/app.git",
                    "https://github.com/acme/app", "ssh://git@github.com/acme/app.git\n"):
            self.assertEqual(ctl.normalize_origin(url), "github.com/acme/app", url)


class CtlTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.home = self.tmp / "home"
        shutil.copytree(ACME, self.home / "acme")
        shutil.copy(ACME / "registry.toml", self.home / "registry.toml")
        rollout = self.home / "acme" / "rollout"
        rollout.write_text(ROLLOUT)
        rollout.chmod(0o755)

        self.repo = self.tmp / "app"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "remote", "add", "origin", "git@github.com:acme/app.git")
        git(self.repo, "-c", "user.email=a@example.com", "-c", "user.name=a", "commit", "-q", "--allow-empty", "-m", "one")
        self.old = git(self.repo, "rev-parse", "HEAD")
        git(self.repo, "-c", "user.email=a@example.com", "-c", "user.name=a", "commit", "-q", "--allow-empty", "-m", "two")
        self.new = git(self.repo, "rev-parse", "HEAD")

        self.releases = self.tmp / "releases.json"
        self.releases.write_text(json.dumps([
            {"service": "billing-api", "commit": self.new},
            {"service": "web", "commit": self.old},
        ]))

    def ctl(self, *args: str) -> tuple[int, str]:
        env = {**os.environ, "CLOSE_THE_LOOP_HOME": str(self.home), "ACME_RELEASES_JSON": str(self.releases)}
        r = subprocess.run([str(CTL), *args], cwd=self.repo, capture_output=True, text=True, env=env)
        return r.returncode, r.stdout + r.stderr

    def test_which_names_the_matching_folder(self):
        code, out = self.ctl("which")
        self.assertEqual(code, 0)
        self.assertIn("github.com/acme/app -> ", out)
        self.assertIn("build, deploys, flags, rollout", out)

    def test_no_matching_entry(self):
        git(self.repo, "remote", "set-url", "origin", "git@github.com:other/app.git")
        code, out = self.ctl("which")
        self.assertNotEqual(code, 0)
        self.assertIn("no adapter", out)

    def test_doctor_lists_subcommands_and_notes(self):
        code, out = self.ctl("doctor")
        self.assertEqual(code, 0, out)
        self.assertIn("deploys: contains (read), latest (read); notes", out)
        self.assertIn("flags: get (read), set (human); no notes", out)

    def test_contains_when_deployed(self):
        code, out = self.ctl("deploys", "contains", self.old)
        self.assertEqual(code, 0, out)
        self.assertTrue(out.startswith("contains 2/2 missing 0 unknown 0"), out)

    def test_contains_names_the_services_missing_it(self):
        code, out = self.ctl("deploys", "contains", self.new)
        self.assertEqual(code, 1, out)
        self.assertIn("missing: web", out)

    def test_contains_scoped_to_one_service(self):
        code, out = self.ctl("deploys", "contains", self.new, "--service", "billing-api")
        self.assertEqual(code, 0, out)
        self.assertTrue(out.startswith("contains 1/1"), out)

    def test_unreadable_source_is_unknown_not_no(self):
        self.releases.unlink()
        code, out = self.ctl("deploys", "contains", self.new)
        self.assertEqual(code, 3, out)
        self.assertIn("unknown", out)

    def test_write_needs_yes(self):
        code, out = self.ctl("rollout", "create", "release")
        self.assertEqual(code, 4)
        self.assertIn("Ask the user, then rerun with --yes", out)
        self.assertNotIn("created", out)

        code, out = self.ctl("rollout", "create", "release", "--yes")
        self.assertEqual(code, 0)
        self.assertIn("created https://dash.example.com/n/1", out)

    def test_human_step_passes_through(self):
        code, out = self.ctl("flags", "set", "new_checkout", "true")
        self.assertEqual(code, 4)
        self.assertIn("Acme admin console", out)

    def test_delegate_prints_the_tool_and_its_arguments(self):
        code, out = self.ctl("flags", "get", "new_checkout")
        self.assertEqual(code, 5)
        first = out.splitlines()[0].split()
        self.assertEqual(first[:3], ["delegate", "mcp", "acme-db__query"])
        self.assertIn("WHERE key = 'new_checkout'", json.loads(Path(first[3]).read_text())["sql"])

    def test_rejects_a_key_that_could_inject_sql(self):
        code, _ = self.ctl("flags", "get", "x'; DROP TABLE feature_flag; --")
        self.assertEqual(code, 2)

    def test_long_output_is_cut(self):
        code, out = self.ctl("rollout", "noisy")
        self.assertEqual(len(out.splitlines()), ctl.MAX_LINES + 1)
        self.assertIn("60 more lines (pass --all", out)

    def test_unknown_subcommand_lists_the_real_ones(self):
        code, out = self.ctl("deploys", "status")
        self.assertEqual(code, 2)
        self.assertIn("contains (read), latest (read)", out)

    def test_wait_stops_at_the_first_yes(self):
        code, out = self.ctl("wait", "--interval", "1", "--timeout", "5", "deploys", "contains", self.old)
        self.assertEqual(code, 0, out)
        self.assertIn("ctl wait: done after", out)
        self.assertIn("1 polls", out)

    def test_wait_times_out_while_not_yet(self):
        code, out = self.ctl("wait", "--interval", "1", "--timeout", "2", "deploys", "contains", self.new)
        self.assertEqual(code, 1, out)
        self.assertIn("ctl wait: timed out", out)
        self.assertEqual(out.count("missing: web"), 1)


if __name__ == "__main__":
    unittest.main()
