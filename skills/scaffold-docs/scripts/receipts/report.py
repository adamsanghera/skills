"""What people and agents read: the rules pasted into briefs, the lead's
side-by-side view, and --lint's write-back.
"""

import json
from pathlib import Path

from .absence import SEARCH_PROGRAMS
from .check import check_receipt
from .formats import FETCH_SOURCE, WRAPPER_NAME
from .model import MAX_SPAN, MethodRow, ROLES, Receipt, Result, STAKES, VERDICTS
from .transcripts import ToolCall


def rules_text(scripts: Path | None = None) -> str:
    """The receipt format and matching rules, for an agent's brief, naming
    the scripts by the absolute paths they're installed at."""
    searches = ", ".join(f"`{p}`" for p in SEARCH_PROGRAMS)
    # `scripts` is the folder the lead ran check-receipts.py from, so the
    # paths match the install (~/.claude/skills/...), not a link's target.
    here = scripts or Path(__file__).resolve().parent.parent
    checker, wrapper, fetch = here / "check-receipts.py", here / WRAPPER_NAME, here / FETCH_SOURCE
    return f"""\
Receipts: one JSON object per line, in the receipts file your brief names.
Unknown keys are errors. Before you return, run
`{checker} --preflight <your receipts file>` and fix what it says.

Fields:
- `claim` (required): the claim exactly as the doc states it.
- `verdict` (required): {", ".join(f"`{v}`" for v in VERDICTS)}. For a
  refuter, `verified` means the claim survived your attack and `disproved`
  means it didn't.
- `marker`: the marker the receipt resolves or attacks. Required for a refuter.
- `stakes`: {" or ".join(f"`{x}`" for x in STAKES)}, copied from your brief.
- `role`: {" or ".join(f"`{x}`" for x in ROLES)} (default `verifier`). A refuter
  writes one receipt for every claim it attacks, including the ones that survive.
- `evidence`: a list of items. An `unresolved` receipt may have none: it claims
  nothing, and its marker stays.

Each evidence item is a citation: point at where the material is, and give a
`summary` of it. The checker reads the cited lines back out of your transcript
and shows them beside your claim, with how and when you accessed them.

The `summary` (required) describes the cited material, dry and neutral, the way
an abstract describes a paper. It may quote: put the source's exact words in
"double quotes" or `backticks`. It holds no analysis: no deduction ("so",
"because"), no verdict ("confirms", "proves"), no opinion ("safe", "bug"), and
nothing about why it matters to the claim. That belongs in the claim.

Before you return, run `{checker} --lint <your receipts file>`. It writes
advisory findings into each receipt: analysis words in a summary, and quoted
text that isn't in the cited lines. Fix them, or keep them if you stand by
them; the lead reads what you kept. Don't edit the lint field by hand.

Evidence items (each also has a "summary"):
- `{{"kind": "file", "source": "<path>", "lines": "330-334"}}`: you read those
  lines of that file with Read (or found them with Grep). Use the line numbers
  Read showed you.
- `{{"kind": "url", "source": "<url>", "lines": "12-15"}}`: you fetched the page
  with `{fetch} <url> --dir <the sources folder your brief names>` and read
  those lines of the file it saved.
  WebFetch is fine for skimming, but a URL you only WebFetched is UNCONFIRMED.
- `{{"kind": "command", "capture": "c-3f9a2b", "lines": "4-6"}}`: lines of a
  command's output. Run every command you may cite through the evidence
  wrapper, alone: `{wrapper} --cwd /abs/dir -- <command>`, or the same with
  `-- '<a | pipeline>'` quoted as one argument.
  It prints a capture ID and numbered output; cite those. Nothing before it
  (no `cd`), nothing after it (no pipe). Unwrapped Bash calls never count.
- `{{"kind": "command", "capture": "c-3f9a2b", "hits": 0}}`: a search found
  nothing. The command must be a search ({searches}, `git grep`,
  `git log -S/-G/--grep`, or a `psql` count) that hides nothing, and its output
  empty, or `0` for a count. A high-stakes absence needs two searches with
  different patterns.
- `{{"kind": "tool", "tool": "<tool name>", "args": {{...}}}}`: another tool's
  result (an MCP query, say). `args` are input fields that pick out exactly one
  of your calls; the checker prints its result. Add `"lines": "3-9"` (counting
  the result's lines from 1) to cite part of it.

A claim that states a number from the appendix, or cites its row in a
`(source: [..., <row id>](appendix-data-sources.md))` tag, is checked by re-running
that row's Method exactly: the same command through the wrapper, or the same tool
call. A different query, aggregation or pattern measures something else, so it
can't verify or disprove the number. If the row records no method, the verdict
is `unresolved`.

Give a line range on every citation, at most {MAX_SPAN} lines; cite two places as two
items. A citation with no range, or a longer one, is allowed but the lint flags it,
since it leaves the reader to find the support. Cite
whole lines and their context, never just the part that sounds right. Calls that
write files never count, and a file you wrote yourself is not evidence.
"""


def side_by_side(receipt: Receipt, result: Result) -> str:
    """A receipt as the lead reads it: the claim, then each piece of
    evidence as a citation (the agent's summary, how and when the material
    was accessed, and the checker's own copy of it), then any findings."""
    stakes = f"  [{receipt.stakes}]" if receipt.stakes else ""
    lines = [f"{result.status.upper():11} {receipt.marker}{stakes}  {receipt.role} {receipt.verdict}",
             f"  claim:    {receipt.claim}"]
    for item, text, access in zip(receipt.evidence, result.texts, result.access):
        lines.append(f"  evidence: {item.label()}")
        lines.append(f"  summary:  {item.summary}")
        if access:
            lines.append(f"  accessed: {access}")
        shown = text.splitlines()
        lines += [f"            | {t}" for t in shown[:MAX_SPAN]]
        if len(shown) > MAX_SPAN:
            lines.append(f"            | ({len(shown) - MAX_SPAN} more lines)")
    lines += [f"  lint:     {f}  (kept by the agent)" for f in receipt.lint]
    lines += [f"  why:      {r}" for r in result.reasons]
    return "\n".join(lines)


def write_lint(path: Path, calls: list[ToolCall], rows: list[MethodRow]) -> int:
    """Run the lint on every receipt in `path` and write its findings into
    each receipt's lint field, so the lead sees what the agent kept. Also
    report every receipt the lead's check would fail and why, so the agent
    can fix it before returning; that part is printed, never written."""
    with open(path, encoding="utf-8") as f:
        lines = f.readlines()
    out, total, failing = [], 0, 0
    for lineno, line in enumerate(lines, 1):
        if not line.strip():
            continue
        data = json.loads(line)
        result = check_receipt(Receipt.from_json({**data, "lint": []}, lineno), calls, rows)
        data.pop("lint", None)
        if result.lint:
            data["lint"] = result.lint
        out.append(json.dumps(data, ensure_ascii=False) + "\n")
        for finding in result.lint:
            print(f"line {lineno} ({data.get('marker', '-')}): {finding}")
        total += len(result.lint)
        problems = [r for r in result.reasons if not r.startswith("the receipt's lint field")]
        if result.status not in ("pass", "unresolved") and problems:
            failing += 1
            for reason in problems:
                print(f"line {lineno} ({data.get('marker', '-')}): WILL {result.status.upper()}: {reason}")
    path.write_text("".join(out), encoding="utf-8")
    print(f"{total} lint findings written to {path}. Fix the summaries, or keep them: the lead sees what you kept.")
    if failing:
        print(f"{failing} receipts will fail the lead's check as they stand (WILL lines above). Fix them before you return.")
    return 0
