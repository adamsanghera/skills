#!/usr/bin/env python3
"""Check verification receipts against the transcript of the agent that
wrote them. No model calls. See ../SKILL.md, "Receipts".

A receipt is one JSON line per claim the agent verified or marker it
resolved:

    {"marker": "peak-overlap", "claim": "...", "verdict": "verified",
     "stakes": "high", "role": "verifier",
     "evidence": [{"kind": "file", "source": "orders-worker/values.yaml", "lines": "2-4"},
                  {"kind": "command", "capture": "c-3f9a2b", "lines": "1"}]}

Agents cite where evidence is, never copy it: the checker reads the cited
lines back out of the transcript and prints them beside the claim, so a
citation can't be mistyped or stitched together, and the lead reads the
checker's copy. Each evidence item is one of:

  file     `source` path and `lines`: a Read or Grep call of that file
           returned those lines
  url      `source` URL and `lines`: fetch-source.py saved the page, and a
           Read or Grep call of the saved file returned those lines
  command  `capture` and `lines` (or "hits": 0): a call of scripts/evidence
           printed that capture, and these lines of its numbered output
  tool     `tool`, optional `args`, optional `lines`: a call of that tool
           whose input includes `args`; the checker prints its result (or
           those lines of it, counting from 1)

No agent-typed text reaches the reader: every quote is the checker's own
copy of whole lines, so a fabricated or trimmed quote can't exist.

Bash calls count only through scripts/evidence, which numbers its output
and names the command it ran. A capture counts only when the Bash call was
the wrapper alone, unpiped and unchained, and its header names the command
the wrapper was given. Calls that write (Edit, Write, a heredoc into a
file) never count, and a file the agent wrote itself is not evidence.

"hits": 0 claims a search found nothing: the capture's command must be a
search that hides nothing, and its output empty (or 0 for a count). A
high-stakes absence needs two such searches. An unresolved receipt (the
marker stays) needs no evidence and reports as UNRESOLVED. Refuters write
receipts with "role": "refuter", one per claim they attack, and
--coverage lists high-stakes claims without one.

WebFetch returns a model's summary of the page, not its text, so a URL
fetched only by WebFetch is UNCONFIRMED, never a pass.

Output puts each claim beside the checker's copy of its evidence, for the
lead's side-by-side read. Exit 0 when every receipt passes or is
unresolved, 1 when any fails or is unconfirmed, 2 on bad input.

    check-receipts.py receipts.jsonl --agent <agentId>   # a sub-agent's
        [--appendix appendix-data-sources.md]            # numbers re-run by their method
        [--before <snapshot> --after <tree> --owns <file>...]  # its edits
    check-receipts.py receipts.jsonl --lead              # this session's
    check-receipts.py receipts.jsonl --transcript <path.jsonl>
    check-receipts.py --print-rules                      # for a brief
    check-receipts.py receipts.jsonl --preflight         # format only
    check-receipts.py --coverage receipts/               # refuter gaps
"""

import argparse
import dataclasses
import json
import os
import re
import shlex
import sys
from dataclasses import dataclass, field
from pathlib import Path

PROJECTS = Path.home() / ".claude" / "projects"
WRITE_TOOLS = {"Edit", "Write", "NotebookEdit", "MultiEdit"}
FILE_TOOLS = {"Read", "Grep"}
# Text the harness adds to a tool result; none of it is the command's output.
HARNESS_NOISE = re.compile(r"<system-reminder>.*?</system-reminder>|\(Bash completed with no output\)", re.S)
HEREDOC = re.compile(r"<<-?\s*['\"]?\w+")
REDIRECT = re.compile(r"(?<![0-9&])>>?\s*[^\s&>]|\btee\b")
REDIRECT_TARGET = re.compile(r"(?<![0-9&])>>?\s*['\"]?([^\s'\"&>]+)|\btee\s+(?:-a\s+)?['\"]?([^\s'\"]+)")
READ_LINE = re.compile(r"^\s*(\d+)\t(.*)$")
GREP_LINE = re.compile(r"^(.+?):(\d+):(.*)$")
# scripts/evidence prints this header; change both together.
CAPTURE_HEADER = re.compile(r"^capture (c-[0-9a-f]+)\ncwd (.*)\ncommand (.*)\nat (\S+)\nrev (\S+)\nexit (-?\d+)\n---\n", re.M)
WRAPPER_NAME = "evidence"
# fetch-source.py prints this; change both together.
SAVED_LINE = re.compile(r"^saved (\S+) to (\S+)", re.M)
# fetch-source.py's first line in the file it saves, as Read shows it.
SAVED_HEADER = re.compile(r"\s*1\tsource: (\S+)")
FETCH_SOURCE = "fetch-source.py"

