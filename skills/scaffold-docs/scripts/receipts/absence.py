"""Claims that something is absent ("hits": 0): which commands count as a
search, and what output counts as finding nothing.
"""

import re

from .model import Capture


SEARCH_PROGRAMS = ("grep", "egrep", "fgrep", "rg", "ag", "find", "fd")


GIT_SEARCHES = ("grep",)


GIT_LOG_SEARCH = re.compile(r"\s(-S|-G|--grep)")


SQL_COUNT = re.compile(r"(?i)\bcount\s*\(")


COUNTING = re.compile(r"(?i)\bwc\s+-l\b|\bcount\s*\(|\s-c\b")


SUPPRESSION = re.compile(r">\s*/dev/null|&>|\|\|\s*(true|:)|;\s*true\b|\s(-q|--quiet|--silent|--no-messages)\b")


def absence_problem(command: str) -> str | None:
    """Why `command` can't back a claim that something is absent, or None.

    Some stage of it must be a search, so that empty output means nothing
    was found: `test -f x` prints nothing whether or not x exists. A
    pipeline into grep counts, since scripts/evidence merges stderr, so an
    earlier stage's error still shows. And nothing may hide output or
    errors, or a failed search looks like an empty one.
    """
    command = command.strip()
    if SUPPRESSION.search(command):
        return f"hits: 0 can't come from a command that hides output or errors: {command!r}"
    stages = [stage.split() for stage in command.split("|")]
    if any(is_search(words, command) for words in stages):
        return None
    searches = ", ".join(SEARCH_PROGRAMS) + ", git grep, git log -S/-G/--grep, or a psql count"
    first = stages[0][0] if stages and stages[0] else ""
    return f"hits: 0 needs a search ({searches}), not {first!r}"


def is_search(words: list[str], command: str) -> bool:
    """One pipeline stage, split into words, runs a search."""
    while words and re.fullmatch(r"\w+=\S*", words[0]):
        words = words[1:]
    program = words[0] if words else ""
    if program == "git":
        rest = words[1:]
        while rest[:1] and rest[0] in ("-C", "-c"):
            rest = rest[2:]
        sub = rest[0] if rest else ""
        return sub in GIT_SEARCHES or (sub == "log" and bool(GIT_LOG_SEARCH.search(command)))
    return program in SEARCH_PROGRAMS or (program == "psql" and bool(SQL_COUNT.search(command)))


def found_nothing(capture: Capture) -> bool:
    """The capture's output is empty, or a single 0 for a command that counts."""
    out = "\n".join(capture.lines.values()).strip()
    return not out or (out == "0" and bool(COUNTING.search(capture.command)))
