# AGENTS.md

Guidance for AI agents editing this repo, whether you opened it directly or
arrived here by editing an "installed" path like `~/.cursor/skills/...`.

## What this repo is

Adam's personal Cursor, Pi, and Claude Code config (skills and rules). Do not add
anything wired to work infrastructure here: no internal repo names,
hostnames, dashboard IDs, coworker handles, or internal tool invocations.
If an example needs a codebase, invent a neutral one. Git workflows here
are plain `git` + `gh` — no Graphite/`gt`, no hooks. GitHub-native stacked
PRs via `gh stack` are the blessed multi-PR lane.

## Symlinks, not copies

`install.sh` wires the live config locations straight into this repo's
working tree:

| Live path | Points to |
|---|---|
| `~/.cursor/skills` | `skills/` |
| `~/.cursor/rules/<name>.mdc` | `rules/<name>.mdc` |
| `~/.pi/agent/skills/<name>` | `skills/<name>` (per skill) |
| `~/.pi/agent/AGENTS.md` | `pi/AGENTS.md` |
| `~/.claude/skills/<name>` | `skills/<name>` (per skill) |
| `~/.claude/CLAUDE.md` | imports `claude/rules.md`, which imports `rules/*.mdc` via `claude/rules/*.md` symlinks |

The installer never replaces a per-skill link (Pi or Claude Code) that
already points outside this repo, so a tool checkout can keep owning that
skill. `pi/AGENTS.md` is Pi's standing prompt; it tells Pi to read the
shared rules and to skip `agent-dash.mdc`. The repo-root `CLAUDE.md` just
imports this file (`@AGENTS.md`), because Claude Code reads `CLAUDE.md`,
not `AGENTS.md`.

Consequences:

- **There is exactly one copy of each file.** Editing
  `~/.cursor/skills/gh-comments/SKILL.md`, or a Pi or Claude Code link that
  points here, IS editing `skills/gh-comments/SKILL.md`. Nothing needs
  syncing.
- **Every edit lands as an uncommitted change in this repo immediately.**
  After editing, run `git status` here and mention the resulting diff in
  your summary. Don't leave mystery diffs.
- Rules are per-file symlinks, so there is no manually-synced twin copy —
  `rules/*.mdc` is the single source of truth.

## Commit etiquette

- Commit only when asked.
- Stage explicit paths (`git add skills/gh-comments/...`); never `git add -A`.
- No secrets in tracked files — resolve keys at runtime from Keychain or env.

## Quick self-check before you finish

```bash
git status --short   # know what you changed
```
