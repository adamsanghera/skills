"""Shared builders for the receipts tests: fake transcripts, captures and
receipts, and the fixtures they read."""

import importlib.machinery
import importlib.util
import json
import shlex
import sys
import tempfile
import types
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRIPTS))
from receipts.appendix import parse_appendix  # noqa: E402
from receipts.check import check_receipt  # noqa: E402
from receipts.formats import HEADER  # noqa: E402
from receipts.model import JsonObject, JsonValue, Receipt  # noqa: E402
from receipts.transcripts import extract_tool_calls  # noqa: E402


def _load(name: str, path: Path) -> types.ModuleType:
    """A script without a .py name (or with a dash in it), as a module."""
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    if spec is None:
        raise ImportError(f"can't load {path}")
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


HERE = SCRIPTS


FIXTURES = HERE / "fixtures" / "transcripts"


WRAPPER = HERE / "evidence"


fs = _load("fetch_source", HERE / "fetch-source.py")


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
    return extract_tool_calls(Path(f.name))


def capture(command, output, cid="c-aaaaaa", cwd="/repo", call=None, exit_code=0, rev="abc123def456"):
    """A Bash call of the wrapper and the result it prints. `call` overrides
    the Bash command, to forge or wrap one."""
    body = "".join(f"{n:6}\t{line}\n" for n, line in enumerate(output, 1)) or "(no output)\n"
    header = HEADER.format(id=cid, cwd=cwd, command=command, at="2026-12-10T15:04:05Z", rev=rev, exit=exit_code)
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


def receipt(*evidence: JsonObject, **fields: JsonValue) -> Receipt:
    """A receipt; evidence items get a neutral summary unless they bring one."""
    items: list[JsonValue] = [{"summary": "The cited lines.", **e} for e in evidence]
    data: JsonObject = {"marker": "m", "claim": "a claim", "verdict": "verified", "evidence": items, **fields}
    return Receipt.from_json(data)


def status(rec, *calls):
    return check_receipt(rec, transcript(*calls)).status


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
    return parse_appendix(Path(f.name))


def recorded_versions() -> list[Path]:
    return sorted(FIXTURES.glob("*/recorded"))
