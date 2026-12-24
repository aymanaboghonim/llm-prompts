"""The settings script runs here against a small fake GitHub that keeps state."""

import copy
import datetime
import http.server
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import settings  # noqa: E402

WANT = json.loads(settings.FILE.read_text(encoding="utf-8"))
TODAY = datetime.date(2026, 12, 24)


class FakeGitHub:
    """Answers like the GitHub API for the few paths that the script uses."""

    def __init__(self):
        self.repo = {"id": 1, **copy.deepcopy(WANT["repo"]), "topics": list(WANT["topics"])}
        self.switches = dict(WANT["switches"])
        self.environment = {"can_admins_bypass": False}
        self.branches = list(WANT["environment"]["branches"])
        self.workflow = dict(WANT["actions_workflow"])
        self.rulesets = {}
        self.refuse_with = 403
        self.writes, self.refuse, self.token_ends = [], None, "2027-06-22 10:00:00 UTC"
        for rule in WANT["rulesets"]:
            self.save(rule)
        self.writes = []

    def save(self, rule, key=None):
        key = key or len(self.rulesets) + 1
        self.rulesets[key] = {"id": key, "source": "x", **copy.deepcopy(rule)}

    def call(self, method, path="", body=None):
        if method != "GET":
            self.writes.append((method, path))
            if self.refuse == path:
                return self.refuse_with, "no permission"
        name = path.strip("/").split("?")[0]
        if name == "":
            if method == "PATCH":
                self.repo.update(body)
            return 200, copy.deepcopy(self.repo)
        if name == "topics":
            self.repo["topics"] = body["names"]
            return 200, None
        if name in self.switches:
            if method != "GET":
                self.switches[name] = method == "PUT"
                return 204, None
            if name == "vulnerability-alerts":
                return (204, None) if self.switches[name] else (404, "off")
            return 200, {"enabled": self.switches[name]}
        if name == "actions/permissions/workflow":
            if method == "PUT":
                self.workflow = body
                return 204, None
            return 200, dict(self.workflow)
        if name.startswith("environments/"):
            if name.endswith("deployment-branch-policies"):
                return 200, {"branch_policies": [{"name": branch} for branch in self.branches]}
            return 200, dict(self.environment)
        if name == "rulesets":
            if method == "POST":
                self.save(body)
                return 201, None
            return 200, [{"id": key, "name": rule["name"]} for key, rule in self.rulesets.items()]
        key = int(name.split("/")[1])
        if method == "PUT":
            self.save(body, key)
        return 200, copy.deepcopy(self.rulesets[key])


