"""The docs site: links go to the right place, and a broken site is found."""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import docs_site  # noqa: E402

CONFIG = {"repo": "https://example.com/r", "pages": {"README.md": "index.md", "docs/a.md": "a.md"}}


class Links(unittest.TestCase):
    def move(self, text, source="docs/a.md"):
        return docs_site.move_links(text, source, CONFIG, ROOT)

    def test_each_kind_of_link(self):
        for before, after in (("[x](../README.md#top)", "[x](index.md#top)"),
                              ("[x](../LICENSE)", "[x](https://example.com/r/blob/main/LICENSE)"),
                              ("[x](../plugins)", "[x](https://example.com/r/tree/main/plugins)"),
                              ("[x](https://example.org)", "[x](https://example.org)"),
                              ("[x](#here)", "[x](#here)")):
            self.assertEqual(self.move(before)[0], after)

    def test_a_picture_is_copied_and_code_stays(self):
        text, pictures = self.move("![x](p/a.png)\n\n```md\n[x](../README.md)\n```\n")
        self.assertEqual(pictures, {"docs/p/a.png": "pictures/docs-p-a.png"})
        self.assertIn("](pictures/docs-p-a.png)", text)
        self.assertIn("[x](../README.md)", text)

    def test_badges_are_left_out(self):
        self.assertEqual(self.move("# T\n\n[![a](https://b.example/x.svg)](LICENSE)\n\nText")[0], "# T\n\n\nText")


class Built(unittest.TestCase):
    def problems(self, **pages):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp).resolve()
            for name, text in pages.items():
                (folder / f"{name}.html").write_text(text, encoding="utf-8")
            return docs_site.check_site(folder, "https://s.example/")

    def test_a_good_site(self):
        self.assertEqual(self.problems(index='<a href="b.html#p">x</a><a href="https://other.example">y</a>',
                                       b='<p id="p"><a href="https://s.example/index.html">home</a>'), [])

    def test_broken_sites(self):
        for html, word in (('<a href="no.html">', "broken link"), ('<a href="#no">', "no part"),
                           ('<a href="https://s.example/no.html">', "broken link"),
                           ('<script src="https://cdn.example/x.js">', "another server"),
                           ('<link rel="stylesheet" href="//cdn.example/x.css">', "another server")):
            found = self.problems(index=html)
            self.assertEqual(len(found), 1, html)
            self.assertIn(word, found[0])
        self.assertEqual(self.problems(), ["there are no pages"])


class Pages(unittest.TestCase):
    def test_every_plugin_and_every_guide_is_on_the_site(self):
        config = docs_site.load_pages()
        real = [p.relative_to(ROOT).as_posix() for p in [*ROOT.glob("plugins/*/README.md"), *ROOT.glob("docs/**/*.md")]]
        self.assertEqual([p for p in real if p not in config["pages"]], [])
        for source in [*config["pages"], *config["demos"]]:
            self.assertTrue((ROOT / source).exists(), source)
        menu = (ROOT / "site" / "zensical.toml").read_text(encoding="utf-8")
        for name in config["pages"].values():
            self.assertIn(f'"{name}"', menu)


if __name__ == "__main__":
    unittest.main()
