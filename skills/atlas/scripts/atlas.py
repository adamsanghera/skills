#!/usr/bin/env python3
"""Mechanical half of the atlas sync model.

The agent re-derives prose; this script decides what needs re-deriving and
catches the rot that prose review misses.

  atlas.py check  [--root DIR] [--json] [--no-render]
      Report stale pages (anchors changed since verified_at, committed or
      not), unverified pages (no verified_at yet: a first build), broken links, dead anchors, unknown verified_at commits, and
      SVGs that differ from a fresh render of their .d2 source.
      Exit 0 clean, 1 stale pages only, 2 integrity errors.

  atlas.py render [--root DIR]
      Regenerate every .svg from its .d2 source.

  atlas.py stamp  [--root DIR] PAGE...
      Set verified_at to HEAD on pages you just re-derived. Refuses when an
      anchored file has uncommitted changes: verified_at must name a commit
      that contains the code you read.

  atlas.py mark   [--root DIR]
      Write a staleness banner into stale pages and remove it from fresh
      ones, so a reader on GitHub sees what `check` sees.

--root defaults to docs/atlas under the current git repository.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

BANNER_START = "<!-- atlas:stale -->"
BANNER_END = "<!-- /atlas:stale -->"
LINK_RE = re.compile(r"!?\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
D2_LINK_RE = re.compile(r"(?:^|[\s.{;])link:\s*\"?([^\s\"};]+)")
FENCE_RE = re.compile(r"^(```|~~~).*?^\1", re.S | re.M)
CODE_SPAN_RE = re.compile(r"`[^`\n]*`")
GLOB_CHARS = set("*?[")


def git(repo: Path, *args: str, check: bool = True) -> str:
    out = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True
    )
    if check and out.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed: {out.stderr.strip()}")
    return out.stdout if out.returncode == 0 else ""


def lines(text: str) -> list[str]:
    return [line for line in text.splitlines() if line]


# --- frontmatter -----------------------------------------------------------


def split_frontmatter(text: str) -> tuple[dict | None, str, str]:
    """Return (fields, frontmatter_block, body). Fields is None without one."""
    if not text.startswith("---\n"):
        return None, "", text
    end = text.find("\n---\n", 3)
    if end == -1:
        return None, "", text
    block, body = text[: end + 5], text[end + 5 :]
    fields: dict = {}
    key = None
    for raw in text[4:end].splitlines():
        item = re.match(r"^\s+-\s+(.*)$", raw)
        if item and key:
            fields.setdefault(key, [])
            if isinstance(fields[key], list):
                fields[key].append(unquote(item.group(1)))
            continue
        kv = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", raw)
        if not kv:
            continue
        key, value = kv.group(1), kv.group(2).strip()
        if value.startswith("[") and value.endswith("]"):
            fields[key] = [unquote(v) for v in value[1:-1].split(",") if v.strip()]
        elif value:
            fields[key] = unquote(value)
        else:
            fields[key] = []
    return fields, block, body


def unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        return value[1:-1]
    return value


def set_verified_at(text: str, rev: str) -> str:
    fields, block, body = split_frontmatter(text)
    if fields is None:
        raise ValueError("no frontmatter")
    if re.search(r"^verified_at:.*$", block, re.M):
        block = re.sub(r"^verified_at:.*$", f"verified_at: {rev}", block, count=1, flags=re.M)
    else:
        block = block[:-4] + f"verified_at: {rev}\n---\n"
    return block + body


def strip_banner(body: str) -> str:
    pattern = re.compile(
        r"\n?" + re.escape(BANNER_START) + r".*?" + re.escape(BANNER_END) + r"\n?",
        re.S,
    )
    if BANNER_START not in body:
        return body
    return "\n" + pattern.sub("\n", body, count=1).lstrip("\n")


# --- anchors ---------------------------------------------------------------


def anchor_matches(anchor: str, path: str) -> bool:
    anchor = anchor.lstrip("./") if anchor.startswith("./") else anchor
    if anchor.endswith("/"):
        return path.startswith(anchor)
    if GLOB_CHARS & set(anchor):
        return fnmatch.fnmatchcase(path, anchor)
    return path == anchor or path.startswith(anchor + "/")


# --- model -----------------------------------------------------------------


@dataclass
class Page:
    path: Path
    rel: str
    anchors: list[str]
    verified_at: str | None
    has_frontmatter: bool
    status: str = "fresh"  # fresh | stale | unverified | narrative | broken
    changed: list[dict] = field(default_factory=list)
    linked_from: list[str] = field(default_factory=list)


@dataclass
class Report:
    root: Path
    repo: Path
    head: str
    pages: list[Page] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def resolve_root(arg: str | None) -> tuple[Path, Path]:
    start = Path(arg).resolve() if arg else Path.cwd()
    probe = start if start.is_dir() else start.parent
    while not probe.exists():
        probe = probe.parent
    top = git(probe, "rev-parse", "--show-toplevel").strip()
    repo = Path(top)
    root = start if arg else repo / "docs" / "atlas"
    if not root.is_dir():
        raise SystemExit(f"no atlas at {root}")
    return root, repo


def load_pages(root: Path) -> list[Page]:
    pages = []
    for path in sorted(root.rglob("*.md")):
        fields, _, _ = split_frontmatter(path.read_text())
        fields = fields or {}
        anchors = fields.get("anchors") or []
        if isinstance(anchors, str):
            anchors = [anchors]
        verified = fields.get("verified_at")
        pages.append(
            Page(
                path=path,
                rel=str(path.relative_to(root)),
                anchors=[a for a in anchors if a],
                verified_at=str(verified) if verified else None,
                has_frontmatter=bool(fields),
            )
        )
    return pages


def check(root: Path, repo: Path, render: bool = True) -> Report:
    head = git(repo, "rev-parse", "--short", "HEAD").strip()
    report = Report(root=root, repo=repo, head=head)
    report.pages = load_pages(root)

    tracked = lines(git(repo, "ls-files"))
    untracked = lines(git(repo, "ls-files", "--others", "--exclude-standard"))
    all_files = tracked + untracked
    dirty = set(lines(git(repo, "diff", "--name-only", "--no-renames", "HEAD")))
    dirty |= set(untracked)
    root_rel = str(root.relative_to(repo)) + "/"
    dirty = {p for p in dirty if not p.startswith(root_rel)}

    diff_cache: dict[str, list[str]] = {}
    for page in report.pages:
        if not page.anchors:
            page.status = "narrative"
            continue
        if not page.verified_at:
            page.status = "unverified"  # first build, never stamped
            check_anchors(report, page, all_files)
            page.changed = [
                {"path": f, "uncommitted": True}
                for f in sorted(dirty)
                if any(anchor_matches(a, f) for a in page.anchors)
            ]
            continue
        rev = page.verified_at
        if not git(repo, "rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}", check=False):
            report.errors.append(f"{page.rel}: verified_at {rev} is not a commit in this repo")
            page.status = "broken"
            continue
        if subprocess.run(
            ["git", "-C", str(repo), "merge-base", "--is-ancestor", rev, "HEAD"],
            capture_output=True,
        ).returncode != 0:
            report.warnings.append(f"{page.rel}: verified_at {rev} is not an ancestor of HEAD")
        check_anchors(report, page, all_files)
        if rev not in diff_cache:
            diff_cache[rev] = lines(git(repo, "diff", "--name-only", "--no-renames", rev, "HEAD"))
        seen = set()
        for path in diff_cache[rev]:
            if any(anchor_matches(a, path) for a in page.anchors):
                page.changed.append({"path": path, "uncommitted": path in dirty})
                seen.add(path)
        for path in sorted(dirty - seen):
            if any(anchor_matches(a, path) for a in page.anchors):
                page.changed.append({"path": path, "uncommitted": True})
        if page.changed:
            page.status = "stale"

    check_links(report)
    check_diagrams(report, render)
    return report


def check_anchors(report: Report, page: Page, all_files: list[str]) -> None:
    for anchor in page.anchors:
        if anchor in ("", ".", "./", "/", "*", "**"):
            report.errors.append(f"{page.rel}: anchor '{anchor}' covers the whole repo. Narrow it")
        elif not any(anchor_matches(anchor, f) for f in all_files):
            report.errors.append(f"{page.rel}: anchor '{anchor}' matches no file (renamed or deleted?)")


def doc_targets(text: str) -> list[str]:
    _, _, body = split_frontmatter(text)
    body = FENCE_RE.sub("", body)
    body = CODE_SPAN_RE.sub("", body)
    return LINK_RE.findall(body)


def is_external(target: str) -> bool:
    return "://" in target or target.startswith(("mailto:", "#", "data:"))


def check_links(report: Report) -> None:
    by_path = {p.path.resolve(): p for p in report.pages}
    sources = [(p.path, doc_targets(p.path.read_text())) for p in report.pages]
    for d2 in sorted(report.root.rglob("*.d2")):
        sources.append((d2, D2_LINK_RE.findall(FENCE_RE.sub("", d2.read_text()))))
    for src, targets in sources:
        rel_src = str(src.relative_to(report.root))
        for target in targets:
            if is_external(target):
                continue
            clean = target.split("#", 1)[0].split("?", 1)[0]
            if not clean:
                continue
            dest = (src.parent / clean).resolve()
            if not dest.exists():
                report.errors.append(f"{rel_src}: broken link {target}")
                continue
            if dest in by_path and src.suffix == ".md" and dest != src.resolve():
                by_path[dest].linked_from.append(rel_src)
            if dest.suffix == ".svg" and not dest.with_suffix(".d2").exists():
                report.errors.append(f"{rel_src}: {clean} has no .d2 source next to it")


def check_diagrams(report: Report, render: bool) -> None:
    for d2 in sorted(report.root.rglob("*.d2")):
        rel = str(d2.relative_to(report.root))
        svg = d2.with_suffix(".svg")
        if not svg.exists():
            report.errors.append(f"{rel}: no rendered .svg (run render)")
            continue
        if not render:
            continue
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.svg"
            run = subprocess.run(["d2", str(d2), str(out)], capture_output=True, text=True)
            if run.returncode != 0:
                msg = (run.stderr.strip().splitlines() or ["d2 failed"])[-1]
                report.errors.append(f"{rel}: does not compile: {msg}")
            elif out.read_bytes() != svg.read_bytes():
                report.errors.append(f"{rel}: .svg differs from a fresh render (run render)")


# --- commands --------------------------------------------------------------


def print_report(report: Report) -> int:
    print(f"atlas: {report.root.relative_to(report.repo)}  (HEAD {report.head})")
    if report.errors:
        print(f"\nerrors ({len(report.errors)})")
        for e in report.errors:
            print(f"  {e}")
    if report.warnings:
        print(f"\nwarnings ({len(report.warnings)})")
        for w in report.warnings:
            print(f"  {w}")
    groups = {s: [p for p in report.pages if p.status == s] for s in ("unverified", "stale", "narrative", "fresh")}
    if groups["unverified"]:
        print(f"\nnever verified, stamp after review ({len(groups['unverified'])})")
        for p in groups["unverified"]:
            print(f"  {p.rel}")
    if groups["stale"]:
        print(f"\nstale ({len(groups['stale'])})")
        for p in groups["stale"]:
            print(f"  {p.rel}  verified_at {p.verified_at}")
            for c in p.changed:
                tag = "  (uncommitted)" if c["uncommitted"] else ""
                print(f"    {c['path']}{tag}")
            if p.linked_from:
                print(f"    re-read claims about it in: {', '.join(sorted(set(p.linked_from)))}")
    if groups["narrative"]:
        print(f"\nnarrative, revisit by hand ({len(groups['narrative'])})")
        for p in groups["narrative"]:
            print(f"  {p.rel}")
    if groups["fresh"]:
        print(f"\nfresh ({len(groups['fresh'])})")
        for p in groups["fresh"]:
            print(f"  {p.rel}  verified_at {p.verified_at}")
    return exit_code(report)


def exit_code(report: Report) -> int:
    if report.errors:
        return 2
    return 1 if any(p.status in ("stale", "unverified") for p in report.pages) else 0


def as_json(report: Report) -> int:
    print(json.dumps({
        "root": str(report.root.relative_to(report.repo)),
        "head": report.head,
        "errors": report.errors,
        "warnings": report.warnings,
        "pages": [
            {
                "page": p.rel, "status": p.status, "verified_at": p.verified_at,
                "anchors": p.anchors, "changed": p.changed,
                "linked_from": sorted(set(p.linked_from)),
            }
            for p in report.pages
        ],
    }, indent=2))
    return exit_code(report)


def cmd_render(root: Path) -> int:
    failed = 0
    for d2 in sorted(root.rglob("*.d2")):
        run = subprocess.run(["d2", str(d2), str(d2.with_suffix(".svg"))], capture_output=True, text=True)
        rel = d2.relative_to(root)
        if run.returncode != 0:
            failed += 1
            print(f"FAIL {rel}: {run.stderr.strip()}")
        else:
            print(f"ok   {rel}")
    return 2 if failed else 0


def cmd_stamp(root: Path, repo: Path, targets: list[str]) -> int:
    report = check(root, repo, render=False)
    head = report.head
    by_rel = {p.rel: p for p in report.pages}
    status = 0
    for target in targets:
        path = Path(target)
        rel = str(path.resolve().relative_to(root)) if path.exists() else target
        page = by_rel.get(rel)
        if page is None:
            print(f"skip {target}: not an atlas page")
            status = 2
            continue
        if not page.anchors:
            print(f"skip {rel}: narrative page, nothing to verify against")
            status = 2
            continue
        dirty = [c["path"] for c in page.changed if c["uncommitted"]]
        if dirty:
            print(f"refuse {rel}: anchored files have uncommitted changes: {', '.join(dirty)}")
            print("       commit the code first so verified_at names what you read")
            status = 2
            continue
        text = set_verified_at(page.path.read_text(), head)
        _, block, body = split_frontmatter(text)
        page.path.write_text(block + strip_banner(body))
        print(f"stamp {rel}: verified_at {page.verified_at} -> {head}")
    return status


def cmd_mark(root: Path, repo: Path) -> int:
    report = check(root, repo, render=False)
    for page in report.pages:
        text = page.path.read_text()
        _, block, body = split_frontmatter(text)
        body = strip_banner(body)
        if page.status == "unverified":
            banner = (
                f"{BANNER_START}\n> **Unverified.** This page has never been stamped "
                f"against a commit. Treat its claims as a draft until it is.\n{BANNER_END}\n\n"
            )
            body = "\n" + banner + body.lstrip("\n")
        elif page.status == "stale":
            files = ", ".join(f"`{c['path']}`" for c in page.changed[:6])
            more = f" and {len(page.changed) - 6} more" if len(page.changed) > 6 else ""
            banner = (
                f"{BANNER_START}\n> **Stale.** Code this page describes changed since "
                f"`{page.verified_at}`: {files}{more}. Treat its claims as unverified "
                f"until the next sync pass.\n{BANNER_END}\n\n"
            )
            body = "\n" + banner + body.lstrip("\n")
        new = block + body
        if new != text:
            page.path.write_text(new)
            print(f"{'mark' if page.status in ('stale', 'unverified') else 'clear'} {page.rel}")
    return 2 if report.errors else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("check", "render", "stamp", "mark"):
        p = sub.add_parser(name)
        p.add_argument("--root", help="atlas directory (default: <repo>/docs/atlas)")
        if name == "check":
            p.add_argument("--json", action="store_true")
            p.add_argument("--no-render", action="store_true", help="skip the d2 re-render comparison")
        if name == "stamp":
            p.add_argument("pages", nargs="+")
    args = parser.parse_args()
    root, repo = resolve_root(args.root)
    if args.cmd == "check":
        report = check(root, repo, render=not args.no_render)
        return as_json(report) if args.json else print_report(report)
    if args.cmd == "render":
        return cmd_render(root)
    if args.cmd == "stamp":
        return cmd_stamp(root, repo, args.pages)
    return cmd_mark(root, repo)


if __name__ == "__main__":
    sys.exit(main())
