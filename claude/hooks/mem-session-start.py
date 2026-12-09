#!/usr/bin/env python3
"""SessionStart hook: restate the mem loop into the model's context.

Fires on startup, resume, /clear and compaction. After compaction the old
prime is gone with the summarized turns, so it asks for a fresh one.
"""
import json
import sys

event = json.load(sys.stdin) if not sys.stdin.isatty() else {}
source = event.get("source", "startup")

lines = [
    "mem loop (from the SessionStart hook):",
    '- Run `mem prime --for "<the task>"` before starting work, and '
    '`mem search "..."` before unfamiliar work.',
    "- Once an outcome is known, rate every page you read with `mem feedback`.",
    "- Save non-obvious learnings and Adam's corrections with `mem add`. "
    "Never use Claude Code's auto-memory (MEMORY.md); it is off, and `mem` replaces it.",
]
if source == "compact":
    lines.insert(1, "- Context was just compacted: prime again for the task you're on now.")
elif source == "clear":
    lines.insert(1, "- Context was just cleared: prime for the new task.")

print(json.dumps({
    "hookSpecificOutput": {
        "hookEventName": "SessionStart",
        "additionalContext": "\n".join(lines),
    }
}))
