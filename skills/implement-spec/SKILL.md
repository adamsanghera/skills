---
name: implement-spec
description: Implement a spec from .adam/{feature}/spec.md with progress tracking. Use when resuming work or starting implementation of an existing spec.
argument-hint: "[feature-name]"
allowed-tools:
  - "Write(/tmp/pr-body-*.md)"
---

# Implement Spec Skill

Implement specs with rigorous progress tracking for context-free resumption.

`{feature-name}` is the directory name under `.adam/`. If it was passed as an
argument, it is: $ARGUMENTS

## When to Use

- User says "implement the spec" or "continue working on X"
- Resuming work after context loss
- Starting implementation of an approved spec

## First Steps

1. **Read the high-level spec**: `.adam/{feature-name}/spec.md`
2. **Read the current phase implementation spec**: `.adam/{feature-name}/phase-N-implementation.md`
3. **Read the scratch file**: `.adam/{feature-name}/scratch.md`
4. **Check git state**: `git status`, `git branch --show-current`,
   `git log --oneline -10` (and `gh stack view` if a stack is in flight)
5. **Determine current state**: What's done? What's in progress? What's next?
6. **Activate skills that might be relevant to this task** (e.g. gh-comments) —
   check the available-skills list your harness provides

## Scratch.md Structure

```markdown
# {Feature Name} - Scratch Notes

## Progress

### Phase 1: {Description}
- [x] PR 1: {description} - Merged/Submitted
  - Tool Call Count Estimate: N
  - Actual Call Count Estimate: M
- [ ] PR 2: {description} - In progress
- [ ] PR 3: {description} - Not started

### Phase 2: {Description}
- [ ] PR 4: {description} - Not started

## Current State

**Status**: {In progress | Blocked | Completed}
**Current phase**: {Phase N}
**Current branch**: {branch-name}
**Current PR**: {PR number and link, if submitted}
**Last completed**: {What was the last thing finished}
**Working on**: {What's currently in progress}
**Next up**: {What comes after current work}

## Git State

```
{Output of `git log --oneline -10` and `git branch --show-current`}
```

## Speedbumps

### {Date or Context}: {Brief title}
**Expected**: {M steps/approach}
**Actual**: {N steps/what happened}
**Root cause**: {Why the gap}
**Learning**: {What to do differently or add to instructions}

## Open Questions Resolved

1. **Q**: {Question that came up}
   **A**: {How it was resolved}

## Validation Results

### Milestone: {description}
- **PRs**: #{n}, #{m}
- **Status**: Passed / Failed / Skipped (with reason)
- **Evidence**: /tmp/{screenshot-or-output}.png
- **Notes**: {any observations}

## Learnings to Codify

- [ ] {Pattern or gotcha to add to skills/rules}
- [ ] {Improvement to spec template}
- [ ] {New agent or tool needed}
```

## Implementation Loop

For each PR in the sequence:

### 1. Start PR
```
Update scratch.md:
- Mark PR as "In progress"
- Set "Working on" to first task
```

### 2. Estimate
Make a guess of how many tool/agent calls it'll take you to implement this feature.

Write this guess down in the scratch.md as described above.

### 3. Implement
- Follow acceptance criteria from spec
- Fix issues as they arise

### 3a. VALIDATE (before every commit)

Run the project's REAL checks — inspect package.json / Makefile /
pyproject.toml etc. to find them:

1. **Stage everything first**: `git add <files>`
2. **Run format, lint, and tests** (whatever the project has)
3. **Check whether format/lint rewrote files**: `git status --porcelain`.
   If anything changed: `git add` it and re-run the checks. Repeat until
   clean.
4. **Then commit**

Do NOT skip checks or claim they passed without running them. If the repo
genuinely has no tooling, say so to the user rather than silently skipping.

### 4. Record Results, Track Speedbumps

Record the number of tool calls.

If something takes longer than expected, or required significant/extensive token space
to research, record it as a speedbump:

```markdown
### {Context}: {Title}
**Expected**: Thought this would be a simple edit to X
**Actual**: Had to also modify Y, Z, and debug W
**Root cause**: {Why}
**Learning**: {What to improve}
```

### 4. Create PR