KINDS = ("file", "url", "command", "tool")
VERDICTS = ("verified", "disproved", "unresolved")
ROLES = ("verifier", "refuter")
STAKES = ("high", "normal")
# Past this many lines (or with no range at all) a citation is flagged by
# the lint: a huge range stands in for a bare path and leaves the reader to
# find the support. The side-by-side shows at most this many lines of one.
MAX_SPAN = 80
STATUSES = ["pass", "unconfirmed", "fail"]  # best to worst, for one evidence item
# A receipt is also "unresolved" when it claims nothing (see check_receipt).
OK_STATUSES = {"pass", "unresolved"}
SEARCH_PROGRAMS = ("grep", "egrep", "fgrep", "rg", "ag", "find", "fd")
GIT_SEARCHES = ("grep",)
GIT_LOG_SEARCH = re.compile(r"\s(-S|-G|--grep)")
SQL_COUNT = re.compile(r"(?i)\bcount\s*\(")
COUNTING = re.compile(r"(?i)\bwc\s+-l\b|\bcount\s*\(|\s-c\b")
SUPPRESSION = re.compile(r">\s*/dev/null|&>|\|\|\s*(true|:)|;\s*true\b|\s(-q|--quiet|--silent|--no-messages)\b")

# What each kind of evidence item carries. hits replaces lines for a command.
REQUIRED = {"file": {"source", "summary"}, "url": {"source", "summary"},
            "command": {"capture", "summary"}, "tool": {"tool", "summary"}}
ALLOWED = {"file": {"source", "lines", "summary"}, "url": {"source", "lines", "summary"},
           "command": {"capture", "lines", "hits", "summary"}, "tool": {"tool", "args", "lines", "summary"}}

# The advisory lint. A summary describes the cited material; deduction,
# verdicts, opinion and relevance belong in the claim. Words inside quotes
# are the source's, so they aren't linted.
NEUTRALITY = {
    "inference": ("because", "so", "therefore", "thus", "hence", "which means", "implies", "meaning that"),
    "verdict": ("confirms", "proves", "shows that", "verifies", "supports", "contradicts", "disproves"),
    "evaluation": ("clearly", "obviously", "safe", "unsafe", "correct", "incorrect", "wrong", "bug", "problem"),
    "relevance": ("the claim", "as expected", "this means", "which is why", "as claimed"),
}
QUOTED = re.compile(r'"([^"\n]{2,})"|\u201c([^\u201d\n]{2,})\u201d|`([^`\n]{2,})`')
# In a claim, only quotation marks quote: the docs' Markdown uses backticks
# for names and paths, which needn't appear in the cited lines.
CLAIM_QUOTED = re.compile(r'"([^"\n]{2,})"|\u201c([^\u201d\n]{2,})\u201d')
# Hints for keys v1 receipts used, by (kind, key).
REPLACED = {
    ("file", "quote"): "quote was replaced by lines: cite the line range the checker should read back",
    ("url", "quote"): "quote was replaced by lines: cite lines of the file fetch-source.py saved",
    ("command", "quote"): "quote was replaced by lines: cite lines of the capture's numbered output",
    ("command", "source"): "cite the capture scripts/evidence printed, not the command",
    ("tool", "quote"): "quote was dropped: name the call with tool and args, and lines if you need part of its result",
}


# Data

@dataclass(frozen=True)
class ToolCall:
    """One tool call from a transcript and the text it returned. `input` is
    the tool's own JSON, whose shape differs per tool."""
    id: str
    name: str
    input: dict
    result: str = ""
    at: str = ""  # the transcript's timestamp for the call

    @property
    def command(self) -> str:
        return self.input.get("command", "") if self.name == "Bash" else ""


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


# Transcripts

def _text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = (b.get("text") or b.get("content") or "" for b in content if isinstance(b, dict))
        return "\n".join(_text(p) for p in parts)
    return ""


def extract_tool_calls(path: Path) -> list[ToolCall]:
    """Every tool call in a Claude Code transcript, each with its result.

    Only user and assistant lines count: other line types (such as
    api-request-blob) can carry a different copy of the same tool result.
    """
    uses, results = [], {}
    with open(path, encoding="utf-8") as f:
        lines = f.readlines()
    for line in lines:
        entry = json.loads(line)
        if entry.get("type") not in ("user", "assistant"):
            continue
        content = (entry.get("message") or {}).get("content")
        if not isinstance(content, list):
            continue
        for b in content:
            if b.get("type") == "tool_use":
                uses.append((b, str(entry.get("timestamp", ""))))
            elif b.get("type") == "tool_result":
                results[b.get("tool_use_id")] = _text(b.get("content"))
    return [ToolCall(b["id"], b["name"], b.get("input", {}), results.get(b["id"], ""), at) for b, at in uses]


