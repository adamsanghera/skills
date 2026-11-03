---
name: memory
description: Recall, record, and rate Adam's persistent memories with the `mem` CLI (semantic search over ~/memories). Use at the start of any task in an unfamiliar domain, when hitting a weird error, when the user asks "have we seen this before", "do you remember", or "remember / note this down", after using a recalled memory (report back with mem feedback), after any fix or answer that took multiple attempts or real digging (save the cause), when the user corrects an assumption, fact, or approach (save the correction), and before wrapping up any task where a future session would benefit from what was learned.
---

# Memory

Adam keeps a persistent memory corpus at `~/memories` (markdown pages +
semantic index + a hit ledger). The `mem` CLI is on PATH. Reads, writes, and
ratings MUST go through it — the ledger decides which memories later get
promoted into skills, so bypassing it (grepping the corpus directly) loses
signal.

The loop: **search → read → work → report back → record what's new.**

## 1. Recall (do this early, it costs one tool call)

```bash
mem prime --for "the task in one line"   # session start: standing pages, heat, skills, bounties
mem search "your question phrased naturally" -k 8
mem show <filename> <filename>       # read the promising ones; logs reads
```

`mem prime` is the first command of every session. It tells you which pages
exist that every session should know about, which skills recently helped
(load them if they fit the task), and whether an open bounty touches your
work.

Search before starting work in a domain you haven't touched this session,
and whenever an error or behavior seems like something previously
encountered. Lower distance = closer match; below ~0.45 is usually relevant.
If the CLI reports "weak results", that search was auto-logged as an open
bounty, and it tells you how many times the gap has been hit before — a
repeat-demand bounty is the highest-value page you can write. Solve the
problem, then `mem add` the page that should have existed.

Every hit and every shown page carries a freshness line, for example
`fast · 2 claims due · 1 unverified`. A due or unverified claim is a
hypothesis until you check it against its source, and a page with no
markers at all reads as unverified. Stale pages are shown, never hidden.

## 2. Report back (required whenever you read memories)

Once you know the task outcome — typically right before you summarize —
rate every page you read. This is what turns raw hit counts into a real
usefulness signal:

```bash
mem feedback solved pg-vacuum-quirk.md --note "exact fix applied"
mem feedback unrelated old-page.md another-page.md
mem feedback miss --note "needed the API retry backoff values"
```

| verdict     | meaning                                            |
|-------------|----------------------------------------------------|
| `solved`    | directly solved the problem / answered the question |
| `partial`   | led toward the solution but was incomplete          |
| `context`   | helpful background; didn't itself solve anything    |
| `unrelated` | surfaced but irrelevant to the task                 |
| `outdated`  | relevant but stale or wrong; needs correction       |
| `verified`  | you checked a claim against its source and it holds |
| `miss`      | searched and nothing useful existed (no page ref)   |

Claim-level verdicts name the claim: `mem feedback verified <page> --claim
<id>` stamps the page's marker with today's date; if the claim is wrong,
fix the sentence first, then `mem feedback outdated <page> --claim <id>
--note "..."`.

Distinguish direct from incidental help: `solved` means the memory itself
was the answer; `partial`/`context` cover incidental help. Add `--note`
explaining why for anything other than `solved`/`context` — detailed
feedback is what the consolidator learns from. After a `miss`, write the
missing memory (step 3) and consider adding a fixture to
`~/memories/meta/evals.yaml`. If a page was `outdated`, fix it (edit the
file, then `mem reindex`) or note what's wrong.

## 3. Record (insert liberally — bad writes cost nothing)

Write triggers — recognizing any of these means save a memory, at that
moment or in your wrap-up:

- A fix or answer took real digging (multiple attempts, reading source,
  chasing logs or docs). Save the conclusion, not the journey.
- The user corrected an assumption, fact, or approach. Save the correction
  and the why.
- You hit a tool, API, or config quirk that will bite again.
- A decision was made with a rationale (chose X over Y because Z).
- You learned a stable, non-obvious fact about a person, team, service, or
  codebase.
- You rated a memory `partial` or `outdated` — extend or fix the page that
  should have existed.

Put a fact where it lives: if it belongs to one module, write it into that
module's code or docs. Memory is for knowledge with no single home in code
(cross-module or cross-repo shape, incidents, decisions, tool quirks,
people). When in doubt, write it: irrelevant memories are never surfaced,
so the only bad memory is the unwritten one.

```bash
mem add --title "Short specific title" \
  --summary "One sentence for search results." \
  --citations "https://source1,path/or/id2" \
  --text "The memory body. Prose, one topic, under 6KB."
```

Mark what you don't know, next to the claim, with the same markers
scaffold-docs uses: `NOTE(unverified:<id>)` on a hypothesis or an unchecked
claim, `NOTE(as-of:<YYYY-MM-DD>)` on an observation that is true as of a
date, `TODO(investigate:<id>)` on a gap you saw but did not fill (it becomes
a bounty). Ids are kebab-case and unique within the page. When you have
checked a claim yourself, write `NOTE(verified:<id>:<YYYY-MM-DD>)`. Set
`--volatility fast` when the page states live-system values (config, pool
counts, role grants), `stable` for incidents, decisions and preferences;
the default is `slow`.

Rules:

- One topic per page, under about 6KB. The embedding model sees 2048
  tokens, and `mem add` refuses a page that does not fit (nothing is
  written): split it into pages of one topic each.
- Always cite sources (URLs, file paths, request IDs) so future passes can
  fact-check. Show full request IDs, never truncated.
- Never store secrets, tokens, or credentials.
- Don't edit `nomic-embed-text-v1.5.sqlite3` or `meta/ledger.jsonl` by
  hand. After hand-editing a page file, run `mem reindex`.

## Wrap-up (before your final summary)

1. Read memories this session? Rate each one (step 2).
2. Any write trigger fired (step 3)? Save the memory now.
3. Wrote anything as a hypothesis? Settle it, or mark it
   `NOTE(unverified:<id>)` so the next reader knows.
4. Mention saves in your summary in one line ("saved memory: <title>") so
   Adam can veto or refine them.

## Maintenance (only when asked)

`mem hot` shows consolidation candidates with their feedback breakdown;
`mem bounties` shows the unmet-demand board (weak searches + misses,
clustered, self-clearing once a satisfying page exists) — pick exploration
and writing targets from it; `mem stats` shows usage and the 30-day helpful
rate; `mem eval` runs retrieval regression fixtures. Outside a dream or a
consolidation pass, propose skill changes rather than writing them.

`mem dream` is installed: a headless dream reflects on each session after
Adam has been away for a while, and saves what the session forgot to. That
is a backstop, not a reason to skip the wrap-up above: the session that
learned something writes it best.

If embedding calls fail: `brew services start ollama`, and
`ollama pull nomic-embed-text` if the model is missing. Tool source:
`~/code/mem`.