**Multi-PR feature (the usual case)**: use GitHub's native stacked PRs —
read the `stacked-prs` skill (`../stacked-prs/SKILL.md`, next to this skill's directory) for
the full workflow. In short:
- First PR: `gh stack init` (names the first branch)
- Each layer: `gh stack add -Am "{message}"` after validating
- Publish/refresh the linked PRs: `gh stack submit`

**Standalone PR**: plain git + gh —
- Create branch: `git checkout -b {branch-name}` from `main`
- Stage and commit: `git add {files}` then `git commit -m "{message}"`
- Push: `git push -u origin HEAD`
- Create the PR: `gh pr create --title "{title}" --body-file /tmp/pr-body-{branch}.md`

### 4a. PR Descriptions (MANDATORY)

**Never use Bash heredocs for PR bodies** - shell escaping breaks markdown
tables, code blocks, etc. Instead:

1. Use the `Write` tool to create `/tmp/pr-body-{branch-or-number}.md`
2. Pass it via `--body-file` on `gh pr create` / `gh pr edit`

Write every description for a reader with almost no context: someone who knows the tools but not this project. Explain the code or system the PR touches before the change, show the current code and the new code, use real output or numbers, and avoid project-internal terms (or define them).

PR descriptions must include:
- **Context**: What is the bigger goal this PR serves? (esp. if part of a
  multi-PR sequence)
- **What?** (optional for small changes): Super terse, focus on what not why
- **Why?**: What prompted the change? Why this solution?
- **How to reason about the safety of merging this change**: what can go
  wrong when this merges (and deploys, if merge deploys), how bad it would be,
  and why it won't happen or how it's contained: the evidence (tests, plan or
  diff comparisons, dry runs), the blast radius, anything that must happen at
  merge time, and how to roll back. Write it for a reviewer deciding whether to
  click merge. A docs-only or test-only PR can say so in one line.

### 4b. Validation Gate (at testable milestones)

If the current PR (or set of just-submitted PRs) completes a milestone
marked as testable in the phase implementation spec, and the project has a
runnable dev environment:

1. **Run the validation steps** from the spec's Validation Milestones section
2. **Capture output** as evidence
3. **Record result** in scratch.md under `## Validation Results`
4. **If validation fails**: stop, debug, fix, re-submit before moving on
5. **If validation passes**: proceed to next milestone

Do NOT skip this gate. The whole point is to catch integration issues
before they compound across later PRs.

### 5. Update Scratch
```markdown
## Current State

**Status**: In progress
**Current branch**: {new-branch}
**Current PR**: #{number} - {url}
**Last completed**: PR {n-1}
**Working on**: PR {n} - {specific task}
**Next up**: PR {n+1}

## Git State
{Fresh `git log --oneline -10` output}
```

### 6. Repeat
Move to next PR in the sequence.

## When to Update Scratch.md

**MANDATORY updates after:**
- Completing a PR (submitted)
- Encountering a speedbump
- Resolving an open question
- Any context that would be lost on session end
- Before any risky operation
- At natural breakpoints (even mid-PR)

**Rule of thumb**: If a context-free agent couldn't figure out where you are, update scratch.md.

## Context-Free Resumption

An agent resuming this work should be able to:

1. Read `spec.md` → Understand the high-level plan
2. Read `phase-N-implementation.md` → Understand current phase details
3. Read `scratch.md` → Know exactly where we are
4. Run `git status` + `git log --oneline` → See the git state matches scratch.md
5. Continue from "Working on" → Pick up immediately

If any of these fail, the scratch.md needs more detail.

## Handling Blocks

If blocked on something:

```markdown
## Current State

**Status**: Blocked
**Blocked on**: {Description of blocker}
**Waiting for**: {What needs to happen}
**Can continue when**: {Condition to unblock}
```

## Completing Implementation

When all PRs are submitted:

1. Update scratch.md Progress (all checked)
2. Set Status to "Completed - Pending Review"
3. Document any remaining learnings
4. Ask user if they want to codify learnings into skills/rules

```markdown
## Current State

**Status**: Completed - Pending Review
**PRs**:
- PR 1: #{num} {url} - {Merged|Pending}
- PR 2: #{num} {url} - {Merged|Pending}
...

## Learnings to Codify

- [x] Added X to the gh-comments skill
- [ ] Should add Y pattern to a rule
```

## Integration with Other Skills

- **stacked-prs**: Use for creating and managing the PR sequence (`gh stack`)
- **gh-comments**: Use for querying and responding to PR review comments

## Error Recovery

If something goes wrong:

1. Document in scratch.md under Speedbumps
2. Include exact error message
3. Document the fix
4. Continue implementation

Never lose error context - it's valuable for improving instructions.