class Settings(unittest.TestCase):
    def setUp(self):
        self.github = FakeGitHub()

    def run_mode(self, mode):
        return settings.run(mode, self.github, WANT, TODAY)

    def test_equal_settings_pass_and_send_nothing(self):
        for mode in ("plan", "check", "apply"):
            with self.subTest(mode):
                self.assertEqual(self.run_mode(mode)[0], 0)
        self.assertEqual(self.github.writes, [])

    def break_everything(self):
        self.github.repo.update(has_wiki=True, topics=["old"])
        self.github.repo["security_and_analysis"]["secret_scanning"]["status"] = "disabled"
        self.github.switches = dict.fromkeys(self.github.switches, False)
        self.github.workflow["default_workflow_permissions"] = "write"
        self.github.rulesets[1]["enforcement"] = "disabled"
        del self.github.rulesets[2]

    def test_check_finds_each_change(self):
        self.break_everything()
        code, record = self.run_mode("check")
        self.assertEqual((code, record["cause"]), (1, "settings-differ"))
        for name in ("repo.has_wiki", "topics", "repo.security_and_analysis", "switches.vulnerability-alerts",
                     "switches.automated-security-fixes", "actions_workflow.default_workflow_permissions",
                     "ruleset.main is protected.enforcement", "ruleset.tags do not move"):
            with self.subTest(name):
                self.assertIn(name, record["detail"])
        self.assertEqual(self.github.writes, [])

    def test_plan_changes_nothing(self):
        self.break_everything()
        self.assertEqual(self.run_mode("plan")[0], 0)
        self.assertEqual(self.github.writes, [])

    def test_apply_fixes_everything_and_the_second_run_does_nothing(self):
        self.break_everything()
        code, record = self.run_mode("apply")
        self.assertEqual(code, 0, record["detail"])
        self.assertTrue(record["before"]["repo"]["has_wiki"])
        self.assertFalse(record["after"]["repo"]["has_wiki"])
        self.github.writes = []
        self.assertEqual(self.run_mode("apply")[0], 0)
        self.assertEqual(self.github.writes, [])

    def test_a_weaker_main_rule_is_found(self):
        rules = self.github.rulesets[1]
        weaker = {
            "a bypass": lambda: rules.update(bypass_actors=[{"actor_id": 5}]),
            "a rule removed": lambda: rules["rules"].pop(),
            "a check removed": lambda: rules["rules"][-1]["parameters"]["required_status_checks"].pop(),
        }
        original = copy.deepcopy(rules)
        for name, change in weaker.items():
            with self.subTest(name):
                rules.update(copy.deepcopy(original))
                change()
                self.assertEqual(self.run_mode("check")[0], 1)

    def test_an_extra_ruleset_is_reported_and_never_deleted(self):
        self.github.save({**WANT["rulesets"][0], "name": "extra"}, 9)
        code, record = self.run_mode("apply")
        self.assertEqual(code, 1)
        self.assertIn("ruleset.extra", record["detail"])
        self.assertIn(9, self.github.rulesets)

    def test_an_environment_that_is_too_open_is_found(self):
        for change in ({"environment": {"can_admins_bypass": True}}, {"branches": ["main", "dev"]}):
            with self.subTest(change):
                self.github = FakeGitHub()
                vars(self.github).update(change)
                code, record = self.run_mode("check")
                self.assertEqual((code, record["cause"]), (1, "settings-differ"))
                self.assertIn("environment.", record["detail"])

    def test_a_dangerous_file_is_refused_in_every_mode(self):
        def change(path, value):
            want = copy.deepcopy(WANT)
            spot = want
            for key in path[:-1]:
                spot = spot[key]
            spot[path[-1]] = value
            return want
        cases = {
            "private": change(["repo", "private"], True),
            "new name": change(["repo", "name"], "x"),
            "archived": change(["repo", "archived"], True),
            "no secret scanning": change(["repo", "security_and_analysis", "secret_scanning", "status"], "disabled"),
            "no alerts": change(["switches", "vulnerability-alerts"], False),
            "strong normal token": change(["actions_workflow", "default_workflow_permissions"], "write"),
            "a bypass": change(["rulesets", 0, "bypass_actors"], [{"actor_id": 5}]),
            "main not protected": change(["rulesets", 0, "enforcement"], "disabled"),
            "main left out": change(["rulesets", 0, "conditions", "ref_name", "exclude"], ["refs/heads/main"]),
            "no rulesets": change(["rulesets"], []),
        }
        for name, want in cases.items():
            for mode in ("plan", "check", "apply"):
                with self.subTest(name, mode=mode):
                    code, record = settings.run(mode, self.github, want, TODAY)
                    self.assertEqual((code, record["cause"]), (1, "file-dangerous"))
        self.assertEqual(self.github.writes, [])

    def test_a_refused_change_fails_and_is_recorded(self):
        self.break_everything()
        self.github.refuse = "/topics"
        for status, cause in ((403, "token-permission"), (422, "file-refused")):
            with self.subTest(status):
                self.github.refuse_with = status
                code, record = self.run_mode("apply")
                self.assertEqual((code, record["cause"]), (1, cause))
                self.assertEqual(record["requests"][-1]["error"], "no permission")
                self.assertTrue(record["before"])

    def test_a_setting_we_cannot_read_is_not_a_pass(self):
        del self.github.repo["delete_branch_on_merge"]
        code, record = self.run_mode("check")
        self.assertEqual((code, record["cause"]), (1, "token-permission"))

    def test_a_bug_in_our_script_is_called_a_bug_in_our_script(self):
        self.github.rulesets[1].pop("name")
        code, record = self.run_mode("check")
        self.assertEqual((code, record["cause"]), (1, "script"))

    def test_a_token_that_ends_soon_fails(self):
        self.github.token_ends = "2027-01-02 10:00:00 UTC"
        code, record = self.run_mode("check")
        self.assertEqual((code, record["cause"]), (1, "token-ends-soon"))
        self.assertIn("ends in 9 days", record["text"])


