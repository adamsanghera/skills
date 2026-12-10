# Receipts v2: cite, don't copy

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

This file is tracked in the repo. Keep it generic: the run it learns from
and the eval it tests against are private, and hold work names.

## Problem

Receipts shipped on 2026-12-08 (`.adam/subagent-receipts/spec.md`). Their
first real use was a large research tree: 39 verifier agents, 15 refuters
and 4 fold agents. An agent that ran it sent back feedback, and the run's
own checker output backs most of it:

- **576 receipts were checked on the first pass, and 71 failed.** The
  reasons, out of 80: 45 quote not in the result, 12 no evidence, 11
  command not matched, 6 `hits: 0` with output, 3 no quote, 2 file not
  matched, 1 fetch-source.
- **Most quote failures were copying errors.** Of the 41 quotes still
  failing after the one retry, 19 match once whitespace is collapsed and 4
  are stitched together from separate lines. 8 match in part. 10 appear
  nowhere in the agent's results: some are paraphrases presented as
  quotes, and the strict check was right to fail them.
- **27 claims were restored as unverified** because their receipts failed
  twice, most of them probably true.
- **The `EVIDENCE=1` marker was misplaced** (`cd X && EVIDENCE=1 cmd`,
  chained commands) often enough that the lead wrapped the checker to
  accept it.
- **Agents added keys the checker rejects** (`doc`, `note`), because the
  brief asked for them: the brief drifted from the checker.
- **The errors that mattered got through.** They were disproofs that
  used a different method than the doc's original number, a "separate
  phase" read as a commit, and `hits: 0` from `test -f`, which prints
  nothing either way. Receipts catch fabricated evidence. They don't
  catch wrong inferences.
- **Evidence from MCP tools (metrics, database queries) couldn't be
  checked at all** without a lead-side wrapper.

- **Unresolved receipts were failed for having no evidence**, though they
  claim nothing and their marker stays (11 cases).

Scored on the private eval built from the run (580 cases, 559 scored), the
checker as the run used it gives 490 ok, 44 false alarms, 23 caught and 2
misses. The false alarms are honest evidence that failed: 17 fall to item
1 below, 16 to item 2, and 11 to item 10. The two misses are a `test -f`
absence claim (item 3) and a count marked verified that its agent couldn't
reproduce (item 7, or the refuter). The 23 caught include quotes found
nowhere, two searches cited only in the agent's own notes, and searches
whose output contradicts the claim: nothing in v2 may let those through.

The pattern: strictness was right, but hand-copying and remembering
conventions made honest agents fail. Moving that work into tools lets the
checker get stricter while agents fail less.

## Design

Decided 2026-12-09 (Adam: "that sgtm let's build it"). Items are ranked
by what each would have saved in the run.