def brief_of(path: Path) -> str:
    """The first user message of a transcript: a sub-agent's brief."""
    with open(path, encoding="utf-8") as f:
        for line in f:
            entry = json.loads(line)
            if entry.get("type") == "user":
                return _text((entry.get("message") or {}).get("content"))
    return ""


def own_transcript(receipts_path: Path, session: str) -> Path:
    """The sub-agent transcript of `session` whose brief names this receipts
    file, so an agent can lint its receipts without knowing its own ID."""
    leads = list(PROJECTS.glob(f"*/{session}.jsonl"))
    if len(leads) != 1:
        sys.exit(f"check-receipts: found {len(leads)} transcripts for session {session}")
    tail = "/".join(receipts_path.parts[-2:])
    found = [p for p in sorted((leads[0].with_suffix("") / "subagents").glob("agent-*.jsonl")) if tail in brief_of(p)]
    if len(found) != 1:
        sys.exit(f"check-receipts: {len(found)} sub-agent briefs name {tail}; pass --agent or --transcript")
    return found[0]


def is_write(call: ToolCall) -> bool:
    """Edit-style tools, and Bash heredocs whose opening line sends the body
    to a file. A heredoc fed to an interpreter (python3 - <<EOF) is a read."""
    if call.name in WRITE_TOOLS:
        return True
    for line in call.command.splitlines():
        if HEREDOC.search(line):
            return bool(REDIRECT.search(line))
    return False


def written_paths(calls: list[ToolCall]) -> list[str]:
    """Files the agent wrote: Edit-style targets, and any Bash redirect or
    tee target, so a file it authored can't be cited as evidence."""
    paths = [c.input.get("file_path", "") for c in calls if c.name in WRITE_TOOLS]
    for c in calls:
        for m in REDIRECT_TARGET.finditer(c.command):
            paths.append(m.group(1) or m.group(2))
    return [p for p in paths if p and p != "/dev/null"]


def find_transcript(session: str, agent: str | None) -> Path:
    """The lead's transcript for `session`, or its sub-agent `agent`'s.

    Claude Code keeps a session at <projects>/<slug>/<session>.jsonl and its
    sub-agents at <projects>/<slug>/<session>/subagents/agent-<id>.jsonl,
    where <id> is the agentId in the Agent tool's result.
    """
    leads = list(PROJECTS.glob(f"*/{session}.jsonl"))
    if len(leads) != 1:
        sys.exit(f"check-receipts: found {len(leads)} transcripts for session {session}")
    if agent is None:
        return leads[0]
    path = leads[0].with_suffix("") / "subagents" / f"agent-{agent}.jsonl"
    if not path.exists():
        sys.exit(f"check-receipts: no transcript at {path}")
    return path


# Checks
#
# Agents write receipts to these rules, as rules_text() states them. If you
# change how anything matches, change rules_text() to say the same.

def absence_problem(command: str) -> str | None:
    """Why `command` can't back a claim that something is absent, or None.

    Some stage of it must be a search, so that empty output means nothing
    was found: `test -f x` prints nothing whether or not x exists. A
    pipeline into grep counts, since scripts/evidence merges stderr, so an
    earlier stage's error still shows. And nothing may hide output or
    errors, or a failed search looks like an empty one.
    """
    command = command.strip()
    if SUPPRESSION.search(command):
        return f"hits: 0 can't come from a command that hides output or errors: {command!r}"
    stages = [stage.split() for stage in command.split("|")]
    if any(is_search(words, command) for words in stages):
        return None
    searches = ", ".join(SEARCH_PROGRAMS) + ", git grep, git log -S/-G/--grep, or a psql count"
    first = stages[0][0] if stages and stages[0] else ""
    return f"hits: 0 needs a search ({searches}), not {first!r}"


def is_search(words: list[str], command: str) -> bool:
    """One pipeline stage, split into words, runs a search."""
    while words and re.fullmatch(r"\w+=\S*", words[0]):
        words = words[1:]
    program = words[0] if words else ""
    if program == "git":
        rest = words[1:]
        while rest[:1] and rest[0] in ("-C", "-c"):
            rest = rest[2:]
        sub = rest[0] if rest else ""
        return sub in GIT_SEARCHES or (sub == "log" and bool(GIT_LOG_SEARCH.search(command)))
    return program in SEARCH_PROGRAMS or (program == "psql" and bool(SQL_COUNT.search(command)))


