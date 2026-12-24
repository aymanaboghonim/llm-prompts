"""The eval script runs here with a stand-in for Claude. No model is called."""

import contextlib
import copy
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import evals  # noqa: E402
import release  # noqa: E402


def runs(score, count=3):
    return [{"score": score, "graders": [{"name": "g", "explanation": "fine"}]} for _ in range(count)]


RESULT = {
    "claudeVersion": "2.1.358", "startedAt": "2026-01-01T10:00:00Z", "partial": False,
    "suite": {"modelOverride": "m", "root": "/home/somebody", "plugins": [{"name": "demo", "version": "0.2.0"}]},
    "cases": [{"name": "one", "arms": {"with": runs(1), "without": runs(0.5)},
               "aggregates": {"score": 1, "scoreWithout": 0.5}},
              {"name": "two", "arms": {"with": runs(0.5), "without": runs(0.5)},
               "aggregates": {"score": 0.5, "scoreWithout": 0.5}}]}


class EvalsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "repo"
        self.tools = Path(folder.name) / "bin"
        self.tools.mkdir()
        config = json.loads((ROOT / "config/plugins.json").read_text(encoding="utf-8"))
        for name, text in {"config/plugins.json": json.dumps(config),
                           "plugins/demo/.claude-plugin/plugin.json": '{"name": "demo", "version": "0.2.0"}',
                           "plugins/demo/evals/one/prompt.md": "x", "plugins/demo/evals/two/prompt.md": "x"}.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        self.result = copy.deepcopy(RESULT)
        for name in ("bwrap", "socat"):
            self.tool(name, "")
        self.record = self.root / "docs/releases/0.1.0.json"

    def tool(self, name, code):
        path = self.tools / name
        path.write_text(f"#!{sys.executable}\n{code}", encoding="utf-8")
        path.chmod(0o755)

    def run_it(self, answers=("yes",), code=None):
        file = self.tools / "answer.json"
        file.write_text(json.dumps(self.result), encoding="utf-8")
        self.tool("claude", code or "import shutil, sys\n"
                  f"shutil.copy({str(file)!r}, sys.argv[sys.argv.index('--json') + 1])\n")
        answers, out = iter(answers), io.StringIO()
        with mock.patch.dict(os.environ, {"PATH": str(self.tools)}), contextlib.redirect_stdout(out):
            status = evals.main(["0.1.0"], self.root, lambda _: next(answers))
        return status, out.getvalue()

    def stops(self, text, **how):
        status, out = self.run_it(**how)
        self.assertEqual(status, 1, out)
        self.assertIn(text, out)
        self.assertFalse(self.record.exists())

    def test_the_record_is_what_a_release_accepts(self):
        status, out = self.run_it()
        self.assertEqual(status, 0, out)
        self.assertIn("12 times", out)
        run = json.loads(self.record.read_text(encoding="utf-8"))["evals"][0]
        self.assertEqual((run["score_with"], run["score_without"]), (0.75, 0.5))
        self.assertEqual(run["judge_model"], "claude-opus-5-6")
        self.assertNotIn("somebody", self.record.read_text(encoding="utf-8"))
        self.assertEqual(release.evidence_problems(self.root, "0.1.0"), [])

    def test_an_empty_line_asks_again(self):
        self.assertEqual(self.run_it(answers=("", "yes"))[0], 0)

    def test_no_means_no(self):
        self.stops("YOU:", answers=("no",))

    def test_a_broken_run_is_not_a_score(self):
        for text, error in {"THIS COMPUTER": "this machine cannot confine it", "YOUR LIMIT": "429",
                            "THE EVAL": "something else"}.items():
            with self.subTest(text):
                self.result["cases"][1]["arms"]["without"][2]["error"] = error
                self.stops(text)

    def test_a_broken_judge_is_not_a_score(self):
        self.result["cases"][0]["arms"]["with"][0]["graders"][0]["explanation"] = "grader threw: Authentication error"
        self.stops("YOUR ACCOUNT")

    def test_a_result_that_is_not_complete(self):
        self.result["cases"][0]["arms"]["without"].pop()
        self.stops("not complete")

    def test_the_cost_ceiling(self):
        self.result["partial"] = True
        self.stops("cost ceiling")

    def test_the_sign_in_was_refused(self):
        self.result.update(partial=True, partialReason="auth_failed")
        self.stops("YOUR ACCOUNT")

    def test_no_result_file(self):
        self.stops("YOUR ACCOUNT", code="print('Please log in')")

    @unittest.skipUnless(sys.platform.startswith("linux"), "the sandbox tools are for Linux")
    def test_no_sandbox(self):
        (self.tools / "bwrap").unlink()
        self.stops("sudo apt install bubblewrap")


if __name__ == "__main__":
    unittest.main()