class Causes(unittest.TestCase):
    """The real client and command, against a local server that fails in each way."""

    def run_against(self, status, headers=(), token="x"):
        class Answer(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(status)
                for name, value in headers:
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(b"{}")

            def log_message(self, *args):
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), Answer)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return self.command(f"http://127.0.0.1:{server.server_port}", token)

    def command(self, url, token="x"):
        env = {key: value for key, value in os.environ.items() if not key.upper().endswith("_PROXY")}
        env.pop("GITHUB_STEP_SUMMARY", None)
        env.update(GITHUB_REPOSITORY="a/b", GITHUB_TOKEN=token, GITHUB_API_URL=url)
        run = subprocess.run([sys.executable, str(ROOT / "scripts/settings.py"), "check"],
                             capture_output=True, text=True, timeout=30, env=env)
        self.assertEqual(run.returncode, 1, run.stdout + run.stderr)
        return run.stdout

    def test_each_failure_names_its_cause(self):
        cases = {
            "token-refused": (401, ()),
            "token-permission": (403, ()),
            "github-limit": (403, (("x-ratelimit-remaining", "0"),)),
            "github-down": (503, ()),
        }
        for cause, (status, headers) in cases.items():
            with self.subTest(cause):
                shown = self.run_against(status, headers)
                self.assertIn(settings.CAUSES[cause][0], shown)
                self.assertIn(settings.CAUSES[cause][1], shown)

    def test_no_connection(self):
        self.assertIn(settings.CAUSES["github-down"][0], self.command("http://127.0.0.1:9"))

    def test_no_token(self):
        self.assertIn(settings.CAUSES["token-missing"][0], self.command("http://127.0.0.1:9", token=""))


FAKE_GH = r"""#!/usr/bin/env python3
import json, os, sys
args, log = sys.argv[1:], os.environ["FAKE_LOG"]
typed = sys.stdin.read() if "--input" in args or args[:2] == ["secret", "set"] else ""
with open(log, "a") as out:
    out.write(json.dumps({"args": args, "stdin": typed, "token": os.environ.get("GH_TOKEN", "")}) + "\n")
line = " ".join(args)
def has(text): return text in line
if has("--jq .permissions.admin"): print("true")
elif has("deployment-branch-policies") and has("select"): print("")
elif has("deployment-branch-policies") and has("join"): print(os.environ.get("FAKE_BRANCHES", "main"))
elif has("actions/permissions"): sys.exit(int(os.environ.get("FAKE_NO_ADMIN", "0")))
elif has(".delete_branch_on_merge"): print("true")
elif has("user/repos"): print(os.environ.get("FAKE_PRIVATE", "0"))
elif has("/secrets"): print("SETTINGS_TOKEN")
"""


