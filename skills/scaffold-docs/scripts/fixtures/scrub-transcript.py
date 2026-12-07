#!/usr/bin/env python3
"""Copy a Claude Code transcript with everything but its shape removed, so
it can be committed as a test fixture.

Kept: every line, identifier-shaped keys, tool names (only in tool_use
blocks: other "name" fields hold MCP server and plugin names), ids, and
the structural fields extract_tool_calls and find_transcript rely on
(type, role, version, isSidechain, ...). Replaced:

- every other string, with lorem ipsum of up to MAX_WORDS words;
- keys that aren't identifiers (model ids under modelUsage), with keyN;
- epoch-millisecond numbers and costs, with 0;
- the provider tag in ids (toolu_bdrk_... becomes toolu_...).

--keep-tools keeps tool inputs and results too, for a recording made in a
scratch repo of invented files, but only on user and assistant lines:
other line types (api-request-blob) hold copies that carry harness text,
such as the names of MCP servers that failed to connect. Paths under --root, in either spelling,
and Claude Code's per-user temp folder are rewritten.

    scrub-transcript.py <in.jsonl> <out.jsonl> [--keep-tools --root <dir>]
"""

import argparse
import json
import re
from pathlib import Path

LOREM = ("lorem ipsum dolor sit amet consectetur adipiscing elit sed do eiusmod "
         "tempor incididunt ut labore et dolore magna aliqua").split()
MAX_WORDS = 8
EPOCH_MS = 10**12  # 2001-09-09; smaller numbers are counts, sizes and durations
IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
PROVIDER_TAG = re.compile(r"\b(msg|toolu|req)_[a-z]{3,5}_")
CLAUDE_TMP = re.compile(r"(/private)?/tmp/claude-\d+/")
STRUCTURAL = {"type", "role", "id", "tool_use_id", "uuid", "parentUuid",
              "version", "isSidechain", "userType", "subtype", "stop_reason",
              "agentId", "sessionId", "is_error", "level", "entrypoint"}


def lorem(s: str) -> str:
    n = min(max(len(s.split()), 1), MAX_WORDS)
    return " ".join(LOREM[i % len(LOREM)] for i in range(n))


def scrub(value, keep_tools: bool, key=None, keep=False):
    """`value` with its strings blanked, except structural fields, tool
    names, and, with keep_tools, everything inside a tool block's input or
    content."""
    if isinstance(value, dict):
        tool_use = value.get("type") == "tool_use"
        tool_block = tool_use or value.get("type") == "tool_result"
        out = {}
        for i, (k, v) in enumerate(value.items()):
            keep_v = keep or (tool_block and keep_tools and k in ("input", "content"))
            if tool_use and k == "name":
                keep_v = True
            out[k if IDENTIFIER.match(k) else f"key{i}"] = scrub(v, keep_tools, k, keep_v)
        return out
    if isinstance(value, list):
        return [scrub(v, keep_tools, key, keep) for v in value]
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return 0 if value >= EPOCH_MS or "cost" in (key or "").lower() else value
    if isinstance(value, str) and not keep and key not in STRUCTURAL:
        return lorem(value)
    return value


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path)
    ap.add_argument("dst", type=Path)
    ap.add_argument("--keep-tools", action="store_true")
    ap.add_argument("--root", help="scratch repo path to rewrite as /repo")
    args = ap.parse_args()
    out = []
    for line in open(args.src, encoding="utf-8"):
        entry = json.loads(line)
        keep_tools = args.keep_tools and entry.get("type") in ("user", "assistant")
        text = json.dumps(scrub(entry, keep_tools))
        text = PROVIDER_TAG.sub(r"\1_", text)
        if args.root:
            # macOS reports /tmp as /private/tmp in some fields, and Claude
            # Code names folders after a path with every non-alphanumeric
            # character as a dash.
            for root in (str(Path(args.root).resolve()), args.root.rstrip("/")):
                text = text.replace(re.sub(r"[^A-Za-z0-9]", "-", root), "-repo").replace(root, "/repo")
            text = CLAUDE_TMP.sub("/tmp/claude/", text)
        out.append(text)
    args.dst.parent.mkdir(parents=True, exist_ok=True)
    args.dst.write_text("\n".join(out) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
