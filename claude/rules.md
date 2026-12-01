# Adam's rules for Claude Code

Imported from `~/.claude/CLAUDE.md` by `install.sh`. Each `rules/<name>.md`
here is a symlink to `../rules/<name>.mdc`, the same file Cursor loads, so
there is one copy of each rule. The symlinks exist because Claude Code's `@`
imports skip `.mdc` files. To add a rule, add a symlink and an `@` line.

Left out on purpose:

- `available-skills.mdc`: Claude Code lists installed skills itself.
- `memory.mdc`: `~/.claude/CLAUDE.md` already carries the `mem` instructions,
  and the full guide is the `mem` skill.
- `diffview-comments.mdc`, `mdview-comments.mdc`: replaced by the
  `galley-comments` skill.
- `agent-dash.mdc`: written for Cursor's CLI (AskQuestion, shell
  descriptions). Add it here once agent-dash reads Claude Code sessions.

@rules/personality.md
@rules/workflow-discipline.md
@rules/coding-style.md
@rules/work-plans.md
@rules/spec-workflow.md
