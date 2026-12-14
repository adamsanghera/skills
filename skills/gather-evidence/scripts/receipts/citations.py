"""Resolving one evidence item against a transcript: finding the call it
cites, copying the cited lines out of that call's result, and saying how
and when the agent got them.

Agents write receipts to these rules, as report.rules_text() states them.
If you change how anything matches, change rules_text() to say the same.
"""

import json
import re
import shlex
from pathlib import Path

from .absence import absence_problem, found_nothing
from .formats import CAPTURE_HEADER, FETCH_SOURCE, SAVED_HEADER, SAVED_LINE, WRAPPER_NAME
from .model import Capture, CommandEvidence, Evidence, FileEvidence, JsonObject, ToolEvidence, UrlEvidence, parse_lines
from .transcripts import HARNESS_NOISE, ToolCall


FILE_TOOLS = {"Read", "Grep"}


READ_LINE = re.compile(r"^\s*(\d+)\t(.*)$")


GREP_LINE = re.compile(r"^(.+?):(\d+):(.*)$")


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
    """Every capture the transcript shows, by ID, from Bash calls that were
    the wrapper alone.

    The header, not the call's text, says what ran: the shell expands
    $(...) and $VAR in a double-quoted command before the wrapper sees it,
    so the two can differ honestly. The header can't be forged from
    inside: the wrapper numbers every line a command prints, so the only
    unnumbered header in its result is its own.
    """
    out: dict[str, Capture] = {}
    for c in calls:
        m = CAPTURE_HEADER.search(c.result) if wrapper_command(c) else None
        if not m:
            continue
        lines: dict[int, str] = {}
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
    out: dict[int, str] = {}
    for c in calls:
        if c.name == "Read" and names_path(c.text("file_path"), source):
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
    paths: list[str] = []
    for c in calls:
        words = c.command.split()
        if words and Path(words[0]).name == FETCH_SOURCE:
            paths += [path for u, path in SAVED_LINE.findall(c.result) if same_url(u, url)]
        elif c.name == "Read" and (header := SAVED_HEADER.match(c.result)) and same_url(header.group(1), url):
            paths.append(c.text("file_path"))
    return [p for p in paths if p]


def fetched_by_webfetch(url: str, calls: list[ToolCall]) -> bool:
    return any(c.name == "WebFetch" and same_url(c.text("url"), url) for c in calls)


def cited(lines: dict[int, str], spec: str | None) -> tuple[str | None, list[int]]:
    """The text of the cited lines, and which of them are missing. With no
    range, every line the agent saw is cited."""
    if spec is None:
        return "\n".join(lines[n] for n in sorted(lines)), []
    span = parse_lines(spec)
    if span is None:  # parse_evidence rejects these; kept so the types say so
        return None, []
    start, end = span
    missing = [n for n in range(start, end + 1) if n not in lines]
    return (None if missing else "\n".join(lines[n] for n in range(start, end + 1))), missing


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
    span = parse_lines(spec) if spec is not None else None
    if span is None:
        return next((c for c in calls if file_lines(path, [c])), None)
    start, end = span
    for c in calls:
        got = file_lines(path, [c])
        if all(n in got for n in range(start, end + 1)):
            return c
    return None


def check_item(item: Evidence, calls: list[ToolCall], written: list[str], caps: dict[str, Capture]) -> tuple[str, str, str, str]:
    """(status, why, text, access): status is "pass", "unconfirmed" or
    "fail", text is the checker's copy of what the item cites, and access
    says how and when the agent got it, all derived from the transcript."""
    if isinstance(item, CommandEvidence):
        return check_command(item, caps)
    if isinstance(item, ToolEvidence):
        return check_tool(item, calls)
    return check_file_or_page(item, calls, written, caps)


def check_command(item: CommandEvidence, caps: dict[str, Capture]) -> tuple[str, str, str, str]:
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


def check_tool(item: ToolEvidence, calls: list[ToolCall]) -> tuple[str, str, str, str]:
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


def fetch_stamp(lines: dict[int, str]) -> dict[str, str]:
    """The fetched: and modified: values from a saved page's header lines."""
    stamp = {}
    for n in range(1, 5):
        m = re.match(r"(fetched|modified): (.*)", lines.get(n, ""))
        if m:
            stamp[m.group(1)] = m.group(2)
    return stamp


def check_file_or_page(item: FileEvidence | UrlEvidence, calls: list[ToolCall], written: list[str],
                       caps: dict[str, Capture]) -> tuple[str, str, str, str]:
    path, fetched = item.source, ""
    if isinstance(item, UrlEvidence):
        copies = saved_copies(item.source, calls)
        if not copies and fetched_by_webfetch(item.source, calls):
            return "unconfirmed", f"{item.source} came from WebFetch, a summary; fetch it with fetch-source.py and cite the saved file", "", "WebFetch"
        if not copies:
            return "fail", f"fetch-source.py never saved {item.source}", "", ""
        path = copies[-1]
        stamp = fetch_stamp(file_lines(path, calls))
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
    if isinstance(item, UrlEvidence):
        return "pass", "", text, fetched + read
    version = version_of((reader.text("file_path") if reader else "") or path, caps)
    return "pass", "", text, f"{read}, {version}"


def matches(call: ToolCall, args: JsonObject | None) -> bool:
    """The call's input has every one of `args`, with the same values."""
    return all(call.input.get(k) == v for k, v in (args or {}).items())
