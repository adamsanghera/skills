#!/usr/bin/env python3
"""Find inline markers spelled outside the forms ../SKILL.md defines.

A drifted spelling such as NOTE(investigate:x) or TODO(unverified:x) is
invisible to a grep for the real forms, so an open marker can survive a
"no open markers" check. This lists every TODO/NOTE/FUTURE marker whose
type isn't one of the defined ones, plus a count of open markers.

Exit 0 when every marker is well formed, 1 when any isn't.

    lint-markers.py docs/{project}
"""

import re
import sys
from pathlib import Path

# If you add a marker type to SKILL.md's Inline Markers table, add it here.
TYPES = {
    "TODO": {"author", "investigate"},
    "NOTE": {"unverified", "boundary", "simplification"},
}
OPEN = {("TODO", "author"), ("TODO", "investigate"), ("NOTE", "unverified")}
# "*" and "…" stand for any id when prose talks about a marker type.
ID = r"(?:[a-z0-9][a-z0-9-]*|\*|…)"
ANY_MARKER = re.compile(r"\b(TODO|NOTE|FUTURE)\(([^)]*)\)")
TYPED = re.compile(rf"^([a-z]+):{ID}$")
FUTURE_ID = re.compile(rf"^{ID}$")


def problem(word: str, body: str) -> str | None:
    """Why `word(body)` isn't a defined marker, or None if it is."""
    if word == "FUTURE":
        return None if FUTURE_ID.match(body) else "FUTURE takes a bare kebab-case id"
    m = TYPED.match(body)
    if not m:
        return f"{word} needs type:kebab-case-id"
    if m.group(1) not in TYPES[word]:
        return f"{word} has no type {m.group(1)!r}; use one of {sorted(TYPES[word])}"
    return None


def main() -> int:
    roots = [Path(a) for a in sys.argv[1:]] or [Path(".")]
    files = [p for r in roots for p in ([r] if r.is_file() else sorted(r.rglob("*.md")))]
    bad = n_open = 0
    for path in files:
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for m in ANY_MARKER.finditer(line):
                word, body = m.groups()
                why = problem(word, body)
                if why:
                    bad += 1
                    print(f"{path}:{lineno}: {m.group(0)}: {why}")
                elif word != "FUTURE" and (word, body.split(":")[0]) in OPEN:
                    n_open += 1
    print(f"{n_open} open markers, {bad} misspelled", file=sys.stderr)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
