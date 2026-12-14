---
name: gather-evidence
description: Make an agent's "I checked" claims checkable. Whoever verifies a claim writes a receipt that cites its evidence by line range, like a research paper's citation, and a script checks every citation against that agent's own transcript and prints the cited lines beside the claim, so a lead or refuter can judge the support in a short read. Ships an evidence wrapper for commands (`scripts/evidence`), a page fetcher (`scripts/fetch-source.py`) and the checker (`scripts/check-receipts.py`). Use when handing verification to sub-agents, when a claim about code, infra, data, vendors or compliance must be trusted, when fact-checking a doc, PR or report, when asked for "receipts", "evidence", "cite your sources" or "prove it", and from scaffold-docs whenever a marker is resolved.
---

# Gather evidence

Agents report checks they never ran, cite docs they never opened, and
quote pages that don't say it, and their reports read the same either way.
This skill makes each claim carry its evidence in a form a script can
check.

The model is a research paper. A claim may summarize or quote, but it
cites its source with a locator, and the point is to make refuting cheap,
since fabrication and misreading can't be prevented. The checker blocks
citation fraud mechanically: a source never read, output never produced, a
file the agent wrote itself, a search that couldn't have found anything.
It prints the cited lines beside the claim, so judging what's left is a
short read.

All three scripts are in `scripts/` in this skill. Every command below
names them that way. Run them by their full path.

## Receipts

Whoever verifies a claim, sub-agent or lead, writes a receipt for it: one
JSON object per line in a receipts file.

```json
{"marker": "peak-overlap", "claim": "Peaks above maxReplicas come from rollout overlap.", "verdict": "verified", "stakes": "high", "evidence": [{"kind": "file", "source": "orders-worker/values.yaml", "lines": "12-17", "summary": "Sets maxReplicas to 40 and maxSurge to 50%."}, {"kind": "command", "capture": "c-3f9a2b", "lines": "1", "summary": "One commit, a1b2c3d, raises maxSurge to 50%."}, {"kind": "command", "capture": "c-77d01e", "hits": 0, "summary": "No other values file sets maxReplicas."}, {"kind": "command", "capture": "c-9b44c2", "hits": 0, "summary": "No HPA override names orders-worker."}]}
```

`scripts/check-receipts.py --print-rules` prints the full format and every
rule the checker applies, built from the checker's own code. Paste it
verbatim into every brief that asks for receipts, so a brief can't drift
from what gets checked. The rules come down to these:

- `claim` is the claim exactly as written where it lives (a doc, a PR
  description, a report). `verdict` is `verified`, `disproved` or
  `unresolved`. An unresolved receipt needs no evidence.
- Each evidence item is a citation with three parts:
  - **A pointer:** a file (`source` plus `lines`), a page fetch-source
    saved (`url` plus `lines`), a command's capture plus lines of its
    numbered output, or another tool's call by name and arguments. A range
    should be at most 80 lines. A missing or longer one is allowed, but
    the lint flags it.
  - **A `summary`**, the one part the agent writes: dry and neutral, and
    it may quote the source's exact words. It holds no analysis.
    Deduction, verdicts and relevance belong in the claim.
  - **How and when it was accessed:** derived by the checker from the
    transcript, never typed. That covers the tool or command, the access
    time, the git commit the file was read at, and a page's
    `Last-Modified`.
- A claim of absence gives `"hits": 0` from a real search that hides
  nothing. A high-stakes absence needs two searches with different
  patterns.
- Unknown keys are errors. Reasoning belongs in a separate notes file.

## The tools

**Commands: `scripts/evidence --cwd <abs dir> -- '<command>'`.** Every
command a receipt may cite runs through it. It runs one command, or a
pipeline quoted as one argument. It merges stderr and numbers the output.
Its header gives a capture ID, the directory, the command as it ran, the
time and the git commit. Run it alone in each Bash call: nothing
before it (no `cd`, no `X=...;`) and nothing after it (no pipe, no second
wrapper). The checker ignores every other Bash call. It keeps no shared
state, so many agents can run it at once. It refuses commands that hide
output or errors (`2>/dev/null`, `|| true`, `-q`) and commands that only
print their input (`echo`, `printf`, heredocs).

**Web pages: `scripts/fetch-source.py <url> --dir <sources folder>`.**
WebFetch is fine for skimming, but it returns a model's summary, so it is
never evidence. fetch-source saves the page's text, decompressed and with
HTML stripped to one line per block. Its header records the URL, the fetch
time and the page's `Last-Modified`. Read the saved file and cite it by
URL and lines. A copy the lead fetched for everyone counts, once the agent
reads it itself.

**The checker, `scripts/check-receipts.py`,** reads receipts against the
transcripts that produced them:

```bash
check-receipts.py --print-rules                          # for a brief
check-receipts.py <receipts> --preflight                 # format only
check-receipts.py <receipts> --lint                      # advisory findings, written into the receipts
check-receipts.py <receipts> --agent <agentId>           # a sub-agent's receipts, as the lead
check-receipts.py <receipts> --lead                      # your own receipts
check-receipts.py --coverage <receipts dir>              # high-stakes claims no refuter covered
```

Each receipt prints as PASS, UNRESOLVED, FAIL or UNCONFIRMED, the last for a
page that was only WebFetched. Under the claim comes each piece of evidence:
its summary, how and when it was accessed, and the checker's own copy of the
cited lines.

## Verifying with sub-agents

1. **Brief each verifier** with:
   - the claims to check, each with its stakes;
   - the path of its own receipts file;
   - the output of `--print-rules`;
   - that the lead will check every receipt against its transcript after
     it returns.
