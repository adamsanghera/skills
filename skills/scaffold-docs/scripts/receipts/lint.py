"""The advisory lint: findings an agent may keep but can't hide.
"""

import re

from .model import MAX_SPAN, CommandEvidence, Receipt, ToolEvidence, parse_lines


# The advisory lint. A summary describes the cited material; deduction,
# verdicts, opinion and relevance belong in the claim. Words inside quotes
# are the source's, so they aren't linted.
NEUTRALITY = {
    "inference": ("because", "so", "therefore", "thus", "hence", "which means", "implies", "meaning that"),
    "verdict": ("confirms", "proves", "shows that", "verifies", "supports", "contradicts", "disproves"),
    "evaluation": ("clearly", "obviously", "safe", "unsafe", "correct", "incorrect", "wrong", "bug", "problem"),
    "relevance": ("the claim", "as expected", "this means", "which is why", "as claimed"),
}


QUOTED = re.compile(r'"([^"\n]{2,})"|\u201c([^\u201d\n]{2,})\u201d|`([^`\n]{2,})`')


# In a claim, only quotation marks quote: the docs' Markdown uses backticks
# for names and paths, which needn't appear in the cited lines.
CLAIM_QUOTED = re.compile(r'"([^"\n]{2,})"|\u201c([^\u201d\n]{2,})\u201d')


def lint(receipt: Receipt, texts: list[str]) -> list[str]:
    """Advisory findings, in a stable order: analysis words in a summary
    (outside quotes), a citation with no line range or more than MAX_SPAN
    lines, and quoted text that isn't in the cited lines: text in
    quotation marks or backticks in a summary, and in quotation marks in the
    claim. They never fail a receipt; --lint writes them into
    it, and the lead reads them beside the evidence."""
    findings = []
    for n, (item, text) in enumerate(zip(receipt.evidence, texts), 1):
        if not (isinstance(item, CommandEvidence) and item.hits == 0):
            span = parse_lines(item.lines) if item.lines else None
            # A tool result has no line numbers the agent saw, so a short one
            # is naturally cited whole.
            if span is None:
                if not isinstance(item, ToolEvidence) or len(text.splitlines()) > MAX_SPAN:
                    findings.append(f"evidence {n}: no line range; cite the lines that support the claim")
            elif span[1] - span[0] + 1 > MAX_SPAN:
                findings.append(f"evidence {n}: cites {span[1] - span[0] + 1} lines; cite the lines that support the claim")
        quotes = [next(g for g in m.groups() if g) for m in QUOTED.finditer(item.summary)]
        bare = QUOTED.sub(" ", item.summary).lower()
        for kind, words in NEUTRALITY.items():
            for word in words:
                if re.search(rf"\b{re.escape(word)}\b", bare):
                    findings.append(f"evidence {n} summary: {word!r} ({kind})")
        for q in quotes:
            if q not in text:
                findings.append(f"evidence {n} summary: quote {q!r} isn't in the cited lines")
    if receipt.evidence:
        for m in CLAIM_QUOTED.finditer(receipt.claim):
            q = next(g for g in m.groups() if g)
            if not any(q in t for t in texts):
                findings.append(f"claim: quote {q!r} isn't in any cited lines")
    return findings
