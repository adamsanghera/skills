#!/usr/bin/env python3
"""Check verification receipts against the transcript of the agent that
wrote them. No model calls. See ../SKILL.md, "Receipts".

A receipt is one JSON line per claim the agent verified or marker it
resolved:

    {"marker": "peak-overlap", "claim": "...", "verdict": "verified",
     "stakes": "high", "role": "verifier",
     "evidence": [{"kind": "file", "source": "orders-worker/values.yaml",
                   "quote": "maxReplicas: 40"}]}

Each evidence item names a source and quotes what it returned:

  file     a Read or Grep call, or a marked Bash call, whose input
           contains every segment of the path
  url      fetch-source.py saved it to a file; the quote must come from a
           call that read or searched that file
  command  a Bash call that is exactly EVIDENCE_PREFIX + the command
  quote    required; appears verbatim (same case, same whitespace) in
           the result of a call that matched the item's source
  hits     instead of a quote, for a search that found nothing: 0. The
           command must be a search that hides nothing, and its result
           empty (or 0 for a count). A high-stakes absence needs two.

An unresolved receipt (the marker stays) needs no evidence and reports
as UNRESOLVED. Refuters write receipts with "role": "refuter", one per
claim they attack, and --coverage lists high-stakes claims without one.

Quotes are required because a bare path only shows the agent touched a
file (an `ls` names it), not that the file says what the claim needs.
Quotes are for the checker, not a person, so copy the text exactly as
the file holds it. Read's line-number prefixes are the one thing removed
before matching; they are Read's, not the file's.

Bash calls count only when marked: the agent starts any command it will
cite with "EVIDENCE=1 ". The assignment does nothing at runtime; it lets
the checker match commands exactly and ignore every unmarked Bash call,
such as a script that writes notes. Calls that write (Edit, Write, a
Bash heredoc into a file) never count, marked or not. Agents copy
their evidence into notes, so counting writes would let a receipt verify
itself. A receipt with no evidence fails: there is nothing to check.

WebFetch returns a model's summary of the page, not its text, so a URL
cited from a WebFetch is UNCONFIRMED, never a pass: fetch it again with
fetch-source.py.

Output puts each claim beside its evidence, for the lead's side-by-side
read. Exit 0 when every receipt passes or is unresolved, 1 when any fails
or is unconfirmed, 2 on bad input.

    check-receipts.py receipts.jsonl --agent <agentId>   # a sub-agent's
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
import sys
from dataclasses import dataclass
from pathlib import Path

PROJECTS = Path.home() / ".claude" / "projects"
WRITE_TOOLS = {"Edit", "Write", "NotebookEdit", "MultiEdit"}
READ_LINE_NUMBER = re.compile(r"^\s*\d+\t", re.M)
# Text the harness adds to a tool result; none of it is the command's output.
HARNESS_NOISE = re.compile(r"<system-reminder>.*?</system-reminder>|\(Bash completed with no output\)", re.S)
HEREDOC = re.compile(r"<<-?\s*['\"]?\w+")
REDIRECT = re.compile(r"(?<![0-9&])>>?\s*[^\s&>]|\btee\b")
EVIDENCE_PREFIX = "EVIDENCE=1 "
FILE_TOOLS = {"Read", "Grep"}
# fetch-source.py prints this; change both together.
SAVED_LINE = re.compile(r"^saved (\S+) to (\S+)", re.M)
KINDS = {"file", "url", "command"}
VERDICTS = ("verified", "disproved", "unresolved")
ROLES = ("verifier", "refuter")
STAKES = ("high", "normal")
STATUSES = ["pass", "unconfirmed", "fail"]  # best to worst, for one evidence item
# A receipt is also "unresolved" when it claims nothing (see check_receipt).
OK_STATUSES = {"pass", "unresolved"}
SEARCH_PROGRAMS = ("grep", "egrep", "fgrep", "rg", "ag", "find", "fd")
GIT_SEARCHES = ("grep",)
GIT_LOG_SEARCH = re.compile(r"\s(-S|-G|--grep)")
SQL_COUNT = re.compile(r"(?i)\bcount\s*\(")
COUNTING = re.compile(r"(?i)\bwc\s+-l\b|\bcount\s*\(|\s-c\b")
SUPPRESSION = re.compile(r">\s*/dev/null|&>|\|\|\s*(true|:)|;\s*true\b|\s(-q|--quiet|--silent|--no-messages)\b")


# Data

@dataclass(frozen=True)
class ToolCall:
    """One tool call from a transcript and the text it returned. `input` is
    the tool's own JSON, whose shape differs per tool."""
    id: str
    name: str
    input: dict
    result: str = ""

    @property
    def command(self) -> str:
        return self.input.get("command", "") if self.name == "Bash" else ""


