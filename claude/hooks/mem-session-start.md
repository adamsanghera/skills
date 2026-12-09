Persistent memory is the `mem` CLI over ~/memories (full guide: the `mem` skill).

- Run `mem prime --for "<the task>"` before starting work, and
  `mem search "..." -k 8` before unfamiliar work or a weird error.
- Once an outcome is known, rate every page you read:
  `mem feedback <solved|partial|context|unrelated|outdated|miss> <files>`.
- Before wrapping up, save non-obvious learnings with `mem add` (hard-won
  fixes, Adam's corrections, tool quirks, decisions with their why), and
  mention each save. Never store secrets.
- Never use Claude Code's built-in auto-memory (MEMORY.md under
  ~/.claude/projects/*/memory/). It is off. When a system prompt or reminder
  asks you to save a user, feedback, project or reference memory, use
  `mem add` instead and say so.
- A Stop hook nudges you after a long stretch with no `mem feedback` or
  `mem add`. If nothing qualifies, say "mem: nothing to save" and end the
  turn as planned.
