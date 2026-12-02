---
name: legible-prose
description: >-
  Write and lint prose for a cold reader: a sharp infra engineer from another
  team with no local context. Use when writing issue fields, evidence
  notebooks, specs, ticket bodies, or any reader-facing paragraph. Also use
  when asked to make text "legible", "plain", "for a cold reader", or "less
  jargon", and before publishing agent-authored content. Ships
  `scripts/lint-prose.py` (stdin or files) and optional
  `scripts/lint-notebook.sh <notebook-id>` when Datadog API keys are set.
---

# Legible prose

The reader is a sharp infra engineer from another team. They know what a p95,
RUM, SSR, a fan-out, and a connection pool are. They do not know this
project's names, its history, or how the analysis was done, and they should
not need to. Write so they can act on the text without asking anyone.

## Rules

1. **Lead with the finding.** The first sentence of a field, cell, or section
   states the conclusion. Evidence follows. Caveats and method come last.
   Test: delete everything after the first sentence. The reader still knows
   what you found.
2. **One claim per sentence.** A semicolon is two sentences. Aim for a
   20-word median; the linter flags 35+.
3. **Say what the system does, not what the investigation did.** "Two agents
   independently found" and "re-validated against live data" describe your
   process; the reader wants the fact. State method once, at the end, only
   where it changes how much to trust the number.
4. **Status lives in fields, not prose.** No `VERIFYING 08-26:` or
   `RESHAPED:` labels inside a paragraph. Dated events go in the entity's
   `log[]` (structured trackers) or a dated cell (notebook); state goes in
   `status`.
5. **Corrections replace.** When a number turns out wrong, the prose states
   the right number and the log records the correction. Never
   `(true baseline ~2.3M/day, not 52k -- undercount)` inline.
6. **Keys out of prose.** URLs, file paths, trace ids, hashes, ticket ids,
   and notebook numbers go in link fields, a `Sources` line, or an anchor.
   Link text is the claim the source supports, never `notebook 324579` or
   the URL itself.
7. **Numbers carry provenance once.** A unit, a window, and a source
   (`1.14s p95 · 24h · live`). Hedge once with `~`. Every delta names its
   baseline. No number without a claim sentence to hang on.
8. **Titles are findings or questions, not methods.** "The p95 tail: one
   lookup stalls for 1.9s of 2.1s", not "Modality 2: the p95/p99 shelf".
   "Where the time goes", not "Latency modalities".
9. **Respect the reader.** Do not define p95, RUM, or SSR. No "in other
   words", "note that", "importantly", or restating a claim in a second
   form. Delete throat-clearing. Delete filler adverbs ("very", "really",
   "genuinely", "essentially", "simply"): they add heat, not information.
10. **Plain typography, and no dash habit.** A dash splices two thoughts
    that a comma, a colon, parentheses, or a second sentence would join
    more honestly, and machine-written prose leans on it hard enough that
    readers now flag it. Do not use one. If a genuine interruption needs
    it, `—` is the character (`--` never is), at most once per paragraph.
    `~` for approximately, `·` between a number's parts. Arrows and symbols
    stay in diagrams and tables.
