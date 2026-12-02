# Atlas design workshop: primitives and guidance

Status: draft for critique. Marked confidence: guessing, fairly sure, or
well-established. §8 records the decisions from your first review and what
remains open.

## 1. What atlas is

A wiki an agent keeps in sync with a codebase. Markdown pages and diagrams,
written for a reader who wants the system in their head. Every page answers
one question at one zoom level and links down to finer detail.

What it is not:

- **Not scaffold-docs.** That skill maps an investigation and ends. Atlas
  maps a codebase and lives as long as the code does.
- **Not generated API reference.** Reference docs enumerate every field.
  Atlas explains shape and journey.
- **Not decision records** (update-spec territory). Those capture why.
  Atlas captures what is.

The strongest case against building atlas: living wikis rot. A rotted wiki
is worse than no wiki because it reads as authority. The design below
answers that fear in §6. If the sync model cannot be made honest, do not
ship the skill.

## 2. The questions every page serves

1. **Shape of data**: what stores and models exist, how they relate.
2. **Life of a request**: the journey from frontend to backend to database
   and back, plus every async offshoot (broker, jobs, events, payloads).
3. **The joints**: what the system is made of and where the parts touch.
   The top level shows only the joints.
4. **Tell me about X**: one domain at a time, across all three views.

A page that serves none of these does not get written.

## 3. Primitives

Eleven primitives. Each entry states what it is, how to design it, and how
it fails.

### P1. Lens

A way of looking at the whole system. Three lenses. Each lens has its own
diagram family and its own seam vocabulary:

| Lens | Question | Diagram family | Seam means |
|------|----------|----------------|------------|
| `data` | what does our data look like? | ERD | cross-domain foreign key or shared table |
| `flow` | what happens when? | sequence / lifecycle | RPC call or event across a domain boundary |
| `topology` | what is it made of? | component map | shared infra (bucket, cache, cluster, network) |

Data-model diagrams are ERDs: entity boxes, attributes, and cardinality.
No methods or inheritance.

Keep the lens list closed and short (≤4). A new lens must answer a question
no existing lens answers. Otherwise it is a view onto an existing lens and
belongs as a page. Failure mode: lens sprawl, where `topology`, `infra`,
and `cloud` become three overlapping trees.

### P2. Map page

A map page answers one question about the system at one zoom level. It is
the unit of progressive disclosure.

The page contains:

- the diagram that answers the question
- an entry for each node. One or two sentences, linking to the child page
- the seams that cross the page boundary (§P5)
- the provenance block (§P9)

Rules for the diagram:

- One question per diagram. If the question needs two sentences, split the
  diagram.
- 7±2 nodes maximum (well-established for working memory). When a diagram
  outgrows that, move nodes to child pages. Do not shrink the font.
- Every node either links to a child page or is defined in place as a leaf.
  No orphans.

Failure mode: the map that shows everything and teaches nothing.

### P3. Node

A named thing in a diagram. Its kind picks its glyph from a closed
vocabulary: actor, compute, store, broker/queue, external service,
domain-box (a collapsed domain), leaf.

The kind-to-glyph mapping is a wiki-wide constant. The same kind looks the
same in every diagram. Every map page carries the legend. Failure mode:
freehand boxes that force the reader to reverse-engineer what a shape means.

### P4. Edge

A directed and labeled connection. The label names the mechanism and the
interface: `HTTP POST /api/cart`, `SQL read orders`, `event order.created`,
`job enqueue: receipt-email`.

An unlabeled arrow is a bug. Direction alone never tells the reader whether
data or control moves, or what contract crosses. When both matter, label
the interface and let the leaf page carry the payload shape. Failure mode:
spaghetti arrows whose labels live only in the author's head.

### P5. Seam

A connection between two domains. This is the "users join to carts" level:
how domains touch, without their internals. A top-level map shows seams and
nothing else between domain boxes. Each lens expresses seams in its own
vocabulary (P1 table): a foreign key, an RPC call or event, a shared bucket.

A seam carries direction, mechanism, and contract ownership (who owns the
interface both sides depend on). Give a seam its own page only when the
contract has a lifecycle worth documenting. Usually that means an event
schema or a shared table. Otherwise it stays a labeled edge on both domains'
maps. Failure mode: documenting one side of a seam and letting the two
sides drift apart. That is where cross-domain bugs live.

### P6. Domain