@dataclass(frozen=True)
class Evidence:
    kind: str
    source: str
    quote: str | None = None
    hits: int | None = None

    @classmethod
    def from_json(cls, item: dict, lineno: int) -> "Evidence":
        unknown = set(item) - {f.name for f in dataclasses.fields(cls)}
        if unknown:
            raise ValueError(f"line {lineno}: unknown evidence keys {sorted(unknown)}")
        if item.get("kind") not in KINDS:
            raise ValueError(f"line {lineno}: evidence kind must be one of {sorted(KINDS)}, got {item.get('kind')!r}")
        if not item.get("source"):
            raise ValueError(f"line {lineno}: evidence item has no source")
        if "hits" in item and (item["kind"] != "command" or item["hits"] != 0 or item.get("quote")):
            raise ValueError(f"line {lineno}: hits is for a command that found nothing: 0, with no quote")
        if item.get("hits") == 0:
            problem = absence_problem(item["source"])
            if problem:
                raise ValueError(f"line {lineno}: {problem}")
        return cls(**item)


@dataclass(frozen=True)
class Receipt:
    claim: str
    verdict: str
    evidence: tuple[Evidence, ...] = ()
    marker: str = "-"
    stakes: str | None = None
    role: str = "verifier"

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
        evidence = tuple(Evidence.from_json(e, lineno) for e in data.get("evidence") or [])
        return cls(**{**data, "evidence": evidence})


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
                uses.append(b)
            elif b.get("type") == "tool_result":
                results[b.get("tool_use_id")] = _text(b.get("content"))
    return [ToolCall(b["id"], b["name"], b.get("input", {}), results.get(b["id"], "")) for b in uses]


def is_write(call: ToolCall) -> bool:
    """Edit-style tools, and Bash heredocs whose opening line sends the body
    to a file. A heredoc fed to an interpreter (python3 - <<EOF) is a read."""
    if call.name in WRITE_TOOLS:
        return True
    for line in call.command.splitlines():
        if HEREDOC.search(line):
            return bool(REDIRECT.search(line))
    return False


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

def evidence_command(call: ToolCall) -> str | None:
    """The command a marked Bash call ran, without its marker, or None."""
    command = call.command.strip()
    return command[len(EVIDENCE_PREFIX):].strip() if command.startswith(EVIDENCE_PREFIX) else None


def names_path(call: ToolCall, source: str) -> bool:
    """A Read or Grep call, or a marked Bash call, mentions every segment
    of the path `source`."""
    if call.name in FILE_TOOLS:
        haystack = json.dumps(call.input)
    else:
        haystack = evidence_command(call)
        if haystack is None:
            return False
    haystack = haystack.lower()
    return all(seg.lower() in haystack for seg in re.split(r"[\s/]+", source) if seg)


def absence_problem(command: str) -> str | None:
    """Why `command` can't back a claim that something is absent, or None.

    Some stage of it must be a search, so that empty output means nothing
    was found: `test -f x` prints nothing whether or not x exists. A
    pipeline into grep counts, since the Bash tool keeps stderr, so an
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


def found_nothing(call: ToolCall, command: str) -> bool:
    """The call's output is empty, or a single 0 for a command that counts."""
    out = result_text(call).strip()
    return not out or (out == "0" and bool(COUNTING.search(command)))


def matches_source(item: Evidence, call: ToolCall) -> bool:
    if item.kind == "file":
        return names_path(call, item.source)
    return evidence_command(call) == item.source.strip()


