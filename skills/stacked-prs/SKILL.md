---
name: stacked-prs
description: Create and manage stacked pull requests with GitHub's native gh stack CLI extension. Use when a change should land as a sequence of dependent, individually-reviewable PRs.
allowed-tools:
  - "Bash(gh *)"
  - "Bash(git add *)"
  - "Bash(git commit *)"
  - "Bash(git status *)"
  - "Bash(git diff *)"
  - "Bash(git log *)"
  - "Bash(git rebase *)"
---

# Stacked PRs (GitHub native)

GitHub supports stacked pull requests natively (public preview since
July 2026). The local workflow is the official `gh stack` CLI extension;
the stack renders linked on github.com, and each PR shows only its own
layer's diff to reviewers.

```bash
gh extension install github/gh-stack   # one-time setup
```

Caveats: preview feature, subject to change. All branches must be in the
same repository (no cross-fork stacks).

## What Makes a Good PR?

In roughly descending order of importance:

- **Atomic/hermetic** - independent of other changes; will pass CI and be safe to deploy on its own
- **Narrow semantic scope** - changes only to module X, or the same change across modules X, Y, Z
- **Small diff** - (heuristic) small total diff line count

**Do NOT worry about creating TOO MANY pull requests.** It is **always** preferable to create more pull requests than fewer.

**NO CHANGE IS TOO SMALL:** tiny PRs allow for the medium/larger-sized PRs to have more clarity.

Always argue in favor of creating more PRs, as long as they independently pass build.

## Branch Naming Conventions

`terse-stack-feature-name/terse-description-of-change`

For example, a 4 PR stack:

```
auth-bugfix/reorder-args
auth-bugfix/improve-logging
auth-bugfix/improve-documentation
auth-bugfix/handle-401-status-codes
```

## Quick Reference

| I want to... | Command |
|--------------|---------|
| Start a stack (first branch) | `gh stack init` (add `--base <branch>` for a non-default trunk) |
| Adopt existing branches into a stack | `gh stack init branch-a branch-b` or `gh stack link <branches-or-PRs>` |
| Commit + create the next layer | `gh stack add -Am "message"` |
| Commit to the current layer | `gh stack add -um "message"` (or plain `git add` + `git commit`) |
| Navigate layers | `gh stack checkout` (interactive) or `gh stack checkout <branch\|pr\|number>` |
| See the whole stack + PR links | `gh stack view` |
| Create/link the PRs on GitHub | `gh stack submit` (`--auto` to skip the editor; add `--open` for non-draft) |
| Push after local changes | `gh stack push` (force-with-lease, all branches) |
| Cascading rebase (bottom-up) | `gh stack rebase` (`--continue` / `--abort` on conflicts) |
| Pull trunk + rebase + push after merges | `gh stack sync` |
| Reorder / drop / combine / rename layers | `gh stack modify`, then `gh stack submit` |
| Merge (bottom-up) | `gh stack merge` |
| Dissolve the stack (keep branches/PRs) | `gh stack unstack` |

## Core Workflow

```bash
# 1. Start the stack; you'll be prompted for the first branch name
gh stack init

# 2. Make changes, then commit + cut the next layer in one step
gh stack add -Am "add auth middleware"
# (repeat: edit files, gh stack add -Am "..." for each layer)

# 3. Inspect
gh stack view

# 4. Create the linked PRs (interactive editor for titles/descriptions;
#    --auto skips it and creates drafts, add --open for ready-for-review)
gh stack submit
```

Each PR is created with the correct base branch: the bottom targets trunk,
every other PR targets the layer below it. Re-running `gh stack submit`
after adding layers appends new PRs to the existing stack on GitHub.

### PR descriptions

`gh stack submit --auto` generates titles only — always follow up with real
descriptions. **Never use Bash heredocs for PR bodies** (shell escaping
breaks markdown). Instead:

1. Use the `Write` tool to create `/tmp/pr-body-<branch-or-number>.md`
2. Apply it: `gh pr edit <number> --body-file /tmp/pr-body-<...>.md`

Write every description for a reader with almost no context: someone who knows the tools but not this project. Explain the code or system the PR touches before the change, show the current code and the new code, use real output or numbers, and avoid project-internal terms (or define them).

Include:
- **Stack Context**: What is the bigger goal of this stack?
- **What?** (optional for small changes): Super terse, focus on what not why
- **Why?**: What prompted the change? Why this solution? How does it fit into the stack?
- **How to reason about the safety of merging this change**: what can go
  wrong when this merges (and deploys, if merge deploys), how bad it would be,
  and why it won't happen or how it's contained: the evidence (tests, plan or
  diff comparisons, dry runs), the blast radius, anything that must happen at
  merge time, and how to roll back. Write it for a reviewer deciding whether to
  click merge. A docs-only or test-only PR can say so in one line.

## Changing a Lower Layer

```bash
gh stack checkout <lower-branch>
# edit files
gh stack add -um "address review feedback"   # commit to the current layer
gh stack rebase                              # cascade the change upward
gh stack push                                # force-with-lease push all branches
```

On rebase conflicts: resolve, `git add`, then `gh stack rebase --continue`
(or `--abort` to back out cleanly).

## After a PR Merges

```bash
gh stack sync
```

This fetches, fast-forwards trunk, cascade-rebases the remaining branches,
and pushes. Run it whenever trunk moves, not just after your own merges.
`sync` never opens PRs — use `submit` for that.

## Merging

Merging is human-gated — never merge without the user asking. When they do,
merge bottom-up with `gh stack merge` (respects branch protection; no
bypass), then `gh stack sync` to rebase the survivors.

## Validation Before Each Layer

Before every `gh stack add` (it creates a commit), run the project's real
checks — format, lint, tests — and re-stage anything the formatter rewrote.
Committing unformatted code into a low layer means rebase noise in every
layer above it.

## Troubleshooting

| Problem | Solution |
|---------|----------|
| Stack and GitHub disagree after manual git surgery | `gh stack sync`; if it reports divergence, delete the stack object on GitHub and re-run `gh stack submit` (PRs and branches are untouched) |
| Need to restructure (reorder/drop/combine/insert) | `gh stack modify`, then `gh stack submit` |
| Manage branches with another tool but want linked PRs | `gh stack link <branches or PR numbers>` (bottom-up order) |
| Conflicts mid-rebase | resolve, `git add`, `gh stack rebase --continue` |
| Want a plain PR chain without stack features | fall back to `gh pr create --base <parent-branch>` per PR |
