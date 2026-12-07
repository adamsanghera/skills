---
name: scaffold-docs
description: Build a documentation tree to map a large or ill-defined problem space before implementation planning begins. Use when the problem is too fuzzy for a spec, when the user says "let's investigate X", "help me understand Y before we plan", "document what we know about Z", or when a project needs exploratory research across code, databases, external systems, and prior art before any PRs make sense. Upstream of `/create-spec`.
---

# Scaffold Docs

Build structured documentation for a problem space that is too large or
ill-defined to jump straight into implementation planning. The output is
a directory tree that serves as scaffolding for the eventual
`/create-spec` → implementation workflow.

## When to Use

- The problem space is fuzzy — you don't yet know what decisions need making
- Multiple subsystems, external references, or unknowns need mapping
- The user wants to build conviction before committing to an approach
- Investigation will span multiple sessions and needs to be resumable
- The eventual output is a body of reference material, not a set of PRs

## When NOT to Use

- You already know the problem and solution shape → use `/create-spec`
- You're triaging bugs or support issues → just triage them
- You need a single-page explainer → just write the doc directly

## Relationship to Other Skills

```
/scaffold-docs → /create-spec → /implement-spec
    ↑                                  ↑
 "what's the       "ok here's       "build
  problem?"         the plan"        it"
```

## Project Root

By default, docs live in `docs/{project}/`. This keeps investigation
artifacts checked in alongside other repo documentation.

If the user specifies a different path, use that instead.

## Output Structure

```
docs/{project}/
├── documentation-plan.md
├── scratch.md
├── appendix-data-sources.md
├── figures/                        # SVG visual guides, named {doc-stem}-{what}.svg
├── receipts/                       # {task}.jsonl per sub-agent task, lead.jsonl (see Receipts)
├── sources/                        # web pages saved by fetch-source.py, for receipts to quote
│
├── {N}0-{series-name}.md          # Series index (every series gets one)
├── {N}1-{topic}.md                # Topic docs within the series
├── {N}2-{topic}.md
│
├── {N}{N}-{series-name}/          # Subdirectory when a series has many docs
│   ├── 00-overview.md             # Series index (same role as {N}0 above)
│   ├── 01-{topic}.md
│   └── {sub-grouping}/            # Further nesting when warranted
│       └── {name}.md
│
└── reviews/
    ├── 00-summary.md
    └── {filename}.review.md
```

## Templates

Read these from the skill directory when creating files:

| File | Template | When to create |
|------|----------|----------------|
| `documentation-plan.md` | [`templates/documentation-plan.md`](templates/documentation-plan.md) | Phase 1: always |
| `scratch.md` | [`templates/scratch.md`](templates/scratch.md) | Phase 1: always |
| Series index (`x0`) | [`templates/series-index.md`](templates/series-index.md) | Phase 1: one per planned series |
| Topic doc | [`templates/topic-doc.md`](templates/topic-doc.md) | Phase 2: one per investigation thread |
| `appendix-data-sources.md` | [`templates/appendix-data-sources.md`](templates/appendix-data-sources.md) | When any doc first cites a statistic or metric |

For what a finished `documentation-plan.md` looks like, see
[`examples/documentation-plan.md`](examples/documentation-plan.md). It is
a reference for Phase 1, Step 2, not a template to copy.

## Naming and Numbering: The Dewey Decimal System

The doc tree uses a Dewey Decimal-style numbering scheme. Think of it
like a library: the tens digit is the *section* (a topic area or
abstraction layer), and the ones digit is the *shelf* (a specific doc
within that section). This makes the tree scannable — a reader can
look at filenames alone and understand both the structure and the
narrative arc.

### Decades = sections / abstraction layers

Each decade (`0x`, `1x`, `2x`, ..., `9x`) represents a section of the
investigation, typically at increasing levels of abstraction. Lower
numbers describe the system as it exists; higher numbers describe what
we want to change.

Example from a database-scalability investigation:

| Decade | Section |
|--------|---------|
| `0x`   | Tables, types, extensions, entity graphs — the raw database |
| `1x`   | The data-access layer and query patterns — how code talks to the database |
| `9x`   | Sharding strategy, partition keys, destination options — what to change |

Example from a code-review-tool investigation:

