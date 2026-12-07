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

**Adam's personal repos (github.com/adamsanghera/\*) get no PRs.** Stack
the branches locally with `gh stack init` so Adam can review each layer in
galley, but never `gh stack submit`. When Adam says "lgtm" or "push",
fast-forward the default branch to the work (`git merge --ff-only`) and push
it. Default branches differ: bash_profile uses `master`; galley, peanut, mem
and skills use `main`. Work repos (withtandem) still get PRs; ask before
pushing to their default branch.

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

This template applies to every PR, stacked or not, unless the repo has its
own PR template or the project's instructions (CLAUDE.md, AGENTS.md) set a
format. Those win: follow their sections and order, and put this template's
content wherever they leave room for it.

**Write for a reader with almost no context**: an engineer who knows the
tools (git, terraform, the language) but nothing about this project, this
stack, or the conversation that produced it. If they'd have to ask "what is
X?" or "why does that matter?", the description isn't done.

**Title**: say what the change does for someone, not which internal step it
is. "Make every AWS folder refuse to run against the wrong account", not
"account guards" or "phase 1 PR 2".

```markdown
## Background

What the code or system this PR touches is and does, in one or two short
paragraphs, before saying anything about the change. Name the files. Give one
concrete example (a real call, a real config value, a real resource name).
If the PR is part of a larger effort, say what that effort is in a sentence
here, in plain words.

## The problem

What is wrong or missing today, and when it bites. Show the current code
when the change is to code. Use real numbers ("12 of 27 folders", "the plan
lists 4,800 resources") rather than adjectives.

## What changes   (or "The fix")

The change, with the new code next to the old where it helps. One bullet per
distinct change. Explain any non-obvious term the first time it appears.

## Testing

What was run and what it showed: commands, real output, a small results
table. Say what was NOT tested and why.

## How to reason about the safety of merging this change

For a reviewer deciding whether to click merge:
- What happens on merge (does merging deploy anything?)
- What could go wrong, how bad it would be, and why it won't happen or how
  it's contained: the evidence (tests, plan or diff comparisons, dry runs)
  and the blast radius.
- What people will notice (changed behavior for engineers, new errors).
- Anything that must happen at merge time, step by step.
- How to roll back.
A docs-only or test-only PR can cover this in one line.
```

Avoid:
- **Project-internal vocabulary** without a definition: phase numbers, layer
  numbers, codenames, words coined in a spec ("baseline", "zero-diff",
  "layer 3"). Say what the thing is.
- **Leading with process** ("this PR is part of phase 2 of…"). Lead with the
  system and the problem; mention the larger effort once, in Background.
- **Conclusions without evidence** ("this is safe"). Show what was checked.
- **Bare PR numbers as explanations** ("see #788"). Say what #788 did.

Run the text through the `legible-prose` linter if it's available.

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

## Dropping a Layer Without `gh stack modify`

`gh stack modify` needs an interactive terminal, which agents don't have. To
drop a middle layer (a PR made moot, say) by hand:

```bash
# 1. Back up every branch head and the stack's metadata
for b in $(git for-each-ref --format='%(refname:short)' refs/heads/<prefix>/); do
  git update-ref "refs/backup/before-drop/$b" "$b"; done
cp .git/gh-stack /somewhere/outside/the/repo/gh-stack.json
# 2. Delete the layer's entry from .git/gh-stack (JSON: stacks[].branches[])
# 3. Rebase
gh stack rebase
```

Removing the entry is not enough to drop the commit: the rebase still replays
the dropped layer's commit onto the branch above it. When it stops on that
commit (check `.git/rebase-merge/message`), skip it, then carry on:

```bash
GIT_EDITOR=true git rebase --skip
gh stack rebase --continue
```

Then check each layer's diff against its parent, and delete the dropped
branch locally (and its PR, if it had one).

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

To merge only the lower part of a stack (e.g. a one-time step must happen
between two merges), use `gh stack merge <pr> --squash --yes`: it merges up to
and including `<pr>` and leaves the PRs above it open. Plain `gh pr merge` on a
PR in a GitHub stack is refused ("must be merged using the asynchronous merge
REST API").

## Validation Before Each Layer

Before every `gh stack add` (it creates a commit), run the project's real
checks — format, lint, tests — and re-stage anything the formatter rewrote.
Committing unformatted code into a low layer means rebase noise in every
layer above it.

## Troubleshooting

| Problem | Solution |
|---------|----------|
| Stack and GitHub disagree after manual git surgery | `gh stack sync`; if it reports divergence, delete the stack object on GitHub and re-run `gh stack submit` (PRs and branches are untouched) |
| Need to restructure (reorder/drop/combine/insert) | `gh stack modify`, then `gh stack submit`; without a terminal, see "Dropping a Layer Without `gh stack modify`" |
| `gh stack rebase` refuses to start, or a checkout stops, over files that one layer tracks and another ignores or leaves untracked (build output, `__pycache__`) | move them outside the repo, rebase, then move them back |
| `gh stack rebase` also moved the stack onto a newer trunk | expected: it fetches and rebases onto the latest trunk, so re-run any checks that depend on trunk |
| After merges, `gh stack rebase` replays a merged branch, or `submit` would open a duplicate PR | that branch's PR was opened with plain `gh pr create`, so `.git/gh-stack` has no `pullRequest` record for it. Back up `.git/gh-stack`, then give the entry `{number, id, url, merged: true, mergedHead}` (id and url from `gh pr view <n> --json id,url`; `mergedHead` is the commit the next branch's recorded `base` points at) |
| Manage branches with another tool but want linked PRs | `gh stack link <branches or PR numbers>` (bottom-up order) |
| Conflicts mid-rebase | resolve, `git add`, `gh stack rebase --continue` |
| Want a plain PR chain without stack features | fall back to `gh pr create --base <parent-branch>` per PR |
