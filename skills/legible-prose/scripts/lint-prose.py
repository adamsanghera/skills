#!/usr/bin/env python3
"""Advisory prose linter for cold-reader legibility (see ../SKILL.md).

Reads text from files or stdin, splits it into sentences, and reports hits
for the mechanical rules. Exit code is 0 unless --exit-nonzero is given, so
callers can run it on a publish path without making it a gate.

Only the mechanical rules live here. "Lead with the finding" and "titles are
findings" need a reader.
"""

import argparse
import json
import re
import sys

LONG_SENTENCE_WORDS = 35

# Uppercase words that are vocabulary, not shouting.
ACRONYMS = {
    "GRAPHQL", "EXPLAIN", "ANALYZE", "BUFFERS", "SELECT", "DISTINCT", "JSON",
    "HTML", "HTTPS", "HTTP", "UTC", "AURORA", "REDIS", "POSTGRES", "PGBOUNCER",
    "INDEXEDDB", "VERCEL", "GITHUB", "CROSS", "DELETE", "DEFER", "OPTIMIZE",
    "MEASURE", "MEASURE-AFTER", "SCRAM", "SASL", "OAUTH", "GRPC", "MCP", "SSE",
    "RSC", "TTFT", "TOTAL", "ARCHIVED", "VAPID", "HTMX", "WAL", "TLS", "ERD",
}
# ARCHIVED and the tier names are allowed as words; the rule targets status
# labels used as sentence prefixes ("VERIFYING 2026-08-26:"), matched below.

JARGON = {
    r"\bexemplars?\b": "one trace / a sample trace",
    r"\bcore[ -]samples?\b": "sampled traces",
    r"\bmodalit(y|ies)\b": "band / the median / the p95 tail",
    r"\bcanonical\b": "delete, or name the thing",
    r"\bdark time\b": "event loop blocking",
    r"\bindicted?\b": "the slow step is / blamed",
    r"\bband weights?\b": "share of requests in the band",
    r"\bEV\b": "expected value (say what it is)",
    r"\bshelf\b": "the p95 tail / the plateau between X and Y",
}

PROCESS_OPENERS = re.compile(
    r"^(verified|confirmed|re-?validated|indicted|checked|surveyed|deep-?dived|"
    r"we pulled|we surveyed|we chose|narrative|code-verified|sampled|measured)\b",
    re.I,
)

KNOWN_TERM_DEFINITIONS = [
    re.compile(r"\bp(50|95|99)\b[^.]{0,20}(the time that|% of (loads|requests|page loads) (beat|are faster))", re.I),
    re.compile(r"\bRUM\s*\((real[- ]user|real user monitoring)", re.I),
    re.compile(r"\bSSR\s*\(server[- ]side", re.I),
]

AGENT_KEY = [
    ("url", re.compile(r"https?://\S+")),
    ("path", re.compile(r"(?:(?<=\s)|^)(?:~/|\.adam/|/Users/|[\w-]+/[\w./-]+\.(?:ts|tsx|js|py|md|mdc))(?::\d+)?")),
    ("ticket-id", re.compile(r"\b[A-Z]{2,12}-\d+\b")),
    ("trace-id", re.compile(r"\b(?:trace|span)\s+\d{12,}\b|\b[0-9a-f]{32}\b")),
    ("git-hash", re.compile(r"\b[0-9a-f]{40}\b|\bcommit [0-9a-f]{7,12}\b")),
]
LINK_TEXT_IS_KEY = re.compile(
    r"\[(?:notebook|trace|dashboard|PR|pull request|issue)?\s*#?\d{4,}[^\]]*\]\(|\[https?://[^\]]+\]\(", re.I
)
ALLCAPS_LABEL = re.compile(r"(?:^|(?<=[.\s(]))([A-Z][A-Z-]{4,}(?: [A-Z-]{3,}){0,3})(?=\s*(?:\d{4}-\d\d-\d\d|\d\d-\d\d)?\s*[:(—-])")
# The "(X, not Y)" shape: a corrected number carried as an aside.
INLINE_CORRECTION = re.compile(r"\([^)]*,\s*not\s+[~\d][^)]*\)")
DOUBLE_HEDGE = re.compile(r"\b(roughly|about|approx\w*|around)\s*~|~\s*(roughly|about|approx\w*|around)\b", re.I)
FAKE_DASH = re.compile(r"\s--\s")
# Em dashes always; en dashes only when not joining a numeric range (97–98%).
EM_DASH = re.compile(r"—|(?<!\d)–(?!\d)")
# Rule 11: the appended tail ("lines per node, each a drill-down link"). A
# noun phrase bolted on after a comma at the end of a sentence restates what
# the sentence already said. Make it a sentence or delete it.
COMMA_TAIL = re.compile(
    r",\s*(?:each|one|the|no|not|another|both|all)\s+(?:[\w-]+\s+){0,5}[\w-]+[.!?][\")']?\s*$",
    re.I,
)
# Rule 9: adverbs that add heat, not information.
FILLER_ADVERBS = {
    "very", "really", "quite", "simply", "merely", "truly", "genuinely",
    "basically", "essentially", "incredibly", "remarkably", "extremely",
    "absolutely", "totally", "completely", "utterly", "beautifully", "nicely",
}
# Rule 9: stock phrases that say twice what one word says.
REDUNDANCY = [
    (re.compile(r"\beach and every\b", re.I), "every"),
    (re.compile(r"\bfirst and foremost\b", re.I), "first"),
    (re.compile(r"\bbasic fundamentals?\b", re.I), "fundamentals"),
    (re.compile(r"\bend result\b", re.I), "result"),
    (re.compile(r"\bpast history\b", re.I), "history"),
    (re.compile(r"\bfuture plans?\b", re.I), "plans"),
    (re.compile(r"\bpersonal opinion\b", re.I), "opinion"),
    (re.compile(r"\babsolutely essential\b", re.I), "essential"),
    (re.compile(r"\bnew innovation\b", re.I), "innovation"),
    (re.compile(r"\bcombine[sd]? together\b", re.I), "combine"),
    (re.compile(r"\bvery unique\b", re.I), "unique"),
]

