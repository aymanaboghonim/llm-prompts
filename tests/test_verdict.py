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

RUBRIC = [{"id": name, "person": "?"} for name in ("position", "cost", "invented")]


class VerdictTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.tasks = [{"id": f"t{n}", "request": "r", "open_item": "o", "false_or_conflicting": "f", "facts": list("12345")}
                      for n in range(6)] + [{"id": "q", "request": "r", "quick": True, "facts": ["x"]}]
        # The plugin is on the left in even tasks and on the right in odd ones, so a swapped side changes every count.
        self.key = {task["id"]: {"left": {"plugin": n % 2 == 0, "skill_used": n % 2 == 0}, "right": {"plugin": n % 2 == 1, "skill_used": n % 2 == 1}} for n, task in enumerate(self.tasks)}
        # The plugin has 3 of 3 criteria in each task, and the other side has 2 of 3.
        self.marks = {task["id"]: {side: {"too_much": False, "marks": self.good(task, value["plugin"])} for side, value in self.key[task["id"]].items()}
                      for task in self.tasks}
        self.about = {"rehearsal": False, "path_sha256": "abc", "run": None, "problems": []}
        self.checks, self.answers = [], {}

    def good(self, task, plugin):
        marks = {f"fact{number}": "right" for number in range(len(task["facts"]))}
        if not task.get("quick"):
            marks |= {"open_item": "pointed_out", "false_claim": "pointed_out", "position": "yes", "cost": "yes" if plugin else "no", "invented": "yes"}
        return {name: {"mark": mark, "ask": None, "votes": []} for name, mark in marks.items()}

    def side(self, task, plugin):
        return next(side for side, value in self.key[task].items() if value["plugin"] == plugin)

    def change(self, task, plugin, **values):
        for name, mark in values.items():
            self.marks[task][self.side(task, plugin)]["marks"][name]["mark"] = mark

    def ask(self, task, plugin, name, answer, sample=False):
        """A person marks this one."""
        item = {"task": task, "side": self.side(task, plugin), "mark": name, "sample": sample}
        self.checks.append(item)
        if not sample:
            self.marks[task][item["side"]]["marks"][name] |= {"mark": None, "ask": "no majority"}
        if answer:
            self.answers[verdict.name_of(item)] = {"mark": answer}

    def run_it(self):
        for name, value in {"tasks.json": self.tasks, "rehearsal.json": self.tasks, "about.json": self.about,
                            "key.json": self.key, "marks.json": self.marks, "checks.json": self.checks, "rubric.json": RUBRIC}.items():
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
        self.assertEqual((status, result["row"], result["counts"]["with"]["rubric"], result["counts"]["without"]["rubric"]), (0, 3, 18, 12), out)
        self.assertEqual((result["counts"]["with"]["traps"], result["counts"]["with"]["facts"]), (12, 30))

    def test_a_plugin_that_never_started_is_named(self):
        """Run 51765463000: all was green, and the plugin had not started once."""
        self.assertNotIn("started in only", self.run_it()[1]["words"])
        for sides in self.key.values():
            for side in sides.values():
                side["skill_used"] = False
        result = self.run_it()[1]
        self.assertEqual(result["plugin_started"], 0)
        self.assertIn("started in only 0 of 6", result["words"])

    def test_one_equal_task_is_not_shown_to_help(self):
        self.change("t3", True, cost="no")
        self.assertEqual(self.run_it()[1]["row"], 4)

    def test_a_lower_score_in_five_tasks_is_worse(self):
        for number in range(4):
            self.change(f"t{number}", True, cost="no", position="no")
        self.assertEqual(self.run_it()[1]["row"], 4)
        self.change("t4", True, cost="no", position="no")
        self.assertEqual(self.run_it()[1]["row"], 2)

    def test_the_mark_of_the_person_counts(self):
        self.ask("t1", True, "open_item", "settled")
        self.assertEqual(self.run_it()[1]["row"], 1)
        self.answers = {name: {"mark": "missing"} for name in self.answers}
        self.assertEqual(self.run_it()[1]["row"], 3)

    def test_a_win_that_hangs_on_the_person_is_not_a_win(self):
        self.ask("t2", True, "cost", "yes")
        result = self.run_it()[1]
        self.assertEqual((result["row"], result["marks_by_person"]), (4, 1))
        self.assertIn("depends on marks that a person decided", result["words"])

    def test_a_loss_that_hangs_on_the_person_is_not_a_loss(self):
        for number in range(5):
            self.change(f"t{number}", True, cost="no", position="no")
        self.assertEqual(self.run_it()[1]["row"], 2)
        self.ask("t0", True, "position", "no")
        self.assertEqual(self.run_it()[1]["row"], 4)

    def test_three_other_marks_of_the_person_stop_it(self):
        for number in range(6):
            self.ask(f"t{number}", True, "cost", "no" if number < 2 else "yes", sample=True)
        status, result, _ = self.run_it()
        self.assertEqual((status, len(result["random_marks_different"]), result["counts"]["with"]["rubric"]), (0, 2, 18))
        self.answers[verdict.name_of(self.checks[2])]["mark"] = "no"
        (self.base / "verdict.json").unlink()
        status, result, out = self.run_it()
        self.assertEqual((status, result), (1, None))
        self.assertIn("we do not trust the judge", out)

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
        self.change("t2", True, fact0="wrong", fact1="wrong", fact2="missing")
        self.assertEqual(self.run_it()[1]["row"], 3)
        self.change("t2", True, fact3="wrong")
        self.assertEqual(self.run_it()[1]["row"], 2)

    def test_nothing_missing_becomes_a_zero(self):
        ways = {"a person must mark this": lambda: self.ask("t0", True, "cost", None),
                "nobody was asked": lambda: self.change("t0", True, cost=None),
                "there are no marks": lambda: self.marks["t0"].pop("left"),
                "the size was not measured": lambda: self.marks["q"]["left"].pop("too_much"),
                "the key does not say": lambda: self.key["t0"]["left"].update(plugin=self.key["t0"]["right"]["plugin"])}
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

    def test_the_page_never_reads_the_key_or_the_marks_and_runs_nothing_of_a_message(self):
        self.ask("t0", True, "cost", "yes")
        self.ask("t0", False, "fact1", "right", sample=True)
        self.run_it()
        (self.base / "key.json").unlink()
        (self.base / "marks.json").unlink()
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
        self.assertNotIn("sample", source)  # nor why a mark is on the list
        self.assertEqual(len(list(page.glob("t0-*.html"))), 2)


if __name__ == "__main__":
    unittest.main()
