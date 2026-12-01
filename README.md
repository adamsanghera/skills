# personal-ai-usage

Adam's personal agent config — skills and rules — portable across machines.

Skills work in both Cursor and Claude Code (they follow the
[Agent Skills](https://agentskills.io) format: one `SKILL.md` with `name` and
`description` frontmatter per directory). Rules load in both too: Claude Code
imports them through `claude/rules.md`. No hooks and no Graphite/`gt` tooling — the
skills assume plain `git` + `gh`, including GitHub's native stacked pull
requests (`gh stack`).

## Layout

| Path | What it is |
|---|---|
| `rules/*.mdc` | Always-on Cursor rules (personality, coding style, spec workflow, work plans, workflow discipline, memory, mdview/diffview comments, agent-dash, skills index) |
| `skills/` | Agent skills: planning (`create-spec`, `implement-spec`, `scaffold-docs`, `update-spec`), git (`stacked-prs`, `gh-comments`, `diffview-comments`), docs (`mdview-comments`, `legible-prose`), memory (`memory`, `mem-consolidate`), voice (`emulating-adam`) |
| `claude/rules.md` | Claude Code entry point: `@`-imports the shared rules through `.md` symlinks in `claude/rules/` |
| `install.sh` | Symlinks the live Cursor and Claude Code config locations into this repo |

## Install

```bash
./install.sh
```

The installer symlinks:

- `~/.cursor/skills` → `skills/`
- `~/.cursor/rules/<name>.mdc` → `rules/<name>.mdc` (per file)
- `~/.claude/skills/<name>` → `skills/<name>` (per skill, since that directory
  also holds skills from other repos). Skipped: `memory`, `mem-consolidate`,
  `diffview-comments` and `mdview-comments`, which Claude Code gets from the
  mem and galley repos instead. A symlink another repo already owns is left
  alone.
- `~/.claude/CLAUDE.md` gets one line, `@<repo>/claude/rules.md`, appended
  if it's missing. That file explains which rules are left out for Claude
  Code and why.

Existing non-symlink files/dirs are moved to `*.backup.<timestamp>` first.
Because these are symlinks, edits through either path are the same file —
there is no install step after the first one, and every edit shows up as an
uncommitted change here.
