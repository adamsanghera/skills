"""Appendix rows and the rule that a number from them is checked by
re-running the method recorded for it.
"""

import json
import re
from pathlib import Path

from .citations import matches
from .model import Capture, CommandEvidence, JsonValue, MethodRow, Receipt, ToolEvidence
from .transcripts import ToolCall


METHOD_CELL = re.compile(r"`([^`]+)`")


# How docs cite an appendix row (templates/appendix-data-sources.md):
# (source: [2026-12-04 snapshot, call-sites](appendix-data-sources.md))
SOURCE_TAG = re.compile(r"source:\s*\[[^\]]*?,\s*([a-z0-9][a-z0-9-]*)\]")


def parse_appendix(path: Path) -> list[MethodRow]:
    """Rows of every table in the appendix whose header has ID, Value and
    Method columns. A Method cell is a backticked command, `tool: <name>
    <json args>`, or empty when nothing reproducible was recorded. A pipe
    inside a cell is written \\| , as Markdown tables require."""
    rows, cols = [], None
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip().startswith("|"):
            cols = None
            continue
        cells = [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
        if cols is None:
            names = [c.lower() for c in cells]
            cols = {n: names.index(n) for n in ("id", "value", "method")} if {"id", "value", "method"} <= set(names) else {}
            continue
        if not cols or set("".join(cells)) <= set("-: "):
            continue
        rid = cells[cols["id"]].strip("`")
        value = cells[cols["value"]].strip("`")
        m = METHOD_CELL.search(cells[cols["method"]])
        method = m.group(1).strip() if m else ""
        if method.startswith("tool:"):
            name, _, args = method[len("tool:"):].strip().partition(" ")
            parsed: JsonValue = json.loads(args) if args.strip() else {}
            if not isinstance(parsed, dict):
                raise ValueError(f"appendix row {rid}: a tool method's args are a JSON object")
            rows.append(MethodRow(rid, value, tool=name, args=parsed))
        else:
            rows.append(MethodRow(rid, value, command=method or None))
    return rows


def method_problem(receipt: Receipt, rows: list[MethodRow], calls: list[ToolCall], caps: dict[str, Capture]) -> str | None:
    """Why the receipt can't verify or disprove an appendix number, or None.

    A claim that states an appendix row's value, or cites the row by ID in
    a source tag, is checked by re-running that row's method exactly: a different query, aggregation or search
    pattern measures something else, so it can neither confirm the number
    nor refute it. A row with no recorded method can only be unresolved.
    """
    if receipt.verdict == "unresolved":
        return None
    tagged = set(SOURCE_TAG.findall(receipt.claim))
    for row in rows:
        # The tag catches the number however the doc writes it (2,360, 2360, 2.4k).
        if row.id not in tagged and not (row.value and row.value in receipt.claim):
            continue
        if not (row.command or row.tool):
            return f"appendix row {row.id} records no method, so its number ({row.value}) can only be unresolved"
        if row.command:
            ran = any(isinstance(i, CommandEvidence) and i.capture in caps and caps[i.capture].command == row.command
                      for i in receipt.evidence)
        else:
            ran = any(isinstance(i, ToolEvidence) and i.tool == row.tool and any(
                c.name == row.tool and matches(c, row.args) and matches(c, i.args) for c in calls)
                for i in receipt.evidence)
        if not ran:
            return f"re-run appendix row {row.id}'s method exactly ({row.describe()}) to check {row.value}"
    return None
