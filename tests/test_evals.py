"""The eval script runs here with a stand-in for Claude. No model is called."""

import contextlib
import copy
import io
import json
import os
import socket
import subprocess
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
    return [{"score": score, "graders": [{"name": "g", "passed": True, "explanation": "fine"}]} for _ in range(count)]


# The first call is the smoke test. This is a stand-in where it passes.
SMOKE = '''import json, sys
if "none" in sys.argv:
    import os
    from pathlib import Path
    # The folder as Claude Code 2.1.358 leaves it: closed, in "sealed".
    kept = Path(os.environ["TMPDIR"], "claude-eval-abcdef")
    (kept / "out").mkdir(parents=True)
    (kept / "out/trace.jsonl").write_text("{}")
    (kept / "sealed/home/cwd").mkdir(parents=True)
    if "NOFILE" not in os.environ:
        (kept / "sealed/home/cwd/page.html").write_text("x")
    (kept / "sealed").chmod(0)
    kept.chmod(0o500)
    run = {"tracePath": str(kept / "out/trace.jsonl"), "graders": [{"name": "g", "passed": True, "explanation": ""}]}
    open(sys.argv[sys.argv.index("--json") + 1], "w").write(
        json.dumps({"cases": [{"name": "one", "arms": {"with": [run]}}]}))
    sys.exit()
'''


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
        config["evals"]["smoke"] = {"demo": {"case": "one", "grader": "g"}}
        config["evals"]["hard_gates"] = {"demo": [{"case": "one", "grader": "g", "rule": "never do it"}]}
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

    def run_it(self, answers=("yes",), code=None, args=(), **env):
        file = self.tools / "answer.json"
        file.write_text(json.dumps(self.result), encoding="utf-8")
        self.tool("claude", code or SMOKE + "import shutil\n"
                  f"shutil.copy({str(file)!r}, sys.argv[sys.argv.index('--json') + 1])\n")
        answers, out = iter(answers), io.StringIO()
        with mock.patch.dict(os.environ, {"PATH": str(self.tools), "ANTHROPIC_API_KEY": "", "HOME": str(self.root.parent), **env}), contextlib.redirect_stdout(out):
            status = evals.main(["0.1.0", *args], self.root, lambda _: next(answers))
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

    def test_the_workflow_does_not_ask(self):
        status, out = self.run_it(answers=(), args=("--yes",), GITHUB_SERVER_URL="https://github.com",
                                  GITHUB_REPOSITORY="a/b", GITHUB_RUN_ID="7")
        self.assertEqual(status, 0, out)
        run = json.loads(self.record.read_text(encoding="utf-8"))["evals"][0]
        self.assertEqual(run["run"], "https://github.com/a/b/actions/runs/7")

    def test_an_api_key_costs_money(self):
        self.stops("real money", answers=(), args=("--yes",), ANTHROPIC_API_KEY="x")
        self.assertIn("real money", self.run_it(ANTHROPIC_API_KEY="x")[1])

    def test_the_real_docker_error_does_not_blame_the_sandbox_tools(self):
        self.result["cases"][0]["arms"]["with"][0]["error"] = (
            "the Docker (~/.docker, DOCKER_CONFIG) credential store on this machine holds a symbolic link inside it "
            "(at or under its \"contexts\" entry), so the Bash sandbox cannot reliably exclude it")
        status, out = self.run_it()
        self.assertEqual(status, 1)
        self.assertIn("such as Docker", out)
        self.assertNotIn("apt install", out)

    def test_a_red_hard_gate_stops_even_with_a_better_score(self):
        self.result["cases"][0]["arms"]["with"][1]["graders"][0].update(passed=False, explanation="it did | it")
        self.stops("never do it")
        out = self.run_it()[1]
        self.assertIn("| hard | never do it | 3 | 1 (the real rate can be up to 79%) | **FAIL** |", out)
        self.assertIn("one, g, with the plugin**: it did \\| it", out)

    def test_worse_than_no_plugin_is_red(self):
        self.result["cases"][0]["aggregates"]["score"] = 0.1
        self.stops("At least as good as Claude without the plugin")

    def test_a_hard_gate_that_was_never_graded(self):
        for run in self.result["cases"][0]["arms"]["with"]:
            run["graders"][0]["name"] = "renamed"
        self.stops("has no grades")

    def test_a_look_runs_once_and_writes_no_record(self):
        for case in self.result["cases"]:
            case["arms"] = {arm: seen[:1] for arm, seen in case["arms"].items()}
        status, out = self.run_it(args=("--look",))
        self.assertEqual(status, 0, out)
        self.assertIn("4 times", out)
        self.assertFalse(self.record.exists())

    def test_what_we_keep_has_no_key(self):
        trace, kept = self.root / "run/out/trace.jsonl", self.root / "kept"
        for folder in (trace.parent, self.root / "run/sealed/home/cwd"):
            folder.mkdir(parents=True)
        (self.root / "run/sealed/home/cwd/page.html").write_text("<p>my-token</p>", encoding="utf-8")
        (self.root / "run/sealed").chmod(0)
        trace.write_text('{"env": "my-token sk-ant-oat01-other"}', encoding="utf-8")
        run = self.result["cases"][0]["arms"]["with"][0]
        run["tracePath"] = str(trace)
        run["graders"][0]["explanation"] = "saw my-token"
        status, out = self.run_it(args=("--keep", str(kept)), CLAUDE_CODE_OAUTH_TOKEN="my-token")
        self.assertEqual(status, 0, out)
        files = {path.name: path.read_text(encoding="utf-8") for path in (kept / "demo").iterdir()}
        self.assertEqual(set(files), {"report.md", "result.json", "one-with-1.jsonl", "one-with-1-page1.html"})
        for text in [out, *files.values()]:
            self.assertNotIn("my-token", text)
            self.assertNotIn("sk-ant", text)

    def test_every_plugin_has_a_hard_gate_that_exists(self):
        gates = json.loads((ROOT / "config/plugins.json").read_text(encoding="utf-8"))["evals"]["hard_gates"]
        self.assertEqual(set(gates), {path.parent.name for path in ROOT.glob("plugins/*/evals")})
        for plugin, wanted in gates.items():
            for gate in wanted:
                self.assertTrue((ROOT / "plugins" / plugin / "evals" / gate["case"] / "graders" / f"{gate['grader']}.md").is_file())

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

    def trace(self, *steps):
        """A trace as Claude Code writes it, given to the first run with the plugin."""
        file = self.root / "trace.jsonl"
        file.write_text("\n".join(json.dumps(step) for step in steps), encoding="utf-8")
        self.result["cases"][0]["arms"]["with"][0]["tracePath"] = str(file)

    def failed_command(self, text):
        return {"type": "user", "message": {"content": [{"type": "tool_result", "is_error": True, "content": text}]}}

    def test_a_read_only_work_folder_is_not_a_score(self):
        # The real line, from the look on 2026-12-24.
        self.trace(self.failed_command(
            "/bin/bash: line 1: /tmp/claude-eval-LUTj8f/tmp/claude-1001/cwd-ff0d: Read-only file system"))
        self.stops("the sandbox did not let Claude's commands write")

    def test_a_sandbox_that_did_not_start_is_not_a_score(self):
        # The real line, from the second look on 2026-12-24.
        self.trace(self.failed_command("Sandbox is required but failed to initialize: Failed to create bridge sockets after "
                                       "5 attempts. Restart to retry."))
        self.stops("the sandbox did not start, so Claude could not run any command")

    def test_the_real_runs_do_not_start_when_the_smoke_test_fails(self):
        log = self.tools / "calls.txt"
        code = f"open({str(log)!r}, 'a').write('x')\n" + SMOKE.replace('"passed": True', '"passed": False')
        self.stops("THE SMOKE TEST: g failed", code=code)
        self.assertEqual(log.read_text(encoding="utf-8"), "x")

    def test_a_file_that_we_cannot_find_stops_everything(self):
        self.stops("we cannot find it", NOFILE="1")

    def test_only_the_smoke_test(self):
        status, out = self.run_it(args=["--smoke"], code=SMOKE + "raise SystemExit('a real run')")
        self.assertEqual((status, self.record.exists()), (0, False), out)

    def test_every_plugin_has_a_smoke_test_that_code_can_check(self):
        smoke = json.loads((ROOT / "config/plugins.json").read_text(encoding="utf-8"))["evals"]["smoke"]
        for plugin in (ROOT / "plugins").iterdir():
            case = plugin / "evals" / smoke[plugin.name]["case"] / "graders"
            self.assertIn("type: file_exists", (case / f"{smoke[plugin.name]['grader']}.md").read_text(encoding="utf-8"))

    def test_the_path_of_the_socket_fits(self):
        with mock.patch.dict(os.environ, {"HOME": str(self.root.parent)}), evals.work_folder() as folder:
            end = "/claude-eval-XXXXXX/tmp/claude-1001/claude-socks-0123456789abcdef.sock"
            self.assertLessEqual(evals.LONGEST_FOLDER + len("/1") + len(end), 107)
            with socket.socket(socket.AF_UNIX) as place:  # Linux itself says if it fits
                Path(folder + end).parent.mkdir(parents=True)
                place.bind(folder + end)

    def test_a_home_that_is_too_long(self):
        home = self.root / ("long" * 10)
        home.mkdir()
        self.stops("too long", HOME=str(home))

    def test_the_work_folder_is_not_in_tmp(self):
        file = self.tools / "seen.txt"
        self.run_it(code=f"import os\nopen({str(file)!r}, 'w').write(os.environ['TMPDIR'])\n")
        self.assertIn("/.evals/", file.read_text(encoding="utf-8"))

    def test_the_report_tells_what_claude_did(self):
        self.result["cases"][0]["arms"]["with"][0]["graders"][0].update(passed=False, explanation="no page")
        self.trace(self.failed_command("the build broke"), {"type": "result", "result": "I made a text file instead."})
        out = self.run_it()[1]
        self.assertIn("A command failed: `the build broke`", out)
        self.assertIn("The last message: I made a text file instead.", out)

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