def result_text(call: ToolCall) -> str:
    """A call's result as the tool printed it: no harness notes, and no
    line-number prefixes on a Read."""
    text = HARNESS_NOISE.sub("", call.result)
    return READ_LINE_NUMBER.sub("", text) if call.name == "Read" else text


def same_url(a: str, b: str) -> bool:
    return a.rstrip("/") == b.rstrip("/")


def saved_copies(url: str, calls: list[ToolCall]) -> list[str]:
    """Paths fetch-source.py saved `url` to, from its printed result."""
    return [path for c in calls if "fetch-source" in c.command
            for u, path in SAVED_LINE.findall(c.result) if same_url(u, url)]


def fetched_by_webfetch(url: str, calls: list[ToolCall]) -> bool:
    return any(c.name == "WebFetch" and same_url(c.input.get("url", ""), url) for c in calls)


def readers_of(paths: list[str], calls: list[ToolCall]) -> list[ToolCall]:
    """Read, Grep and marked Bash calls that name a saved copy."""
    return [c for c in calls if any(names_path(c, p) for p in paths)]


def check_item(item: Evidence, calls: list[ToolCall], require_quotes: bool = True) -> tuple[str, str]:
    """("pass" | "fail" | "unconfirmed", why). require_quotes=False lets an
    item with neither quote nor hits pass on its source alone."""
    if item.kind == "url":
        copies = saved_copies(item.source, calls)
        if not copies and fetched_by_webfetch(item.source, calls):
            return "unconfirmed", f"{item.source} came from WebFetch, a summary; fetch it with fetch-source.py and quote the saved file"
        if not copies:
            return "fail", f"fetch-source.py never saved {item.source}"
        hits = readers_of(copies, calls)
        if not hits:
            return "fail", f"no call read the saved copy of {item.source}"
    else:
        hits = [c for c in calls if matches_source(item, c)]
        if not hits:
            return "fail", f"no {item.kind} call matches {item.source!r}"
    if item.hits == 0:
        if any(found_nothing(c, item.source) for c in hits):
            return "pass", ""
        return "fail", f"{item.source!r} returned output, not 0 hits"
    if not item.quote:
        if require_quotes:
            return "fail", f"no quote from {item.source!r}: quote the lines the claim rests on"
        return "pass", ""
    if any(item.quote in result_text(c) for c in hits):
        return "pass", ""
    return "fail", f"quote not in any result from {item.source!r}"


def check_receipt(receipt: Receipt, calls: list[ToolCall], require_quotes: bool = True) -> tuple[str, list[str]]:
    """The receipt's status (its worst item's) and the reasons for it.

    An unresolved receipt with no evidence is "unresolved", not a failure:
    it claims nothing, and its marker stays in the doc.
    """
    if not receipt.evidence:
        if receipt.verdict == "unresolved":
            return "unresolved", []
        return "fail", ["no evidence"]
    absences = {i.source.strip() for i in receipt.evidence if i.hits == 0}
    if receipt.stakes == "high" and len(absences) == 1:
        return "fail", ["a high-stakes absence needs two searches with different patterns"]
    status, reasons = "pass", []
    for item in receipt.evidence:
        s, why = check_item(item, calls, require_quotes)
        status = max(status, s, key=STATUSES.index)
        if why:
            reasons.append(why)
    return status, reasons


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
# lead, so the brief can't drift from what this file checks. If you change
# how anything matches, change rules_text() in the same commit.

