#!/usr/bin/env python3
"""Stop hook: nudge once when a long stretch of work left mem untouched.

Blocks the stop at most once per NUDGE_INTERVAL per session, and only when
at least MIN_TOOL_USES tool calls have run since the last nudge (or session
start) with no `mem feedback` or `mem add` among them. Short turns and turns
that already used mem pass straight through, so this never loops.
"""
import json
import os
import sys
import time

MIN_TOOL_USES = 40
NUDGE_INTERVAL = 60 * 60  # seconds
STATE_DIR = os.path.expanduser("~/.cache/mem-hooks")


def tool_uses(transcript_path):
    """Yield (line_number, tool_use) for every tool call in the transcript."""
    with open(transcript_path) as f:
        for n, line in enumerate(f):
            try:
                content = (json.loads(line).get("message") or {}).get("content")
            except ValueError:
                continue
            if isinstance(content, list):
                for part in content:
                    if isinstance(part, dict) and part.get("type") == "tool_use":
                        yield n, part


def used_mem(tool_use):
    command = (tool_use.get("input") or {}).get("command", "")
    return tool_use.get("name") == "Bash" and (
        "mem feedback" in command or "mem add" in command
    )


def main():
    event = json.load(sys.stdin)
    if event.get("stop_hook_active"):
        return
    session = event.get("session_id", "unknown")
    transcript = event.get("transcript_path")
    if not transcript or not os.path.exists(transcript):
        return

    os.makedirs(STATE_DIR, exist_ok=True)
    state_path = os.path.join(STATE_DIR, f"{session}.json")
    state = {"line": -1, "time": 0}
    if os.path.exists(state_path):
        with open(state_path) as f:
            state = json.load(f)
    if time.time() - state["time"] < NUDGE_INTERVAL:
        return

    since = [(n, t) for n, t in tool_uses(transcript) if n > state["line"]]
    if any(used_mem(t) for _, t in since):
        state = {"line": since[-1][0], "time": state["time"]}
        with open(state_path, "w") as f:
            json.dump(state, f)
        return
    if len(since) < MIN_TOOL_USES:
        return

    with open(state_path, "w") as f:
        json.dump({"line": since[-1][0], "time": time.time()}, f)
    print(json.dumps({
        "decision": "block",
        "reason": (
            f"mem check (Stop hook): {len(since)} tool calls since the last "
            "check, and none rated or saved a mem page. Before ending the turn: "
            "`mem feedback` the pages you read, and `mem add` anything non-obvious "
            "you learned (hard-won fixes, Adam's corrections, tool quirks, "
            "decisions and why). Use mem, not Claude Code's auto-memory. If "
            "nothing qualifies, say 'mem: nothing to save' and end the turn as "
            "planned, keeping any wait you parked."
        ),
    }))


if __name__ == "__main__":
    main()
