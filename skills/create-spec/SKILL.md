---
name: create-spec
description: Create implementation specs through interactive research and iteration, including design decisions and PR sequencing. Use when starting a new feature, bugfix, or refactor that needs planning.
allowed-tools:
  - "Bash(mkdir -p .adam/*)"
---

# Create Spec Skill

Guide the creation of implementation specs that enable context-free resumption.

## When to Use

- Starting a new feature, bugfix, or refactor
- User says "let's plan X" or "help me spec out Y"
- Complex work that will span multiple PRs
- Work that might be interrupted and resumed later

## Output Structure

All specs live in `.adam/{feature-name}/`:

```
.adam/
└── {feature-name}/
    ├── spec.md                    # High-level spec (the "why" and "what")
    ├── phase-1-implementation.md  # Implementation details for phase 1
    ├── phase-2-implementation.md  # Implementation details for phase 2 (if applicable)
    ├── scratch.md                 # Progress tracking (created during implementation)
    └── *.sql                      # Any supporting files (cleanup scripts, etc.)
```

## Spec Building Process

### Phase 1: Discovery

1. **Understand the problem**: What's broken? What's the desired outcome?
2. **Investigate the codebase**: Find relevant files, patterns, existing solutions
3. **Query the database** (if relevant): Understand data shapes, volumes, edge cases
4. **Pull runtime evidence** (if relevant): logs, metrics, or traces from
   whatever observability tooling the project has, to illustrate the problem
5. **Document findings** as you go - these become part of the spec

### Phase 2: Design

1. **Identify approach options**: List alternatives considered
2. **Make design decisions**: Document rationale for chosen approach
3. **Identify risks**: What could go wrong? How to mitigate?
4. **Plan observability**: How will we know it's working? What would we watch
   after shipping?
5. **Plan rollout**: Feature flags? Staged deployment? Milestones?

### Phase 2b: API Contracts

Before diving into implementation details, summarize the key API contracts
that connect the different layers of the system. The goal is to make the
*shape* of data flowing between layers obvious to the human reviewer
without burying them in implementation detail.

For each boundary the feature crosses (e.g. FE → API → service → DB),
document:

1. **Who calls whom** — caller and callee, with direction
2. **Input shape** — what the caller sends (pseudocode is fine)
3. **Output shape** — what the callee returns
4. **Key invariants** — ordering, idempotency, error semantics, anything
   the caller relies on that isn't obvious from the shape

Keep it concise. Pseudocode or shorthand types are preferred over full
TypeScript — the reader wants to see the contract, not the implementation.
Only include contracts that are new or materially changed by this feature;
don't re-document stable existing APIs.

Example:

```
listInvoices (endpoint orchestrator)
  → getInvoicePage(accountId, filter, cursor, sort)
    input:  { accountId, filter: InvoiceFilter, cursor?, sort }
    output: { invoices: Invoice[], hasMore: bool, nextCursor? }
    invariant: invoices are sorted by `sort`; unknown accountId → 404 (never empty page)
```

Include this section in spec.md under **Proposed Solution**, after the
high-level description and before Observability.

### Phase 2c: Query Plans for Net-New SQL

If the spec introduces non-trivial SQL (raw queries, new query shapes, new
indexes), run `EXPLAIN (ANALYZE, BUFFERS)` against realistic data volumes
before the PR ships, and save the plan + parameters to
`.adam/{feature-name}/sql-reports/{query-name}.md`. Watch for sequential
scans on large tables, row estimates off by >100x, and nested-loop blowups.
Toy-sized local data lies — use the most realistic dataset available.

### Phase 3: Implementation Planning

1. **Break into phases/milestones**: Each phase is independently deployable
2. **Break phases into atomic PRs**: Each PR can be reviewed and merged independently
3. **Order for reviewability**: Later PRs may build on earlier ones —
   dependent sequences land as a GitHub PR stack (see the `stacked-prs`
   skill) — and PR count should track **review units**, not rollout units
   (flags handle rollout granularity; a reviewer reads diffs). One
   purpose-built SQL query + its tests is usually its own PR.
4. **Name branches**: `{feature-name}/{n}-{terse-description}`
5. **Define acceptance criteria**: What must be true for each PR to be complete?
6. **Identify validation milestones**: if the project has a runnable dev
   environment, mark the milestones where the feature can be exercised
   end-to-end, and define setup / steps / expected result for each

## High-Level Spec Template (spec.md)