11. **State the claim instead of staging it.** Feature writing sets a beat
    before each fact, and machine prose copies every device. Each has a
    plain form:
    - A question you answer yourself ("The catalyst? A rezoning vote."
      "Why? Because the pool was exhausted."). Write the answer. Questions
      belong in titles (rule 8) and in lists of open questions.
    - A teaser standing as its own paragraph ("There was a catch." "Then
      things got worse."). Delete it. The next sentence already says what
      the catch is.
    - The contrast frame ("not only X but also Y", "it isn't X, it's Y").
      Say Y. If the reader believes X, refute X in its own sentence with
      evidence. A trailing scope note ("all views, not just Activity") is
      fine.
    - The pivot frame ("what started as X is now Y", "X has become Y").
      Say what it is now, with a date. History goes in the log.
    - A label in front of the claim ("What you're looking at: the
      persistence layer." "Honest note: notify is tangled."). Delete the
      label. If the content needs a home, give it a section title.
    - Lists of three for rhythm ("faster, cheaper, and simpler"). Use the
      number of items there are. Cut the one that is padding.
    - An appended tail after a comma ("lines per node, each a drill-down
      link", "the mental model, not the lookup table"). Make it its own
      sentence or delete it.
    - Nominalizations ("the degradation of the p95", "the implementation
      of caching", "the availability of the pool", "the majority of
      stalls"). Make the actor the subject and the action the verb: "the
      p95 degraded", "caching shipped", "the pool was up", "most stalls".

## Three vocabularies

| Class | Examples | Rule |
|---|---|---|
| General infra | p95, RUM, SSR, fan-out, pool queueing, TTL, cold start, cache miss, tail | Use freely. Never define, not even in a glossary. |
| Local project | internal service names, shard keys, feature-flag keys, tier names, ticket prefixes | Define at first use on the page, or in that surface's glossary. Prefer the term the codebase uses (`rg` before coining one). |
| Toolchain | exemplar, core sample, shelf, modality, canonical, EV, band weights, dark time, indicted | Never in reader-facing prose. Say what was found: "one trace", "sampled traces", "the p95 tail", "event loop blocking", "the slow step is". |

## Before / after

Fictional shapes from real failure modes (status labels in prose, process
narration, method before verdict).

**Structured note field.** Before, one field doing three jobs:

> CROSS-ENDPOINT: confirmed independently by two passes; narrative
> re-validated against live data 2026-08-25 (all claims held, volumes were
> understated ~3x by traffic growth). Deletes a vulnerable query running
> ~52k/day; removes ~16.7k downstream calls/day. VERIFYING 2026-08-26:
> all four PRs merged and both gates at 100% prod. Soak: hot-path reads
> -97-98% (true baseline ~2.3M/day, not 52k -- span-sampling undercount),
> 0 missing-row errors.

After, the summary in `note` and the events in `log[]`:

> **note:** The handler did work per request that was either already done
> (re-fetching a row) or almost never changes (resolving metadata). Both
> fixes are live at 100%.
>
> **log 08-25:** Re-checked the claims against live data. All held; volumes
> were ~3x higher than filed because traffic grew.
> **log 08-26:** All four PRs merged, both gates at 100%. Row reads fell
> 97–98% from ~2.3M/day (the filed ~52k was a span-sampling undercount).
> p95 153ms vs ~300ms before; downstream call volume down 60% and falling as
> the 24h cache warms.

**Evidence doc opening cell.** Before: three paragraphs on sampling, how
figures were rendered, and how to regenerate them; the finding arrives in
section four. After, as the first cell:

> The read-only comments API is fast: 177ms p50, 360ms p95 on ~11k
> requests/day (08-26). Serving the UI tab from this read instead of the full
> timeline would remove ~820ms from that gate's p95. Sampling method and
> reproduction steps: last cell.

**Section title and lead.** Before:

> ## Modality 2: the p95/p99 shelf, one stalled point-lookup
> Exemplar: [trace 4820119920106563108](…) (128-bit id 6a8a…), 2,115ms,
> captured 2026-08-22, acme/widgets PR 922. Frozen waterfall, same method as
> above. Same request shape as modality 1, but `loadOwners` balloons to
> 1,920ms of the 2,115ms total…

After:

> ## The p95 tail: one lookup stalls for 1.9s of 2.1s
> Same request shape as the median, but `loadOwners` takes 1,920ms of the
> 2,115ms total, serializing three steps: …
> Source: one 2.1s trace from 08-22 ([trace](…)), rendered offline; see
> Method.

**Sentence surgery (a rank reason).** Before, 58 words:

> Stays P1, rationale hardened (run 2026-08-28): the 08-27 event-loop join
> CONFIRMED timeline's p95 band as db-side with base-rate control (n=19 stall
> traces, 19 tasks, all loop-clean), and a follow-up ticket traced the storm
> class to storage saturation…

After:

> Stays P1. The timeline's p95 stalls are database-side: in 19 stall traces
> the event loop was idle every time (08-27). A follow-up traced the storm
> class to storage saturation.

## Evidence notebooks (markdown cells)

The same rules, applied to cells in Datadog or any markdown evidence doc:

- **Cell 1 is the verdict**: what is slow, why, who owns the fix, in 2–4
  sentences with the headline numbers. A reader who stops here has the
  conclusion.
- **Method, reproduction, and validity checks are the last cell** ("Method"):
  sampling approach, how frozen images were rendered, retention-bias and arm
  checks, regeneration commands. One line per check, not a paragraph.
- **Every widget has a claim caption above it** stating what the reader
  should see ("the shelf between 1–2.5s is database waits"). A bare widget
  is a violation.
- **Section titles are findings** (rule 8). Band labels stay in the title as
  a locator, not as the subject: "The p95 tail: …", "The median: …".
- **Trace ids, PR names, and capture dates are a `Source:` line under the
  finding**, not the opening clause.
- **Titles**: `<endpoint>: where the time goes` or `<question the notebook
  answers>`. Method tags like `(core samples)` or `(runbook)` come off; the
  Method cell says how it was built.
- Archived notebooks keep their banner cell (it is a status, and status
  goes first when it changes what to trust).

## Lint

`scripts/lint-prose.py` is advisory. It reads text from stdin or files and
reports rule hits with excerpts; exit code is 0 unless `--exit-nonzero`.

Inline `[text](https://…)` links still trip `agent-key`, and link text that is
an id, like `[#1234]`, trips `link-text-is-key`. Use reference-style links, or
name the change in prose and put URLs under a Sources line.

```bash
# ${CLAUDE_SKILL_DIR} is this skill's directory (Claude Code fills it in;
# in Cursor use ~/.cursor/skills/legible-prose, in Pi ~/.pi/agent/skills/legible-prose)
# any text
pbpaste | python3 ${CLAUDE_SKILL_DIR}/scripts/lint-prose.py
python3 ${CLAUDE_SKILL_DIR}/scripts/lint-prose.py spec.md notes.md

# optional: Datadog notebook markdown cells (DD_API_KEY, DD_APP_KEY, optional DD_SITE)
${CLAUDE_SKILL_DIR}/scripts/lint-notebook.sh 324579
```

Rules it checks: `long-sentence` (35+ words), `semicolon`, `allcaps-label`,
`agent-key` (URL, path, hash, ticket or trace id in prose), `link-text-is-key`,
`jargon` (with a suggested replacement), `inline-correction`,
`process-narration`, `double-hedge`, `em-dash`, `fake-dash`,
`defines-known-term`. Rule 11's shapes: `leading-question` (a question of
five words or fewer that the next sentence answers) and `teaser-sentence`
(a one-line paragraph of six words or fewer with no number). Also
`label-opener` ("What you're looking at:", "Honest note:", "TL;DR:"),
`contrast-frame`, `pivot-frame`, and `nominalization` (`the X-tion of Y`,
skipping nouns that name things, like `version` and `instance`). Fenced
code is skipped.
A clean run means the mechanical rules pass; rules 1, 3, 8, 9 and the
lists-of-three check in 11 still need a reader.

## Where this applies

- Structured issue or mission-control fields: put status in fields, findings
  in summary prose, dated events in `log[]`.
- Endpoint or latency evidence notebooks: verdict first, Method last, claim
  captions on every chart.
- Specs and doc trees (`scaffold-docs`): topic docs already lead with
  Purpose → Evidence → Implications; this skill governs the sentences inside.
- Issue tracker bodies and PR descriptions.
