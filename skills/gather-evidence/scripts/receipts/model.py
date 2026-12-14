"""The receipt format: what a receipt and each kind of evidence item may
carry, and the checks on that shape that need no transcript.

Each kind of evidence item is its own dataclass, holding exactly the
fields that kind requires, so code that resolves an item (citations.py)
never has to trust that validation filled in an optional field.
"""

import json
import re
from dataclasses import dataclass, field
from typing import ClassVar, TypeAlias

# JSON as json.loads returns it, so receipts and tool inputs are typed.
JsonValue: TypeAlias = "str | int | float | bool | None | list[JsonValue] | dict[str, JsonValue]"
JsonObject: TypeAlias = dict[str, JsonValue]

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
EVIDENCE_KEYS = {"kind"} | set().union(*ALLOWED.values())

# Hints for keys v1 receipts used, by (kind, key).
REPLACED = {
    ("file", "quote"): "quote was replaced by lines: cite the line range the checker should read back",
    ("url", "quote"): "quote was replaced by lines: cite lines of the file fetch-source.py saved",
    ("command", "quote"): "quote was replaced by lines: cite lines of the capture's numbered output",
    ("command", "source"): "cite the capture scripts/evidence printed, not the command",
    ("tool", "quote"): "quote was dropped: name the call with tool and args, and lines if you need part of its result",
}
RECEIPT_KEYS = {"claim", "verdict", "evidence", "marker", "stakes", "role", "lint"}


@dataclass(frozen=True)
class FileEvidence:
    """Lines of a file the agent read with Read or Grep."""
    source: str
    summary: str
    lines: str | None = None
    kind: ClassVar[str] = "file"

    def label(self) -> str:
        return _label(self.kind, self.source, self.lines)


@dataclass(frozen=True)
class UrlEvidence:
    """Lines of a page fetch-source.py saved, which the agent read."""
    source: str
    summary: str
    lines: str | None = None
    kind: ClassVar[str] = "url"

    def label(self) -> str:
        return _label(self.kind, self.source, self.lines)


@dataclass(frozen=True)
class CommandEvidence:
    """Lines of a scripts/evidence capture's output, or "hits": 0."""
    capture: str
    summary: str
    lines: str | None = None
    hits: int | None = None
    kind: ClassVar[str] = "command"

    def label(self) -> str:
        return _label(self.kind, self.capture, self.lines)


@dataclass(frozen=True)
class ToolEvidence:
    """Another tool's result, picked out by its name and input fields."""
    tool: str
    summary: str
    args: JsonObject | None = None
    lines: str | None = None
    kind: ClassVar[str] = "tool"

    def label(self) -> str:
        return _label(self.kind, self.tool, self.lines)


Evidence: TypeAlias = FileEvidence | UrlEvidence | CommandEvidence | ToolEvidence


def _label(kind: str, where: str, lines: str | None) -> str:
    """How the side-by-side names an item."""
    return f"{kind} {where}" + (f" lines {lines}" if lines else "")


def _text(item: JsonObject, key: str, lineno: int) -> str:
    value = item[key]
    if not isinstance(value, str):
        raise ValueError(f"line {lineno}: {key} must be a string, got {value!r}")
    return value


def _optional_text(item: JsonObject, key: str, lineno: int) -> str | None:
    return _text(item, key, lineno) if key in item else None


def parse_evidence(item: JsonValue, lineno: int) -> Evidence:
    """One evidence item from a receipt's JSON, validated."""
    if not isinstance(item, dict):
        raise ValueError(f"line {lineno}: each evidence item is an object")
    v1_keys = {key for _, key in REPLACED}  # get a hint below, not "unknown"
    unknown = set(item) - EVIDENCE_KEYS - v1_keys
    if unknown:
        raise ValueError(f"line {lineno}: unknown evidence keys {sorted(unknown)}")
    kind = item.get("kind")
    if not isinstance(kind, str) or kind not in KINDS:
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
    lines = _optional_text(item, "lines", lineno)
    if lines is not None and parse_lines(lines) is None:
        raise ValueError(f"line {lineno}: lines is \"N\" or \"N-M\", got {lines!r}")
    summary = _text(item, "summary", lineno)
    if not summary.strip():
        raise ValueError(f"line {lineno}: {kind} item needs a summary of the cited material")
    if kind == "file":
        return FileEvidence(_text(item, "source", lineno), summary, lines)
    if kind == "url":
        return UrlEvidence(_text(item, "source", lineno), summary, lines)
    if kind == "command":
        return CommandEvidence(_text(item, "capture", lineno), summary, lines, 0 if "hits" in item else None)
    args = item.get("args")
    if args is not None and not isinstance(args, dict):
        raise ValueError(f"line {lineno}: args is an object of the tool's input fields")
    return ToolEvidence(_text(item, "tool", lineno), summary, args, lines)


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
    def from_json(cls, data: JsonValue, lineno: int = 0) -> "Receipt":
        if not isinstance(data, dict):
            raise ValueError(f"line {lineno}: a receipt is a JSON object")
        unknown = set(data) - RECEIPT_KEYS
        if unknown:
            raise ValueError(f"line {lineno}: unknown receipt keys {sorted(unknown)}")
        claim = data.get("claim")
        if not isinstance(claim, str) or not claim:
            raise ValueError(f"line {lineno}: receipt has no claim")
        verdict = data.get("verdict")
        if not isinstance(verdict, str) or verdict not in VERDICTS:
            raise ValueError(f"line {lineno}: verdict must be one of {list(VERDICTS)}, got {verdict!r}")
        role = data.get("role", "verifier")
        if not isinstance(role, str) or role not in ROLES:
            raise ValueError(f"line {lineno}: role must be one of {list(ROLES)}, got {role!r}")
        stakes = data.get("stakes")
        if stakes is not None and (not isinstance(stakes, str) or stakes not in STAKES):
            raise ValueError(f"line {lineno}: stakes must be one of {list(STAKES)}, got {stakes!r}")
        marker = data.get("marker", "-")
        if not isinstance(marker, str):
            raise ValueError(f"line {lineno}: marker must be a string, got {marker!r}")
        if role == "refuter" and marker == "-":
            raise ValueError(f"line {lineno}: a refuter receipt names the marker it attacked")
        lint = data.get("lint", [])
        if not isinstance(lint, list) or not all(isinstance(f, str) for f in lint):
            raise ValueError(f"line {lineno}: lint is the list --lint wrote")
        items = data.get("evidence") or []
        if not isinstance(items, list):
            raise ValueError(f"line {lineno}: evidence is a list of items")
        evidence = tuple(parse_evidence(e, lineno) for e in items)
        return cls(claim, verdict, evidence, marker, stakes, role, tuple(str(f) for f in lint))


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
    args: JsonObject | None = None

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


def parse_lines(spec: str) -> tuple[int, int] | None:
    """(first, last) of an "N" or "N-M" line range, or None if malformed."""
    m = re.fullmatch(r"(\d+)(?:-(\d+))?", spec.strip())
    if not m:
        return None
    start, end = int(m.group(1)), int(m.group(2) or m.group(1))
    return (start, end) if 1 <= start <= end else None
