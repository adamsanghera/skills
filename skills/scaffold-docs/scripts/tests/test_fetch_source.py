"""Tests for fetch-source.py."""

import gzip
import unittest
import zlib

from tests.helpers import fs
from receipts.formats import SAVED, SAVED_FILE_HEADER, SAVED_HEADER, SAVED_LINE
from receipts.formats import SAVED_LINE


class Decompress(unittest.TestCase):
    """Servers may compress whatever the request asked for."""

    PAGE = b"<html><body><p>Row locks are held until commit.</p></body></html>"

    def test_gzip_by_header_or_by_magic_bytes(self):
        packed = gzip.compress(self.PAGE)
        self.assertEqual(fs.decompress(packed, "gzip"), self.PAGE)
        self.assertEqual(fs.decompress(packed, ""), self.PAGE)

    def test_deflate_with_and_without_the_zlib_wrapper(self):
        self.assertEqual(fs.decompress(zlib.compress(self.PAGE), "deflate"), self.PAGE)
        raw = zlib.compressobj(wbits=-zlib.MAX_WBITS)
        self.assertEqual(fs.decompress(raw.compress(self.PAGE) + raw.flush(), "deflate"), self.PAGE)

    def test_identity_passes_through(self):
        self.assertEqual(fs.decompress(self.PAGE, "identity"), self.PAGE)

    def test_an_encoding_it_cant_decode_is_an_error_not_garbage(self):
        with self.assertRaises(ValueError):
            fs.decompress(b"\x0b\x02\x80", "br")


class FetchSource(unittest.TestCase):
    def test_html_becomes_one_line_per_block(self):
        html = ("<html><head><style>p{}</style><script>var x=1</script></head><body>"
                "<h1>Locks</h1><p>Row locks are   held\nuntil <b>commit</b>.</p><ul><li>one</li><li>two</li></ul></body></html>")
        self.assertEqual(fs.html_to_text(html), "Locks\nRow locks are held\nuntil commit.\none\ntwo\n")

    def test_slug_is_filename_safe(self):
        self.assertEqual(fs.slug_for("https://example.com/docs/a b?x=1"), "example-com-docs-a-b-x-1")

    def test_saved_line_and_file_header_parse_back(self):
        line = SAVED.format(url="https://example.com/a", path="sources/example-com-a.txt")
        self.assertEqual(SAVED_LINE.findall(line), [("https://example.com/a", "sources/example-com-a.txt")])
        header = SAVED_FILE_HEADER.format(url="https://example.com/a", fetched="t", modified="m", type="text/html")
        as_read = "".join(f"{n}\t{line}\n" for n, line in enumerate(header.splitlines(), 1))
        match = SAVED_HEADER.match(as_read)
        self.assertIsNotNone(match)
        self.assertEqual(match.group(1) if match else None, "https://example.com/a")


if __name__ == "__main__":
    unittest.main()
