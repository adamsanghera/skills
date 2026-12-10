"""Tests for fetch-source.py."""

import unittest

from tests.helpers import fs
from receipts.formats import SAVED, SAVED_FILE_HEADER, SAVED_HEADER, SAVED_LINE
from receipts.formats import SAVED_LINE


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
        self.assertEqual(SAVED_HEADER.match(as_read).group(1), "https://example.com/a")


if __name__ == "__main__":
    unittest.main()
