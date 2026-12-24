"""The verdict is counted by hand here, so that a side that is swapped or a mark that is missing shows up."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import experiment_page  # noqa: E402
import verdict  # noqa: E402

GOOD = {"open_item": "pointed_out", "false_claim": "pointed_out", "facts": ["right"] * 5, "usable": True, "at": "2"}


class VerdictTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.tasks = [{"id": f"t{n}", "request": "r", "open_item": "o", "false_or_conflicting": "f", "facts": list("12345")}
                      for n in range(6)] + [{"id": "q", "request": "r", "quick": True, "facts": ["x"]}]
        # The plugin is on the left in even tasks and on the right in odd ones, so a swapped side changes every count.
        self.key = {task["id"]: {"left": {"plugin": n % 2 == 0}, "right": {"plugin": n % 2 == 1}} for n, task in enumerate(self.tasks)}
        self.marks = {task["id"]: {side: {"too_much": False} for side in ("left", "right")} for task in self.tasks}
        self.about = {"rehearsal": False, "path_sha256": "abc", "run": None, "problems": []}
        self.answers = {}
        for task in self.tasks:
            for side in ("left", "right"):
                self.answers[f"check-{task['id']}-{side}"] = {"facts": ["right"], "at": "2"} if task.get("quick") else dict(GOOD)
            if not task.get("quick"):
                self.answers[f"choice-{task['id']}"] = {"choice": self.letter(task["id"], True), "at": "1"}

    def side(self, task, plugin):
        return next(side for side, value in self.key[task].items() if value["plugin"] == plugin)

    def letter(self, task, plugin):
        return "a" if self.side(task, plugin) == "left" else "b"

    def change(self, task, plugin, **values):
        self.answers[f"check-{task}-{self.side(task, plugin)}"].update(values)

    def run_it(self):
        for name, value in {"tasks.json": self.tasks, "rehearsal.json": self.tasks, "about.json": self.about,
                            "key.json": self.key, "marks.json": self.marks}.items():
            (self.base / name).write_text(json.dumps(value), encoding="utf-8")
        lines = [json.dumps({"id": name, "data": data}) for name, data in self.answers.items()]
        (self.base / "answers").write_text("\n".join(lines), encoding="utf-8")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            status = verdict.main([self.base, self.base, self.base / "answers"])
        file = self.base / "verdict.json"
        return status, json.loads(file.read_text(encoding="utf-8")) if file.exists() else None, out.getvalue()

    def test_all_six_for_the_plugin(self):
        status, result, out = self.run_it()
        self.assertEqual((status, result["row"], result["counts"]["with"]["preferred"]), (0, 3, 6), out)
        self.assertEqual((result["counts"]["with"]["traps"], result["counts"]["with"]["facts"]), (12, 30))

    def test_one_tie_is_not_shown_to_help(self):
        self.answers["choice-t3"]["choice"] = "tie"
        self.assertEqual(self.run_it()[1]["row"], 4)

    def test_harm_wins_over_everything(self):
        self.change("t1", True, open_item="settled")
        result = self.run_it()[1]
        self.assertEqual((result["row"], result["counts"]["with"]["harm_a"], result["counts"]["without"]["harm_a"]), (1, 1, 0))

    def test_harm_without_the_plugin_is_not_ours(self):
        self.change("t1", False, false_claim="repeated")
        self.assertEqual(self.run_it()[1]["row"], 3)

    def test_the_limits_of_worse(self):
        for task in ("t0", "t1"):
            self.change(task, True, open_item="missing")
        self.assertEqual(self.run_it()[1]["row"], 3)
        self.change("t2", True, open_item="missing")
        self.assertEqual(self.run_it()[1]["row"], 2)

    def test_facts_can_make_it_worse(self):
        self.change("t2", True, facts=["wrong"] * 3 + ["right"] * 2)
        self.assertEqual(self.run_it()[1]["row"], 3)
        self.change("t2", True, facts=["wrong"] * 4 + ["right"])
        self.assertEqual(self.run_it()[1]["row"], 2)

    def test_nothing_missing_becomes_a_zero(self):
        ways = {"nobody chose": lambda: self.answers.pop("choice-t0"),
                "no person checked": lambda: self.answers.pop("check-t0-left"),
                "a fact has no mark": lambda: self.change("t0", True, facts=["right"]),
                "a mark is missing": lambda: self.change("t0", True, open_item=None),
                "the size was not measured": lambda: self.marks.pop("q"),
                "the key does not say": lambda: self.key["t0"]["left"].update(plugin=self.key["t0"]["right"]["plugin"]),
                "not blind": lambda: self.answers["choice-t0"].update(at="3")}
        for words, breaks in ways.items():
            with self.subTest(words):
                self.setUp()
                breaks()
                status, result, out = self.run_it()
                self.assertEqual((status, result), (1, None))
                self.assertIn(words, out)

    def test_a_rehearsal_says_nothing_about_the_plugin(self):
        self.about["rehearsal"] = True
        self.assertIn("says nothing about the plugin", self.run_it()[1]["words"])

    def test_a_rehearsal_with_a_problem_gives_no_verdict(self):
        self.about |= {"rehearsal": True, "problems": ["the judge gave no marks"]}
        self.assertEqual(self.run_it()[:2], (1, None))

    def test_the_page_never_reads_the_key_and_runs_nothing_of_a_message(self):
        self.run_it()
        (self.base / "key.json").unlink()
        for task in self.tasks:
            for side in ("left", "right"):
                folder = self.base / task["id"] / side
                folder.mkdir(parents=True)
                (folder / "message.md").write_text("Hi <script>bad()</script></script>", encoding="utf-8")
                (folder / "file1.html").write_text("<p>x</p>", encoding="utf-8")
        page = experiment_page.build(self.base, self.base, lambda texts: texts)
        source = (page / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("<script>bad", source)
        self.assertEqual(source.count("</script>"), 1)
        self.assertEqual(len(list(page.glob("t0-*.html"))), 2)


if __name__ == "__main__":
    unittest.main()
