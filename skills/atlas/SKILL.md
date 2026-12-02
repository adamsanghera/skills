---
name: atlas
description: (Experimental) Build and sync an atlas, a wiki in docs/atlas/ that explains a codebase's data model, request lifecycle, and deployment with D2 diagrams, kept honest by anchor-driven staleness checks. Use when asked to "atlas" a repo, map or explain how a system fits together, draw its ERD, request flow, or topology, or to "sync atlas" after code changes. Ships `scripts/atlas.py` (check, render, stamp, mark).
---

# Atlas

> **Experimental.** The page shape, lenses, and `atlas.py` commands may
> change without notice. Tell the user it is experimental when you start a
> build, and expect to revise this skill from what the build teaches.

A wiki in `docs/atlas/` that puts a system in the reader's head. Every page
answers one question with one diagram, then explains it in prose. An agent
builds it once and re-syncs it when the code moves.

Atlas is not generated API reference: it explains shape and journey, not
every field. It is not a decision record: it says what is, not why. It is
not `/scaffold-docs`, which maps an investigation and ends. Atlas lives as
long as the code.

A rotted wiki is worse than none because it reads as authority. So the
mechanics that keep it honest are not prose rules here: `scripts/atlas.py`
computes staleness, catches broken links and stale SVGs, and refuses to
stamp a page as verified against uncommitted code. Run it. Do not
hand-compute what it computes.

```bash
# SKILL_DIR is the directory holding this SKILL.md
# (~/.claude/skills/atlas, ~/.cursor/skills/atlas; Claude Code also sets ${CLAUDE_SKILL_DIR})
python3 "$SKILL_DIR/scripts/atlas.py" check            # what is stale, what is broken
python3 "$SKILL_DIR/scripts/atlas.py" render           # every .d2 -> .svg
python3 "$SKILL_DIR/scripts/atlas.py" stamp PAGE...    # verified_at := HEAD
python3 "$SKILL_DIR/scripts/atlas.py" mark             # write/clear stale banners
```

`check` exits 0 when clean, 1 when pages are stale, and 2 on integrity
errors. Run it from anywhere in the repo. `--root` overrides `docs/atlas`.

## When not to use

- A single script or a repo under ~500 lines: a README section is enough.
- The question is one-off ("how does login work?"): answer it in chat.
- The repo already has a maintained architecture doc: extend that instead.

## The three lenses

Every page belongs to one lens. The list is closed. A fourth lens must
answer a question none of these answers.

| Lens | Question | Diagram form (D2) |
|------|----------|-------------------|
| data | what does our data look like? | `shape: sql_table` ERD: tables, columns, keys, cardinality on edges |
| flow | what happens when? | `shape: sequence_diagram`: one journey, top to bottom |
| topology | what is it made of, and where does it run? | component map: processes, stores, external services |

Flow diagrams are always sequence diagrams. A box-and-arrow graph of a
request loses the order of steps, which is the whole point of the lens
(this was the pilot's worst diagram). Async offshoots (a job enqueued, an
event published, a push sent) are messages in the same sequence, labeled
with the mechanism.

## Layout and growth

Start small. Split pages for size, never to file concepts.

```
docs/atlas/
├── README.md              # front door: see "The README" below
├── system-data.md  + system-data.d2  + system-data.svg
├── system-flow.md  + system-flow.d2  + system-flow.svg
├── system-topology.md + system-topology.d2 + system-topology.svg
└── SYNC.md                # sync log only
```

Grow only under pressure:

- **Split a section into its own page** (`data/billing.md`,
  `flow/checkout.md`) when its diagram would pass 9 nodes, or a second
  journey needs its own sequence. The parent keeps a one-line entry linking
  down, and the parent's diagram node gets `link: data/billing.md`.
- **Several distinct journeys** (an import, a sync, a deploy, a page
  view) get one sub-page each under `flow/`. The root flow page keeps a
  coarse sequence with one numbered group per journey, plus a table
  linking each group to its sub-page and the command that starts it.
- **Add domain hub pages** (`domains/<name>.md`) only when the lens pages
  no longer answer "tell me about X". Typically that means several
  deployables or teams. Until then, a domain table on the README is enough.
