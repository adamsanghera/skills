"""Reading Claude Code transcripts: the tool calls an agent made and what
each returned, finding a session's or sub-agent's transcript, and which
calls wrote files.
"""

import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path


PROJECTS = Path.home() / ".claude" / "projects"


WRITE_TOOLS = {"Edit", "Write", "NotebookEdit", "MultiEdit"}


# Text the harness adds to a tool result; none of it is the command's output.
HARNESS_NOISE = re.compile(r"<system-reminder>.*?</system-reminder>|\(Bash completed with no output\)", re.S)


HEREDOC = re.compile(r"<<-?\s*['\"]?\w+")


REDIRECT = re.compile(r"(?<![0-9&])>>?\s*[^\s&>]|\btee\b")


REDIRECT_TARGET = re.compile(r"(?<![0-9&])>>?\s*['\"]?([^\s'\"&>]+)|\btee\s+(?:-a\s+)?['\"]?([^\s'\"]+)")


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