A partition of the codebase by product capability (`auth`, `shopping`,
`billing`, ...). Declared once in a manifest of the domain's dirs,
packages, and tables. Reused by every lens. Each domain gets a hub page
that links its ERD, its flows, its topology slice, and lists its seams.

The manifest is the source of truth. No diagram invents its own partition.
The partition covers the whole codebase, with an explicit `platform` bucket
for cross-cutting code (config, observability, shared utils). Unassigned
code hides drift. Skip domain partitioning for codebases too small to have
seams. Failure mode: two lenses draw different boundaries around `auth` and
the seam map stops being additive.

When a codebase has more seams than domains, say so in the wiki. Do not
force a clean model onto a messy territory. Name the mess plainly and
recommend a refactor (decision in §8).

Below a few thousand lines, skip the domain hubs. One table of
domain, owns, seams on the root page replaces them (pilot finding,
2026-11-11). Hub pages exist to aggregate across lenses when the lens
pages no longer answer "tell me about X" on their own.

### P7. Leaf reference

A non-decomposable detail page: a table schema, a message shape, an
endpoint contract, a state machine. State machines live here as leaf pages
with a small diagram. They are not a fourth diagram family (decision in
§8).

Leaf pages favor completeness over readability. Use a table or a
pseudotype block and one worked example. Failure mode: a leaf page that
re-explains the system. It should assume you clicked in from the map that
explains it.

### P8. Zoom level

The disclosure tree has four rungs:

| Level | Contents | Example |
|-------|----------|---------|
| L0 | the whole system, one diagram per lens | domain boxes, seams, externals |
| L1 | one domain, one diagram | auth's services, stores, workers |
| L2 | one component, flow, or contract | the login sequence, the order.created journey |
| L3 | leaf reference | `orders` schema, `order.created` payload |

The tree runs lens, then domain, then detail. The other axis (a domain
across lenses) is served by the domain hub (P6). The disclosure contract
(P2) is identical at every rung. Node kinds coarsen as you go up. Failure
mode: levels that mean different things in different lenses. Then "L2"
stops predicting what you get.

Page budget scales with the codebase, not with the taxonomy (pilot
finding, 2026-11-11). For a small system (one deployable, a few thousand
lines), one page per lens holds L0 and its details as sections. Split a
page only when a section exceeds the node budget. Pages are a size tool,
not a way to file concepts.

### P9. Provenance

Every page carries frontmatter: `anchors` (the code, migrations, and
schemas it was derived from, as globs) and `verified_at` (the commit or
date it was last checked against). Inline claims reuse scaffold-docs'
markers (`NOTE(unverified:id)`, `TODO(investigate:id)`).

A page with no anchors is a narrative page and gets labeled as one. It can
never be auto-staled, only revisited by hand. Every factual claim should
trace to an anchor so that a changed anchor names the claims to re-derive.
Failure mode: anchors so coarse (one glob for the repo) that every commit
invalidates every page. Then nobody believes the staleness signal.

### P10. Glossary term

