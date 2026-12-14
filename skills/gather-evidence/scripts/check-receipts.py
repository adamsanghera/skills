#!/usr/bin/env python3
"""Check verification receipts against the transcript of the agent that
wrote them. No model calls. See ../SKILL.md.

A receipt is one JSON line per claim the agent verified or marker it
resolved:

    {"marker": "peak-overlap", "claim": "...", "verdict": "verified",
     "stakes": "high", "role": "verifier",
     "evidence": [{"kind": "file", "source": "orders-worker/values.yaml", "lines": "2-4"},
                  {"kind": "command", "capture": "c-3f9a2b", "lines": "1"}]}

Agents cite where evidence is, never copy it: the checker reads the cited
lines back out of the transcript and prints them beside the claim, so a
citation can't be mistyped or stitched together, and the lead reads the
checker's copy. Each evidence item is one of:

  file     `source` path and `lines`: a Read or Grep call of that file
           returned those lines
  url      `source` URL and `lines`: fetch-source.py saved the page, and a
           Read or Grep call of the saved file returned those lines
  command  `capture` and `lines` (or "hits": 0): a call of scripts/evidence
           printed that capture, and these lines of its numbered output
  tool     `tool`, optional `args`, optional `lines`: a call of that tool
           whose input includes `args`; the checker prints its result (or
           those lines of it, counting from 1)

No agent-typed text reaches the reader: every quote is the checker's own
copy of whole lines, so a fabricated or trimmed quote can't exist.

Bash calls count only through scripts/evidence, which numbers its output
and names the command it ran. A capture counts only when the Bash call was
the wrapper alone, unpiped and unchained, and its header names the command
the wrapper was given. Calls that write (Edit, Write, a heredoc into a
file) never count, and a file the agent wrote itself is not evidence.

"hits": 0 claims a search found nothing: the capture's command must be a
search that hides nothing, and its output empty (or 0 for a count). A
high-stakes absence needs two such searches. An unresolved receipt (the
marker stays) needs no evidence and reports as UNRESOLVED. Refuters write
receipts with "role": "refuter", one per claim they attack, and
--coverage lists high-stakes claims without one.

WebFetch returns a model's summary of the page, not its text, so a URL
fetched only by WebFetch is UNCONFIRMED, never a pass.

Output puts each claim beside the checker's copy of its evidence, for the
lead's side-by-side read. Exit 0 when every receipt passes or is
unresolved, 1 when any fails or is unconfirmed, 2 on bad input.

    check-receipts.py receipts.jsonl --agent <agentId>   # a sub-agent's
        [--appendix appendix-data-sources.md]            # numbers re-run by their method
        [--before <snapshot> --after <tree> --owns <file>...]  # its edits
    check-receipts.py receipts.jsonl --lead              # this session's
    check-receipts.py receipts.jsonl --transcript <path.jsonl>
    check-receipts.py --print-rules                      # for a brief
    check-receipts.py receipts.jsonl --preflight         # format only
    check-receipts.py --coverage receipts/               # refuter gaps
"""

import argparse
import dataclasses
import json
import os
import sys
from pathlib import Path

