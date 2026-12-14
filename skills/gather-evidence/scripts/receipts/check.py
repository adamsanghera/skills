"""Checking whole receipts: combining the evidence, lint and appendix
checks into one status, loading receipts files, and the format-only and
coverage checks.
"""

import json
from collections.abc import Sequence
from pathlib import Path

from .appendix import method_problem
from .citations import captures, check_item
from .lint import lint
from .model import CommandEvidence, MethodRow, Receipt, Result
from .transcripts import ToolCall, is_write, written_paths


STATUSES = ["pass", "unconfirmed", "fail"]  # best to worst, for one evidence item


# A receipt is also "unresolved" when it claims nothing (see check_receipt).
OK_STATUSES = {"pass", "unresolved"}


def check_receipt(receipt: Receipt, calls: list[ToolCall], rows: Sequence[MethodRow] = ()) -> Result:
    """Check one receipt against every call in its writer's transcript, and
    against the appendix's recorded methods when `rows` are given.

    The receipt's status is its worst item's. An unresolved receipt with no
    evidence is "unresolved", not a failure: it claims nothing, and its
    marker stays in the doc.
    """
    if not receipt.evidence:
        return Result("unresolved") if receipt.verdict == "unresolved" else Result("fail", ["no evidence"])
    written = written_paths(calls)
    reads = [c for c in calls if not is_write(c)]
    caps = captures(reads)
    result = Result("pass")
    for item in receipt.evidence:
        status, why, text, access = check_item(item, reads, written, caps)
        result.status = max(result.status, status, key=STATUSES.index)
        result.texts.append(text)
        result.access.append(access)
        if why:
            result.reasons.append(why)
    result.lint = lint(receipt, result.texts)
    if tuple(result.lint) != receipt.lint:
        result.status = "fail"
        result.reasons.append("the receipt's lint field doesn't match what --lint finds now: run --lint and keep what it writes")
    absences = {caps[i.capture].command for i in receipt.evidence
                if isinstance(i, CommandEvidence) and i.hits == 0 and i.capture in caps}
    if receipt.stakes == "high" and len(absences) == 1:
        result.status = "fail"
        result.reasons.append("a high-stakes absence needs two searches with different patterns")
    problem = method_problem(receipt, list(rows), reads, caps)
    if problem:
        result.status = "fail"
        result.reasons.append(problem)
    return result


def load_receipts(path: Path) -> list[Receipt]:
    with open(path, encoding="utf-8") as f:
        lines = f.readlines()
    return [Receipt.from_json(json.loads(line), lineno) for lineno, line in enumerate(lines, 1) if line.strip()]


def preflight(path: Path) -> list[str]:
    """Every format error in a receipts file, without reading a transcript.
    Agents run this themselves: it checks shape only, never evidence, so it
    can't be used to make a weak receipt pass."""
    errors = []
    with open(path, encoding="utf-8") as f:
        lines = f.readlines()
    for lineno, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            Receipt.from_json(json.loads(line), lineno)
        except json.JSONDecodeError as e:
            errors.append(f"line {lineno}: not one JSON object per line ({e.msg})")
        except (ValueError, TypeError) as e:
            errors.append(str(e))
    return errors


def uncovered(receipts: list[Receipt]) -> list[Receipt]:
    """High-stakes verified or disproved receipts whose marker no refuter
    receipt names. A refuter writes a receipt for every claim it attacks,
    including the ones that survive."""
    refuted = {r.marker for r in receipts if r.role == "refuter"}
    return [r for r in receipts if r.role == "verifier" and r.stakes == "high"
            and r.verdict != "unresolved" and r.marker not in refuted]
