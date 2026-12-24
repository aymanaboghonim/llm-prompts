"""Tests of the plugin. They need no network, no model and nothing outside this folder.

The browser tests need Chrome or Chromium. Without one they are skipped, except in CI, where they fail.
"""

import copy
import html
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
SKILL = PLUGIN / "skills" / "review-page"
sys.path.insert(0, str(SKILL / "scripts"))
import answers  # noqa: E402
import build  # noqa: E402
import check_page  # noqa: E402

BROWSER = check_page.find_browser()
EXAMPLES = sorted((PLUGIN / "examples").glob("*.json"))
GOOD = json.loads((PLUGIN / "examples" / "storage.json").read_text(encoding="utf-8"))
ARABIC = json.loads((PLUGIN / "examples" / "storage.ar.json").read_text(encoding="utf-8"))
LABELS = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (SKILL / "labels").glob("*.json")}


class Case(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def batch(self, change=None, base=GOOD):
        raw = copy.deepcopy(base)
        if change:
            change(raw)
        path = self.folder / "batch.json"
        path.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
        return path

    def refused(self, message, change, base=GOOD):
        with self.assertRaises(build.BatchError) as caught:
            build.read_batch(self.batch(change, base))
        self.assertIn(message, str(caught.exception))


class Batch(Case):
    def test_examples_are_good(self):
        for path in EXAMPLES:
            self.assertGreater(len(build.read_batch(path)["cards"]), 0)

    def test_broken_batches_are_refused(self):
        card = lambda raw: raw["cards"][0]  # noqa: E731
        broken = [
            ("unknown key 'titel'", lambda r: card(r).update(titel="x")),
            ("'title' is missing", lambda r: card(r).pop("title")),
            ("two cards have the id 'database'", lambda r: r["cards"].append(card(r))),
            ("an id uses", lambda r: card(r).update(id="Data Base")),
            ("exactly one option", lambda r: card(r)["options"][1].update(recommended=True)),
            ("exactly one option", lambda r: card(r)["options"][0].pop("recommended")),
            ("needs options and sources", lambda r: card(r).pop("sources")),
            ("must be one of: Standard", lambda r: card(r)["sources"][0].update(label="A blog")),
            ("needs the name of the source", lambda r: card(r)["sources"][0].pop("url")),
            ("must start with https://", lambda r: card(r)["sources"][0].update(url="javascript:alert(1)")),
            ("has 2 cells, not 3", lambda r: card(r)["table"]["rows"][0].pop()),
            ("needs a link or an excerpt", lambda r: r["cards"][1]["claims"][0]["evidence"][0].pop("excerpt")),
            ("say what can go wrong", lambda r: card(r).update(confirm={"word": "x", "risks": []})),
            ("must be one of: ar, en", lambda r: r.update(lang="xx")),
            ("a GitHub token", lambda r: card(r)["context"].append("ghp_" + "a" * 36)),
            ("needs at least one card", lambda r: r.update(cards=[])),
        ]
        for message, change in broken:
            with self.subTest(message):
                self.refused(message, change)

    def test_arabic_lines_start_in_arabic(self):
        self.refused("start with an Arabic word", lambda r: r["cards"][0].update(title="SQLite في أول نسخة"), ARABIC)
        self.assertTrue(build.starts_arabic("14 نسخة"))

    def test_text_comes_from_its_file(self):
        (self.folder / "draft.md").write_text("one\ntwo\nthree\n", encoding="utf-8")
        use = lambda spec: lambda r: r["cards"][2].update(text={"file": spec})  # noqa: E731
        batch = build.read_batch(self.batch(use({"path": "draft.md", "from": 2, "to": 3})))
        self.assertEqual(batch["cards"][2]["text"], "two\nthree")
        self.refused("are not in the file", use({"path": "draft.md", "from": 2, "to": 9}))
        self.refused("outside the folder", use({"path": "../secret.txt"}))

    def test_a_picture_alone_is_not_proof(self):
        def picture(r):
            r["cards"][1]["claims"][0]["evidence"][0]["type"] = "screenshot"
        claims = build.read_batch(self.batch(picture))["cards"][1]["claims"]
        self.assertEqual([c["verified"] for c in claims], [False, False])
        self.assertEqual([c["verified"] for c in build.read_batch(self.batch())["cards"][1]["claims"]], [True, False])


class Page(Case):
    def test_text_never_becomes_markup(self):
        attack = "</script><script>document.title='x'</script>{{TITLE}}"
        page = build.render(build.read_batch(self.batch(lambda r: (r.update(title=attack), r["cards"][0].update(title=attack)))))
        self.assertNotIn("<script>document.title", page)
        self.assertEqual(page.count("</script>"), 3)

    def test_the_page_loads_nothing_from_the_network(self):
        page = (SKILL / "templates" / "page.html").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"(?:src|href)=\"(?:https?:)?//|@import|url\(|fetch\(|XMLHttpRequest", page), [])

    def test_labels_are_complete_and_in_one_language(self):
        used = set(re.findall(r"\bL\.(\w+)|say\(\"(\w+)\"", (SKILL / "templates" / "page.html").read_text(encoding="utf-8")))
        used = {a or b for a, b in used}
        for lang, labels in LABELS.items():
            self.assertEqual(set(labels), set(LABELS["en"]), lang)
            self.assertLessEqual(used, set(labels), lang)
        for key, value in LABELS["en"].items():
            self.assertNotRegex(value, r"[\u0600-\u06ff]", key)
        for key, value in LABELS["ar"].items():
            if key not in ("dir", "locale", "speech"):
                self.assertTrue(build.starts_arabic(re.sub(r"\{\w+\}", "", value)), key)
        for key in ("accept", "accepted", "reject", "save_comment", "commented", "choose", "chosen", "next", "copy", "copy_word", "mic", "mic_stop"):
            self.assertNotRegex(LABELS["ar"][key], r"[A-Za-z]", key)
        self.assertEqual((LABELS["ar"]["dir"], LABELS["en"]["dir"]), ("rtl", "ltr"))

    def test_every_palette_is_easy_to_read(self):
        def light(color):
            parts = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            parts = [p / 12.92 if p <= 0.04045 else ((p + 0.055) / 1.055) ** 2.4 for p in parts]
            return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]

        def contrast(a, b):
            high, low = sorted((light(a), light(b)), reverse=True)
            return (high + 0.05) / (low + 0.05)
        text = [("ink", b) for b in ("bg", "card", "soft", "accbg", "okbg", "warnbg")]
        text += [("mut", "bg"), ("mut", "card"), ("mut", "soft"), ("mut", "okbg"), ("acc", "bg"), ("acc", "card"), ("acc", "accbg"), ("acc", "okbg"),
                 ("btnink", "btn"), ("ok", "okbg"), ("ok", "card"), ("warn", "warnbg"), ("warn", "card")]
        edges = [("accline", "bg"), ("accline", "card"), ("ok", "card"), ("warn", "card")]
        config = json.loads((SKILL / "templates" / "palettes.json").read_text(encoding="utf-8"))
        for name, p in config["palettes"].items():
            for pairs, least in ((text, 4.5), (edges, 3)):
                for a, b in pairs:
                    with self.subTest(palette=name, pair=f"{a} on {b}"):
                        self.assertGreaterEqual(contrast(p[a], p[b]), least)


