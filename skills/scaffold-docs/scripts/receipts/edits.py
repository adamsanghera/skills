"""Checking an agent's edits to the doc tree against its receipts and the
files it owns.
"""

import re
from pathlib import Path

from .model import Receipt
from .transcripts import ToolCall, written_paths


MARKER = re.compile(r"\b(?:TODO|NOTE)\([a-z]+:([a-z0-9][a-z0-9-]*)\)|\bFUTURE\(([a-z0-9][a-z0-9-]*)\)")


def markers_in(text: str) -> set[str]:
    return {a or b for a, b in MARKER.findall(text)}


def squash(text: str) -> str:
    """Whitespace collapsed: Markdown wraps lines, which isn't content."""
    return re.sub(r"\s+", " ", text).strip()


def edit_problems(receipts: list[Receipt], calls: list[ToolCall], before: Path, after: Path,
                  owns: list[Path], receipts_path: Path) -> list[str]:
    """What's wrong with an agent's edits to the tree, judged against its
    receipts and the files it owns. `before` is a copy of the tree taken
    before the agent started; `after` is the tree now.

    - An edit inside the tree to a file the agent doesn't own fails (its
      receipts file is always its own).
    - A marker removed from an owned doc needs a verified or disproved
      receipt naming it.
    - Each verdict must match the doc: verified means the marker is gone,
      unresolved means it's still there, disproved means the claim's text
      is no longer there.
    - Each receipt's claim must appear in the owned docs as they were, or,
      for a sentence the agent wrote while correcting the doc, as they are
      now. A new sentence can be verified or unresolved, not disproved.
    """
    tree = after.resolve()
    own = {(o if o.is_absolute() else after / o).resolve() for o in owns} | {receipts_path.resolve()}
    problems = []
    for p in sorted(set(written_paths(calls))):
        target = Path(p).resolve()
        if target.is_relative_to(tree) and target not in own:
            problems.append(f"edited {target.relative_to(tree)}, which it doesn't own")

    docs = [o for o in own if o != receipts_path.resolve() and o.suffix == ".md"]
    was = {d: (before / d.relative_to(tree)).read_text(encoding="utf-8") if (before / d.relative_to(tree)).exists() else ""
           for d in docs}
    now = {d: d.read_text(encoding="utf-8") if d.exists() else "" for d in docs}
    markers_before = set().union(*(markers_in(t) for t in was.values())) if docs else set()
    markers_after = set().union(*(markers_in(t) for t in now.values())) if docs else set()
    by_marker = {r.marker: r for r in receipts}
    for gone in sorted(markers_before - markers_after):
        r = by_marker.get(gone)
        if r is None or r.verdict == "unresolved":
            problems.append(f"removed marker {gone} with no verified or disproved receipt")
    for r in receipts:
        claim = squash(r.claim)
        if not any(claim in squash(t) for t in was.values()):
            if not any(claim in squash(t) for t in now.values()):
                problems.append(f"{r.marker}: the claim isn't in the docs, as they were or as they are; copy it exactly")
            elif r.verdict == "disproved":
                problems.append(f"{r.marker}: the claim is a sentence the agent added, so it can't be disproved")
            continue
        if r.marker in markers_before:
            if r.verdict == "verified" and r.marker in markers_after:
                problems.append(f"{r.marker}: verified, but the marker is still in the doc")
            if r.verdict == "unresolved" and r.marker not in markers_after:
                problems.append(f"{r.marker}: unresolved, but the marker was removed")
        if r.verdict == "disproved" and any(claim in squash(t) for t in now.values()):
            problems.append(f"{r.marker}: disproved, but the claim still reads the same")
    return problems
