#!/usr/bin/env python3
"""Make a release only when its facts are true.

  python3 scripts/release.py check 0.1.0     say what is missing, change nothing
  python3 scripts/release.py publish 0.1.0   check, make the tag and the release, read them again

It needs GITHUB_REPOSITORY, GITHUB_TOKEN and GITHUB_SHA. The release notes are the part of
CHANGELOG.md for that version, so nobody writes them twice. Standard library only.
"""

import datetime
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from settings import GitHub, Trouble  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
VERSION = re.compile(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)")
OWN_JOBS = {"release check", "release publish"}
GOOD = {"success", "skipped", "neutral"}


def real_date(text):
    try:
        return datetime.date.fromisoformat(text) <= datetime.datetime.now(datetime.timezone.utc).date()
    except (TypeError, ValueError):
        return False


def notes_of(changelog, version):
    """(notes, problems) for one version. The heading is '## 0.1.0 - 2026-12-24'."""
    parts = {}
    for part in re.split(r"^## ", changelog, flags=re.M)[1:]:
        heading, _, body = part.partition("\n")
        parts[heading.strip()] = body.strip()
    problems = []
    if parts.get("Unreleased"):
        problems.append("CHANGELOG.md: lines are still under 'Unreleased'. Move them under the version.")
    found = [heading for heading in parts if heading.split(" - ")[0] == version]
    if len(found) != 1:
        return "", problems + [f"CHANGELOG.md: it needs one heading '## {version} - YYYY-MM-DD'."]
    if not real_date(found[0].partition(" - ")[2]):
        problems.append(f"CHANGELOG.md: the heading of {version} needs a real date that is not in the future.")
    if not parts[found[0]]:
        problems.append(f"CHANGELOG.md: the part for {version} is empty.")
    return parts[found[0]], problems


def evidence_problems(root, version):
    """Every plugin needs one run of its evals, with and without it, for the version that ships."""
    name = f"docs/releases/{version}.json"
    path = root / name
    if not path.is_file():
        return [f"{name}: it is not there. It holds the results of the evals."]
    try:
        runs = {run["plugin"]: run for run in json.loads(path.read_text(encoding="utf-8"))["evals"]}
    except (ValueError, KeyError, TypeError):
        return [f"{name}: it needs a list 'evals', and each item names its 'plugin'."]
    problems = []
    for manifest in sorted(root.glob("plugins/*/.claude-plugin/plugin.json")):
        plugin = json.loads(manifest.read_text(encoding="utf-8"))
        run = runs.get(plugin["name"])
        if run is None:
            problems.append(f"{name}: no eval run for {plugin['name']}.")
            continue
        if run.get("version") != plugin["version"]:
            problems.append(f"{name}: the evals of {plugin['name']} ran on {run.get('version')}, "
                            f"but {plugin['version']} would ship.")
        scores = [run.get("score_with"), run.get("score_without")]
        if any(type(score) not in (int, float) or not 0 <= score <= 1 for score in scores):
            problems.append(f"{name}: {plugin['name']} needs 'score_with' and 'score_without', from 0 to 1.")
        elif scores[0] < scores[1]:
            problems.append(f"{name}: {plugin['name']} did worse with the plugin than without it.")
        gates = run.get("gates")
        if not isinstance(gates, list) or not any(gate.get("kind") == "hard" for gate in gates):
            problems.append(f"{name}: {plugin['name']} has no hard gate. Each plugin needs one in config/plugins.json.")
        elif not all(gate.get("pass") is True for gate in gates):
            problems.append(f"{name}: a gate of {plugin['name']} is red.")
        if not real_date(run.get("date")) or not all(run.get(key) for key in ("model", "judge_model", "claude_code_version")):
            problems.append(f"{name}: {plugin['name']} needs a real 'date', a 'model', a 'judge_model' and a 'claude_code_version'.")
    return problems