Wrap the pre-review checklist from `rules/spec-workflow.mdc` (at
`../../rules/spec-workflow.mdc` from this skill's directory) in an HTML comment
immediately after the title so galley readers skip it; agents still read the
raw file before opening PRs (see **Pre-review checklist in spec.md** below).

```markdown
# {Feature Name}

<!--
Pre-review checklist (for agents; hidden in galley):

(paste checklist from spec-workflow.mdc — plain text, no blockquote prefixes)
-->

## Key Decisions

> Executive summary - keep these high-level, not implementation details

- {Decision 1 in plain language}
- {Decision 2 in plain language}

## Background

{Context needed to understand the problem. What does a reader need to know to review this change?}

## Problem

{What's motivating us to change the system? What's broken or missing?}

## Goals vs Non-Goals

### Goals
- {What's in scope}

### Non-Goals
- {What's explicitly out of scope}

## Proposed Solution

{High-level description of the chosen approach}

### API Contracts

{Summarize the key API contracts connecting the layers of the system that
this feature touches. Show the shape of data flowing across boundaries —
who calls whom, input/output shapes, key invariants. Pseudocode is fine.
Only include contracts that are new or materially changed by this feature.}

### Observability

- {How will we know it's working?}
- {What metrics/logs to watch?}
- {Alerting considerations}

### Rollout

| Phase | Description | Status |
|-------|-------------|--------|
| Phase 1 | {Description} | {Not started / In progress / Complete} |
| Phase 2 | {Description} | {Not started / In progress / Complete} |

{Feature flag strategy, staged rollout steps, rollback procedure}

### Risks

| Risk | Likelihood | Impact | Mitigation |
|------|------------|--------|------------|
| ... | ... | ... | ... |

## Considered Alternatives

| Option | Pros | Cons | Why not chosen |
|--------|------|------|----------------|
| ... | ... | ... | ... |

## Appendix

### Implementation Specs
- [Phase 1: {Description}](./phase-1-implementation.md)
- [Phase 2: {Description}](./phase-2-implementation.md)

### Investigation Findings
{Optional: Key files, database findings, gotchas discovered during investigation}
```

## Notion Formatting Guidelines

When syncing to Notion:

1. **Key Decisions callout**: Use a blue callout with scroll icon:
   ```
   ::: callout {icon="📜" color="blue_bg"}
   ## Key Decisions
   - Decision 1
   - Decision 2
   :::
   ```

2. **No horizontal rules**: Avoid using `---` breaks between sections. They're visually distracting and interrupt document flow. Sections are separated by headers alone.

3. **Toggle lists for details**: Use `<details>` for collapsible sections like PR details in implementation specs.

## Implementation Spec Template (phase-N-implementation.md)

```markdown
# {Feature Name} - Phase {N}: {Phase Description}

## Overview

{Brief description of what this phase accomplishes}

## PRs

### PR 1: `{branch-name/1-description}`

**Purpose**: {What this PR accomplishes}

**Files**:
- `path/to/file.ts` - {what changes}

**Key changes**:
```typescript
// Code examples if helpful
```

**Acceptance Criteria**:
- [ ] {Criterion 1}
- [ ] {Criterion 2}

---

### PR 2: `{branch-name/2-description}`
...

## Implementation Notes

{Gotchas, important context, things to watch out for}

## Testing

{How to test locally, what to verify}

## Validation Milestones

{Only include milestones that are testable end-to-end in this project's dev
environment. Not every phase has one — skip this section if nothing is
e2e-testable.}

### Milestone: {description} (after PR {n})

**Setup**:
- {seed data, DB state, or config needed}

**Validation steps**:
```bash
# example: curl an endpoint, run a CLI command, check a page
```

**Expected result**: {what "passing" looks like}
```

## Notion Sync

When creating specs, optionally create a corresponding Notion page structure:

1. **Parent page**: High-level spec content (mirrors spec.md)
2. **Sub-pages**: One per implementation phase (mirrors phase-N-implementation.md)

Use toggle lists (`<details>`) for collapsible sections like PR details.

## What Makes a Good Spec

1. **Clear separation**: High-level spec explains "why" and "what"; implementation specs explain "how"
2. **Self-contained**: A context-free agent can read it and start implementing
3. **Decision rationale**: Key Decisions section captures the important "why"s upfront
4. **Scoped**: Goals vs Non-Goals prevents scope creep
5. **Phased**: Work broken into deployable milestones
6. **Atomic PRs**: Each PR can be reviewed, merged, and deployed independently
7. **Clear acceptance criteria**: Unambiguous definition of "done" for each PR

## Asking Clarifying Questions

During spec creation, use AskUserQuestion to resolve:
- Ambiguous requirements
- Design tradeoffs that need user input
- Scope decisions (what's in vs out)
- Rollout preferences

Don't proceed with ambiguity - capture decisions in the spec.

## Pre-review checklist in spec.md

When writing `spec.md`, embed the full pre-review checklist from
`rules/spec-workflow.mdc` (`../../rules/spec-workflow.mdc` from this skill's
directory) in an HTML comment right after the `#` title. galley
and similar readers hide `<!-- … -->`; agents implementing the spec still see
it in the file and must run that pass before requesting review.

## Finishing Up

Before completing spec creation:

1. **Write spec.md** to `.adam/{feature-name}/spec.md`
2. **Write phase implementation specs** to `.adam/{feature-name}/phase-N-implementation.md`
3. **Sync to Notion** (if user wants): Create parent page with sub-pages per phase
4. **Review with user**: Walk through the spec, get approval
5. **Create scratch.md stub**: Initialize `.adam/{feature-name}/scratch.md` with:

```markdown
# {Feature Name} - Scratch Notes

## Progress

### Phase 1: {Description}
- [ ] PR 1: {description}
- [ ] PR 2: {description}

### Phase 2: {Description}
- [ ] PR 3: {description}
- [ ] PR 4: {description}

## Current State

**Status**: Not started
**Current phase**: Phase 1
**Current branch**: main
**Last completed**: N/A

## Speedbumps

{Track issues where expected M steps took N steps, M << N}

## Learnings to Codify

{Patterns, gotchas, or improvements to add to skills/rules later}
```

6. **Spec self-assessment**: Before returning control to the user, re-read
   the entire spec (spec.md + all phase-N-implementation.md files) and
   answer each of these questions. Fix every issue you find, then re-read
   once more. Only proceed when every answer is "yes" or "N/A".

   ### Clarity — is it super obvious?

   - **Is every design decision justified?** Not "we chose X" but "we chose
     X because Y, and not Z because W." A reader who disagrees should be
     able to find the tradeoff, not just the conclusion.
   - **Are SQL/code snippets concrete?** If the spec says "upsert," does it
     show the actual mechanism (raw SQL, ORM pattern, error-catch
     fallback)? Especially for anything that doesn't map to a native
     operation of the project's ORM (partial unique indexes, CTEs, raw
     queries).
   - **Are interaction effects documented?** When a new feature changes how
     an existing endpoint behaves (new precondition, new filter, new field),
     is that called out explicitly with the endpoint name and file path?
   - **Are API contracts summarized?** For each boundary the feature crosses,
     is the input/output shape documented in the API Contracts section?
     The human should be able to see data flow across layers without reading
     implementation details.

   ### Implementability — would a context-free agent trip?

   - **Ambiguous file paths**: "update the handler" — which handler? Be
     specific with full paths.
   - **Missing code context**: does the spec reference functions, types, or
     patterns that a fresh agent would need to look up? Inline the key
     signatures or link to the file + line range.
   - **Under-researched areas**: any PR where the spec says "figure out X"
     or "TBD" instead of a concrete plan. Go investigate now and fill it in.
   - **Implicit knowledge**: assumptions about how a system works that aren't
     written down. If you relied on codebase exploration during planning,
     capture the findings in the spec.
   - **Missing error/edge cases**: are there failure modes the acceptance
     criteria don't cover?
   - **Unclear ordering constraints**: would a fresh agent know *why* PR 2
     must come after PR 1? Make dependencies explicit. Don't say "PRs 1–3
     are independent" if PR 2 reads a column that PR 1 creates.
   - **New enum values / event types**: if the spec mentions a new event
     type, enum value, or feature flag that doesn't exist yet, does it
     say where to add it and what file to modify?
   - **Data-access mechanisms**: for each new data-access method, is the
     SQL/ORM approach specified (not just the signature)? Pay special
     attention to upserts, partial indexes, and raw queries.
   - **Query plans checked**: does every net-new non-trivial SQL query have
     a Phase 2c EXPLAIN ANALYZE report listed as a pre-submit acceptance
     criterion, with realistic parameters identified?

   ### Completeness — are there unanswered questions?

   - **Search for TODO, TBD, "figure out", "investigate", "need to confirm"**
     in spec.md and phase-N-implementation.md. Every one must either be
     resolved (with the answer inlined) or explicitly deferred with a
     rationale for why it's non-blocking.
   - **Cross-feature interactions**: does the feature touch anything shared
     (common modules, notifications, serialization boundaries)? If so, is
     the boundary documented?
   - **Rollback story**: if the feature is rolled back, what happens to
     in-flight data? Is the answer written down?
   - **Migration safety**: for schema changes, is the backfill strategy
     specified? Is the migration idempotent? Does it lock tables?

7. **Report self-assessment results to the user.** After fixing all issues
   found in step 6, give a short summary under four headings:

   - **API contracts** — summarize the key API contracts from the spec.
     Show the data flow across layer boundaries: who calls whom,
     input/output shapes, key invariants. This is the most important
     part of the summary — the human trusts the agent to implement
     details correctly but wants to verify the contracts connecting
     layers are right. Use the same pseudocode/shorthand format from
     the spec's API Contracts section.
   - **Is it obvious?** — call out any decisions or mechanisms that were
     ambiguous and what you did to fix them. If nothing was ambiguous,
     say so.
   - **Would a context-free agent trip?** — list the concrete traps you
     found and fixed (e.g. "PR dependency graph was wrong — PR 2
     depends on PR 1, not independent"). If none, say so.
   - **Unanswered questions?** — list any remaining open items and whether
     they're blocking or explicitly deferred. If everything is resolved,
     say so.

   This gives the user a quick read on spec quality without them needing
   to re-read the whole thing.

8. **Inform user**: Spec is ready, they can run `/implement-spec {feature-name}` to begin