| Decade | Section |
|--------|---------|
| `0x`   | Prior art — how existing review tools model the problem |
| `1x`   | Our data models — PR, revision, stacking, review, mergeability |
| `2x`   | Business logic and serialization boundaries |
| `3x`   | Event infrastructure — change feeds, webhooks, audit logs |

A good heuristic: lower decades are more grounded and factual (things
that exist and won't change), higher decades are more speculative and
malleable (things we're still deciding). Decades can also represent
parallel workstreams at the same level when that fits better.

Not every project needs many decades. A simpler investigation might
only use `0x` and `9x`.

### `x0` = section index

Every decade gets an index doc at position `0` — the card catalog for
that section. Examples: `00-overview.md`, `10-overview.md`,
`90-scaling-overview.md`. Use the series-index template.

The index doc is the entry point: it explains what the section covers,
links to every doc in the section, and summarizes key findings.

### `-` separates parallel topics within a section

Docs within a decade are siblings, not a hierarchy. Use `-` to
separate the section number from a topic identifier:

- `98-01-data-model-and-query-compatibility.md`
- `98-02-routing-and-shard-key-correctness.md`
- `98-03-transactions-consistency-and-hot-state.md`

These are parallel concerns shelved in the same section, not steps in
a sequence.

### Special positions

| Position | Role |
|----------|------|
| `x0`     | Section index/summary (every decade gets one) |
| `97`     | Decision documents — singular important choices |
| `98-NN`  | Concern deep-dives — one per risk area |
| `99`     | Cross-cutting summary / rollup |

### When to use a subdirectory

When a section has ~5+ files, or when it naturally contains
sub-groupings (e.g. `1x-models/`, `workload-taxonomy/domains/`).
The subdirectory gets its own `00-overview.md` index — the same
Dewey Decimal pattern applies recursively inside it.

## Inline Markers

Use these grepable markers consistently throughout docs. They let
future agents and human reviewers quickly find what needs attention.

Each marker gets a kebab-case ID so they can be tracked, deduped, and
referenced across docs: `MARKER(type:id)`.

| Marker | When to use | Example |
|--------|-------------|---------|
| `TODO(author:id)` | Needs human input — a decision, detail, or clarification only the author can provide | `TODO(author:clarify-ownership)` |
| `TODO(investigate:id)` | Needs agent investigation — answerable by reading code, docs, or data | `TODO(investigate:ci-data-models)` |
| `NOTE(unverified:id)` | A claim or assumption not yet validated against code or data | `NOTE(unverified:repo-shard-key-viable)` |
| `NOTE(boundary:id)` | An ownership boundary or external interface that needs confirmation | `NOTE(boundary:auth-provider-owns-rbac)` |
| `NOTE(simplification:id)` | A place where we're intentionally simplifying from the source material | `NOTE(simplification:collapsed-branch-protection)` |
| `FUTURE(id)` | A deliberate deferral of a known improvement or feature. Not a TODO (those are immediate). Captures "we thought about it, decided not now, and want to find it later." | `FUTURE(three-way-interdiff)` |

IDs should be unique within a project. Reuse the same ID across docs
when multiple docs reference the same open question.

During validation (Phase 3), review agents should flag remaining
`TODO(author:*)`, `TODO(investigate:*)` and `NOTE(unverified:*)` markers
as issues. `NOTE(boundary:*)` and `NOTE(simplification:*)` are
informational and don't need resolution.

Spell markers exactly as the table does. A drifted spelling such as
`NOTE(investigate:x)` hides an open marker from every grep for the real
forms. `scripts/lint-markers.py docs/{project}` lists misspelled markers
and counts open ones; run it before any "no open markers" claim.

## Receipts

Whoever verifies a claim or resolves a marker, sub-agent or lead, writes a
receipt for it: one JSON line naming the evidence and quoting it. A script
then checks each receipt against the transcript of the agent that wrote
it. This exists because agents report checks they never ran, cite docs
they never opened, and quote pages that don't say it, and their final
reports read the same either way.

```json
{"marker": "peak-overlap", "claim": "Peaks above maxReplicas come from rollout overlap.", "verdict": "verified", "stakes": "high", "evidence": [{"kind": "file", "source": "orders-worker/values.yaml", "quote": "autoscaling:\n  minReplicas: 4\n  maxReplicas: 40\nstrategy:\n  rollingUpdate:\n    maxSurge: 50%"}, {"kind": "command", "source": "git log -S maxSurge -- orders-worker/", "quote": "a1b2c3d raise maxSurge to 50% for faster rollouts"}, {"kind": "command", "source": "grep -rn replicas orders-worker/hpa-overrides/", "hits": 0}]}
```

- `claim` is the claim exactly as the doc states it. Don't paraphrase.
- `verdict` is `verified`, `disproved` (the doc was corrected), or
  `unresolved` (the marker stays).
- `stakes` is `high` or `normal`, copied from the brief (see below).
- Each evidence item is a `file`, `url` or `command`, and every one
  carries a `quote` copied from what it returned. A path alone proves
  only that the agent touched the file. Quote too much rather than too
  little. Take whole lines and the context around them, never just the
  fragment that sounds right.
- A search that found nothing has nothing to quote. Give `"hits": 0`
  instead, with the exact command, and the checker confirms its output was
  empty. That covers every claim of absence.
- WebFetch is fine for reading and skimming, but it is never receipt
  evidence. It returns a model's summary, so a quote from it may be a
  paraphrase, and the checker marks any URL cited from it UNCONFIRMED.
  Fetch every page a receipt will cite with `scripts/fetch-source.py <url>`. `fetch-source.py` saves the page's text to
  `sources/` and prints where. Read or grep that file, then cite the page
  as `{"kind": "url", "source": "<url>", "quote": ...}`. The checker
  follows the URL to the saved file and finds the quote there. Delete
  saved pages the docs don't end up citing.

**How the checker matches.** Write receipts to pass these rules, which
are all it checks. Paste this list into every brief that asks for
receipts.

- **Mark every Bash command you may cite.** Start it with `EVIDENCE=1 `,
  as in `EVIDENCE=1 git log --oneline -S maxSurge`. The assignment does
  nothing when the command runs. The checker ignores every Bash call
  without it, so an unmarked command can never be evidence, and neither
  can a script that writes notes. Read and Grep need no marker.
- A `command` item matches a marked Bash call whose command, after
  `EVIDENCE=1 `, is exactly the cited command, character for character.
  Cite it as you ran it, without the marker, including any `cd … &&` or
  `| head`.
- A `file` item matches a Read or Grep call, or a marked Bash call, whose
  input contains every segment of the path. Segments split on `/` and
  spaces, and case is ignored.
- A `url` item matches only through `fetch-source.py`: the URL must
  appear in a `saved <url> to <path>` line it printed. The quote is then
  checked against calls whose input names the saved file.
- A `quote` must appear verbatim in the output of a call that matched:
  same case, same whitespace, same punctuation. Copy it from the tool
  output. Don't fix typos, re-indent, join or split lines, or mark gaps
  with `...`. To quote two separate places, give two evidence items. The
  only thing removed before matching is the line number and tab Read puts
  before each line, which are Read's, not the file's.
- `"hits": 0` passes when a matched call's output is empty, apart from
  the harness's own notes.
- Calls that write files never match: Edit, Write, and a Bash heredoc
  whose first line sends its text into a file (`cat > notes.md <<EOF`).
  Writing your evidence into notes doesn't verify it.

Receipts go in `receipts/{writer}.jsonl` beside `scratch.md`: one file
per sub-agent task, and `receipts/lead.jsonl` for the lead.

**Stakes.** The lead decides each marker's stakes when it writes the
brief, so the sub-agent knows how hard to dig. These kinds are always
`high`. A tree's `documentation-plan.md` can add kinds but not remove any:

- Strong guarantees or claims about correctness and ordering: control-flow
  semantics, what is or isn't a critical region under concurrency (locks,
  transactions), error handling and disaster recovery. ("The status
  update commits before the slow call, so no row lock is held during it.")
- Claims about our own code or infra. ("orders-worker runs 40 replicas
  at peak.")
- Compliance and vendor facts. ("The vendor retains logs for 30 days.")
- Claims of absence. ("Nothing else writes to this table.")

A `high` claim gets a refuter (see Resolving markers), so its sub-agent
should read the source itself rather than infer from a neighbour, and
search for an absence with more than one pattern.

**Checking.** Run the checker as soon as an agent's receipts exist:

```bash
scripts/check-receipts.py receipts/{task}.jsonl --agent <agentId>   # a sub-agent's
scripts/check-receipts.py receipts/lead.jsonl --lead                # your own
```

The `agentId` is in the Agent tool's result. Each receipt prints as PASS,
FAIL or UNCONFIRMED, with its claim beside its evidence. Calls that write
(Edit, Write, a heredoc into a file) never count as evidence, so copying
evidence into notes doesn't verify it.

## Investigation Tools

Code search and reading is the default, but several other tools produce
higher-quality evidence:

- **Database inspection**: Query the project's database(s) for table
  shapes, sizes, index health, write rates, query plans. Essential for
  any investigation that touches data storage.
- **Observability tooling**: Pull logs, metrics, traces, and dashboard
  data for runtime behavior — traffic patterns, latency, error rates,
  hot paths.
- **Web search / `WebFetch` / `scripts/fetch-source.py`**: External
  documentation, reference implementations, vendor docs. Search and
  WebFetch to find and skim pages. Fetch any page you'll cite with
  `fetch-source.py` (see Receipts), since WebFetch isn't receipt evidence.
- **Git history / `git log` / `git blame`**: Understand *why* code was
  written the way it was.
- **Other codebases**: Reference implementations from other projects
  solving similar problems.

Cite sources when documenting findings. Uncited statistics get flagged
during validation.

## Process

### Phase 1: Agree on the Layout

This phase is collaborative and iterative. The goal is to agree on a
Dewey Decimal structure *before* doing any substantive investigation.
Do not start writing findings until the layout is settled.

**Step 1 — Draft the layout.** Based on the driving question and known
unknowns, propose a full tree: which decades exist, what each section
covers, what docs go in each section. Write this into
`documentation-plan.md` under "Expected Doc Tree Shape."

**Step 2 — Iterate with the user.** Present the layout and ask for
feedback. Expect multiple rounds. Before the first round, read
[`examples/documentation-plan.md`](examples/documentation-plan.md): a
plan at lock after three review rounds, prefaced by what those rounds
changed. Walk each draft against those lessons before presenting it.
Key things to align on:
- Are the sections complete? Any missing areas?
- Are the abstraction layers right? (grounded → speculative)
- Which sections are we *confident* about vs. which are provisional?
  Mark provisional sections explicitly — it's fine to start with some
  sections marked `TODO: structure based on Nx results`.
- Where are the ownership boundaries between sections?
- Does the layout feel carve-able — could different people own
  different sections?

**Step 3 — Lock the layout.** Once both sides are satisfied, finalize
`documentation-plan.md` and seed the tree:
- Write `documentation-plan.md` from template.
- Seed topic files from the topic-doc template. Each starts with
  `# Title`, `## Purpose`, and questions to answer.
- Create a section index (`x0`) for each planned decade.
- Create `scratch.md` from template.

The layout isn't immutable — it will evolve during investigation — but
it should be stable enough that agents can work autonomously within
a section without needing to renegotiate the structure.

### Phase 2: Investigate (Mostly Autonomous)

Once the layout is agreed, investigation is largely autonomous. The
agent's job is to fill in the seeded docs with real findings while
maintaining three kinds of consistency across the tree:

- **Structural**: every doc follows the topic-doc template shape
  (Purpose → Evidence → Implications). Section indexes stay current.
- **Tonal**: docs are factual reference material, not persuasive prose.
  Same level of detail and citation rigor throughout.
- **Coined terms**: when a doc or series introduces project-specific
  vocabulary, open with a **Terms** section (series indexes: a short **Terms
  used below**) before using the words in findings. Give one worked picture
  (a number line, example IDs, or one record's rows) per coined term — a
  formula alone is not enough.
- **Connective**: docs cross-reference each other. When a finding in
  one doc is relevant to another, add the link immediately.

**Between series — synthesize and seed forward.** When a decade is
complete, before starting the next one:
1. Read the Implications sections of every doc in the completed series.
2. Identify the tensions, themes, and open questions that emerged.
3. Summarize these in the completed series' `x0` index under Key
   Findings.
4. Use them to frame the questions in the *next* series' topic docs.
   Each tension becomes a "Questions to Answer" item in the
   downstream doc that needs to resolve it.

This is how the narrative arc builds: `0x` surfaces facts, the
synthesis step distills tensions, and `1x` docs are seeded with
those tensions as their driving questions. The investigation doesn't
start from a blank slate — it starts from the unresolved threads of
the previous series.

The core loop within a series:

1. **Choose the next topic** from the investigation queue in `scratch.md`.
2. **Investigate** using the tools described in "Investigation Tools."
3. **Write findings incrementally** — don't hoard for a big write-up.
4. **Track new questions.** One finding typically spawns 2-3 new
   questions. Add them to the investigation queue.
5. **Update `scratch.md`** with session progress.
6. **Before calling a doc done, ask where a picture would help** (see
   Visual guides below). When in doubt, draw it.

**Visual guides.** As a rule of thumb, draw a figure when a doc holds
any of:

- hierarchical or compartmentalized information (layers, ownership,
  what contains what),
- many nouns with dense relationships between them (services, tables,
  teams, and who calls or points at whom),
- information that varies over time (timelines, state changes, rollouts).

The rule exists to force the question, not to answer it. Err toward
drawing: a review pass can trim a figure that doesn't earn its place,
but nobody adds the one that was never drawn. Prefer an SVG drawing to a
table, too. Draw it as a hand-written SVG:

- Save it as `figures/{doc-stem}-{what}.svg` and embed it with
  `![what to notice](figures/{doc-stem}-{what}.svg)`. SVG is text, so it
  diffs, and it renders in galley's docs view and on GitHub.
- One idea per figure. Let the figure carry what it shows, and don't
  re-describe it in prose: the text around it says what to notice and
  what it means, and the alt text says the same in one line.
- Labels are `<text>` elements, not paths, so they stay searchable and
  editable. Use a `viewBox` with no fixed size, a system font, a white
  background rect so it reads in dark mode, and two or three colors.
- A figure is a claim like any other: one drawn from code or data cites
  its source in the sentence that introduces it.
- Look at it before you call it done. `qlmanage -t -s 1000 -o /tmp/figs
  figures/x.svg` writes a PNG you can open with the Read tool. Fix
  overlapping text, clipped labels, and arrows that point at nothing.
- For charts of real numbers, follow the `dataviz` skill instead.

**Sub-agents**: When the investigation queue has 3+ independent threads,
spawn sub-agents to parallelize. Each sub-agent gets:
- A specific topic and its questions
- The list of files it owns (reads and writes)
- A strict instruction to not edit files outside its assignment
- The three consistency expectations above
- The visual-guide check: which of its docs earn a figure
- Its markers to resolve, each with its stakes, and its receipts file
  (`receipts/{task}.jsonl`). Say that the lead will check every receipt
  against the sub-agent's transcript after it returns, and paste the
  receipt format and "How the checker matches" from Receipts above.
- That WebFetch is fine for skimming but never counts as receipt
  evidence: every page it cites must come from `fetch-source.py`

File ownership boundaries are critical. Sub-agents that share files
will clobber each other.

On Claude Code, pass `model: sonnet` to the Agent tool for topic, fold,
review and copy-write sub-agents. The lead stays on the session's model.

After parallel topic sub-agents finish a series, spawn one **fold**
sub-agent that owns every doc in the series and merges cross-doc routing
notes (the lead should not edit those files in parallel). When a series
completes, synthesize tensions in the series `x0` overview before
starting the next decade.

Parallel sub-agents should not each `mem add` the same fact — the lead
merges duplicates and reindexes once.

**Resolving markers**: As investigation proceeds, actively resolve
`TODO` and `NOTE(unverified:*)` markers:
- `TODO(investigate:*)` — resolve by doing the investigation and
  replacing the marker with findings.
- `TODO(author:*)` — batch these up and ask the user periodically.
  Don't block on each one individually; collect related questions and
  ask them together. Update the doc once answered.
- `NOTE(unverified:*)` — attempt to verify against code/data. If
  verified, remove the marker. If disproved, update the claim. Either
  way, write a receipt.

A marker deleted by a sub-agent stays deleted only after the lead:

1. **Runs the checker** on that sub-agent's receipts. A deletion with no
   receipt counts as a FAIL. On any FAIL or UNCONFIRMED, send the
   checker's output back to the same sub-agent (SendMessage, so it keeps
   its context) and check its new receipts once. If they fail again,
   restore the marker and log the claim in `scratch.md` as unverified.
   Then leave the user a comment on it in galley:
   `galley docs comments add <doc> --quote "<claim text>" -m "<checker output>"`.
   One retry only: more would reward receipts that pass over checks that
   were done.
2. **Reads each claim beside its quote.** The checker prints them
   together. Ask whether the quote supports *this* claim, not a
   neighbouring one: confirming the numbers doesn't confirm why they are
   what they are.
3. **Sends every `high` claim to a refuter**: a fresh sub-agent given the
   claim, its receipt and the sources, told to find the strongest reason
   it is wrong and to write its own receipts. This is the only step that
   catches a wrong inference from a source that was read correctly. A
   commit releases row locks, and a launch date is not a founding date.
   Skip it only for kinds of claim the documentation plan waives under
   High-Stakes Claims, which the user agrees to while seeding the tree. A
   refuted claim goes back in the doc as `NOTE(unverified:…)` with a
   galley comment, as in step 1.

Your own claims follow the same rules: write the receipt, run the
checker with `--lead`, and send your `high` claims to a refuter. If one
of your receipts fails, redo the check or leave the marker.

**Bias toward asking.** When investigation surfaces a decision point —
a design tradeoff, an ambiguous requirement, a finding that could be
interpreted multiple ways — ask the user rather than making the call
yourself. This is collaborative research, not autonomous execution.
The agent's job is to surface decisions with context; the human's job
is to make them.

**When to stop deepening**: Check in with the user when:
- A topic feels answered enough for the driving question
- Findings are confirming what's already known (diminishing returns)
- A new thread would take the investigation in a fundamentally new
  direction

### Phase 3: Validate

1. **Lint markers**: `scripts/lint-markers.py docs/{project}`. Fix every
   misspelling before counting what's still open.

2. **Group docs by theme** (5-8 groups, one agent per group).

3. **Spawn review agents.** Each writes a `reviews/{filename}.review.md`
   per doc with: verdict (sound / minor-issues / needs-revision),
   2-3 sentence summary, validated claims, uncited statistics,
   clarity issues, cross-reference issues, and visuals: a figure that's
   missing where the doc holds hierarchy, dense relationships, or change
   over time; one that misleads; and one that adds nothing, to trim. If a subagent will return a
   list the lead must act on later (appendix rows, cross-doc fixes),
   tell it to append the same list to `scratch.md` under a dated
   heading — subagent final reports are not kept in agent transcripts
   after summarization.

4. **Synthesize** into `reviews/00-summary.md` with aggregate verdicts,
   systemic issues, and a prioritized fix list.

5. **Spawn copy-write agents** to fold review feedback into original
   docs. Group by *fix type* (e.g. "add citations everywhere",
   "fix cross-references"), not by original review groups — one agent
   owning one class of change across the whole tree produces more
   coherent edits.

### Phase 4: Hand off for review

1. **Serve the tree in galley**: `galley docs docs/{project}`, and give
   the user the URL it prints.
2. **Watch for comments** with `galley docs comments wait docs/{project}`,
   then answer them with `/galley-comments`.
3. **Update `scratch.md`** with the review state: what is waiting on the
   user, and which threads are resolved.

## Resumption

If context is lost between sessions:

1. Read `scratch.md` — current phase, investigation queue, session log
2. Read `documentation-plan.md` — scope and driving question
3. Scan the doc tree to see what exists
4. Check `reviews/00-summary.md` if present
5. Pick up from wherever `scratch.md` says we left off

## What Makes Good Scaffolding

1. **Driven by a question**: every doc exists to answer a specific question.
2. **Evidence-based**: claims cite code, queries, metrics, or external docs.
3. **Interconnected**: docs cross-reference each other; the tree has a
   navigable narrative arc.
4. **Resumable**: `scratch.md` lets a fresh agent continue seamlessly.
5. **Shown, not only told**: hierarchy, dense relationships, and change
   over time get a figure, not a paragraph or a table.