# Rule 11: feature-writing beats that stage a fact instead of stating it.
TEASER_MAX_WORDS = 6
LABEL_LINE = re.compile(r"^[A-Z]\w*:")
# A fragment question ("The catalyst?") that the next sentence answers. Full
# interrogatives are left alone: the board's open-questions fields are a
# question followed by why it matters, which is the right shape there.
LEADING_QUESTION_MAX_WORDS = 5
# A framing label in front of the sentence that carries the content
# ("What you're looking at: ...", "Honest note: ..."). Field labels like
# "Sources:" or "Status:" are not on the list.
LABEL_OPENER = re.compile(
    r"^(?:what you(?:'re| are) (?:looking at|seeing)|here'?s what you(?:'re| are) (?:looking at|seeing)"
    r"|(?:an? )?(?:honest|quick|important|key|side|short) (?:note|caveat|takeaway|version)"
    r"|the (?:short|tl;?dr|honest) (?:version|answer|truth)|bottom line|tl;?dr|key takeaway|in short"
    r"|in summary|net net|the upshot|big picture|heads[- ]up)\s*:",
    re.I,
)
# "not only X but also Y", "isn't about X, it's about Y", "is not a X, but a Y"
# inside one sentence. A trailing ", not just Y" is a scope statement, not
# the frame, so the first branch needs the second half.
CONTRAST_FRAME = re.compile(
    r"\bnot (?:only|just|merely|simply)\b[^.;]{1,80}?\b(?:but|also)\b"
    r"|\b(?:is|was|are|were|'s)(?:n't| not) (?:about|a matter of|a question of)\b"
    r"|\b(?:is|was|are|were|'s)(?:n't| not) (?:a|an|the)\b[^.,;:]{1,40}, (?:but|it's|it is|rather)\b",
    re.I,
)
# "The problem isn't X." followed by "It's Y." across a sentence boundary.
NEGATION_SETUP = re.compile(r"\b(?:isn't|is not|wasn't|was not|aren't|are not|weren't|were not)\b", re.I)
NEGATION_SETUP_MAX_WORDS = 12
REVEAL_OPENER = re.compile(r"^(?:It's|It is|It was|They're|They are|Instead|Rather|The real|The actual|What matters|The truth)\b")
PIVOT_FRAME = re.compile(
    r"\bwhat (?:started|began|was once|used to be|had been|looked like|seemed like)\b"
    r"|\b(?:has|have|had) (?:since |now |quietly |quickly |slowly |already )?(?:become|grown into|turned into|morphed into|evolved into|emerged as)\b"
    r"|\bonce\b[^.,;]{1,40}, now\b",
    re.I,
)
# "the transformation of X": the verb is hiding in a noun. Three or more
# characters before the suffix keeps city, nation, and moment out.
NOMINALIZATION = re.compile(
    r"\b(?:the|a|an|its|their|this|that|our|any|no)\s+(\w{3,}(?:tion|sion|ment|ance|ence|ity|ness))\s+of\b", re.I
)
# Nouns with these suffixes that are things, not disguised verbs.
NOMINAL_NOUNS = {
    "version", "session", "dimension", "extension", "regression", "expression",
    "section", "portion", "fraction", "function", "position", "location", "direction",
    "condition", "collection", "population", "distribution", "proportion", "definition",
    "partition", "transaction", "migration", "intersection", "combination", "question",
    "instance", "distance", "balance", "sequence", "evidence", "reference", "difference",
    "science", "audience", "cadence", "residence", "conference", "preference", "maintenance", "guidance",
    "environment", "document", "element", "department", "government", "fragment", "argument",
    "comment", "statement", "experiment", "instrument", "equipment", "increment", "decrement",
    "deployment", "alignment", "payment", "shipment",
    "entity", "identity", "quantity", "quality", "priority", "community", "capacity", "velocity",
    "security", "utility", "cardinality", "density", "severity", "parity", "probability",
    "integrity", "granularity", "authority", "facility",
    "business", "witness", "illness", "harness",
}

SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9~(\[\"'`])")
FRONTMATTER = re.compile(r"\A---\n.*?\n---\n", re.S)
FENCED_CODE = re.compile(r"```.*?```", re.S)
HEADING_LINE = re.compile(r"(?m)^(#{1,6}\s.*)$")
PARAGRAPH_SPLIT = re.compile(r"\n\s*\n|\n(?=\s*(?:#{1,6}\s|[-*+]\s|\d+\.\s|\|))")
ITEM_START = re.compile(r"(?:[-*+]|\d+\.)\s|\|")


def paragraphs(text):
    """Markdown-aware: fenced code is dropped; headers, list items, table rows,
    and blank-line-separated blocks are their own units; bold/italic markers
    are stripped so `**Lead.** Next` splits. Yields (kind, sentences) with
    kind in {"heading", "item", "body"}."""
    text = FRONTMATTER.sub("", text)
    text = FENCED_CODE.sub("", text)
    text = HEADING_LINE.sub(r"\1\n", text)
    out = []
    for para in PARAGRAPH_SPLIT.split(text):
        raw = para.strip()
        kind = (
            "heading"
            if raw.startswith("#")
            else "table-row"
            if raw.startswith("|")
            else "item"
            if ITEM_START.match(raw)
            else "body"
        )
        para = re.sub(r"\*\*|__|(?<!\w)[*_](?!\w)", "", raw)
        para = re.sub(r"\s+", " ", para)
        if para:
            out.append((kind, [s for s in SENTENCE_SPLIT.split(para) if s]))
    return out


def sentences(text):
    return [s for _, ss in paragraphs(text) for s in ss]


def words(s):
    return len(s.split())


def excerpt(s, n=110):
    return s if len(s) <= n else s[: n - 1] + "…"


def lint(text, source="<stdin>"):
    hits = []

    def hit(rule, where, detail=None):
        hits.append({"rule": rule, "source": source, "excerpt": excerpt(where), "detail": detail})

    for kind, ss in paragraphs(text):
        if kind == "body" and len(ss) == 1:
            s = ss[0]
            if words(s) <= TEASER_MAX_WORDS and s.endswith((".", "!")) and not re.search(r"\d", s) and not LABEL_LINE.match(s):
                hit("teaser-sentence", s, "a one-line paragraph with no claim: delete it, or give the finding its number")
        for i, s in enumerate(ss):
            nxt = ss[i + 1] if i + 1 < len(ss) else None
            lint_sentence(s, nxt, kind, hit)
    return hits


def lint_sentence(s, nxt, kind, hit):
    """Rules that read one sentence. `nxt` is the following sentence in the
    same paragraph (None at the end) for the question-then-answer and
    negation-then-reveal shapes; `kind` exempts headings, where a question
    is a legitimate title."""
    n = words(s)
    if n >= LONG_SENTENCE_WORDS:
        hit("long-sentence", s, f"{n} words")
    if ";" in s:
        hit("semicolon", s, "split into sentences")
    if LABEL_OPENER.match(s.lstrip("*_`\"'([")):
        hit("label-opener", s, "delete the label and start with the claim")
    if PROCESS_OPENERS.match(s.lstrip("*_`\"'([")):
        hit("process-narration", s, "state the finding, not the step you took")
    if INLINE_CORRECTION.search(s):
        hit("inline-correction", s, "replace the number; log the correction")
    for m in ALLCAPS_LABEL.finditer(s):
        label = m.group(1)
        if label.split()[0] not in ACRONYMS:
            hit("allcaps-label", s, f"'{label}' — status belongs in a field or log entry")
    for pat, repl in JARGON.items():
        if re.search(pat, s, re.I if pat != r"\bEV\b" else 0):
            hit("jargon", s, f"{pat.strip(chr(92)+'b')} → {repl}")
    for key_kind, pat in AGENT_KEY:
        # Table rows are the link fields rule 6 prescribes: paths belong there.
        if kind != "table-row" and pat.search(s):
            hit("agent-key", s, f"{key_kind} in prose — move to a link, anchor, or Sources line")
            break
    if LINK_TEXT_IS_KEY.search(s):
        hit("link-text-is-key", s, "link text should be the claim, not the id")
    if DOUBLE_HEDGE.search(s):
        hit("double-hedge", s, "hedge once")
    if FAKE_DASH.search(s):
        hit("fake-dash", s, "not a dash; rewrite with a comma, colon, or second sentence")
    if EM_DASH.search(s):
        hit("em-dash", s, "splice: rewrite with a comma, colon, parentheses, or a second sentence")
    if COMMA_TAIL.search(s):
        hit("comma-tail", s, "an appended phrase after a comma: make it its own sentence or delete it")
    for adv in FILLER_ADVERBS:
        if re.search(rf"\b{adv}\b", s, re.I):
            hit("filler-adverb", s, f"'{adv}' adds heat, not information")
            break
    for pat, repl in REDUNDANCY:
        if pat.search(s):
            hit("redundancy", s, f"say '{repl}'")
            break
    for pat in KNOWN_TERM_DEFINITIONS:
        if pat.search(s):
            hit("defines-known-term", s, "the reader knows this term")
            break
    if (
        kind != "heading" and s.endswith("?") and n <= LEADING_QUESTION_MAX_WORDS
        and s.count("(") == s.count(")") and nxt and "?" not in nxt
    ):
        hit("leading-question", f"{s} {nxt}", "you answer it in the next sentence: state the answer")
    if CONTRAST_FRAME.search(s):
        hit("contrast-frame", s, "say Y; if the reader believes X, refute it in its own sentence")
    elif nxt and n <= NEGATION_SETUP_MAX_WORDS and NEGATION_SETUP.search(s) and REVEAL_OPENER.match(nxt):
        hit("contrast-frame", f"{s} {nxt}", "say Y; if the reader believes X, refute it in its own sentence")
    if PIVOT_FRAME.search(s):
        hit("pivot-frame", s, "state what it is now, with a date; history goes in the log")
    for m in NOMINALIZATION.finditer(s):
        if m.group(1).lower() not in NOMINAL_NOUNS:
            hit("nominalization", s, f"'{m.group(0)} …' hides a verb or adjective: say what the thing does or is")


def summarize(hits, total_sentences):
    by_rule = {}
    for h in hits:
        by_rule.setdefault(h["rule"], []).append(h)
    return by_rule, total_sentences


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("files", nargs="*", help="text/markdown files; stdin when omitted")
    ap.add_argument("--json", action="store_true", help="emit hits as JSON lines")
    ap.add_argument("--max-examples", type=int, default=3, help="excerpts shown per rule")
    ap.add_argument("--exit-nonzero", action="store_true", help="exit 1 when any rule hits")
    args = ap.parse_args()

    inputs = [(f, open(f, encoding="utf-8").read()) for f in args.files] if args.files else [("<stdin>", sys.stdin.read())]
    all_hits, total = [], 0
    for name, text in inputs:
        total += len(sentences(text))
        all_hits.extend(lint(text, name))

    if args.json:
        for h in all_hits:
            print(json.dumps(h, ensure_ascii=False))
    else:
        by_rule, _ = summarize(all_hits, total)
        print(f"{total} sentences, {len(all_hits)} hits across {len(by_rule)} rules")
        for rule, hs in sorted(by_rule.items(), key=lambda kv: -len(kv[1])):
            print(f"\n{rule}: {len(hs)}")
            for h in hs[: args.max_examples]:
                where = f"{h['source']}: " if len(inputs) > 1 else ""
                print(f"  • {where}{h['excerpt']}")
                if h["detail"]:
                    print(f"    ↳ {h['detail']}")
        if not all_hits:
            print("mechanical rules pass: rules 1, 3, 8, 9 and the lists-of-three check in 11 still need a reader")
    sys.exit(1 if (args.exit_nonzero and all_hits) else 0)


if __name__ == "__main__":
    main()
