# Appendix: Data Sources

Every number the docs state comes from a row here. Its Method is what
re-checks it: a receipt that verifies or disproves the number must re-run
that method exactly, and `check-receipts.py --appendix` enforces it. A
different query, aggregation or search pattern measures something else.

Add a section for each snapshot date.

## {YYYY-MM-DD} Snapshot

**Source**: {observability tool / database / repo}
**Environment**: {prod / staging}

| ID | Metric / Stat | Value | Method |
|----|---------------|-------|--------|
| {kebab-id} | {what it measures} | {the number exactly as the docs state it, unit included} | {method} |

- **Value** is matched against claims word for word, so write it the way
  the docs do (`2,360`, `88 min`).
- **Method** is one of:
  - a command, in backticks, exactly as `scripts/evidence` ran it
    (`grep -rn 'Session(' python/ \| wc -l`). Write a pipe inside the
    cell as `\|`.
  - a tool call, in backticks: `tool: <name> <json args>`
    (`tool: mcp__metrics__query {"metric": "txn.duration.max", "aggregation": "max", "range": "7d"}`).
  - empty, when nothing reproducible was recorded. Then any receipt about
    the number can only be `unresolved`, so record the method when you
    take the number.

Documents cite as: `(source: [{date} snapshot, {kebab-id}](appendix-data-sources.md))`