- **Leaf pages** (one schema, one message payload, one state machine) are
  for contracts other code depends on. Use a table or type block and one
  worked example. Do not write prose below the level of contracts.

## Two readers

The pages are for a human who wants the system in their head. The
frontmatter, the `.d2` files, `SYNC.md`, and this skill are for the agent
that maintains them. Keep the two apart. Page prose never mentions
anchors, lenses, seams, `verified_at`, staleness checks, or how diagrams
are built. The banner `mark` writes is the only sync machinery a reader
sees, and it explains itself.

## The README

The front door, written for someone who has never seen the code. In
order:

1. **What the system is**, in two or three sentences: what it does, for
   whom, and what it runs on. Then one line on how to use the wiki: pick
   the question you have from the table below.
2. **A question table**: each row is a question in plain words ("What
   data do we keep?", "What happens when a player makes a move?", "Where
   does it run?") linking to its page.
3. **Parts of the system**: a table of the domains, what each owns, and
   how each one talks to the others.
4. **Where the code diverges from the map.** Expected in every atlas,
   because real code rarely matches the clean partition. One subsection
   per divergence: what the map draws, what the code does (with file
   names), what it costs a maintainer, and a fenced prompt the reader can
   paste into an agent session to investigate and fix it. The prompt
   names the files and the goal, asks for a plan before edits, and does
   not prescribe the fix. If nothing diverges, say so in one line.
5. **Terms**, split in two. First, vocabulary from the problem domain
   (the game, the business, the protocol), introduced by naming the
   domain ("Terms from French Tarot, the card game:"). Second, names the
   code coined. Use a two-column table, term and meaning, one example
   where the meaning is not obvious.
6. **Diagram key**: the shape table below, in one short list.

## Page contract

```markdown
---
anchors: [app/models.py, migrations/, app/routes/checkout.py]
verified_at: 3f9c2e1
---

# Data: five tables and one big JSON      ← the title states the answer

![ERD](system-data.svg)

One to three sentences that answer the title's question and set the
scope. Start with the claim, never with a label ("What you're looking
at:", "Note:", "Summary:").

- **orders**. One or two sentences per diagram node. Link down if a child
  page exists.

## Where this connects to the rest

Each place this part touches another part: the mechanism (foreign key,
call, event, shared bucket) and which side owns the contract.

## Detail sections as needed
```

- **anchors** list the files and dirs the page's claims come from,
  relative to the repo root. Keep them narrow: one glob for the whole repo
  stales every page on every commit, and nobody trusts the signal after
  that. `check` rejects whole-repo anchors and anchors that match nothing.
- **verified_at** is a commit, written only by `stamp`. Never type it.
  On a first build, leave it out. `check` reports the page as "never
  verified" and `mark` gives it a draft banner until it is stamped.
- Anchor the files a claim actually comes from, not every file the page
  mentions in passing. A frequently edited file anchored for one fact
  stales the page on unrelated edits. Prefer moving that fact to the page
  that owns the file, or cite it without anchoring it.
- A page with no anchors is narrative (README, SYNC.md). `check` lists it
  for review by hand and never marks it stale.
- Tag claims you could not confirm with `NOTE(unverified:<id>)`, same as
  `/scaffold-docs`.

## Diagram rules

- The `.d2` file is the source. The `.svg` is a committed build artifact,
  produced by `render`. Never hand-edit an SVG. `check` re-renders and
  flags any SVG that differs from its source (D2 output is deterministic).
- At most 9 nodes. Count what the reader has to scan: tables in an ERD,
  participants in a sequence diagram, boxes and containers in a component
  map. Sequence groups do not count. Past 9, collapse a group into one
  node and link it to a child page. Do not shrink the text.
- Every edge has a label naming the mechanism and the interface:
  `HTTP POST /api/cart`, `SQL UPDATE orders`, `event order.created`,
  `enqueue receipt-email`. In an ERD the mechanism is the join:
  `FK seats.game_id, N:1`, or `logical join, no FK`. An unlabeled arrow is
  a bug.
- One shape per kind, in component maps and as sequence participants:
  actor `person`, compute `rectangle`, store `cylinder`, queue or broker
  `queue`, external service `cloud`, collapsed domain `package`. ERDs use
  `sql_table` only. List this key once, in the README's diagram key.
- Number the steps of a long sequence with labeled groups
  (`move: 1. The human plays a card { ... }`), one per phase of the
  journey.
- Look at every diagram before calling it done, in a browser. `rsvg-convert`
  ignores the SVG masks D2 draws behind labels, so lines strike through the
  text and a clean diagram looks broken. Headless Chrome works:
  `"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --hide-scrollbars --window-size=1400,1200 --screenshot=out.png "file://$PWD/system-flow.svg"`.
- If a component map tangles, or a container ignores its own `direction`,
  switch the layout engine in the file so `render` and `check` agree:
  `vars: { d2-config: { layout-engine: elk } }`. ELK output is
  deterministic too.
- D2 v0.9 quirks: no `browser` shape (use `rectangle`). A quoted edge
  label cannot have text after its closing quote. Labels containing `|`,
  `{`, or `:` need quoting.

## Building an atlas

1. **Survey.** Read the entry points, models or migrations, route tables,
   job and broker config, and deploy scripts. Work out what each lens
   would show.
2. **Propose scope before writing.** Tell the user in a few lines: which
   lenses, which domains (by product capability, with a `platform` bucket
   for cross-cutting code), which journey the flow page traces, and what
   you will leave out. Coverage is the user's call. If the code has more
   cross-domain seams than clean domains, say so plainly and recommend the
   refactor instead of drawing a tidy partition that is not there.
3. **Write** README and the three lens pages, `.d2` first, then prose.
   Leave `verified_at` out of the frontmatter.
4. **Render, check, stamp.** `render`, then `check` until it reports no
   errors, then `stamp` every lens page. `stamp` refuses when the code a
   page describes has uncommitted changes. Never stamp around it: leave
   the pages unverified, run `mark`, and tell the user which commit would
   let you stamp.
5. **Lint the prose.** Run `/legible-prose`'s `scripts/lint-prose.py` over
   every page and fix the hits that apply. The reader is the cold reader
   that skill describes.
6. **Hand off for review.** Point the user at the files (galley's docs view
   works well for the Markdown) and ask the §"Is it working" questions after they have
   used it.

## Sync pass

Triggered by the user ("sync atlas"), or on a schedule they set up.

1. `check`. Fix integrity errors first. They are rot that already
   happened.
2. For each stale page, read what changed in its anchors:
   `git diff <verified_at> -- <changed files>` (plus the working tree for
   files marked uncommitted). The pages listed under "re-read claims about
   it in" link to the stale page. Check what they say about it, because
   seams drift on both sides.
3. Re-derive only the claims those changes touch. Edit the `.d2` before the
   prose. Do not rewrite untouched sections, and do not polish wording in
   a sync pass: the diff should show code changes and nothing else.
4. `render`, `check`, then `stamp` each page you re-derived, including
   pages where the diff touched no claim. That is a real verification, so
   say so in the summary.
5. Append to SYNC.md (format below) and report in chat, one or two
   sentences per page: what moved in the code and what changed on the
   page. Pages you did not get to stay stale. Run `mark` so the banner
   tells readers.

Never commit regenerated pages without the user reviewing the diff.

## SYNC.md

A log, newest first. The anchors live in page frontmatter, not here.

```markdown
## 2026-11-17, stamped at 3f9c2e1   ← or "unstamped: code uncommitted"

- system-data.md: `orders.refunded_at` added (migration 0042). ERD and
  the orders entry updated.
- system-flow.md: diff touched `checkout.py` logging only. No claim
  affected, re-stamped.
- system-topology.md: still stale, not reached this pass.
```

## Is it working

The test of a wiki is whether the human comes back to it. After real use,
ask: did you open a page twice? Did the last sync pass touch only the
pages you expected? Did any page contradict the code when you checked?
Record the answers in SYNC.md. Three "no"s mean the shape is wrong.