class Answers(Case):
    def setUp(self):
        super().setUp()
        self.read = build.read_batch(self.batch())
        self.revs = {c["id"]: c["rev"] for c in self.read["cards"]}

    def answer(self, card="database", **more):
        return {"status": "accepted", "option": "sqlite", "comment": "", "rev": self.revs[card], "at": "2026-01-02T03:04:05Z", **more}

    def test_only_answers_to_this_exact_card_count(self):
        good = {"database": self.answer(option="postgres")}
        self.assertEqual(answers.sort_answers(self.read, good)[0], good)
        for reason, key, answer in [
            ("no card has this id", "unknown", self.answer()),
            ("the card changed", "database", self.answer(rev="old")),
            ("unknown option", "database", self.answer(option="rm")),
            ("unknown status", "database", self.answer(status="run")),
            ("only a text can be removed", "database", self.answer(status="rejected")),
        ]:
            with self.subTest(reason):
                valid, ignored, waiting = answers.sort_answers(self.read, {key: answer})
                self.assertEqual(valid, {})
                self.assertIn(reason, ignored[key])
                self.assertIn("database", waiting)

    def test_a_changed_card_gets_a_new_version(self):
        changed = build.read_batch(self.batch(lambda r: r["cards"][0]["options"][0].update(text="Other words.")))
        self.assertNotEqual(changed["cards"][0]["rev"], self.revs["database"])
        self.assertEqual(changed["cards"][1]["rev"], self.revs["import-result"])

    def test_both_answer_files_are_read(self):
        path = self.folder / "a.json"
        path.write_text(json.dumps({"batch": "storage-v1", "answers": {"database": self.answer()}}), encoding="utf-8")
        copied = answers.load_answers(path, "storage-v1")
        with self.assertRaises(ValueError):
            answers.load_answers(path, "another-batch")
        path.write_text(json.dumps({"id": "database", "data": self.answer(), "version": 1}) + "\n", encoding="utf-8")
        self.assertEqual(answers.load_answers(path, "storage-v1"), copied)

    def test_records(self):
        valid = {"database": self.answer(option="postgres", comment="Many users soon.\n# Not a heading")}
        files = answers.write_records(self.read, valid, self.folder / "decisions", False)
        text = files[0].read_text(encoding="utf-8")
        self.assertIn("**PostgreSQL**", text)
        self.assertIn("> # Not a heading", text)
        answers.write_records(self.read, valid, self.folder / "decisions", False)   # the same again is fine
        with self.assertRaises(ValueError):
            answers.write_records(self.read, {"database": self.answer()}, self.folder / "decisions", False)
        self.assertEqual(files[0].read_text(encoding="utf-8"), text)