# python -I leaves the script's own folder off the import path.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from receipts.appendix import parse_appendix  # noqa: E402
from receipts.check import OK_STATUSES, check_receipt, load_receipts, preflight, uncovered  # noqa: E402
from receipts.edits import edit_problems  # noqa: E402
from receipts.report import rules_text, side_by_side, write_lint  # noqa: E402
from receipts.transcripts import extract_tool_calls, find_transcript, own_transcript  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("receipts", type=Path, nargs="?")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--print-rules", action="store_true", help="print the rules for an agent's brief")
    mode.add_argument("--preflight", action="store_true", help="check the receipts file's format only")
    mode.add_argument("--lint", action="store_true",
                      help="write advisory findings into each receipt (an agent runs this on its own receipts)")
    mode.add_argument("--coverage", type=Path, metavar="DIR",
                      help="list high-stakes receipts in DIR/*.jsonl that no refuter receipt covers")
    who = ap.add_mutually_exclusive_group()
    who.add_argument("--agent", help="sub-agent id, from the Agent tool's result")
    who.add_argument("--lead", action="store_true", help="the session's own transcript")
    who.add_argument("--transcript", type=Path, help="a transcript path")
    ap.add_argument("--session", default=os.environ.get("CLAUDE_CODE_SESSION_ID"),
                    help="lead session id (default: $CLAUDE_CODE_SESSION_ID)")
    ap.add_argument("--appendix", type=Path,
                    help="the tree's appendix-data-sources.md: numbers it lists must be re-run by their method")
    ap.add_argument("--before", type=Path, help="a copy of the tree taken before the agent started")
    ap.add_argument("--after", type=Path, help="the tree now")
    ap.add_argument("--owns", type=Path, action="append", default=[],
                    help="a file the agent owns, relative to --after (repeat for each)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    if args.print_rules:
        # normpath, not resolve(): drop a "../" without following the skill's link.
        print(rules_text(Path(os.path.normpath(Path(__file__).absolute().parent))), end="")
        return 0
    if args.coverage:
        return report_coverage(args.coverage)
    if not args.receipts:
        ap.error("name a receipts file")
    if args.preflight:
        errors = preflight(args.receipts)
        print("\n".join(errors) or f"{args.receipts}: format ok")
        return 2 if errors else 0
    if not (args.agent or args.lead or args.transcript or args.lint):
        ap.error("say whose transcript to check: --agent, --lead or --transcript")
    if bool(args.before) != bool(args.after) or (args.before and not args.owns):
        ap.error("--before, --after and --owns go together")

    if args.transcript:
        transcript = args.transcript
    elif not args.session:
        ap.error("no session id: pass --session or set CLAUDE_CODE_SESSION_ID")
    elif args.lint and not (args.agent or args.lead):
        transcript = own_transcript(args.receipts, args.session)
    else:
        transcript = find_transcript(args.session, args.agent)
    try:
        receipts = load_receipts(args.receipts)
    except (ValueError, TypeError, json.JSONDecodeError) as e:
        print(f"check-receipts: {args.receipts}: {e}", file=sys.stderr)
        return 2

    calls = extract_tool_calls(transcript)
    rows = parse_appendix(args.appendix) if args.appendix else []
    if args.lint:
        return write_lint(args.receipts, calls, rows)
    results = [(r, check_receipt(r, calls, rows)) for r in receipts]
    edits = edit_problems(receipts, calls, args.before, args.after, args.owns, args.receipts) if args.before else []
    if args.json:
        print(json.dumps({"receipts": [{**dataclasses.asdict(r), **dataclasses.asdict(x)} for r, x in results],
                          "edits": edits}))
    else:
        print("\n\n".join(side_by_side(r, x) for r, x in results))
        counts = {s: sum(1 for _, x in results if x.status == s) for s in ("pass", "unresolved", "unconfirmed", "fail")}
        print(f"\n{len(results)} receipts: " + ", ".join(f"{n} {s}" for s, n in counts.items()))
        if args.before:
            print("\n".join(["", "edits:"] + [f"  FAIL  {e}" for e in edits] if edits else ["", "edits: ok"]))
    return 0 if all(x.status in OK_STATUSES for _, x in results) and not edits else 1


def report_coverage(directory: Path) -> int:
    receipts = []
    for path in sorted(directory.glob("*.jsonl")):
        try:
            receipts += load_receipts(path)
        except (ValueError, TypeError, json.JSONDecodeError) as e:
            print(f"check-receipts: {path}: {e}", file=sys.stderr)
            return 2
    missing = uncovered(receipts)
    for r in missing:
        print(f"no refuter receipt: {r.marker}  ({r.verdict}) {r.claim[:100]}")
    print(f"{len(missing)} high-stakes receipts without a refuter receipt")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
