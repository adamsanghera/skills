"""The receipt format: what a receipt and each kind of evidence item may
carry, and the checks on that shape that need no transcript.
"""

import dataclasses
import json
import re
from dataclasses import dataclass, field


KINDS = ("file", "url", "command", "tool")


VERDICTS = ("verified", "disproved", "unresolved")


ROLES = ("verifier", "refuter")


STAKES = ("high", "normal")


# Past this many lines (or with no range at all) a citation is flagged by
# the lint: a huge range stands in for a bare path and leaves the reader to
# find the support. The side-by-side shows at most this many lines of one.
MAX_SPAN = 80


# What each kind of evidence item carries. hits replaces lines for a command.
REQUIRED = {"file": {"source", "summary"}, "url": {"source", "summary"},
            "command": {"capture", "summary"}, "tool": {"tool", "summary"}}


ALLOWED = {"file": {"source", "lines", "summary"}, "url": {"source", "lines", "summary"},
           "command": {"capture", "lines", "hits", "summary"}, "tool": {"tool", "args", "lines", "summary"}}


# Hints for keys v1 receipts used, by (kind, key).
REPLACED = {
    ("file", "quote"): "quote was replaced by lines: cite the line range the checker should read back",
    ("url", "quote"): "quote was replaced by lines: cite lines of the file fetch-source.py saved",
    ("command", "quote"): "quote was replaced by lines: cite lines of the capture's numbered output",
    ("command", "source"): "cite the capture scripts/evidence printed, not the command",
    ("tool", "quote"): "quote was dropped: name the call with tool and args, and lines if you need part of its result",
}


@dataclass(frozen=True)
class Evidence:
    kind: str
    source: str | None = None
    lines: str | None = None
    capture: str | None = None
    hits: int | None = None
    tool: str | None = None
    args: dict | None = None
    summary: str = ""

    @classmethod
    def from_json(cls, item: dict, lineno: int) -> "Evidence":
        v1_keys = {key for _, key in REPLACED}  # get a hint below, not "unknown"
        unknown = set(item) - {f.name for f in dataclasses.fields(cls)} - v1_keys
        if unknown:
            raise ValueError(f"line {lineno}: unknown evidence keys {sorted(unknown)}")
        kind = item.get("kind")
        if kind not in KINDS:
            raise ValueError(f"line {lineno}: evidence kind must be one of {list(KINDS)}, got {kind!r}")
        extra = sorted(set(item) - {"kind"} - ALLOWED[kind])
        if extra:
            hints = [REPLACED.get((kind, key), f"a {kind} item has no {key}") for key in extra]
            raise ValueError(f"line {lineno}: {kind} item: " + "; ".join(hints))
        missing = REQUIRED[kind] - set(item)
        if missing:
            raise ValueError(f"line {lineno}: {kind} item needs {sorted(missing)}")
        if kind == "command" and "lines" in item and "hits" in item:
            raise ValueError(f"line {lineno}: a command item gives lines, or \"hits\": 0 for a search that found nothing, not both")
        if "hits" in item and item["hits"] != 0:
            raise ValueError(f"line {lineno}: hits is only ever 0")
        if "lines" in item:
            span = parse_lines(item["lines"])
            if span is None:
                raise ValueError(f"line {lineno}: lines is \"N\" or \"N-M\", got {item['lines']!r}")
        if not str(item.get("summary", "")).strip():
            raise ValueError(f"line {lineno}: {kind} item needs a summary of the cited material")
        if "args" in item and not isinstance(item["args"], dict):
            raise ValueError(f"line {lineno}: args is an object of the tool's input fields")
        return cls(**item)

    def label(self) -> str:
        """How the side-by-side names this item."""
        where = self.source or self.capture or self.tool
        return f"{self.kind} {where}" + (f" lines {self.lines}" if self.lines else "")


@dataclass(frozen=True)
class Receipt:
    claim: str
    verdict: str
    evidence: tuple[Evidence, ...] = ()
    marker: str = "-"
    stakes: str | None = None
    role: str = "verifier"
    lint: tuple[str, ...] = ()  # the lint's findings, as --lint wrote them

    @classmethod
    def from_json(cls, data: dict, lineno: int = 0) -> "Receipt":
        unknown = set(data) - {f.name for f in dataclasses.fields(cls)}
        if unknown:
            raise ValueError(f"line {lineno}: unknown receipt keys {sorted(unknown)}")
        if not data.get("claim"):
            raise ValueError(f"line {lineno}: receipt has no claim")
        if data.get("verdict") not in VERDICTS:
            raise ValueError(f"line {lineno}: verdict must be one of {list(VERDICTS)}, got {data.get('verdict')!r}")
        if data.get("role", "verifier") not in ROLES:
            raise ValueError(f"line {lineno}: role must be one of {list(ROLES)}, got {data.get('role')!r}")
        if data.get("stakes") not in (None, *STAKES):
            raise ValueError(f"line {lineno}: stakes must be one of {list(STAKES)}, got {data.get('stakes')!r}")
        if data.get("role") == "refuter" and data.get("marker", "-") == "-":
            raise ValueError(f"line {lineno}: a refuter receipt names the marker it attacked")
        if not isinstance(data.get("lint", []), list):
            raise ValueError(f"line {lineno}: lint is the list --lint wrote")
        evidence = tuple(Evidence.from_json(e, lineno) for e in data.get("evidence") or [])
        return cls(**{**data, "evidence": evidence, "lint": tuple(data.get("lint", []))})


@dataclass(frozen=True)
class Capture:
    """One scripts/evidence run, as its header and numbered output show it."""
    id: str
    cwd: str
    command: str
    at: str
    rev: str
    exit: int
    lines: dict[int, str]


@dataclass(frozen=True)
class MethodRow:
    """One appendix row: a number as the docs state it, and the exact method
    that produced it (a scripts/evidence command or a tool call), or none."""
    id: str
    value: str
    command: str | None = None
    tool: str | None = None
    args: dict | None = None

    def describe(self) -> str:
        if self.command:
            return f"the command {self.command!r}"
        return f"{self.tool} with {json.dumps(self.args or {})}" if self.tool else "no method"


@dataclass
class Result:
    """A receipt's status, why it isn't a pass, and the checker's own copy
    of each evidence item's text, in the receipt's order."""
    status: str
    reasons: list[str] = field(default_factory=list)
    texts: list[str] = field(default_factory=list)
    access: list[str] = field(default_factory=list)
    lint: list[str] = field(default_factory=list)


def parse_lines(spec) -> tuple[int, int] | None:
    m = re.fullmatch(r"(\d+)(?:-(\d+))?", str(spec).strip())
    if not m:
        return None
    start, end = int(m.group(1)), int(m.group(2) or m.group(1))
    return (start, end) if 1 <= start <= end else None
