"""The release script runs here against a small fake GitHub. Nothing is sent anywhere."""

import contextlib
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
import release  # noqa: E402

SHA = "a" * 40
LOG = "# Changelog\n\n## Unreleased\n\n## 0.1.0 - 2026-01-02\n\n### Added\n\n- One thing.\n\n## 0.0.1 - 2025-01-01\n\n- Old.\n"
RUN = {"plugin": "demo", "version": "0.2.0", "date": "2026-01-01", "model": "m", "judge_model": "j", "claude_code_version": "2",
       "score_with": 0.9, "score_without": 0.5,
       "gates": [{"kind": "hard", "rule": "r", "pass": True}]}


def check(name, conclusion="success", status="completed", app=15368):
    return {"name": name, "status": status, "conclusion": conclusion, "app": {"id": app}}


class FakeGitHub:
    def __init__(self):
        self.main, self.tags, self.releases, self.writes = SHA, {}, {}, []
        self.runs = [check(name, app=app) for name, app in release.required_checks(ROOT)]
        self.broken_tag = False

    def call(self, method, path="", body=None):
        if method == "POST":
            self.writes.append(path)
            self.tags[body["tag_name"]] = "b" * 40 if self.broken_tag else body["target_commitish"]
            self.releases[body["tag_name"]] = {"draft": False, "body": body["body"], "html_url": "https://x/r"}
            return 201, {}
        if path == "/git/ref/heads/main":
            return 200, {"object": {"sha": self.main}}
        if path.startswith("/git/ref/tags/"):
            sha = self.tags.get(path.rsplit("/", 1)[1])
            return (200, {"object": {"sha": sha}}) if sha else (404, "Not Found")
        if path.startswith("/releases/tags/"):
            return 200, self.releases[path.rsplit("/", 1)[1]]
        if "/check-runs" in path:
            page = int(path.rsplit("=", 1)[1])
            return 200, {"total_count": len(self.runs), "check_runs": self.runs[(page - 1) * 100:page * 100]}
        raise AssertionError(path)


class ReleaseTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root, self.github = Path(folder.name), FakeGitHub()
        self.put("CHANGELOG.md", LOG)
        self.put("config/repo-settings.json", (ROOT / "config/repo-settings.json").read_text(encoding="utf-8"))
        self.put("plugins/demo/.claude-plugin/plugin.json", json.dumps({"name": "demo", "version": "0.2.0"}))
        self.record(RUN)

    def put(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def record(self, *runs):
        self.put("docs/releases/0.1.0.json", json.dumps({"evals": runs}))

    def run_it(self, mode="publish", version="0.1.0"):
        env = {"GITHUB_REPOSITORY": "o/r", "GITHUB_TOKEN": "x", "GITHUB_SHA": SHA, "GITHUB_STEP_SUMMARY": ""}
        out = io.StringIO()
        with mock.patch.dict(os.environ, env), mock.patch.object(release, "GitHub", lambda *a: self.github), \
                contextlib.redirect_stdout(out):
            code = release.main([mode, version], self.root)
        return code, out.getvalue()

    def stops(self, text, **how):
        code, out = self.run_it(**how)
        self.assertEqual(code, 1, out)
        self.assertIn(text, out)
        self.assertEqual(self.github.writes, [])

    def test_publish_makes_one_release_with_the_notes_of_that_version(self):
        code, out = self.run_it()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.github.tags, {"v0.1.0": SHA})
        self.assertEqual(self.github.releases["v0.1.0"]["body"], "### Added\n\n- One thing.")

    def test_check_changes_nothing(self):
        code, out = self.run_it("check")
        self.assertEqual((code, self.github.writes), (0, []), out)

    def test_a_second_publish_stops(self):
        self.run_it()
        code, out = self.run_it()
        self.assertEqual((code, len(self.github.writes)), (1, 1))
        self.assertIn("tags do not move", out)

    def test_a_tag_on_another_commit_is_reported(self):
        self.github.broken_tag = True
        code, out = self.run_it()
        self.assertEqual(code, 1)
        self.assertIn("not what we asked for", out)

    def test_versions(self):
        for bad in ("v0.1.0", "0.1", "01.0.0", "0.1.0\n", "0.1.0; ls"):
            with self.subTest(bad):
                self.stops("VERSION", version=bad)

    def test_checks(self):
        good = self.github.runs
        for text, runs in {
            "did not run": good[1:],
            "'check' is not green": [check("check", "failure"), *good[1:]],
            "'check' did not run": [check("check", app=1), *good[1:]],
            "still running": [*good, check("publish the site", None, "in_progress")],
            "'settings on main' is not green": [*good, check("settings on main", "failure")],
            "'last page' is not green": [*good, *[check(f"n{i}") for i in range(120)], check("last page", "timed_out")],
        }.items():
            with self.subTest(text):
                self.github.runs = runs
                self.stops(text)

    def test_its_own_jobs_do_not_stop_it(self):
        self.github.runs += [check("release check", "failure"), check("release publish", None, "in_progress")]
        self.assertEqual(self.run_it()[0], 0)

    def test_main_moved(self):
        self.github.main = "c" * 40
        self.stops("MAIN")

    def test_changelog(self):
        for text, log in {
            "still under": LOG.replace("## Unreleased\n", "## Unreleased\n\n- New.\n"),
            "needs one heading": LOG.replace("0.1.0", "0.1.1"),
            "real date": LOG.replace("2026-01-02", "2999-01-02"),
            "is empty": LOG.replace("### Added\n\n- One thing.\n", ""),
        }.items():
            with self.subTest(text):
                self.put("CHANGELOG.md", log)
                self.stops(text)

    def test_evidence(self):
        for text, runs in {
            "no eval run": [],
            "would ship": [{**RUN, "version": "0.1.0"}],
            "from 0 to 1": [{**RUN, "score_with": 90}],
            "did worse": [{**RUN, "score_with": 0.4}],
            "a real 'date'": [{**RUN, "model": ""}],
        }.items():
            with self.subTest(text):
                self.record(*runs)
                self.stops(text)
        (self.root / "docs/releases/0.1.0.json").unlink()
        self.stops("it is not there")

    def test_no_answer_from_github(self):
        with mock.patch.object(self.github, "call", side_effect=release.Trouble("github-down", "HTTP 503")):
            self.stops("HTTP 503")


class GatesInTheRecord(unittest.TestCase):
    setUp, put, record = ReleaseTest.setUp, ReleaseTest.put, ReleaseTest.record

    def test_a_red_gate_or_no_hard_gate_stops(self):
        hard = {"kind": "hard", "rule": "r", "pass": True}
        for text, gates in {"is red": [hard, {"kind": "quality", "rule": "q", "pass": False}],
                            "has no hard gate": [{"kind": "quality", "rule": "q", "pass": True}]}.items():
            with self.subTest(text):
                self.record({**RUN, "gates": gates})
                self.assertTrue(any(text in problem for problem in release.evidence_problems(self.root, "0.1.0")))


if __name__ == "__main__":
    unittest.main()
