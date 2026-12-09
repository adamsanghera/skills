#!/usr/bin/env python3
"""PreCompact hook: keep mem bookkeeping alive across compaction.

PreCompact's plain-text output feeds the compaction, so this asks the summary
to carry what the next context needs in order to finish the mem loop.
"""
print(
    "When summarizing, keep a short 'mem' section: the mem pages read this "
    "session and whether each was rated with `mem feedback`, and any "
    "non-obvious learnings or corrections from Adam not yet saved with `mem add`."
)