def wrapper_command(call: ToolCall) -> tuple[str, str] | None:
    """(cwd, command) a Bash call asked scripts/evidence to run, or None
    when the call isn't the wrapper alone: anything before it (a cd) or
    after it (a pipe, a chain, a redirect) changes what its output means."""
    if call.name != "Bash":
        return None
    lexer = shlex.shlex(call.command, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    try:
        tokens = list(lexer)
    except ValueError:
        return None
    if not tokens or Path(tokens[0]).name != WRAPPER_NAME:
        return None
    if any(t and all(ch in "|&;<>()" for ch in t) for t in tokens):
        return None
    args = tokens[1:]
    if args[:1] != ["--cwd"] or len(args) < 3:
        return None
    cwd, rest = args[1], args[2:]
    if rest[:1] == ["--"]:
        rest = rest[1:]
    if not rest:
        return None
    return cwd, rest[0] if len(rest) == 1 else shlex.join(rest)


def captures(calls: list[ToolCall]) -> dict[str, Capture]:
    """Every capture the transcript shows, by ID. A result counts only when
    its header names the cwd and command the wrapper was given."""
    out = {}
    for c in calls:
        asked = wrapper_command(c)
        m = CAPTURE_HEADER.search(c.result) if asked else None
        if not m or (m.group(2), m.group(3)) != asked:
            continue
        lines = {}
        for line in c.result[m.end():].splitlines():
            n = READ_LINE.match(line)
            if not n:
                break
            lines[int(n.group(1))] = n.group(2)
        out[m.group(1)] = Capture(m.group(1), m.group(2), m.group(3), m.group(4), m.group(5), int(m.group(6)), lines)
    return out


def names_path(text: str, source: str) -> bool:
    """`text` mentions every segment of the path `source`."""
    text = text.lower()
    return all(seg.lower() in text for seg in re.split(r"[\s/]+", source) if seg)


def file_lines(source: str, calls: list[ToolCall]) -> dict[int, str]:
    """The lines of file `source` that its Read and Grep calls returned."""
    out = {}
    for c in calls:
        if c.name == "Read" and names_path(c.input.get("file_path", ""), source):
            for line in HARNESS_NOISE.sub("", c.result).splitlines():
                m = READ_LINE.match(line)
                if m:
                    out[int(m.group(1))] = m.group(2)
        elif c.name == "Grep":
            for line in c.result.splitlines():
                m = GREP_LINE.match(line)
                if m and names_path(m.group(1), source):
                    out[int(m.group(2))] = m.group(3)
    return out


def same_url(a: str, b: str) -> bool:
    return a.rstrip("/") == b.rstrip("/")


def saved_copies(url: str, calls: list[ToolCall]) -> list[str]:
    """Paths of fetch-source.py copies of `url`: ones this agent saved, and
    ones it read whose first line is fetch-source's header, so a page the
    lead fetched before the fan-out counts too. (A copy the agent wrote
    itself never counts; check_item rejects it.)"""
    paths = []
    for c in calls:
        words = c.command.split()
        if words and Path(words[0]).name == FETCH_SOURCE:
            paths += [path for u, path in SAVED_LINE.findall(c.result) if same_url(u, url)]
        elif c.name == "Read" and same_url(SAVED_HEADER.match(c.result).group(1) if SAVED_HEADER.match(c.result) else "", url):
            paths.append(c.input.get("file_path", ""))
    return [p for p in paths if p]


def fetched_by_webfetch(url: str, calls: list[ToolCall]) -> bool:
    return any(c.name == "WebFetch" and same_url(c.input.get("url", ""), url) for c in calls)


def cited(lines: dict[int, str], spec: str | None) -> tuple[str | None, list[int]]:
    """The text of the cited lines, and which of them are missing. With no
    range, every line the agent saw is cited."""
    if spec is None:
        return "\n".join(lines[n] for n in sorted(lines)), []
    start, end = parse_lines(spec)
    missing = [n for n in range(start, end + 1) if n not in lines]
    return (None if missing else "\n".join(lines[n] for n in range(start, end + 1))), missing


def found_nothing(capture: Capture) -> bool:
    """The capture's output is empty, or a single 0 for a command that counts."""
    out = "\n".join(capture.lines.values()).strip()
    return not out or (out == "0" and bool(COUNTING.search(capture.command)))


def when(at: str) -> str:
    """A transcript or capture timestamp, readable, or "time unknown"."""
    m = re.match(r"(\d{4}-\d\d-\d\d)T(\d\d:\d\d)", at or "")
    return f"{m.group(1)} {m.group(2)} UTC" if m else "time unknown"


def version_of(path: str, caps: dict[str, Capture]) -> str:
    """The git commit a file was read at, from a capture run in a directory
    that holds it, or "version unknown"."""
    revs = [c.rev for c in caps.values() if c.rev != "-" and path.startswith(c.cwd.rstrip("/") + "/")]
    return f"rev {revs[-1]}" if revs else "version unknown"


def reader_of(path: str, spec: str | None, calls: list[ToolCall]) -> ToolCall | None:
    """The Read or Grep call that returned the cited lines of `path` (with
    no range, the first that returned any)."""
    if spec is None:
        return next((c for c in calls if file_lines(path, [c])), None)
    start, end = parse_lines(spec)
    for c in calls:
        got = file_lines(path, [c])
        if all(n in got for n in range(start, end + 1)):
            return c
    return None


def check_item(item: Evidence, calls: list[ToolCall], written: list[str], caps: dict[str, Capture]) -> tuple[str, str, str, str]:
    """(status, why, text, access): status is "pass", "unconfirmed" or
    "fail", text is the checker's copy of what the item cites, and access
    says how and when the agent got it, all derived from the transcript."""
    if item.kind == "command":
        cap = caps.get(item.capture)
        if cap is None:
            return "fail", f"no scripts/evidence call printed capture {item.capture}", "", ""
        access = f"scripts/evidence in {cap.cwd} at {when(cap.at)}, " + (f"rev {cap.rev}" if cap.rev != "-" else "not a git repo")
        if item.hits == 0:
            problem = absence_problem(cap.command)
            if problem:
                return "fail", problem, cap.command, access
            if found_nothing(cap):
                return "pass", "", f"$ {cap.command}\n(no output)", access
            return "fail", f"{cap.command!r} printed output, not 0 hits", cap.command, access
        text, missing = cited(cap.lines, item.lines)
        if text is None:
            return "fail", f"capture {cap.id} has no output lines {missing[:3]}", cap.command, access
        return "pass", "", f"$ {cap.command}\n{text}", access

    if item.kind == "tool":
        hits = [c for c in calls if c.name == item.tool and matches(c, item.args)]
        if not hits:
            return "fail", f"no {item.tool} call with args {item.args or {}}", "", ""
        if any(c.input != hits[-1].input for c in hits):
            return "fail", f"{len(hits)} different {item.tool} calls match args {item.args or {}}; add args that pick one", "", ""
        # Identical calls are one query run again; its latest result counts.
        access = f"{item.tool} with {json.dumps(hits[-1].input, sort_keys=True)[:200]} at {when(hits[-1].at)}"
        result = HARNESS_NOISE.sub("", hits[-1].result).strip("\n").splitlines()
        text, missing = cited(dict(enumerate(result, 1)), item.lines)
        if text is None:
            return "fail", f"the {item.tool} result has no lines {missing[:3]}", "", access
        return "pass", "", text, access

    path, fetched = item.source, ""
    if item.kind == "url":
        copies = saved_copies(item.source, calls)
        if not copies and fetched_by_webfetch(item.source, calls):
            return "unconfirmed", f"{item.source} came from WebFetch, a summary; fetch it with fetch-source.py and cite the saved file", "", "WebFetch"
        if not copies:
            return "fail", f"fetch-source.py never saved {item.source}", "", ""
        path = copies[-1]
        head = file_lines(path, calls)
        stamp = {k: v for k, v in (re.match(r"(fetched|modified): (.*)", head.get(n, "")).groups()
                                   for n in range(1, 5) if re.match(r"(fetched|modified): ", head.get(n, "")))}
        fetched = f"fetch-source.py at {when(stamp.get('fetched', ''))}, page modified {stamp.get('modified', 'unknown')}; "
    if any(names_path(w, path) for w in written):
        return "fail", f"the agent wrote {path} itself", "", ""
    lines = file_lines(path, calls)
    if not lines:
        return "fail", f"no Read or Grep call returned lines of {path}", "", fetched
    text, missing = cited(lines, item.lines)
    if text is None:
        return "fail", f"lines {missing[:3]} of {path} never appear in a Read or Grep result", "", fetched
    reader = reader_of(path, item.lines, calls)
    read = f"{reader.name} at {when(reader.at)}" if reader else "read in pieces"
    access = fetched + read + ("" if item.kind == "url" else f", {version_of(reader.input.get('file_path', path) if reader else path, caps)}")
    return "pass", "", text, access


def lint(receipt: Receipt, texts: list[str]) -> list[str]:
    """Advisory findings, in a stable order: analysis words in a summary
    (outside quotes), a citation with no line range or more than MAX_SPAN
    lines, and quoted text that isn't in the cited lines: text in
    quotation marks or backticks in a summary, and in quotation marks in the
    claim. They never fail a receipt; --lint writes them into
    it, and the lead reads them beside the evidence."""
    findings = []
    for n, (item, text) in enumerate(zip(receipt.evidence, texts), 1):
        if item.hits is None:
            span = parse_lines(item.lines) if item.lines else None
            # A tool result has no line numbers the agent saw, so a short one
            # is naturally cited whole.
            if span is None:
                if item.kind != "tool" or len(text.splitlines()) > MAX_SPAN:
                    findings.append(f"evidence {n}: no line range; cite the lines that support the claim")
            elif span[1] - span[0] + 1 > MAX_SPAN:
                findings.append(f"evidence {n}: cites {span[1] - span[0] + 1} lines; cite the lines that support the claim")
        quotes = [next(g for g in m.groups() if g) for m in QUOTED.finditer(item.summary)]
        bare = QUOTED.sub(" ", item.summary).lower()
        for kind, words in NEUTRALITY.items():
            for word in words:
                if re.search(rf"\b{re.escape(word)}\b", bare):
                    findings.append(f"evidence {n} summary: {word!r} ({kind})")
        for q in quotes:
            if q not in text:
                findings.append(f"evidence {n} summary: quote {q!r} isn't in the cited lines")
    if receipt.evidence:
        for m in CLAIM_QUOTED.finditer(receipt.claim):
            q = next(g for g in m.groups() if g)
            if not any(q in t for t in texts):
                findings.append(f"claim: quote {q!r} isn't in any cited lines")
    return findings


def check_receipt(receipt: Receipt, calls: list[ToolCall], rows: list[MethodRow] = ()) -> Result:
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
    absences = {caps[i.capture].command for i in receipt.evidence if i.hits == 0 and i.capture in caps}
    if receipt.stakes == "high" and len(absences) == 1:
        result.status = "fail"
        result.reasons.append("a high-stakes absence needs two searches with different patterns")
    problem = method_problem(receipt, list(rows), reads, caps)
    if problem:
        result.status = "fail"
        result.reasons.append(problem)
    return result


METHOD_CELL = re.compile(r"`([^`]+)`")
# How docs cite an appendix row (templates/appendix-data-sources.md):
# (source: [2026-12-04 snapshot, call-sites](appendix-data-sources.md))
SOURCE_TAG = re.compile(r"source:\s*\[[^\]]*?,\s*([a-z0-9][a-z0-9-]*)\]")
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
    - Each receipt's claim must appear in the owned docs as they were.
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
            problems.append(f"{r.marker}: the claim isn't in the docs as they were; copy it exactly")
            continue
        if r.marker in markers_before:
            if r.verdict == "verified" and r.marker in markers_after:
                problems.append(f"{r.marker}: verified, but the marker is still in the doc")
            if r.verdict == "unresolved" and r.marker not in markers_after:
                problems.append(f"{r.marker}: unresolved, but the marker was removed")
        if r.verdict == "disproved" and any(claim in squash(t) for t in now.values()):
            problems.append(f"{r.marker}: disproved, but the claim still reads the same")
    return problems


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
            rows.append(MethodRow(rid, value, tool=name, args=json.loads(args) if args.strip() else {}))
        else:
            rows.append(MethodRow(rid, value, command=method or None))
    return rows


def method_problem(receipt: Receipt, rows: list[MethodRow], calls: list[ToolCall], caps: dict[str, "Capture"]) -> str | None:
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
            ran = any(i.capture in caps and caps[i.capture].command == row.command for i in receipt.evidence)
        else:
            ran = any(i.kind == "tool" and i.tool == row.tool and any(
                c.name == row.tool and matches(c, row.args) and matches(c, i.args) for c in calls)
                for i in receipt.evidence)
        if not ran:
            return f"re-run appendix row {row.id}'s method exactly ({row.describe()}) to check {row.value}"
    return None


def matches(call: ToolCall, args: dict | None) -> bool:
    """The call's input has every one of `args`, with the same values."""
    return all(call.input.get(k) == v for k, v in (args or {}).items())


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


# Rules
#
# Agents write receipts to rules_text(), pasted into their briefs by the
# lead, so the brief can't drift from what this file checks.

def rules_text() -> str:
    """The receipt format and matching rules, for an agent's brief, naming
    the scripts by the absolute paths they're installed at."""
    searches = ", ".join(f"`{p}`" for p in SEARCH_PROGRAMS)
    here = Path(__file__).resolve().parent
    checker, wrapper, fetch = here / "check-receipts.py", here / WRAPPER_NAME, here / FETCH_SOURCE
    return f"""\
Receipts: one JSON object per line, in the receipts file your brief names.
Unknown keys are errors. Before you return, run
`{checker} --preflight <your receipts file>` and fix what it says.

Fields:
- `claim` (required): the claim exactly as the doc states it.
- `verdict` (required): {", ".join(f"`{v}`" for v in VERDICTS)}. For a
  refuter, `verified` means the claim survived your attack and `disproved`
  means it didn't.
- `marker`: the marker the receipt resolves or attacks. Required for a refuter.
- `stakes`: {" or ".join(f"`{x}`" for x in STAKES)}, copied from your brief.
- `role`: {" or ".join(f"`{x}`" for x in ROLES)} (default `verifier`). A refuter
  writes one receipt for every claim it attacks, including the ones that survive.
- `evidence`: a list of items. An `unresolved` receipt may have none: it claims
  nothing, and its marker stays.

Each evidence item is a citation: point at where the material is, and give a
`summary` of it. The checker reads the cited lines back out of your transcript
and shows them beside your claim, with how and when you accessed them.

The `summary` (required) describes the cited material, dry and neutral, the way
an abstract describes a paper. It may quote: put the source's exact words in
"double quotes" or `backticks`. It holds no analysis: no deduction ("so",
"because"), no verdict ("confirms", "proves"), no opinion ("safe", "bug"), and
nothing about why it matters to the claim. That belongs in the claim.

Before you return, run `{checker} --lint <your receipts file>`. It writes
advisory findings into each receipt: analysis words in a summary, and quoted
text that isn't in the cited lines. Fix them, or keep them if you stand by
them; the lead reads what you kept. Don't edit the lint field by hand.

Evidence items (each also has a "summary"):
- `{{"kind": "file", "source": "<path>", "lines": "330-334"}}`: you read those
  lines of that file with Read (or found them with Grep). Use the line numbers
  Read showed you.
- `{{"kind": "url", "source": "<url>", "lines": "12-15"}}`: you fetched the page
  with `{fetch} <url> --dir <the sources folder your brief names>` and read
  those lines of the file it saved.
  WebFetch is fine for skimming, but a URL you only WebFetched is UNCONFIRMED.
- `{{"kind": "command", "capture": "c-3f9a2b", "lines": "4-6"}}`: lines of a
  command's output. Run every command you may cite through the evidence
  wrapper, alone: `{wrapper} --cwd /abs/dir -- <command>`, or the same with
  `-- '<a | pipeline>'` quoted as one argument.
  It prints a capture ID and numbered output; cite those. Nothing before it
  (no `cd`), nothing after it (no pipe). Unwrapped Bash calls never count.
- `{{"kind": "command", "capture": "c-3f9a2b", "hits": 0}}`: a search found
  nothing. The command must be a search ({searches}, `git grep`,
  `git log -S/-G/--grep`, or a `psql` count) that hides nothing, and its output
  empty, or `0` for a count. A high-stakes absence needs two searches with
  different patterns.
- `{{"kind": "tool", "tool": "<tool name>", "args": {{...}}}}`: another tool's
  result (an MCP query, say). `args` are input fields that pick out exactly one
  of your calls; the checker prints its result. Add `"lines": "3-9"` (counting
  the result's lines from 1) to cite part of it.

A claim that states a number from the appendix, or cites its row in a
`(source: [..., <row id>](appendix-data-sources.md))` tag, is checked by re-running
that row's Method exactly: the same command through the wrapper, or the same tool
call. A different query, aggregation or pattern measures something else, so it
can't verify or disprove the number. If the row records no method, the verdict
is `unresolved`.

Give a line range on every citation, at most {MAX_SPAN} lines; cite two places as two
items. A citation with no range, or a longer one, is allowed but the lint flags it,
since it leaves the reader to find the support. Cite
whole lines and their context, never just the part that sounds right. Calls that
write files never count, and a file you wrote yourself is not evidence.
"""


# Report

def side_by_side(receipt: Receipt, result: Result) -> str:
    """A receipt as the lead reads it: the claim, then each piece of
    evidence as a citation (the agent's summary, how and when the material
    was accessed, and the checker's own copy of it), then any findings."""
    stakes = f"  [{receipt.stakes}]" if receipt.stakes else ""
    lines = [f"{result.status.upper():11} {receipt.marker}{stakes}  {receipt.role} {receipt.verdict}",
             f"  claim:    {receipt.claim}"]
    for item, text, access in zip(receipt.evidence, result.texts, result.access):
        lines.append(f"  evidence: {item.label()}")
        lines.append(f"  summary:  {item.summary}")
        if access:
            lines.append(f"  accessed: {access}")
        shown = text.splitlines()
        lines += [f"            | {t}" for t in shown[:MAX_SPAN]]
        if len(shown) > MAX_SPAN:
            lines.append(f"            | ({len(shown) - MAX_SPAN} more lines)")
    lines += [f"  lint:     {f}  (kept by the agent)" for f in receipt.lint]
    lines += [f"  why:      {r}" for r in result.reasons]
    return "\n".join(lines)


def write_lint(path: Path, calls: list[ToolCall], rows: list[MethodRow]) -> int:
    """Run the lint on every receipt in `path` and write its findings into
    each receipt's lint field, so the lead sees what the agent kept."""
    with open(path, encoding="utf-8") as f:
        lines = f.readlines()
    out, total = [], 0
    for lineno, line in enumerate(lines, 1):
        if not line.strip():
            continue
        data = json.loads(line)
        result = check_receipt(Receipt.from_json({**data, "lint": []}, lineno), calls, rows)
        data.pop("lint", None)
        if result.lint:
            data["lint"] = result.lint
        out.append(json.dumps(data, ensure_ascii=False) + "\n")
        for finding in result.lint:
            print(f"line {lineno} ({data.get('marker', '-')}): {finding}")
        total += len(result.lint)
    path.write_text("".join(out), encoding="utf-8")
    print(f"{total} lint findings written to {path}. Fix the summaries, or keep them: the lead sees what you kept.")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("receipts", type=Path, nargs="?")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--print-rules", action="store_true", help="print the rules for an agent's brief")
    mode.add_argument("--preflight", action="store_true", help="check the receipts file's format only")
    mode.add_argument("--lint", action="store_true",
                      help="write advisory findings into each receipt (an agent runs this on its own receipts)")
    mode.add_argument("--coverage", type=Path, metavar="DIR",
                      help="list high-stakes receipts in DIR/*.jsonl that no refuter receipt covers")
    who = ap.add_mutually_exclusive_group()
    who.add_argument("--agent", help="sub-agent id, from the Agent tool's result")
    who.add_argument("--lead", action="store_true", help="the session's own transcript")
    who.add_argument("--transcript", type=Path, help="a transcript path")
    ap.add_argument("--session", default=os.environ.get("CLAUDE_CODE_SESSION_ID"),
                    help="lead session id (default: $CLAUDE_CODE_SESSION_ID)")
    ap.add_argument("--appendix", type=Path,
                    help="the tree's appendix-data-sources.md: numbers it lists must be re-run by their method")
    ap.add_argument("--before", type=Path, help="a copy of the tree taken before the agent started")
    ap.add_argument("--after", type=Path, help="the tree now")
    ap.add_argument("--owns", type=Path, action="append", default=[],
                    help="a file the agent owns, relative to --after (repeat for each)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    if args.print_rules:
        print(rules_text(), end="")
        return 0
    if args.coverage:
        return report_coverage(args.coverage)
    if not args.receipts:
        ap.error("name a receipts file")
    if args.preflight:
        errors = preflight(args.receipts)
        print("\n".join(errors) or f"{args.receipts}: format ok")
        return 2 if errors else 0
    if not (args.agent or args.lead or args.transcript or args.lint):
        ap.error("say whose transcript to check: --agent, --lead or --transcript")
    if bool(args.before) != bool(args.after) or (args.before and not args.owns):
        ap.error("--before, --after and --owns go together")

    if args.transcript:
        transcript = args.transcript
    elif not args.session:
        ap.error("no session id: pass --session or set CLAUDE_CODE_SESSION_ID")
    elif args.lint and not (args.agent or args.lead):
        transcript = own_transcript(args.receipts, args.session)
    else:
        transcript = find_transcript(args.session, args.agent)
    try:
        receipts = load_receipts(args.receipts)
    except (ValueError, TypeError, json.JSONDecodeError) as e:
        print(f"check-receipts: {args.receipts}: {e}", file=sys.stderr)
        return 2

    calls = extract_tool_calls(transcript)
    rows = parse_appendix(args.appendix) if args.appendix else []
    if args.lint:
        return write_lint(args.receipts, calls, rows)
    results = [(r, check_receipt(r, calls, rows)) for r in receipts]
    edits = edit_problems(receipts, calls, args.before, args.after, args.owns, args.receipts) if args.before else []
    if args.json:
        print(json.dumps({"receipts": [{**dataclasses.asdict(r), **dataclasses.asdict(x)} for r, x in results],
                          "edits": edits}))
    else:
        print("\n\n".join(side_by_side(r, x) for r, x in results))
        counts = {s: sum(1 for _, x in results if x.status == s) for s in ("pass", "unresolved", "unconfirmed", "fail")}
        print(f"\n{len(results)} receipts: " + ", ".join(f"{n} {s}" for s, n in counts.items()))
        if args.before:
            print("\n".join(["", "edits:"] + [f"  FAIL  {e}" for e in edits] if edits else ["", "edits: ok"]))
    return 0 if all(x.status in OK_STATUSES for _, x in results) and not edits else 1


def report_coverage(directory: Path) -> int:
    receipts = []
    for path in sorted(directory.glob("*.jsonl")):
        try:
            receipts += load_receipts(path)
        except (ValueError, TypeError, json.JSONDecodeError) as e:
            print(f"check-receipts: {path}: {e}", file=sys.stderr)
            return 2
    missing = uncovered(receipts)
    for r in missing:
        print(f"no refuter receipt: {r.marker}  ({r.verdict}) {r.claim[:100]}")
    print(f"{len(missing)} high-stakes receipts without a refuter receipt")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