Coined project vocabulary, defined once with one worked picture (a number
line, one record's rows, one message). Rule lifted from scaffold-docs: a
formula alone is not enough. Failure mode: a term that means different
things on different pages.

### P11. Staleness banner (derived, not authored)

No one writes this. It renders whenever `verified_at` predates the last
change to the page's anchors. A stale page says so loudly. See §6.

## 4. Diagram rendering (settled: D2)

The diagrams serve two readers: you, and the agent that regenerates them.
Fairly sure: the source of truth for a diagram must be text, with SVG as a
committed build artifact. Hand-authored SVG is the one option to rule out.
The agent cannot diff or regenerate it, and the sync model dies with it.

Candidates for the text source, all generating SVG:

- **Graphviz (DOT)**: ubiquitous, one brew install, good maps and ERDs,
  deterministic with a pinned layout seed. Weakest at sequence diagrams.
- **D2**: the best-looking output and native sequence diagrams and layers,
  shipped as one binary. (guessing: better output, added dependency)
- **Mermaid**: zero install and renders on GitHub. Worst layout of the
  three.

Pick: D2, for lens coverage (its sequence diagrams carry the `flow` lens)
and for keeping every diagram in one tool. The pilot bake-off ran the same
ERD through D2 and Graphviz on 2026-11-11. D2 won on readability.

Design goal regardless of tool: node glyphs carry `href` links to their
child page in the SVG, so drill-down works by clicking where the renderer
supports it. Browsers support it. mdview can grow SVG link support if it
lacks it (decision in §8).

## 5. File layout

In the repo being described, at `docs/atlas/` (decision in §8). Semantic
names. No Dewey numbers. Atlas is browsed by question, not read in
sequence:

```
docs/atlas/
├── README.md                  # how to read, root maps, lens index
├── glossary.md
├── system.data.d2|dot → .svg  # L0 per lens (system.flow.*, system.topology.*)
├── data/
│   ├── auth.d2 → auth.svg     # L1: auth's entity diagram
│   └── shopping.d2 → shopping.svg
├── flow/
│   ├── checkout.md            # L2: sequence doc (diagram + narration)
│   └── async/
│       ├── README.md          # broker, topics, consumer map
│       └── order-created.md   # L3: message shape leaf
├── topology/
│   └── ...
├── domains/
│   └── auth/README.md         # hub: links across lenses + seam list
└── SYNC.md                    # anchor manifest + last-sync log
```

One naming rule worth stealing from scaffold-docs: filenames sort so a
directory reads as a story.

## 6. The sync model (highest stakes)

Anchor-driven staleness with deliberate regeneration. Never silent
rewrites.

A sync pass:

1. Take `git diff <verified_at>..HEAD` and map changed paths to affected
   pages via anchors (P9).
2. **Seam propagation**: an affected page pulls its seam partners into the
   pass. A change on one side of a seam invalidates both sides' seam
   sections.
3. Re-derive affected pages from code evidence (migrations, route tables,
   broker configs, message types). Regenerate their diagrams from the text
   source. Bump `verified_at`.
4. Emit a change summary per page: what moved and why, in one or two
   sentences, so a human review reads the diff with a running commentary.
5. Anything not re-derived keeps its banner (P11). It is not silently
   trusted.

The trigger is you. Say "sync atlas", or run it on a weekly cadence.
In-PR sync and CI nudges wait until agent negligence proves them necessary
(decision in §8). Guessing: agents that change code usually update related
docs, and a git hook can wait.

The human review loop is mdview-native. Regenerated pages are Markdown, so
critique lands as comments on the diff, same as this doc.

Anti-goals: auto-committing regenerated prose without a human diff. Pages
that claim verified status they did not earn. A pass that touched nothing
but rewrote the wiki.

## 7. What "working" looks like

The signal for a wiki is whether the human reopens pages. Pilot on one
real project. My pick is the tarot engine or the tarot web service:
self-contained, real async, real data model. Measure three things. Do you
open the same page twice? Does a sync pass after a real change touch only
the pages you expect? Does any page contradict the code at review time?
Three "no"s and the design is wrong in a way this workshop cannot predict.

## 8. Decisions from your first review

Settled:

- **Placement**: `docs/atlas/` in the repo being described.
- **Naming**: semantic. No Dewey numbering.
- **Diagram source**: D2 (§4). The bake-off settled it: D2 beat Graphviz
  on readability (2026-11-11).
- **State machines**: leaf pages with a small diagram (P7).
- **Depth policy**: L3 leaves stop at contracts and schemas. No prose below
  that.
- **Clickable SVG drill-down**: not a tool constraint. mdview can support
  clickable SVGs and gets tweaked if needed.
- **Coverage scope**: the agent makes the judgment call and asks the user.
  Depends on the project.

Provisional, validated by the pilots:

- **Topology as its own lens** (P1). Test on a couple of projects.

Deferred:

- **Sync triggers beyond the manual sweep** (§6). Revisit on evidence of
  agent negligence.

## 9. Concerns ranked by cost of being wrong

1. **Sync model** (§6). If it is wrong, the wiki rots and misleads you at
   the worst moment (incident, onboarding, a design call). Everything else
   is recoverable. This one is existential for the skill.
2. **Diagram tool** (§4). If it is wrong, regeneration is painful.
   Diagrams drift toward hand-editing, and sync dies slowly.
3. **Lens taxonomy** (P1). If it is wrong, the tree does not answer your
   questions and every page needs structural rework.
4. **Domain partition** (P6). If it is wrong, seam maps are noise. The one
   view you wanted from partitioning becomes useless. When a codebase is
   spaghetti and seams outnumber domains, the wiki calls it out and
   recommends a refactor instead of modeling the mess.

What would change my mind: the pilot in §7, and your reaction to one real
L0 map. The test is whether it tells you something you did not already
know, in under a minute.
