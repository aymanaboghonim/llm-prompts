"""Only invented names here: Blue Fox, Zed."""

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "private-names.py"
spec = importlib.util.spec_from_file_location("private_names", SCRIPT)
private_names = importlib.util.module_from_spec(spec)
spec.loader.exec_module(private_names)
NAMES = private_names.patterns("# my list\nBlue Fox\n\nZed\n")


class Search(unittest.TestCase):
    def test_it_finds_every_way_to_write_a_name(self):
        for text in ("Blue Fox", "blue-fox", "BLUE_FOX", "myBlueFoxApp", "ask Zed", "zed_app"):
            with self.subTest(text):
                self.assertTrue(private_names.search("x", text, NAMES))

    def test_normal_words_pass(self):
        for text in ("a blue car and a fox", "blazedly", "zedx", ""):
            with self.subTest(text):
                self.assertEqual(private_names.search("x", text, NAMES), [])

    def test_the_place_is_shown_and_the_name_is_not(self):
        self.assertEqual(private_names.search("a.md", "one\nBlue Fox\n", NAMES),
                         ["a.md, line 2: the name on line 2 of your list"])


class Repo(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.git("init", "-q", "-b", "main")
        self.commit("a.md", "clean", "first")
        self.base = self.git("rev-parse", "HEAD")
        self.git("checkout", "-q", "-b", "feat/x")

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false",
                               *args], cwd=self.root, check=True, capture_output=True, text=True, timeout=30).stdout.strip()

    def commit(self, name, text, message):
        (self.root / name).write_text(text, encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-q", "-m", message)

    def problems(self, **more):
        found = private_names.search_repo(self.root, NAMES, self.base, **more)
        self.assertNotRegex(" ".join(found).lower(), "blue.?fox")
        return found

    def test_clean(self):
        self.commit("b.md", "clean", "second")
        self.assertEqual(self.problems(), [])

    def test_a_name_in_a_file_even_before_the_commit(self):
        (self.root / "new.md").write_text("Blue Fox", encoding="utf-8")
        self.assertEqual(len(self.problems()), 1)

    def test_a_name_in_a_file_name(self):
        (self.root / "blue-fox.md").write_text("Blue Fox", encoding="utf-8")
        self.assertEqual(len(self.problems()), 2)

    def test_a_name_in_a_message_or_a_branch(self):
        self.commit("b.md", "clean", "add b\n\n- copied from Blue Fox")
        self.assertEqual(len(self.problems()), 1)
        self.assertEqual(len(self.problems(branch="feat/blue-fox")), 2)

    def test_a_name_that_was_added_and_then_removed(self):
        self.commit("b.md", "Blue Fox", "add")
        self.commit("b.md", "clean", "fix")
        self.assertEqual(len(self.problems()), 1)

    def test_removing_an_old_name_is_fine(self):
        self.commit("old.md", "Blue Fox", "old")
        self.base = self.git("rev-parse", "HEAD")
        self.commit("old.md", "clean", "remove it")
        self.assertEqual(self.problems(), [])

    def test_commits_that_cannot_be_checked_are_a_problem(self):
        self.base = "origin/none"
        self.assertEqual(len(self.problems()), 1)


class Command(unittest.TestCase):
    def run_script(self, args, typed="", **env):
        with tempfile.TemporaryDirectory() as folder:
            clean = {"PATH": os.environ["PATH"], "HOME": folder}
            return subprocess.run([sys.executable, str(SCRIPT), *args], input=typed, capture_output=True, text=True,
                                  timeout=60, env={**clean, **env}, cwd=folder)

    def test_no_list_stops(self):
        for env in ({}, {"GITHUB_ACTIONS": "true"}, {"PRIVATE_NAMES": ""}):
            with self.subTest(env):
                run = self.run_script(["text"], "anything", **env)
                self.assertEqual(run.returncode, 1)
                self.assertIn("nothing was checked", run.stdout)

    def test_text(self):
        self.assertEqual(self.run_script(["text"], "hello", PRIVATE_NAMES="Blue Fox").returncode, 0)
        run = self.run_script(["text"], "hello bluefox", PRIVATE_NAMES="Blue Fox")
        self.assertEqual(run.returncode, 1)
        self.assertNotIn("fox", run.stdout.lower())

    def pull(self, login="someone", title="feat: x", body=""):
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
        with tempfile.TemporaryDirectory() as folder:
            event = Path(folder, "event.json")
            event.write_text(json.dumps({"pull_request": {
                "user": {"login": login}, "title": title, "body": body,
                "base": {"sha": head}, "head": {"sha": head, "ref": "feat/x"}}}), encoding="utf-8")
            names = {} if login == "dependabot[bot]" else {"PRIVATE_NAMES": "Blue Fox Of The Test List"}
            return self.run_script(["repo"], GITHUB_ACTIONS="true", GITHUB_EVENT_NAME="pull_request",
                                   GITHUB_EVENT_PATH=str(event), **names)

    def test_a_pull_request(self):
        name = "blue-fox-of-" + "the-test-list"
        self.assertEqual(self.pull(login="dependabot[bot]").returncode, 0)
        for change in ({"title": f"feat: {name}"}, {"body": f"From {name}"}):
            with self.subTest(change):
                run = self.pull(**change)
                self.assertEqual(run.returncode, 1)
                self.assertIn("the pull request", run.stdout)


FAKE_GH = """#!/bin/sh
case "$*" in
  *permissions.admin*) echo true;;
  "secret set"*) cat > "$FAKE_SAVED";;
  *actions/secrets*) echo PRIVATE_NAMES;;
esac
"""


class Setup(unittest.TestCase):
    def test_names_are_saved_twice_and_not_printed(self):
        with tempfile.TemporaryDirectory() as folder:
            gh, saved = Path(folder, "gh"), Path(folder, "saved")
            gh.write_text(FAKE_GH, encoding="utf-8")
            gh.chmod(0o755)
            env = {"PATH": f"{folder}:{os.environ['PATH']}", "HOME": folder, "FAKE_SAVED": str(saved)}

            def setup(typed):
                return subprocess.run(["bash", str(ROOT / "scripts/setup-private-names.sh")], input=typed, env=env,
                                      cwd=folder, capture_output=True, text=True, timeout=30)
            run = setup("\nHidden Owl\nab\nZed\n\n")
            self.assertEqual(run.returncode, 0, run.stderr)
            local = Path(folder, ".config/agent-groundwork/private-names.txt")
            self.assertEqual(local.read_text(), "Hidden Owl\nZed\n")
            self.assertEqual(local.stat().st_mode & 0o777, 0o600)
            self.assertEqual(saved.read_text(), local.read_text())
            self.assertNotIn("Hidden", run.stdout + run.stderr)
            self.assertEqual(setup("Third\n\n").returncode, 0)
            self.assertEqual(saved.read_text(), "Hidden Owl\nThird\nZed\n")


if __name__ == "__main__":
    unittest.main()