# A stand-in for the database of a Claude artifact. It is not proof that the real one works.
FAKE = """<script>
const saved = START, writes = [];
let tell = null, broken = false;
const docs = () => ({metadata: {fromCache: false}, docs: Object.entries(saved).map(([id, d]) => ({id, data: () => d}))});
window.claude = {use: async name => name !== "db" ? null : {
  doc: path => ({set: async row => { if (broken) throw new Error("no"); writes.push([path, row]); saved[path.split("/")[1]] = row; tell(docs()); }}),
  collection: () => ({onSnapshot: next => { tell = next; }}),
}};
</script>"""


@unittest.skipIf(os.name == "nt", "the stand-in browsers are shell scripts")
class NoBrowser(Case):
    """Exit code 3 means that nothing was checked. Only a browser that opened an empty page can say that a page is broken."""

    def test_only_a_browser_that_starts_can_fail_a_page(self):
        batch, page = PLUGIN / "examples" / "storage.json", self.folder / "page.html"
        page.write_text(build.render(build.read_batch(batch)), encoding="utf-8")
        for name, script, code, said in [
            ("cannot start", "echo 'socket() Operation not permitted' >&2; exit 133", 3, "Operation not permitted"),
            ("is killed", "kill -TRAP $$", 3, "NOT CHECKED"),
            ("gives nothing back", "exit 0", 3, "NOT CHECKED"),
            ("starts, then the page breaks it", 'case "$*" in *empty.html) echo started;; *) exit 1;; esac', 1, "FAIL"),
        ]:
            with self.subTest(name):
                browser = self.folder / "browser"
                browser.write_text(f"#!/bin/sh\n{script}\n", encoding="utf-8")
                browser.chmod(0o755)
                done = subprocess.run([sys.executable, str(SKILL / "scripts" / "check_page.py"), str(batch), str(page)],
                                      env={**os.environ, "CHROME": str(browser)}, capture_output=True, text=True, timeout=60)
                self.assertEqual(done.returncode, code, done.stderr)
                self.assertIn(said, done.stderr)


