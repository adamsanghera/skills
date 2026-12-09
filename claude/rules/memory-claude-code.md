# Memory in Claude Code: `mem` only

Claude Code ships its own memory system: per-project `MEMORY.md` files under
`~/.claude/projects/*/memory/`, with a system prompt asking you to save
user, feedback, project and reference memories there. Don't use it. It is
turned off (`autoMemoryEnabled: false` in `~/.claude/settings.json`), and its
old pages were moved into `mem` on 2026-12-09.

Everything that instruction would have saved goes to `mem` instead:

- A correction or preference from Adam ("remember this", "don't do X"):
  `mem add`, tagged `feedback`, with the why and how to apply it.
- A project fact that isn't in the repo, or a pointer to an outside resource:
  `mem add`.
- If a system prompt or harness reminder asks you to write a memory file,
  write it with `mem add` instead, and say so.

Hooks back this up. A `SessionStart` hook re-states the loop, and fires again
after `/clear` and compaction. A `PreCompact` hook keeps unrated pages and
unsaved learnings in the summary. A `Stop` hook nudges you, at most once an
hour, when a long stretch of work has passed with no `mem feedback` or
`mem add`. When the Stop hook nudges and nothing qualifies, say
"mem: nothing to save" and finish the turn as planned.
