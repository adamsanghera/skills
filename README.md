# personal-ai-usage

Adam's personal agent config — skills and rules — portable across machines.

Skills work in Cursor, [Pi](https://github.com/earendil-works/pi), and Claude Code (they follow the
[Agent Skills](https://agentskills.io) format: one `SKILL.md` with `name` and
`description` frontmatter per directory). Rules load in all three: Pi reads them
from `pi/AGENTS.md`, and Claude Code imports them through `claude/rules.md`. No hooks and no Graphite/`gt` tooling — the
skills assume plain `git` + `gh`, including GitHub's native stacked pull
requests (`gh stack`).

## Layout

| Path | What it is |
|---|---|
| `rules/*.mdc` | Always-on Cursor rules (personality, coding style, spec workflow, work plans, workflow discipline, memory, agent-dash, skills index) |
| `skills/` | Agent skills: planning (`create-spec`, `implement-spec`, `scaffold-docs`, `update-spec`), verification (`gather-evidence`), git (`stacked-prs`, `gh-comments`), shipping (`close-the-loop`, with per-company adapters kept in `~/.config/close-the-loop/`), docs (`legible-prose`, `atlas` (experimental)), memory (`memory`, `mem-consolidate`), voice (`emulating-adam`). Local diff and doc review is galley's `galley` skill, which lives in the galley repo |
| `pi/AGENTS.md` | Standing instructions Pi injects every session. Points at the shared rules and skips Cursor's dashboard protocol |
| `CLAUDE.md` | Imports `AGENTS.md` so Claude Code sees the repo-editing guidance |
| `claude/rules.md` | Claude Code entry point: `@`-imports the shared rules through `.md` symlinks in `claude/rules/` |
| `install.sh` | Symlinks the live Cursor, Pi, and Claude Code config locations into this repo |

## Install

```bash
./install.sh
```

The installer symlinks:

- `~/.cursor/skills` → `skills/`
- `~/.cursor/rules/<name>.mdc` → `rules/<name>.mdc` (per file)
- `~/.pi/agent/skills/<name>` → `skills/<name>` (per skill). A symlink
  another repo already owns is left alone.
- `~/.pi/agent/AGENTS.md` → `pi/AGENTS.md`
- `~/.claude/skills/<name>` → `skills/<name>` (per skill, since that directory
  also holds skills from other repos). Skipped: `memory` and `mem-consolidate`,
  which Claude Code gets from the mem repo instead. A symlink another repo already owns is left
  alone.
- `~/.claude/CLAUDE.md` gets one line, `@<repo>/claude/rules.md`, appended
  if it's missing. That file explains which rules are left out for Claude
  Code and why.

Existing non-symlink files/dirs are moved to `*.backup.<timestamp>` first.
Because these are symlinks, edits through either path are the same file —
there is no install step after the first one, and every edit shows up as an
uncommitted change here. An open Pi session needs `/reload` before it sees a
new skill.
