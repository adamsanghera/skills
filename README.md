# personal-ai-usage

Adam's personal Cursor agent config — skills and rules — portable across
machines.

Only Cursor is supported. No hooks and no Graphite/`gt` tooling — the
skills assume plain `git` + `gh`, including GitHub's native stacked pull
requests (`gh stack`).

## Layout

| Path | What it is |
|---|---|
| `rules/*.mdc` | Always-on Cursor rules (personality, coding style, spec workflow, work plans, workflow discipline, memory, mdview/diffview comments, agent-dash, skills index) |
| `skills/` | Agent skills: planning (`create-spec`, `implement-spec`, `scaffold-docs`, `update-spec`), git (`stacked-prs`, `gh-comments`, `diffview-comments`), docs (`mdview-comments`, `legible-prose`), memory (`memory`, `mem-consolidate`), voice (`emulating-adam`) |
| `install.sh` | Symlinks the live Cursor config locations into this repo |

## Install

```bash
./install.sh
```

The installer symlinks:

- `~/.cursor/skills` → `skills/`
- `~/.cursor/rules/<name>.mdc` → `rules/<name>.mdc` (per file)

Existing non-symlink files/dirs are moved to `*.backup.<timestamp>` first.
Because these are symlinks, edits through either path are the same file —
there is no install step after the first one, and every edit shows up as an
uncommitted change here.
