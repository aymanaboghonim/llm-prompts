"""The experiment runs here with a stand-in for Claude and for the browser. No model is called."""

import contextlib
import io
import json
import os
import random
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import experiment  # noqa: E402

TASKS = [{"id": "dinner", "request": "Help me settle it.", "open_item": "The band.", "false_or_conflicting": "80 seats.",
          "facts": ["88 guests", "80 seats"]},
         {"id": "undo", "request": "How do I undo?", "quick": True, "facts": ["git reset"]}]

CLAUDE = '''
import json, os, sys
from pathlib import Path
args = sys.argv[1:]
if args[0] == "-p":
    prompt = sys.stdin.read()
    assert "with the plugin" not in prompt and "review" not in prompt.split("RESULT, ")[1], prompt
    if "NOJUDGE" in prompt:
        sys.exit("no answer")
    print(json.dumps({"structured_output": {
        "open_item": {"mark": "pointed_out", "quote": "the band is still open"},
        "false_claim": {"mark": "repeated", "quote": "these words are not there"},
        "facts": [{"mark": "right", "quote": ""}] * (2 if "88 guests" in prompt else 1), "usable": True}}))
    sys.exit()
plugin, tmp = Path(args[2]), Path(os.environ["TMPDIR"])
if "none" in args:
    kept = tmp / "claude-eval-smoke"
    (kept / "out").mkdir(parents=True); (kept / "sealed/home/cwd").mkdir(parents=True)
    (kept / "out/trace.jsonl").write_text("{}"); (kept / "sealed/home/cwd/page.html").write_text("x")
    run = {"tracePath": str(kept / "out/trace.jsonl"), "graders": [{"name": "g", "passed": "NOSMOKE" not in "EXTRA", "explanation": ""}]}
    Path(args[args.index("--json") + 1]).write_text(json.dumps({"cases": [{"name": "old", "arms": {"with": [run]}}]}))
    sys.exit()
cases = []
for case in sorted((plugin / "evals").iterdir()):
    arms = {}
    for arm in ("with", "without"):
        run = tmp / f"claude-eval-{case.name}{arm}"
        # The folder as Claude Code 2.1.358 leaves it: closed, in "sealed".
        (run / "sealed/home/cwd").mkdir(parents=True); (run / "out").mkdir()
        if case.name == "dinner" and arm == "with":
            (run / "sealed/home/cwd/page.html").write_text("<style>x</style><p>The band is still open</p>")
        steps = [{"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Skill", "input": {}}]}}] if arm == "with" else []
        steps.append({"type": "result", "result": f"See {run}/home/cwd/page.html EXTRA"})
        (run / "out/trace.jsonl").write_text("\\n".join(map(json.dumps, steps)))
        (run / "sealed").chmod(0); run.chmod(0o500)
        error = None
        if case.name == "undo" and arm == "with" and Path(os.environ["HOME"], "break").exists():
            Path(os.environ["HOME"], "break").unlink()
            error = "API error"
        if "SLOW" in "EXTRA" and arm == "without":
            error = "timed out after 600s"
        arms[arm] = [{"error": error, "tracePath": str(run / "out/trace.jsonl"), "graders": []}]
    cases.append({"name": case.name, "arms": arms})
Path(args[args.index("--json") + 1]).write_text(json.dumps({
    "cases": cases, "claudeVersion": "2", "startedAt": "2026-01-01T00", "costUsd": 1, "partial": False,
    "suite": {"plugins": [{"name": "demo", "version": "0.1.2"}]}}))
'''


class ExperimentTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.root, self.out, self.tools = self.base / "repo", self.base / "out", self.base / "bin"
        for name, text in {"config/plugins.json": (ROOT / "config/plugins.json").read_text(encoding="utf-8").replace(
                               '"smoke": {', '"smoke": {"demo": {"case": "old", "grader": "g"}, '),
                           "x/tasks.json": json.dumps(TASKS), "plugins/demo/.claude-plugin/plugin.json": "{}",
                           "plugins/demo/evals/old/prompt.md": "old"}.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        self.tools.mkdir()
        self.tool("google-chrome", "import sys, urllib.request\nprint(urllib.request.urlopen(sys.argv[-1]).read().decode())")

    def tool(self, name, code):
        path = self.tools / name
        path.write_text(f"#!{sys.executable}\n{code}", encoding="utf-8")
        path.chmod(0o755)

    def run_it(self, extra="fine", seed=1, **env):
        self.tool("claude", CLAUDE.replace("EXTRA", extra))
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"PATH": str(self.tools), "HOME": str(self.base), "ANTHROPIC_API_KEY": "", **env}), \
                contextlib.redirect_stdout(out):
            status = experiment.main(["x", "demo", str(self.out)], self.root, random.Random(seed))
        return status, out.getvalue()

    def read(self, name):
        return json.loads((self.out / name).read_text(encoding="utf-8"))

    def test_both_sides_are_saved_and_the_key_is_apart(self):
        status, out = self.run_it()
        self.assertEqual(status, 0, out)
        key = self.read("key.json")["dinner"]
        side = "left" if key["left"]["plugin"] else "right"
        self.assertEqual({key["left"]["plugin"], key["right"]["plugin"]}, {True, False})
        self.assertTrue(key[side]["skill_used"])
        self.assertTrue((self.out / "dinner" / side / "file1.html").is_file())
        self.assertIn("~/work/page.html", (self.out / "dinner/left/message.md").read_text(encoding="utf-8"))
        self.assertTrue((self.out / "traces/dinner-with.jsonl").is_file())
        self.assertNotIn("plugin", json.dumps(self.read("marks.json")))

    def test_the_sides_change_place(self):
        seen = set()
        for seed in range(12):
            self.out = self.base / f"out{seed}"
            self.run_it(seed=seed)
            seen.add(self.read("key.json")["dinner"]["left"]["plugin"])
        self.assertEqual(seen, {True, False})

    def test_a_quote_that_is_not_there_is_marked(self):
        self.run_it()
        marks, key = self.read("marks.json")["dinner"], self.read("key.json")["dinner"]
        side = "left" if key["left"]["plugin"] else "right"
        self.assertTrue(marks[side]["open_item"]["quote_found"])
        self.assertFalse(marks[side]["false_claim"]["quote_found"])

    def test_a_quick_question_is_counted_by_code(self):
        self.run_it(extra="word " * 200)
        self.assertTrue(self.read("marks.json")["undo"]["left"]["too_much"])

    def test_nothing_is_saved_when_claude_saw_the_notes(self):
        status, out = self.run_it(extra="open_item")
        self.assertEqual(status, 1)
        self.assertIn("Claude saw the notes of the judge", out)
        self.assertFalse(self.out.exists())

    def test_a_broken_task_runs_again_and_the_key_says_so(self):
        (self.base / "break").touch()
        status, out = self.run_it()
        self.assertEqual(status, 0, out)
        key = self.read("key.json")
        self.assertEqual((key["undo"]["left"]["ran_again"], key["dinner"]["left"]["ran_again"]), (1, 0))

    def test_a_timeout_of_claude_stays_in_the_result(self):
        self.assertEqual(self.run_it(extra="SLOW")[0], 0)
        sides = self.read("key.json")["dinner"].values()
        self.assertEqual([side["failed"] for side in sides if not side["plugin"]], ["timed out after 600s"])

    def test_a_lost_judge_does_not_lose_the_runs(self):
        status, out = self.run_it(extra="NOJUDGE")
        self.assertEqual(status, 0, out)
        self.assertIn("a person must give them", out)
        self.assertIn("judge_error", self.read("marks.json")["dinner"]["left"])

    def test_a_result_is_never_overwritten(self):
        self.run_it()
        self.assertIn("never overwritten", self.run_it()[1])

    def test_nothing_starts_when_the_smoke_test_fails(self):
        status, out = self.run_it(extra="NOSMOKE")
        self.assertEqual((status, self.out.exists()), (1, False), out)

    def test_an_api_key_costs_money(self):
        self.assertIn("real money", self.run_it(ANTHROPIC_API_KEY="x")[1])

    def test_the_real_tasks_are_complete(self):
        tasks = json.loads((ROOT / "docs/experiments/review-page-1/tasks.json").read_text(encoding="utf-8"))
        self.assertEqual([len(task["facts"]) for task in tasks if not task.get("quick")], [5] * 6)
        for task in tasks:
            self.assertTrue(task.get("quick") or (task["open_item"] and task["false_or_conflicting"]), task["id"])


if __name__ == "__main__":
    unittest.main()