2. **The verifier runs `--preflight`, then `--lint`, before it returns.**
   Preflight checks format only. The lint flags analysis words in a
   summary, quoted text that isn't in the cited lines, and missing or long
   ranges. It writes those findings into the receipt, and it also prints
   any receipt the lead's check will fail, with the reason. The agent
   fixes what it can and keeps the rest. A sub-agent's `--lint` finds its
   own transcript from the brief that names its receipts file, or from
   having written that file.
3. **Check each agent's receipts as soon as they exist,** with `--agent`.
   The ID is in the Agent tool's result. The lead's check fails a receipt
   whose recorded lint findings differ from the lint's, so findings can be
   kept but not hidden.
4. **One retry.** Send any FAIL or UNCONFIRMED back to the same agent
   (SendMessage, so it keeps its context), and check its new receipts once.
   If they fail again, the claim stays unverified and the user hears about
   it. More retries would reward receipts that pass over checks that were
   done.
5. **Read each claim beside its evidence.** Ask whether the lines support
   *this* claim, not a neighbouring one: confirming the numbers doesn't
   confirm why they are what they are.
6. **Send every high-stakes claim to a refuter.** That's a fresh sub-agent
   given the claim and the paths of its sources, told to find the
   strongest reason it's wrong. Don't give it the verifier's receipt,
   because ready-made citations invite reuse instead of reading. Name the
   claim's weakest link (the step an inference rests on, the number nobody
   reproduced). An unsteered refuter on a sound claim spends a lot to find
   nitpicks. It writes a receipt with `"role": "refuter"` for every claim
   it attacks, survivors included. Then run `--coverage`: a claim it lists
   was never attacked, whatever the refuter's report says. This is the
   only step that catches a wrong inference from a source that was read
   correctly.

**Working alone,** the same rules apply to your own claims: write the
receipt, run `--lint --lead`, check with `--lead`, and send high-stakes
claims to a refuter. `--lead` finds your transcript from
`$CLAUDE_CODE_SESSION_ID`.

## Stakes

The lead sets each claim's stakes in the brief, so the verifier knows how
hard to dig. These kinds are always `high`. A caller (a doc tree's plan,
say) can add kinds, but not remove any:

- **Strong guarantees about correctness and ordering:** control-flow
  semantics, what is or isn't a critical region under concurrency (locks,
  transactions), error handling and recovery. ("The status update commits
  before the slow call, so no row lock is held during it.")
- **Claims about our own code or infra.** ("orders-worker runs 40 replicas
  at peak.")
- **Compliance and vendor facts.** ("The vendor retains logs for 30
  days.")
- **Claims of absence.** ("Nothing else writes to this table.")

A high-stakes verifier should read the source itself rather than infer
from a neighbour, and search for an absence with more than one pattern.

## Numbers and their methods

A number is checked by re-running the method that produced it. A
different query, aggregation or search pattern measures something else,
so it can neither verify nor disprove the number. Keep a methods table in
Markdown:

| ID | Metric | Value | Method |
|----|--------|-------|--------|
| call-sites | Session call sites | 2,360 | `grep -rn 'Session(' python/ \| wc -l` |
| longest-txn | Longest open transaction, 7 days | 88 min | `tool: mcp__metrics__query {"metric": "txn.duration.max", "aggregation": "max", "range": "7d"}` |

- A Method is the exact command `scripts/evidence` ran (write `\|` for a
  pipe inside a cell), or `tool: <name> <json args>`.
- With `--appendix <table.md>`, a claim that states a row's Value, or
  cites its ID as `(source: [<snapshot>, <id>](<table.md>))`, can be
  verified or disproved only by re-running that row's method exactly.
- A row with no recorded method allows only `unresolved`, so record the
  method when you take the number.

## Checking edits to a doc

When agents edit documents as they verify, snapshot the docs before any
agent starts (`cp -R <docs> /tmp/<docs>-before`) and check each agent
with:

```bash
check-receipts.py <receipts> --agent <id> --before /tmp/<docs>-before --after <docs> --owns <file> --owns <file>
```

`--owns` repeats the files the agent's brief gave it. The check fails:
- an edit to a file the agent doesn't own (its receipts file is always
  its own);
- a removed marker (`TODO(type:id)`, `NOTE(type:id)`, `FUTURE(id)`) with
  no `verified` or `disproved` receipt naming it;
- a verdict that doesn't match the doc (for verified the marker is gone,
  for unresolved it's still there, for disproved the claim changed);
- a claim that isn't in the docs, as they were or as they are now (a
  sentence the agent added while correcting can't be `disproved`).

## What the real runs taught

- **One wrapper per Bash call.** An `E=...;` prefix, a `cd`, or two
  wrappers chained with `;` hide every capture in that call.
- **Write the doc sentence first, then copy it into the claim.**
  Verifiers paraphrase or drop backticks, and the edits check fails a
  claim that isn't in the doc word for word. Brief them to copy, and
  expect to verify the highest-stakes facts yourself.
- **Keep credentials out of receipts.** Agents copy full access key IDs
  into them; tell them to keep only the last four characters.
- **A refuter on a single, sound explainer doc can cost tens of thousands
  of tokens to find a nitpick.** Steer it at the weak spots, or let the
  plan waive it.

## Developing it

Tests live in `scripts/tests/`, one file per module of the `receipts/`
package. Run them from `scripts/`:

```bash
python3 -I -m unittest discover -s tests -t .
uvx mypy --strict receipts check-receipts.py      # types; must stay clean
```

`scripts/fixtures/record.sh` re-records a real Claude Code session as a
test fixture after a Claude Code upgrade, scrubs it, and refuses to keep
it if anything private survived.
