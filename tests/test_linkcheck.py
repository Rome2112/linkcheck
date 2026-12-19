import tempfile
import unittest
from pathlib import Path

from linkcheck import LinkResult, extract_links, render_html_report


class ExtractLinksTests(unittest.TestCase):
    def test_extracts_unique_links_and_source_paths(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            (root / "nested").mkdir()
            (root / "one.md").write_text(
                "[first](https://example.com) and [again](https://example.com)\n",
                encoding="utf-8",
            )
            (root / "nested" / "two.md").write_text(
                "[other](http://example.org)\n", encoding="utf-8"
            )
            (root / ".git").mkdir()
            (root / ".git" / "ignored.md").write_text(
                "[ignored](https://ignored.example)", encoding="utf-8"
            )

            links, file_count = extract_links(root)

        self.assertEqual(file_count, 2)
        self.assertEqual(
            links,
            {
                "https://example.com": ["one.md"],
                "http://example.org": ["nested/two.md"],
            },
        )


class HtmlReportTests(unittest.TestCase):
    def test_generates_dark_report_with_status_sources_and_escaped_content(self):
        report = render_html_report(
            [
                LinkResult(
                    "https://example.com/?a=1&b=2",
                    200,
                    None,
                    ["docs/guide.md"],
                ),
                LinkResult(
                    "https://broken.example",
                    None,
                    "connection failed",
                    ["<unsafe>.md"],
                ),
            ]
        )

        self.assertIn("color-scheme: dark", report)
        self.assertIn("https://example.com/?a=1&amp;b=2", report)
        self.assertIn("docs/guide.md", report)
        self.assertIn("connection failed", report)
        self.assertIn("&lt;unsafe&gt;.md", report)
        self.assertIn("Broken", report)


if __name__ == "__main__":
    unittest.main()
