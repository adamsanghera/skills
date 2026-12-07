# Checkable verification claims for scaffold-docs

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

This file is tracked in the repo. Keep it generic: the eval it cites is
private and holds work names, so none of them belong here.

## Problem

`scaffold-docs` hands verification to sub-agents ("check this claim, then
remove its marker"). Sub-agents often report success without doing the
work: a search they never ran, a doc they never opened, a quote that is in
no page they fetched, the neighbouring fact checked instead of the marked
one, or a wrong inference from code they did read. The lead can't tell from
the report, and reading every transcript costs too much. "The lead re-checks
harder" is what was already failing.

## Design: four layers, cheapest first

1. **Receipts.** For every claim it verifies or marker it resolves, the
   agent writes one JSON line: the claim verbatim, a verdict, and evidence
   items. Each item is a file path, URL, or command plus an exact quote from
   its result. A claim of absence cites the exact search and its hit count.
2. **Receipt check (script, no model).** Every evidence item must match a
   real tool call in that agent's transcript, and every quote must appear in
   that call's result. Calls that write (Edit, Write, Bash heredocs into a
   file) never count as evidence, or a receipt copied into notes verifies
   itself. A claim with no receipt fails.
3. **Side by side.** The lead reads each claim next to its quote. Catches
   "checked the neighbouring fact".
4. **Refuter.** For high-stakes claims only, a separate agent gets claim,
   receipt and source and tries to disprove it. The only layer that catches
   wrong inferences.

### Finding the sub-agent's transcript (verified 2026-12-07)

The Agent tool's result in the lead transcript carries
`toolUseResult.agentId`, and the sub-agent's transcript is
`~/.claude/projects/<project-slug>/<lead-session-id>/subagents/agent-<agentId>.jsonl`.
So the lead can locate it without the sub-agent reporting its own id.
Checked on one real lead session with several sub-agents. The tool result
tells the model not to show the id to the user; the lead only needs it to
pass to the checker, so that's fine.

### WebFetch

WebFetch returns a model's summary, not the page. A quote check against it
can false-alarm (real quote missing from the summary) or false-pass (a
paraphrase quoted back). Receipts quoting a web source cite a raw fetch
(`curl -sL <url> -o <file>` then `grep`), and WebFetch quote checks are
reported as advisory, never as a pass.

## Decisions

```galley-field id=who-writes-receipts group=decisions
**Who writes receipts?** Only sub-agents, or the lead too? (The eval has
one case of the lead making an unsupported claim about its own infra.)
```

**Decided (Adam):** "I just want the principal making the claim to be
writing the receipt, irrespective of whether it's a lead or sub-agent."
(This replaces his first answer, which read the question as the lead
writing receipts on a sub-agent's behalf.)

So whoever makes a claim writes its receipt, and the checker runs against
that agent's own transcript:

- **Sub-agent:** its brief says its receipts will be checked against its
  transcript after it returns. The lead finds that transcript from the
  Agent result's `agentId`.
- **Lead:** it finds its own transcript from `$CLAUDE_CODE_SESSION_ID`
  (verified 2026-12-07: the variable matches the session's file name,
  `~/.claude/projects/<project-slug>/<session-id>.jsonl`). A failed lead
  receipt has nobody to send back to, so the lead redoes the check itself
  or leaves the marker in place.

This covers the eval's lead failure, so the checker can be scored on it.

```galley-field id=failed-receipt group=decisions
**What does a failed receipt do?** Block the marker deletion outright, or
send it back to the sub-agent once and then block?
```

**Decided (Adam):** "send it back to the sub-agent imo"

The lead sends the checker's failures back to the same sub-agent (via
SendMessage, so it keeps its context) and re-checks the new receipts. One
round only: if they fail again, the marker stays, and the lead logs the
claim in `scratch.md` as unverified. Unbounded retries would reward an agent
for producing receipts that pass rather than doing the check.

```galley-field id=high-stakes-tagging group=decisions
**Who tags claims high-stakes for the refuter?** A fixed list in the skill
(locks and transactions, our own code or infra, compliance and vendor
facts), or each tree's documentation plan?
```

**Adam's direction:** "this is a good question that I'm open to
suggestions on. I feel like it should be pre-sub-agent, so that sub-agents
know how hard to work to chase down leads."

**Decided (Adam approved the proposal):** the lead tags every marker with a stakes
level when it writes the sub-agent's brief, before dispatch.

- The skill ships a fixed default list of high-stakes kinds:
  - strong guarantees or claims about correctness and ordering, including
    but not limited to control-flow semantics, what is or isn't a critical
    region under concurrency (locks, transactions), and error handling or
    disaster recovery;
  - claims about our own code or infra;
  - compliance and vendor facts;
  - any claim of absence ("X is not in the repo").

  Each kind carries a one-line example in the skill, so leads apply the
  broad first kind the same way.
- A tree's documentation plan can add kinds to that list but not remove
  any.
- The brief tells the sub-agent each marker's level and what it means:
  high-stakes claims get a refuter, so the sub-agent should read the
  source itself and quote it rather than infer, and run absence searches
  with more than one pattern.

The case against: the lead tagging at brief time is itself an unchecked
judgment, and a lead in a hurry will under-tag. The fixed floor is what
limits that.

## PR stack

Local commits on one stack, reviewed in galley before anything is pushed.

1. **Receipt format and checker.** `skills/scaffold-docs/scripts/check-receipts.py`,
   ported from the eval's checker and trace parser. Takes a receipts JSONL
   file and a transcript (or a lead transcript plus agent id). Exits 1 on
   any failed receipt. Format documented in the skill, receipts written to
   `receipts.jsonl` beside the tree's `scratch.md`.
2. **scaffold-docs skill text.** Briefs require receipts; the lead runs the
   checker before accepting any marker deletion, reads claim and quote side
   by side, and sends high-stakes claims to a refuter. Lead claims about own
   code or infra need receipts (pending the open question). Fold in a
   marker-spelling lint: drifted spellings hid open markers from the grep.
3. **Score layers 3 and 4** on the private eval (no repo change, or a
   scorer only if it can stay generic). Expected: three wrong claims fall to
   side-by-side, two to the refuter. Measure the refuter's cost per claim.
4. Later, only if another skill hands off verification: move the checker to
   its own skill.

## Feature flags

None. This is skill text and a script; the "flag" is whether a tree's lead
follows the new section. Old trees keep working.

## Observability

The checker's own output in each tree's `scratch.md`: receipts checked,
failed, advisory. Over time, the eval is the measure.

## Testing

- The private eval is the regression suite: `python3 -I score.py` there must
  stay green with the shipped checker swapped in (catches 4, misses 0, no
  false alarms).
- The write-exclusion regression: without it, the "search it never ran"
  case passes. Check this by disabling the exclusion once and seeing the
  scorer fail.
- Generic fixture tests in the repo (a tiny made-up transcript and receipts
  file) so the script is testable without the private eval.

## What would change the plan

- If layers 3 and 4 show most real failures are wrong inferences, receipts
  matter less and the refuter is the main lever.
- If transcripts move or vanish before the lead checks them (Claude Code
  prunes old ones), the lead must run the checker as soon as the sub-agent
  returns, not at the end of the tree.