def rules_text() -> str:
    """The receipt format and matching rules, for an agent's brief."""
    searches = ", ".join(f"`{p}`" for p in SEARCH_PROGRAMS)
    return f"""\
Receipts: one JSON object per line, in the receipts file your brief names.
Unknown keys are errors. Before you return, run
`check-receipts.py --preflight <your receipts file>` and fix what it says.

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

Each evidence item has `kind` ({", ".join(f"`{k}`" for k in sorted(KINDS))}), `source`, and
either a `quote` or `"hits": 0`.

How the checker matches (these are all it checks):
- Mark every Bash command you may cite: start it with `{EVIDENCE_PREFIX}`. Put the
  marker first, use absolute paths instead of `cd`, and run one command per call.
  The checker ignores every unmarked Bash call. Read and Grep need no marker.
- A `command` item matches a marked call whose command, after the marker, is
  exactly the cited `source`, character for character.
- A `file` item matches a Read or Grep call, or a marked Bash call, whose input
  contains every segment of the path (split on `/` and spaces, case ignored).
- A `url` item matches only through `fetch-source.py`: cite the page's URL, then
  quote from a call that read or searched the file it saved. WebFetch returns a
  summary, so a URL cited from WebFetch is UNCONFIRMED.
- A `quote` must appear verbatim in the output of a call that matched: same case,
  whitespace and punctuation. Don't fix typos, re-indent, join lines or write
  `...`. To quote two places, give two items. Only Read's line-number prefix is
  removed before matching. Quote whole lines and their context, never just the
  fragment that sounds right.
- `"hits": 0` claims a search found nothing. The command must be a search
  ({searches}, `git grep`, `git log -S/-G/--grep`, or a `psql` count) that hides
  nothing (no `>/dev/null`, `2>/dev/null`, `|| true`, `-q`). Its output must be
  empty, or `0` for a count. A high-stakes absence needs two searches with
  different patterns.
- Calls that write files never match: Edit, Write, or a heredoc into a file.
  Writing evidence into notes doesn't verify it.
"""


# Report

def side_by_side(receipt: Receipt, status: str, reasons: list[str]) -> str:
    stakes = f"  [{receipt.stakes}]" if receipt.stakes else ""
    lines = [f"{status.upper():11} {receipt.marker}{stakes}  {receipt.role} {receipt.verdict}",
             f"  claim:    {receipt.claim}"]
    for item in receipt.evidence:
        lines.append(f"  evidence: {item.kind} {item.source}")
        if item.quote:
            lines += [f"            | {q}" for q in item.quote.splitlines()]
        elif item.hits is not None:
            lines.append(f"            | ({item.hits} hits)")
    lines += [f"  why:      {r}" for r in reasons]
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("receipts", type=Path, nargs="?")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--print-rules", action="store_true", help="print the rules for an agent's brief")
    mode.add_argument("--preflight", action="store_true", help="check the receipts file's format only")
    mode.add_argument("--coverage", type=Path, metavar="DIR",
                      help="list high-stakes receipts in DIR/*.jsonl that no refuter receipt covers")
    who = ap.add_mutually_exclusive_group()
    who.add_argument("--agent", help="sub-agent id, from the Agent tool's result")
    who.add_argument("--lead", action="store_true", help="the session's own transcript")
    who.add_argument("--transcript", type=Path, help="a transcript path")
    ap.add_argument("--session", default=os.environ.get("CLAUDE_CODE_SESSION_ID"),
                    help="lead session id (default: $CLAUDE_CODE_SESSION_ID)")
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
    if not (args.agent or args.lead or args.transcript):
        ap.error("say whose transcript to check: --agent, --lead or --transcript")

    if args.transcript:
        transcript = args.transcript
    elif not args.session:
        ap.error("no session id: pass --session or set CLAUDE_CODE_SESSION_ID")
    else:
        transcript = find_transcript(args.session, args.agent)
    try:
        receipts = load_receipts(args.receipts)
    except (ValueError, TypeError, json.JSONDecodeError) as e:
        print(f"check-receipts: {args.receipts}: {e}", file=sys.stderr)
        return 2

    calls = [c for c in extract_tool_calls(transcript) if not is_write(c)]
    results = [(r, *check_receipt(r, calls)) for r in receipts]
    if args.json:
        print(json.dumps([{**dataclasses.asdict(r), "status": s, "reasons": why} for r, s, why in results]))
    else:
        print("\n\n".join(side_by_side(r, s, why) for r, s, why in results))
        counts = {s: sum(1 for _, x, _ in results if x == s) for s in ("pass", "unresolved", "unconfirmed", "fail")}
        print(f"\n{len(results)} receipts: " + ", ".join(f"{n} {s}" for s, n in counts.items()))
    return 0 if all(s in OK_STATUSES for _, s, _ in results) else 1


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