1. **Cite line ranges, and let the checker extract the text.** A file or
   saved page is cited as `"lines": "330-334"`, a command as a capture plus
   lines of its numbered output, and a tool call by name and arguments.
   The checker reads those lines back out of the transcript and prints
   them beside the claim, at most 80 lines per citation. No agent-typed
   text reaches the reader, so a fabricated or trimmed quote can't exist.

   Decided 2026-12-10 against adding a short verbatim "says" phrase
   inside the cited lines. A phrase the agent picks is a partial quote,
   which invites misleading editorializing (Adam: "fabricated quotes is
   much much worse than honest receipts failing"). The cost: pointing at
   real lines that don't support the claim is caught only by the side-by-
   side read and the refuter, as it was in v1 for real quotes.
2. **An evidence wrapper with captures replaces `EVIDENCE=1`.**
   `scripts/evidence --cwd <abs dir> -- <cmd>` runs one command, prints a
   capture ID and its output, and refuses output suppression
   (`>/dev/null`, `|| true`). Receipts cite `"capture": "c-3f9a2b"` plus an
   output line range.

   Many sub-agents run it at once, so it keeps no shared state:
   - **No counter.** A capture ID is random per call. The checker reads
     one agent's transcript at a time, so an ID only has to be unique
     there.
   - **No files.** The checker trusts only the transcript. A capture file
     could hold only output the agent never saw (past the Bash tool's
     truncation), which a receipt mustn't cite, and the agent could
     rewrite it. Dropping files removes the race and a forgeable artifact.
   - **No working-directory state.** `--cwd` is required and absolute, so
     no call depends on an earlier `cd`.

   Test it by starting many wrappers at once. Every ID must be unique, and
   no call's output may appear in another's.
3. **`hits: 0` only from a search.** An absence claim's command must be a
   search (grep, rg, git grep, find, a SQL count) with nothing suppressed.
   High-stakes absence claims need two searches with different patterns.
4. **Tool evidence.** `{"kind": "tool", "tool": ..., "args": {...}}`
   matches the agent's own call to any tool (MCP included) by name and
   arguments, with its result quoted or cited by line.
5. **Rules generated from the checker.** `check-receipts.py --print-rules`
   prints the schema and "How the checker matches" for the brief, and
   `--preflight` checks only format, so agents can run it themselves
   without being able to make a weak receipt pass.
6. **Every high-stakes receipt has a refuter receipt.** The checker lists
   high-stakes markers with no refuter receipt, including the ones a
   refuter survived.
7. **An appendix number is checked by re-running its method.** Each
   appendix row records an ID, the value as the docs state it, and its
   method: the exact command `scripts/evidence` ran, or a tool call with
   its arguments. With `--appendix`, a receipt whose claim states a row's
   value can be `verified` or `disproved` only if it re-ran that method
   exactly, and a row with no method allows only `unresolved`. Verified
   receipts are covered too: the run's call-site count was verified
   without anyone reproducing it.
8. **Check doc edits against receipts.** Snapshot the tree before agents
   start. Afterwards, diff each agent's edits. A removed marker or changed
   claim with no receipt fails, and so does an edit outside the agent's
   files. Each verdict must match its edit: for verified the marker is
   gone, for unresolved it is still there, and for disproved the claim
   changed. Needs each agent's
   files in a form the checker reads.
9. **The lead pre-fetches shared sources** into `sources/` before the
   fan-out. Skill text only.
10. **An unresolved receipt needs no evidence.** It claims nothing and its
    marker stays, so the checker passes it and lists it apart.

11. **Evidence items read like citations** (added 2026-12-10, from Adam's
    research-paper model: you may quote or summarize, but you must cite
    with a locator, and the point is to make refuting cheap, since abuse
    can't be prevented). Each item has:
    - a pointer: the line-range citation of item 1;
    - a `summary` the agent writes: dry, neutral, possibly quoting, with no
      analysis;
    - how and when it was accessed, which the checker derives from the
      transcript and never takes from the agent. That covers the tool or
      command, the access time, the git commit the file was read at
      (recorded by the wrapper), and a page's `Last-Modified` (recorded by
      fetch-source).

    An advisory lint (`--lint`, run by the agent) flags analysis words in a
    summary, and quoted text that isn't in the cited lines (quotation marks
    or backticks in a summary, quotation marks in the claim). It writes its
    findings into the receipt. The lead's check fails only when the
    recorded findings differ from the lint's, so findings can be kept but
    not hidden. On the run's cases it raised one finding in 580: a claim
    that quoted its source with "the" for "The".

Rejected: checking lock and commit order from cited line numbers. Line
order isn't execution order (loops, branches, early returns, async), and
a pass would give false confidence on the claims where being wrong costs
most. Those stay with the refuter.

## Testing

The private eval gains cases from this run before any checker change, so
each PR shows which failures it fixes and that it catches no fewer real
errors. Every PR reports the eval's false alarms and misses before and
after, and misses must not rise.

Items 1 and 2 change the receipt format. The eval scores them by
converting each case's v1 receipt the way an agent would have written it.
A quote becomes the line range of the result that holds it, and a command
becomes its capture. A quote found nowhere has no line range, so it still
fails. The run's content is replaced with lorem ipsum, consistently in
each case's receipt and transcript, so exact-match relations survive.
Every case is checked to give the same result before and after
scrubbing, and a fresh-eyes agent reviews the scrubbed cases for leaks.

## Feature flags

None, and no v1 compatibility (Adam, 2026-12-09: "no feature flags.
force agents to switch over"). Once line ranges and the wrapper land, the
checker rejects `quote` and `EVIDENCE=1` receipts with an error that
names the replacement. A tree with v1 receipts re-verifies in v2.

## Observability

The checker's summary per task (pass, unconfirmed, fail, by reason),
appended to the tree's `scratch.md`. The run above is the baseline.

## PR stack

1. Eval: lorem-ipsumed cases from this run (private, no repo change).
2. Checker: `hits: 0` search rule, `--print-rules`, `--preflight`,
   refuter coverage, unresolved receipts (items 3, 5, 6, 10).
3. Checker and skill: line-range citations, the evidence wrapper and tool
   evidence (items 1, 2, 4). Replaces `quote` and `EVIDENCE=1`. Tool
   evidence lands here so it cites line ranges from the start.
4. Skill and template: recorded methods, and the disproved-number rule
   (item 7).
5. Checker: edits against receipts (item 8).
6. Skill: pre-fetching (item 9), folded into whichever PR touches the
   brief first.
