#!/usr/bin/env python3
"""Fetch a web page as plain text into the tree, so a receipt can cite it.

Use this instead of WebFetch for any page a receipt will cite. WebFetch
hands back a model's summary, not the page. This saves the page's own text
to a file and prints only where it went. Read the file, then cite the page
as {"kind": "url", "source": <url>, "lines": "12-15"}, using the line
numbers Read showed; check-receipts.py follows the URL to the saved file
and reads those lines back.

HTML becomes text: scripts, styles and markup dropped, one line per block
element. Other text types are saved as they are. Delete saved files the
docs don't end up citing.

Exit 0 on success, 1 when the fetch fails.

    fetch-source.py <url> [--dir sources]
"""

import argparse
import gzip
import re
import sys
import zlib
import urllib.error
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

# python -I leaves the script's own folder off the import path.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from receipts.formats import SAVED, SAVED_FILE_HEADER  # noqa: E402

TIMEOUT_SECONDS = 30
GZIP_MAGIC = b"\x1f\x8b"
MAX_UNDECODABLE = 0.01  # share of U+FFFD characters past which a body isn't text
try:  # Python 3.14+ ships zstd; ask for it only when we can decode it
    from compression import zstd
except ImportError:
    zstd = None
ACCEPT_ENCODING = "gzip, deflate" + (", zstd" if zstd is not None else "")
MAX_SLUG = 80
USER_AGENT = "fetch-source/1"

BLOCK_TAGS = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6",
              "pre", "blockquote", "section", "article", "header", "footer", "dt", "dd", "td", "th"}
SKIP_TAGS = {"script", "style", "noscript", "svg", "template"}


class TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.skipping = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in SKIP_TAGS:
            self.skipping += 1
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in SKIP_TAGS:
            self.skipping = max(0, self.skipping - 1)
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skipping:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    parser = TextExtractor()
    parser.feed(html)
    lines = (re.sub(r"[ \t\r\f\v]+", " ", line).strip() for line in "".join(parser.parts).split("\n"))
    return "\n".join(line for line in lines if line) + "\n"


def slug_for(url: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "-", re.sub(r"^https?://", "", url)).strip("-")
    return slug[:MAX_SLUG] or "page"


def decompress(data: bytes, encoding: str) -> bytes:
    """`data` undone of its Content-Encoding. Some servers compress whatever
    the request asked for, so gzip's magic bytes are honoured even when the
    header doesn't name it."""
    encoding = encoding.strip().lower()
    if encoding in ("gzip", "x-gzip") or data[:2] == GZIP_MAGIC:
        return gzip.decompress(data)
    if encoding == "deflate":
        try:
            return zlib.decompress(data)
        except zlib.error:  # some servers send raw deflate, without the zlib wrapper
            return zlib.decompress(data, -zlib.MAX_WBITS)
    if encoding == "zstd" and zstd is not None:
        return zstd.decompress(data)
    if encoding in ("", "identity"):
        return data
    raise ValueError(f"the page came {encoding}-compressed, which this Python can't decode")


def fetch(url: str) -> tuple[str, str, str]:
    """(text, content type, Last-Modified or "-") of `url`."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Encoding": ACCEPT_ENCODING})
    with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:
        ctype = resp.headers.get_content_type()
        modified = resp.headers.get("Last-Modified") or "-"
        raw = decompress(resp.read(), resp.headers.get("Content-Encoding", ""))
        body = raw.decode(resp.headers.get_content_charset() or "utf-8", errors="replace")
    if not ctype.startswith("text/") and ctype not in ("application/json", "application/xml"):
        raise ValueError(f"{ctype} is not text")
    if body and body.count("\ufffd") > len(body) * MAX_UNDECODABLE:
        raise ValueError("the body isn't readable text (still compressed, or the wrong charset)")
    return (html_to_text(body) if ctype == "text/html" else body), ctype, modified


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("url")
    ap.add_argument("--dir", type=Path, default=Path("sources"))
    args = ap.parse_args()
    try:
        text, ctype, modified = fetch(args.url)
    except (urllib.error.URLError, ValueError, TimeoutError) as e:
        print(f"fetch-source: {args.url}: {e}", file=sys.stderr)
        return 1
    args.dir.mkdir(parents=True, exist_ok=True)
    path = args.dir / f"{slug_for(args.url)}.txt"
    fetched = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    header = SAVED_FILE_HEADER.format(url=args.url, fetched=fetched, modified=modified, type=ctype)
    path.write_text(header + text, encoding="utf-8")
    print(SAVED.format(url=args.url, path=path), f"({text.count(chr(10))} lines)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
