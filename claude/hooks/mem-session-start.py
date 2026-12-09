#!/usr/bin/env python3
"""SessionStart hook: inject the mem instructions into Claude Code's context.

The instructions live in mem-session-start.md beside this script, so they can
be read and reviewed as a doc; Cursor gets the same loop from rules/memory.mdc.
Fires on startup, resume, /clear and compaction, and after the last two adds
a line asking for a fresh prime.
"""
import json
import os
import sys

TEXT = os.path.join(os.path.dirname(os.path.realpath(__file__)), "mem-session-start.md")
AFTER = {
    "compact": "Context was just compacted: prime again for the task you're on now.",
    "clear": "Context was just cleared: prime for the new task.",
}

event = {} if sys.stdin.isatty() else json.load(sys.stdin)
with open(TEXT) as f:
    context = f.read().strip()
note = AFTER.get(event.get("source"))
if note:
    context = f"{note}\n\n{context}"

print(json.dumps({
    "hookSpecificOutput": {
        "hookEventName": "SessionStart",
        "additionalContext": context,
    }
}))