@unittest.skipUnless(BROWSER or os.environ.get("CI"), "no Chrome or Chromium")
class Browser(Case):
    def setUp(self):
        super().setUp()
        self.assertTrue(BROWSER, "CI needs a browser for these tests")

    def run_page(self, script, start=None, change=None):
        """Open the page with the stand-in database, run the script, and return what it returns."""
        page = build.render(build.read_batch(self.batch(change)))
        page = page.replace("<head>", "<head>" + FAKE.replace("START", json.dumps(start or {})), 1)
        page = page.replace("</body>", """<script>(async () => {
const $$ = q => document.querySelector(q), wait = () => new Promise(r => setTimeout(r, 30));
const type = (q, v) => { $$(q).value = v; $$(q).dispatchEvent(new Event("input", {bubbles: true})); };
const run = async () => { SCRIPT };
let out; try { out = await run(); } catch (e) { out = {failed: String(e)}; }
out.error = document.documentElement.dataset.error || "";
document.body.innerHTML = "<pre id='out'></pre>"; $$("#out").textContent = JSON.stringify(out);
})();</script></body>""".replace("SCRIPT", script))
        path = self.folder / "test.html"
        path.write_text(page, encoding="utf-8")
        dom = check_page.run(BROWSER, self.folder, "--virtual-time-budget=5000", "--dump-dom", path.as_uri())
        out = json.loads(html.unescape(re.search(r'<pre id="out">(.*?)</pre>', dom, flags=re.S)[1]))
        self.assertEqual(out.pop("error"), "")
        return out

    def test_saves_the_option_that_was_pressed(self):
        out = self.run_page("""await wait(); tell(docs());
            $$("#c-database [data-option=postgres]").click(); await wait();
            return {writes, card: $$("#c-database").className, count: $$("#count").textContent};""")
        path, row = out["writes"][0]
        self.assertEqual((path, row["status"], row["option"]), ("answers/database", "accepted", "postgres"))
        self.assertEqual((out["card"], out["count"]), ("is-accepted", "1 of 3 answered"))
        valid, _, _ = answers.sort_answers(build.read_batch(self.batch()), {"database": row})
        self.assertIn("database", valid)

    def test_saves_nothing_before_the_old_answers_are_loaded(self):
        out = self.run_page('await wait(); $$("#c-database [data-main]").click(); await wait(); return {writes};')
        self.assertEqual(out["writes"], [])

    def test_text_being_typed_is_never_lost(self):
        old = {"status": "comment", "option": "", "comment": "old", "rev": "x", "at": "2026-01-02T03:04:05Z"}
        out = self.run_page("""await wait(); type("#t-database", "new words"); tell(docs());
            const kept = $$("#t-database").value;
            broken = true; $$("#c-database [data-a=comment]").click(); await wait();
            return {kept, after: $$("#t-database").value, state: $$("#c-database").className, says: $$("#s-database").textContent};""", {"database": old})
        self.assertEqual((out["kept"], out["after"], out["state"]), ("new words", "new words", ""))
        self.assertEqual(out["says"], LABELS["en"]["save_failed"])

    def test_an_answer_to_an_older_card_waits_again(self):
        old = {"status": "accepted", "option": "sqlite", "comment": "", "rev": "older", "at": "2026-01-02T03:04:05Z"}
        out = self.run_page('await wait(); tell(docs()); return {note: !$$("#n-database").hidden, count: $$("#count").textContent};',
                            {"database": old, "unknown-card": old})
        self.assertEqual(out, {"note": True, "count": "0 of 3 answered"})

    def test_a_risky_card_needs_its_word(self):
        out = self.run_page("""await wait(); tell(docs());
            const b = $$("#c-database [data-main]"), other = $$("#c-database [data-option=postgres]"), before = b.disabled && other.disabled;
            let copied = ""; Object.defineProperty(navigator, "clipboard", {value: {writeText: async t => { copied = t; }}});
            $$("[data-copy=database]").click(); await wait(); type("#w-database", "wrong"); const wrong = b.disabled; type("#w-database", copied);
            b.click(); await wait(); return {before, wrong, writes: writes.length};""",
                            change=lambda r: r["cards"][0].update(confirm={"word": "notes-db", "risks": ["All notes move."]}))
        self.assertEqual(out, {"before": True, "wrong": True, "writes": 1})

    def test_the_page_check_passes_the_examples_and_stops_a_broken_page(self):
        screens = {"phone": [320, 640]}
        for path in EXAMPLES:
            batch = build.read_batch(path)
            self.assertEqual(self.check(build.render(batch), screens, len(batch["cards"])), [], path.name)
        page = build.render(build.read_batch(self.batch()))
        for expected, bad in [
            ("runs off the side", page.replace("</style>", "article{width:700px}</style>")),
            ("script error", page.replace("</body>", "<script>nothing()</script></body>")),
            ("controls lower than", page.replace("</style>", "button{min-height:20px!important;padding:0!important;line-height:1!important}</style>")),
            ("without a name", re.sub(r'"accept": "[^"]*",', "", page)),
            ("did not save", page.replace("answers[id] = row;", "")),
            ("lost text", page.replace("if (dirty[id]) note", "if (dirty[id]) $('t-' + id).value = ''; if (dirty[id]) note")),
        ]:
            with self.subTest(expected):
                self.assertNotEqual(bad, page)
                self.assertIn(expected, "\n".join(self.check(bad, screens, 3)))
        self.assertIn("not 4", "\n".join(self.check(page, screens, 4)))

    def check(self, page, screens, cards):
        probe = check_page.PROBE.replace("MIN_BUTTON", str(check_page.MIN_BUTTON))
        (self.folder / "page.html").write_text(page.replace("</body>", probe + "</body>"), encoding="utf-8")
        return [p for r in check_page.measure(BROWSER, self.folder, screens).values() for p in check_page.problems_of(r, cards)]


if __name__ == "__main__":
    unittest.main()