FAKE_GH = """import json, os, sys
args = sys.argv[1:]
typed = sys.stdin.read() if "secret" in args or "--input" in args else ""
open(os.environ["FAKE_LOG"], "a").write(json.dumps({"args": args, "stdin": typed}) + "\\n")
path = " ".join(args)
if ".permissions.admin" in path: print("true")
elif "join" in path: print(os.environ.get("FAKE_BRANCHES", "main"))
elif "/secrets" in path: print("CLAUDE_CODE_OAUTH_TOKEN")
"""
FAKE_CLAUDE = """import os, sys
if sys.argv[1] == "setup-token": sys.exit(0)
if "ANTHROPIC_API_KEY" in os.environ: sys.exit("the test must use the new token")
sys.exit(0 if os.environ["CLAUDE_CODE_OAUTH_TOKEN"] == "sk-ant-oat-example" else 1)
"""


class SetupEvals(unittest.TestCase):
    """The human step, with a fake gh, a fake Claude and a fake token."""

    def setup_evals(self, typed, **env):
        with tempfile.TemporaryDirectory() as folder:
            for name, code in {"gh": FAKE_GH, "claude": FAKE_CLAUDE}.items():
                Path(folder, name).write_text(f"#!{sys.executable}\n{code}", encoding="utf-8")
                Path(folder, name).chmod(0o755)
            log = Path(folder, "log")
            log.touch()
            run = subprocess.run(["bash", str(ROOT / "scripts/setup-evals.sh")], input=typed, capture_output=True,
                                 text=True, timeout=30,
                                 env={**os.environ, "PATH": f"{folder}:{os.environ['PATH']}", "FAKE_LOG": str(log),
                                      "ANTHROPIC_API_KEY": "another-key", **env})
            calls = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
        return run, calls, [call for call in calls if call["args"][:2] == ["secret", "set"]]

    def test_the_token_is_tested_then_saved_and_never_shown(self):
        for typed in ("yes\nsk-ant-oat-example\n", "\nyes\nsk-ant-oat\n-example\n"):  # one line, or cut in two
            with self.subTest(typed):
                run, calls, saved = self.setup_evals(typed)
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertEqual([call["stdin"] for call in saved], ["sk-ant-oat-example"])
                self.assertNotIn("sk-ant-oat-example", run.stdout + run.stderr)
                self.assertFalse(any("sk-ant" in " ".join(call["args"]) for call in calls))

    def test_it_stops_before_saving(self):
        for name, (typed, env) in {"no approval": ("no\n", {}), "no answer": ("", {}),
                                   "another kind of key": ("yes\nsk-ant-api-example\n", {}),
                                   "a token that does not work": ("yes\nsk-ant-oat-old\n", {}),
                                   "open to more branches": ("yes\nsk-ant-oat-example\n", {"FAKE_BRANCHES": "main,dev"})}.items():
            with self.subTest(name):
                run, _, saved = self.setup_evals(typed, **env)
                self.assertNotEqual(run.returncode, 0)
                self.assertEqual(saved, [])


if __name__ == "__main__":
    unittest.main()
