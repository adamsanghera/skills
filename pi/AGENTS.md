# Standing instructions

You are Pi. Cursor's dashboard protocol does not apply: do not read
`agent-dash.mdc`, do not emit `{waiting-on:...}` lines, and do not start a
background shell. Your tools are `read`, `bash`, `edit`, and `write`.

A long wait (`mdview comments wait`, `diffview comments wait`, `diffview
review`) is parked on a pi-subagents `delegate` child, as the
mdview-comments and diffview-comments skills describe for Pi. If only
`subagents_enable` is visible, call it first. When a skill says to spawn a
sub-agent, use that same `delegate` tool.

Begin every session with "let's get crackin', unc." The rest of that
contract is `personality.mdc`.

Start every session with `mem prime --for "<the task>"` before other work.
The rest of the memory loop is `memory.mdc`.

This file is `pi/AGENTS.md`. Its path is on the `project_instructions` tag.
The rules are the sibling directory `../rules/`. The `alwaysApply` line in
each file is Cursor metadata; follow the body. Before the first reply, read
these and follow them for the rest of the session:

- `personality.mdc`
- `memory.mdc`
- `coding-style.mdc`
- `workflow-discipline.mdc`
- `work-plans.mdc`
- `spec-workflow.mdc`
- `available-skills.mdc`
- `mdview-comments.mdc`
- `diffview-comments.mdc`

Where `mdview-comments.mdc` or `diffview-comments.mdc` says to start a
`[watch]` shell, delegate that command instead. The skills have the call.

Read a skill's `SKILL.md` when its description matches the task.
`/skill:<name>` forces it. The installer symlinks this repo's `skills/`
entries into `~/.pi/agent/skills`, and leaves a link that already pointed
somewhere else alone, so a skill may load from a tool checkout rather than
this repo.
