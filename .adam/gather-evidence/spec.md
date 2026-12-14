# gather-evidence: receipts as their own skill

<!--
Pre-review checklist (for agents; hidden in galley):

Distilled from recurring review feedback; walk the whole stack diff against
it after implementation, before requesting review.

Comments (apply `coding-style.mdc`'s Antirez taxonomy):

- Every surviving comment must be classifiable as one of the taxonomy's six
  worthwhile types (function, design, why, teacher, checklist, guide).
  A comment that restates the code is a trivial comment (type 7): delete
  it. Self-evident tracing or logging calls need no comment.
- Function contracts live at the definition, never the call site — the
  reader clicks through (the taxonomy's placement rule for type 1).
- Rubber-duck narration written while implementing does not get committed
  (the taxonomy's meta-lesson): PR-description context — motivation,
  evidence, ticket numbers — belongs in the PR body, not the source. Never
  put issue/ticket identifiers in code or committed docs.
- Inline why/guide comments that survive: one sentence, in the file's
  existing style. Length is earned only by genuine design/teacher comments
  per the taxonomy — AI-sloppy paragraphs are neither.

Naming and links:

- Use the project's established nomenclature; don't coin codenames in
  committed artifacts. Check existing docs for the term the team already
  uses.
- Every link (doc, dashboard, run) carries a terse in-place statement of
  why it's relevant. Tangential links get dropped, not annotated.

Prior art:

- Before proposing a new dashboard, monitor, metric, or doc, search for the
  existing one and extend it when it already covers the problem.
-->

## Problem

Receipts (cite evidence by line range, check each citation against the
writing agent's transcript, refute the high-stakes ones) live inside
`scaffold-docs`. They're useful anywhere an agent claims to have checked
something, so they should be a skill of their own that `scaffold-docs`
calls on.

## Design

- **New skill `skills/gather-evidence/`.** It takes the scripts (`check-receipts.py`,
  `evidence`, `fetch-source.py`), the `receipts/` package, its tests and
  fixtures, and the receipt rules from scaffold-docs' "Receipts" section,
  written generally. Its SKILL.md covers:
  - the citation model: a summary, a pointer, and derived provenance;
  - running commands through the wrapper;
  - checking, the side-by-side read, refuters and coverage;
  - the methods table (an "ID | Value | Method" table, which scaffold-docs
    calls its appendix);
  - the edits check;
  - the lessons the real runs taught.
- **`scaffold-docs` keeps** what's specific to doc trees: markers and
  `lint-markers.py`, stakes per marker, the `receipts/` and `sources/`
  folders, the appendix template, and when in its process the lead runs
  each check. It names `gather-evidence` and links to it wherever it
  relied on the Receipts section before.
- **Paths:** scaffold-docs points at the scripts through the installed
  skill (`~/.claude/skills/gather-evidence/scripts/...`, by way of
  `--print-rules`), not a path inside scaffold-docs.
- **No behaviour change** in the checker; the move uses `git mv`.

## Yak-shave first: explicit types

The repo's coding-style rule says that when a change touches code with
less-than-explicit types, the types get fixed first and called out
separately. `mypy --strict` (run with `uvx`, which needs no install)
reports 22 errors in `receipts/`: bare `dict` and `list` types, untyped
helpers, a `Capture` annotation in `appendix.py` that's never imported,
and a `list` parameter in `check_receipt` that defaults to `()`. The first
commit fixes them, with no behaviour change, and leaves
`uvx mypy --strict receipts check-receipts.py` clean.

## Testing

The same 101 tests pass after each commit, run from the new location, and
both private evals score the same. mypy is clean.

## Feature flags, observability

None. It's a move.

## PR stack

One branch, three commits:
1. explicit types (the yak-shave);
2. move to `gather-evidence`;
3. both skills' texts.

Plus the install link and the skills indexes (`README.md`,
`rules/available-skills.mdc`).
