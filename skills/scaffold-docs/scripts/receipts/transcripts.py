"""Reading Claude Code transcripts: the tool calls an agent made and what
each returned, finding a session's or sub-agent's transcript, and which
calls wrote files.
"""

import dataclasses
import json
import re
import shlex
import sys
from dataclasses import dataclass
from pathlib import Path

from .model import JsonObject, JsonValue


PROJECTS = Path.home() / ".claude" / "projects"


WRITE_TOOLS = {"Edit", "Write", "NotebookEdit", "MultiEdit"}


# Text the harness adds to a tool result; none of it is the command's output.
HARNESS_NOISE = re.compile(r"<system-reminder>.*?</system-reminder>|\(Bash completed with no output\)", re.S)


HEREDOC = re.compile(r"<<-?\s*['\"]?\w+")


REDIRECT = re.compile(r"(?<![0-9&])>>?\s*[^\s&>]|\btee\b")


HEREDOC_START = re.compile(r"<<-?\s*['\"]?(\w+)['\"]?")


@dataclass(frozen=True)
class ToolCall:
    """One tool call from a transcript and the text it returned. `input` is
    the tool's own JSON, whose shape differs per tool."""
    id: str
    name: str
    input: JsonObject
    result: str = ""
    at: str = ""  # the transcript's timestamp for the call

    def text(self, key: str) -> str:
        """A string field of the input, or "" when it's missing or not a string."""
        value = self.input.get(key)
        return value if isinstance(value, str) else ""

    @property
    def command(self) -> str:
        return self.text("command") if self.name == "Bash" else ""


def _text(content: JsonValue) -> str:
    """The text of a message's content: a string, or the text of its blocks."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = (b.get("text") or b.get("content") or "" for b in content if isinstance(b, dict))
        return "\n".join(_text(p) for p in parts)
    return ""


def _content(entry: JsonValue) -> JsonValue:
    """A transcript line's message content, or None."""
    message = entry.get("message") if isinstance(entry, dict) else None
    return message.get("content") if isinstance(message, dict) else None


def extract_tool_calls(path: Path) -> list[ToolCall]:
    """Every tool call in a Claude Code transcript, each with its result.

    Only user and assistant lines count: other line types (such as
    api-request-blob) can carry a different copy of the same tool result.
    """
    uses: list[ToolCall] = []
    results: dict[str, str] = {}
    with open(path, encoding="utf-8") as f:
        lines = f.readlines()
    for line in lines:
        entry: JsonValue = json.loads(line)
        if not isinstance(entry, dict) or entry.get("type") not in ("user", "assistant"):
            continue
        content = _content(entry)
        if not isinstance(content, list):
            continue
        for b in content:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "tool_use":
                inp = b.get("input")
                uses.append(ToolCall(str(b.get("id", "")), str(b.get("name", "")),
                                     inp if isinstance(inp, dict) else {}, "", str(entry.get("timestamp", ""))))
            elif b.get("type") == "tool_result":
                results[str(b.get("tool_use_id", ""))] = _text(b.get("content"))
    return [dataclasses.replace(c, result=results.get(c.id, "")) for c in uses]


def brief_of(path: Path) -> str:
    """The first user message of a transcript: a sub-agent's brief."""
    with open(path, encoding="utf-8") as f:
        for line in f:
            entry: JsonValue = json.loads(line)
            if isinstance(entry, dict) and entry.get("type") == "user":
                return _text(_content(entry))
    return ""


def own_transcript(receipts_path: Path, session: str) -> Path:
    """The sub-agent transcript of `session` that owns this receipts file,
    so an agent can lint its receipts without knowing its own ID: the one
    whose brief names the file (by its receipts/<name> tail or bare name),
    or failing that, the one that wrote the file."""
    leads = list(PROJECTS.glob(f"*/{session}.jsonl"))
    if len(leads) != 1:
        sys.exit(f"check-receipts: found {len(leads)} transcripts for session {session}")
    agents = sorted((leads[0].with_suffix("") / "subagents").glob("agent-*.jsonl"))
    tail, name = "/".join(receipts_path.parts[-2:]), receipts_path.name
    def brief_names_tail(p: Path) -> bool:
        return tail in brief_of(p)

    def brief_names_file(p: Path) -> bool:
        return name in brief_of(p)

    def wrote_file(p: Path) -> bool:
        return any(Path(w).name == name for w in written_paths(extract_tool_calls(p)))

    for owns in (brief_names_tail, brief_names_file, wrote_file):
        found = [p for p in agents if owns(p)]
        if len(found) == 1:
            return found[0]
    sys.exit(f"check-receipts: can't tell which sub-agent owns {name}: name it in exactly one brief, "
             "or pass --transcript <path> (the lead can: sub-agent transcripts are in "
             f"{leads[0].with_suffix('') / 'subagents'})")


def is_write(call: ToolCall) -> bool:
    """Edit-style tools, and Bash heredocs whose opening line sends the body
    to a file. A heredoc fed to an interpreter (python3 - <<EOF) is a read."""
    if call.name in WRITE_TOOLS:
        return True
    for line in call.command.splitlines():
        if HEREDOC.search(line):
            return bool(REDIRECT.search(line))
    return False


def without_heredoc_bodies(command: str) -> str:
    """The command with every heredoc's body and terminator removed: a
    body is data (an SVG's </defs>, a note's "a -> b"), not shell."""
    kept, ending = [], None
    for line in command.splitlines():
        if ending is not None:
            if line.strip() == ending:
                ending = None
            continue
        kept.append(line)
        m = HEREDOC_START.search(line)
        if m:
            ending = m.group(1)
    return "\n".join(kept)


def redirect_targets(shell: str) -> list[str]:
    """Files a shell command writes with >, >> or tee, read the way the shell
    tokenizes it, so a > inside quotes isn't a redirect. fd duplications
    (2>&1, >&2) write no file."""
    lexer = shlex.shlex(shell, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    try:
        tokens = list(lexer)
    except ValueError:  # unbalanced quotes: nothing reliable to read
        return []
    targets = []
    for i, tok in enumerate(tokens):
        nxt = tokens[i + 1] if i + 1 < len(tokens) else ""
        if tok in (">", ">>", ">|", "&>", "&>>") and nxt and not nxt.startswith("&"):
            targets.append(nxt)
        elif tok == "tee":
            for arg in tokens[i + 1:]:
                if all(ch in "|&;<>()" for ch in arg):
                    break
                if not arg.startswith("-"):
                    targets.append(arg)
    return targets


def written_paths(calls: list[ToolCall]) -> list[str]:
    """Files the agent wrote: Edit-style targets, and any Bash redirect or
    tee target, so a file it authored can't be cited as evidence."""
    paths = [c.text("file_path") for c in calls if c.name in WRITE_TOOLS]
    for c in calls:
        if c.command:
            paths += redirect_targets(without_heredoc_bodies(c.command))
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