class SetupToken(unittest.TestCase):
    """The human step, with a fake gh and a fake token."""

    def setup_token(self, typed, *args, **env):
        with tempfile.TemporaryDirectory() as folder:
            gh, log = Path(folder, "gh"), Path(folder, "log")
            gh.write_text(FAKE_GH, encoding="utf-8")
            gh.chmod(0o755)
            log.touch()
            for name in ("wslview", "powershell.exe", "open", "xdg-open"):
                Path(folder, name).write_text("#!/bin/sh\nexit ${FAKE_BROWSER:-0}\n", encoding="utf-8")
                Path(folder, name).chmod(0o755)
            run = subprocess.run(["bash", str(ROOT / "scripts/setup-token.sh"), *args], input=typed,
                                 capture_output=True, text=True, timeout=30,
                                 env={**os.environ, "PATH": f"{folder}:{os.environ['PATH']}",
                                      "FAKE_LOG": str(log), "GH_TOKEN": "", **env})
            calls = [json.loads(line) for line in log.read_text().splitlines()]
        return run, calls, [call for call in calls if call["args"][:2] == ["secret", "set"]]

    def test_the_token_is_tested_then_saved_and_never_shown(self):
        token = "github_pat_" + "example"
        run, calls, saved = self.setup_token(f"yes\n{token}\n")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual([call["stdin"] for call in saved], [token])
        self.assertNotIn(token, run.stdout + run.stderr)
        self.assertFalse(any(token in " ".join(call["args"]) for call in calls))

    def test_it_stops_before_saving(self):
        good = "yes\ngithub_pat_example\n"
        cases = {"no approval": ("no\n", {}), "no answer at all": ("", {}), "wrong kind of token": ("yes\nghp_example\n", {}),
                 "no permission": (good, {"FAKE_NO_ADMIN": "1"}), "opens private repos": (good, {"FAKE_PRIVATE": "1"}),
                 "open to more branches": (good, {"FAKE_BRANCHES": "main,dev"})}
        for name, (typed, env) in cases.items():
            with self.subTest(name):
                run, _, saved = self.setup_token(typed, **env)
                self.assertNotEqual(run.returncode, 0)
                self.assertEqual(saved, [])

    def test_the_link_and_the_permissions_are_shown_before_the_token_is_asked(self):
        """The browser may not open, so the text alone must be enough."""
        run, _, _ = self.setup_token("yes\ngithub_pat_example\n")
        for part in ("https://github.com/settings/personal-access-tokens/new?", "Administration: read and write",
                     "Contents: read and write"):
            self.assertIn(part, run.stdout)

    def test_an_empty_line_asks_again(self):
        run, _, saved = self.setup_token("\n\nyes\ngithub_pat_example\n")
        self.assertEqual((run.returncode, len(saved)), (0, 1), run.stderr)

    def test_a_browser_that_does_not_open_is_reported(self):
        run, _, saved = self.setup_token("yes\ngithub_pat_example\n", FAKE_BROWSER="1")
        self.assertIn("The browser did not open", run.stdout)
        self.assertEqual(len(saved), 1)

    def test_dry_run_calls_nothing(self):
        run, calls, _ = self.setup_token("", "--dry-run")
        self.assertEqual((run.returncode, calls), (0, []))

    def test_it_matches_the_settings_file(self):
        text = (ROOT / "scripts/setup-token.sh").read_text(encoding="utf-8")
        for part in (f'ENVIRONMENT="{WANT["environment"]["name"]}"', f'SECRET="{WANT["environment"]["secret"]}"',
                     f'BRANCH="{WANT["environment"]["branches"][0]}"', f'DAYS={WANT["token"]["days"]}\n'):
            self.assertIn(part, text)


class RequiredChecks(unittest.TestCase):
    def test_every_required_check_is_a_job_that_runs_on_every_pull_request(self):
        """A required check that never runs would block every merge."""
        text = "".join((ROOT / ".github/workflows" / name).read_text(encoding="utf-8")
                       for name in ("ci.yml", "codeql.yml"))
        self.assertNotIn("paths:", text)
        rule = next(r for r in WANT["rulesets"][0]["rules"] if r["type"] == "required_status_checks")
        for item in rule["parameters"]["required_status_checks"]:
            name = item["context"]
            found = f"name: {name}\n" in text or (
                name.startswith("analyze (") and "name: analyze (${{ matrix.language }})" in text
                and name[9:-1] in text.split("language: [")[1].split("]")[0].split(", "))
            self.assertTrue(found, name)


if __name__ == "__main__":
    unittest.main()