def check_run_problems(runs, required):
    """Every required check must be green, and nothing else on the commit may be red or still running."""
    problems = []
    for name, app in required:
        mine = [run for run in runs if run["name"] == name and run["app"]["id"] == app]
        if not mine:
            problems.append(f"CHECKS: '{name}' did not run on this commit.")
        elif any(run["conclusion"] != "success" for run in mine if run["status"] == "completed"):
            problems.append(f"CHECKS: '{name}' is not green.")
    for run in runs:
        if run["name"] in OWN_JOBS:
            continue
        if run["status"] != "completed":
            problems.append(f"CHECKS: '{run['name']}' is still running. Wait for it, then start again.")
        elif run["conclusion"] not in GOOD and (run["name"], run["app"]["id"]) not in required:
            problems.append(f"CHECKS: '{run['name']}' is not green.")
    return problems


def required_checks(root):
    settings = json.loads((root / "config" / "repo-settings.json").read_text(encoding="utf-8"))
    return [(item["context"], item["integration_id"])
            for ruleset in settings["rulesets"] for rule in ruleset["rules"]
            if rule["type"] == "required_status_checks"
            for item in rule["parameters"]["required_status_checks"]]


def answer(github, method, path, body=None, fine=(200,)):
    status, data = github.call(method, path, body)
    if status not in fine:
        raise Trouble("github", f"{method} {path}: HTTP {status} {data}")
    return status, data


def github_problems(github, root, version, sha):
    problems = []
    _, main = answer(github, "GET", "/git/ref/heads/main")
    if main["object"]["sha"] != sha:
        problems.append("MAIN: it moved after this run started. Start again, so that the newest commit ships.")
    status, _ = answer(github, "GET", f"/git/ref/tags/v{version}", fine=(200, 404))
    if status == 200:
        problems.append(f"TAG: v{version} is there already, and tags do not move. Use the next version.")
    runs, page = [], 1
    while True:
        _, data = answer(github, "GET", f"/commits/{sha}/check-runs?per_page=100&page={page}")
        runs += data["check_runs"]
        if len(runs) >= data["total_count"] or not data["check_runs"]:
            break
        page += 1
    return problems + check_run_problems(runs, required_checks(root))


def publish(github, version, sha, notes):
    """One request makes the tag and the release. Then GitHub is asked again."""
    tag = f"v{version}"
    answer(github, "POST", "/releases",
           {"tag_name": tag, "target_commitish": sha, "name": tag, "body": notes}, fine=(201,))
    _, ref = answer(github, "GET", f"/git/ref/tags/{tag}")
    _, release = answer(github, "GET", f"/releases/tags/{tag}")
    if ref["object"]["sha"] != sha or release["draft"] or release["body"].strip() != notes.strip():
        raise Trouble("github", f"{tag} is on GitHub, but it is not what we asked for. Look at it now.")
    return release["html_url"]


def say(text):
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
            summary.write(text + "\n")


def main(arguments, root=ROOT):
    if len(arguments) != 2 or arguments[0] not in ("check", "publish"):
        print(__doc__)
        return 2
    mode, version = arguments
    if not VERSION.fullmatch(version):
        say("STOPPED. VERSION: write three numbers, such as 0.1.0, without a v.")
        return 1
    missing = [name for name in ("GITHUB_REPOSITORY", "GITHUB_TOKEN", "GITHUB_SHA") if not os.environ.get(name)]
    if missing:
        say(f"STOPPED. OUR WORKFLOW: {', '.join(missing)} is not set.")
        return 1
    sha = os.environ["GITHUB_SHA"]
    github = GitHub(os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"])
    notes, problems = notes_of((root / "CHANGELOG.md").read_text(encoding="utf-8"), version)
    problems += evidence_problems(root, version)
    try:
        problems += github_problems(github, root, version, sha)
        if problems:
            say(f"STOPPED. {version} is not ready, and nothing was changed:\n")
            for problem in problems:
                say(f"- {problem}")
            return 1
        who = os.environ.get("GITHUB_ACTOR", "unknown")
        say(f"{version} is ready. Commit {sha}, started by {who}. The notes:\n\n{notes}\n")
        if mode == "publish":
            say(f"Released: {publish(github, version, sha, notes)}")
    except Trouble as trouble:
        say(f"STOPPED. GITHUB: no good answer. Look at the releases page before you start again.\n\n{trouble.detail}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
