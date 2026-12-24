"""Each gate gets a broken example on purpose, to prove that it really blocks."""

import copy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import check  # noqa: E402

CONFIG = check.load_config()
SHA = "a" * 40
WORKFLOW = f"""on: pull_request
permissions:
  contents: read
jobs:
  test:
    runs-on: ubuntu-24.04
    timeout-minutes: 5
    steps:
      - uses: actions/checkout@{SHA} # v1
"""
ROW = "| P-01 | It broke. | No test. | A test. | {status} | 1 |\n"
PULL = {
    "number": 7, "title": "feat: add a skill", "body": "Text\n\nReview card: pr7-aaaaaaa\n",
    "head": {"ref": "feat/new-skill", "sha": SHA}, "user": {"login": "someone"},
}


class Files(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def workflow(self, text):
        self.write(".github/workflows/ci.yml", text)
        return check.check_workflows(self.root, CONFIG)

    def pitfalls(self, text):
        self.write(CONFIG["pitfalls_file"], text)
        return check.check_pitfalls(self.root, CONFIG)

    def test_json(self):
        good, bad = self.write("a.json", "{}"), self.write("b.json", "{,}")
        self.assertEqual(check.check_json(self.root, [good]), [])
        self.assertEqual(len(check.check_json(self.root, [good, bad])), 1)

    def test_architecture(self):
        self.write("plugins/tool/.claude-plugin/plugin.json", "{}")
        self.write(".github/workflows/ci.yml", WORKFLOW)
        self.assertIn("missing", check.check_architecture(self.root, CONFIG)[0])
        picture = "tool and ci.yml, in words\n```mermaid\nA[\"<b>tool</b>\"]\n{more}```\n"
        self.write(CONFIG["architecture_file"], picture.format(more=""))
        problems = check.check_architecture(self.root, CONFIG)
        self.assertEqual(len(problems), 1)
        self.assertIn("ci.yml", problems[0])
        self.write(CONFIG["architecture_file"], picture.format(more='B["<b>ci.yml</b>"]\n'))
        self.assertEqual(check.check_architecture(self.root, CONFIG), [])

    def test_links(self):
        self.write("there.md", "x")
        good = self.write("a.md", "[a](there.md#part) [b](https://example.com) [c](#here)")
        bad = self.write("b.md", "[a](missing.md)")
        self.assertEqual(check.check_links(self.root, [good]), [])
        self.assertEqual(len(check.check_links(self.root, [bad])), 1)

    def test_good_workflow_passes(self):
        self.assertEqual(self.workflow(WORKFLOW), [])

    def test_bad_workflows_fail(self):
        broken = {
            "not pinned": WORKFLOW.replace(SHA, "v1"),
            "no top-level permissions": WORKFLOW.replace("permissions:\n  contents: read\n", ""),
            "write-all": WORKFLOW.replace("permissions:\n  contents: read", "permissions: write-all"),
            "no timeout-minutes": WORKFLOW.replace("    timeout-minutes: 5\n", ""),
            "too long": WORKFLOW.replace("timeout-minutes: 5", "timeout-minutes: 360"),
            "pull_request_target is not allowed": WORKFLOW.replace("on: pull_request", "on: pull_request_target"),
        }
        for message, text in broken.items():
            with self.subTest(message):
                self.assertIn(message, " ".join(self.workflow(text)))

    def test_pitfalls(self):
        self.write("tests/guard.py", "")
        self.assertEqual(self.pitfalls(ROW.format(status="Code: `tests/guard.py`")), [])
        self.assertEqual(self.pitfalls(ROW.format(status="Planned: later")), [])
        broken = {
            "does not exist": ROW.format(status="Code: `tests/gone.py`"),
            "names no file": ROW.format(status="Code"),
            "status must start with": ROW.format(status="Fine"),
            "no guard": ROW.format(status="Rule").replace("A test.", ""),
            "there twice": ROW.format(status="Rule") * 2,
            "no rows": "# Empty\n",
        }
        for message, text in broken.items():
            with self.subTest(message):
                self.assertIn(message, " ".join(self.pitfalls(text)))

    def test_missing_pitfalls_file_fails(self):
        self.assertTrue(check.check_pitfalls(self.root, CONFIG))


class PullRequest(unittest.TestCase):
    def problems(self, **changes):
        pull = copy.deepcopy(PULL)
        pull["head"].update(changes.pop("head", {}))
        pull.update(changes)
        return {name for name, found in check.check_pr(pull, CONFIG).items() if found}

    def test_good(self):
        self.assertEqual(self.problems(), set())

    def test_branch_name(self):
        for ref in ("claude/project-thread-x", "feature/x", "feat/Bad_Name", "main"):
            with self.subTest(ref):
                self.assertEqual(self.problems(head={"ref": ref}), {"Branch name"})

    def test_title(self):
        for title in ("Add a skill", "feat:", "feat: " + "x" * 80):
            with self.subTest(title):
                self.assertEqual(self.problems(title=title), {"Title"})

    def test_review_card(self):
        self.assertEqual(self.problems(body=None), {"Review card"})
        self.assertEqual(self.problems(head={"sha": "b" * 40}), {"Review card"})

    def test_only_a_dangerous_change_needs_its_risk_in_words(self):
        def found(changed, body=""):
            pull = {**PULL, "body": PULL["body"] + body}
            return bool(check.check_pr(pull, CONFIG, changed)["Dangerous changes"])
        flow = ".github/workflows/x.yml"
        for changed in ({".claude/settings.json": []}, {"config/repo-settings.json": []}, {"scripts/setup-token.sh": []},
                        {flow: ["          TOKEN: ${{ secrets.TOKEN }}"]}, {flow: ["      contents: write"]},
                        {flow: ["    environment: evals # one key"]}, {flow: ["  pull_request_target:"]}):
            with self.subTest(changed):
                self.assertTrue(found(changed))
                self.assertTrue(found(changed, "\nRisk: none\n"))
                self.assertFalse(found(changed, "\nRisk: a mistake here can open main to everyone\n"))
        for changed in ({"README.md": []}, {"scripts/evals.py": []}, {"config/plugins.json": []},
                        {flow: ["      - run: make check", "      contents: read", "      # it has no contents: write"]}):
            with self.subTest(changed):
                self.assertFalse(found(changed))

    def test_changed_files_come_from_git(self):
        with tempfile.TemporaryDirectory() as folder:
            def git(*args):
                return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com",
                                       "-c", "commit.gpgsign=false", *args],
                                      cwd=folder, check=True, capture_output=True, text=True, timeout=30).stdout.strip()
            git("init", "-q")
            git("commit", "-q", "--allow-empty", "-m", "one")
            base = git("rev-parse", "HEAD")
            Path(folder, "Makefile").write_text("x", encoding="utf-8")
            Path(folder, ".github/workflows").mkdir(parents=True)
            Path(folder, ".github/workflows/x.yml").write_text("a: b\n  contents: write\n", encoding="utf-8")
            git("add", ".")
            git("commit", "-q", "-m", "two")
            self.assertEqual(check.changes(base, "HEAD", folder),
                             {"Makefile": [], ".github/workflows/x.yml": ["a: b", "  contents: write"]})

    def test_only_the_real_bot_is_exempt(self):
        ref = {"ref": "dependabot/github_actions/x-1"}
        self.assertEqual(self.problems(head=ref, title="Bump x", body="", user={"login": "dependabot[bot]"}), set())
        self.assertIn("Branch name", self.problems(head=ref))


class Command(unittest.TestCase):
    def test_this_repo_passes(self):
        run = subprocess.run([sys.executable, str(ROOT / "scripts/check.py"), "files"],
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)

    def test_a_problem_makes_the_command_fail(self):
        self.assertEqual(check.report({"x": ["broken"]}), 1)
        self.assertEqual(check.report({"x": []}), 0)


if __name__ == "__main__":
    unittest.main()
