#!/usr/bin/env python3
"""Keep the GitHub settings of this repo equal to config/repo-settings.json.

  python3 scripts/settings.py plan    show what would change, change nothing
  python3 scripts/settings.py check   fail if GitHub differs from the file
  python3 scripts/settings.py apply   change GitHub, then read it again to prove it

It needs GITHUB_REPOSITORY and GITHUB_TOKEN. It never deletes a ruleset: one that is
not in the file is reported, and a person decides. Standard library only.
"""

import datetime
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILE = ROOT / "config" / "repo-settings.json"
UNREADABLE = "(this token cannot read it)"
MISSING = "(not there)"


class GitHub:
    """A very small client. Every request has a time limit."""

    def __init__(self, repo, token):
        self.base = f"https://api.github.com/repos/{repo}"
        self.token = token
        self.token_ends = None

    def call(self, method, path="", body=None):
        request = urllib.request.Request(
            self.base + path, method=method,
            data=None if body is None else json.dumps(body).encode(),
            headers={"Authorization": f"Bearer {self.token}",
                     "Accept": "application/vnd.github+json",
                     "X-GitHub-Api-Version": "2022-11-28",
                     "User-Agent": "repo-settings"})
        try:
            with urllib.request.urlopen(request, timeout=30) as answer:
                self.token_ends = answer.headers.get(
                    "github-authentication-token-expiration", self.token_ends)
                text = answer.read()
                return answer.status, json.loads(text) if text else None
        except urllib.error.HTTPError as error:
            return error.code, error.read().decode(errors="replace")[:300]


def read(github, want):
    """The settings on GitHub now, in the same shape as the file."""
    status, repo = github.call("GET")
    if status != 200:
        raise SystemExit(f"Cannot read the repo: HTTP {status} {repo}")
    now = {"repo": {key: repo.get(key, UNREADABLE) for key in want["repo"]},
           "topics": sorted(repo.get("topics", [])), "switches": {}, "rulesets": {}}
    for name in want["switches"]:
        status, body = github.call("GET", f"/{name}")
        if status == 200 and isinstance(body, dict):
            now["switches"][name] = body.get("enabled", UNREADABLE)
        elif name == "vulnerability-alerts" and status in (204, 404):
            now["switches"][name] = status == 204
        else:
            now["switches"][name] = UNREADABLE
    status, body = github.call("GET", "/actions/permissions/workflow")
    now["actions_workflow"] = {
        key: body.get(key, UNREADABLE) if status == 200 else UNREADABLE
        for key in want["actions_workflow"]}
    status, listed = github.call("GET", "/rulesets?includes_parents=false&per_page=100")
    if status != 200:
        raise SystemExit(f"Cannot read the rulesets: HTTP {status} {listed}")
    for item in listed:
        status, full = github.call("GET", f"/rulesets/{item['id']}")
        if status != 200:
            raise SystemExit(f"Cannot read the ruleset {item['name']}: HTTP {status} {full}")
        full.setdefault("bypass_actors", UNREADABLE)
        now["rulesets"][full["name"]] = full
    return now


def differs(want, have):
    """True when GitHub does not have what the file asks for.

    GitHub may add fields of its own to an object, and those are fine.
    A list must match item by item: an extra rule or an extra bypass is a change.
    """
    if isinstance(want, dict) and isinstance(have, dict):
        return any(differs(value, have.get(key, MISSING)) for key, value in want.items())
    if isinstance(want, list) and isinstance(have, list):
        if len(want) != len(have):
            return True
        order = lambda item: (str(item.get("type") or item.get("context"))
                              if isinstance(item, dict) else str(item))
        return any(differs(a, b) for a, b in zip(sorted(want, key=order), sorted(have, key=order)))
    return want != have


def compare(want, now):
    """A list of (setting, on GitHub, in the file) for everything that differs."""
    rows = []
    for part in ("repo", "switches", "actions_workflow"):
        rows += [(f"{part}.{key}", now[part][key], value)
                 for key, value in want[part].items() if differs(value, now[part][key])]
    if sorted(want["topics"]) != now["topics"]:
        rows.append(("topics", now["topics"], sorted(want["topics"])))
    names = {rule["name"] for rule in want["rulesets"]}
    for rule in want["rulesets"]:
        have = now["rulesets"].get(rule["name"], MISSING)
        if have == MISSING:
            rows.append((f"ruleset.{rule['name']}", MISSING, rule))
        else:
            rows += [(f"ruleset.{rule['name']}.{key}", have.get(key, MISSING), value)
                     for key, value in rule.items() if differs(value, have.get(key, MISSING))]
    rows += [(f"ruleset.{name}", "on GitHub", MISSING)
             for name in now["rulesets"] if name not in names]
    return rows


def apply(github, want, now, rows):
    """Send only what differs. Return the list of requests and their answers."""
    changed, sent = {name for name, _, _ in rows}, []

    def send(method, path, body=None):
        status, answer = github.call(method, path, body)
        sent.append({"request": f"{method} {path or '/'}", "status": status})
        if status not in (200, 201, 202, 204):
            sent[-1]["error"] = answer
            return False
        return True

    repo = {key: value for key, value in want["repo"].items() if f"repo.{key}" in changed}
    if repo and not send("PATCH", "", repo):
        return sent
    if "topics" in changed and not send("PUT", "/topics", {"names": want["topics"]}):
        return sent
    for name, on in want["switches"].items():
        if f"switches.{name}" in changed and not send("PUT" if on else "DELETE", f"/{name}"):
            return sent
    if any(name.startswith("actions_workflow.") for name in changed):
        if not send("PUT", "/actions/permissions/workflow", want["actions_workflow"]):
            return sent
    for rule in want["rulesets"]:
        name = f"ruleset.{rule['name']}"
        if any(row == name or row.startswith(name + ".") for row in changed):
            have = now["rulesets"].get(rule["name"])
            path = f"/rulesets/{have['id']}" if have else "/rulesets"
            if not send("PUT" if have else "POST", path, rule):
                return sent
    return sent


def days_left(ends, today):
    """Days until the token stops working. GitHub sends a date such as 2027-06-22 10:00:00 UTC."""
    return (datetime.date.fromisoformat(ends[:10]) - today).days if ends else None


def cell(value):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    text = text.replace("|", "\\|").replace("\n", " ")
    return text if len(text) <= 160 else text[:157] + "..."


def summary(mode, rows, sent, left, result):
    lines = [f"## Repo settings: {mode}", "",
             f"- Result: **{result}**",
             f"- Who: {os.environ.get('GITHUB_ACTOR', 'local run')}, "
             f"event: {os.environ.get('GITHUB_EVENT_NAME', 'none')}",
             f"- Commit: {os.environ.get('GITHUB_SHA', 'local')}"]
    if left is not None:
        lines.append(f"- The token stops working in {left} days")
    if rows:
        lines += ["", "| Setting | On GitHub before | In the file |", "| :-- | :-- | :-- |"]
        lines += [f"| {cell(name)} | {cell(have)} | {cell(want)} |" for name, have, want in rows]
    if sent:
        lines += ["", "| Request | Answer |", "| :-- | :-- |"]
        lines += [f"| {item['request']} | {item['status']} {cell(item.get('error', ''))} |" for item in sent]
    return "\n".join(lines) + "\n"


def run(mode, github, want, today):
    """Return (exit code, record). The record holds the full state before and after."""
    now = read(github, want)
    rows, sent, after = compare(want, now), [], now
    if mode == "apply" and rows:
        sent = apply(github, want, now, rows)
        after = read(github, want)
    left_over = compare(want, after) if mode == "apply" else rows
    left = days_left(github.token_ends, today)
    if mode == "plan":
        code, result = 0, f"{len(rows)} settings differ or cannot be read. Nothing was changed"
    elif left_over:
        code, result = 1, "GitHub is NOT equal to the file: " + ", ".join(row[0] for row in left_over)
    elif left is not None and left < want["token"]["warn_days"]:
        code, result = 1, f"settings are fine, but the token ends in {left} days: run scripts/setup-token.sh"
    else:
        code, result = 0, "GitHub is equal to the file"
    return code, {"mode": mode, "result": result, "before": now, "after": after, "requests": sent,
                  "text": summary(mode, rows, sent, left, result)}


def main(argv):
    if len(argv) != 1 or argv[0] not in ("plan", "check", "apply"):
        print(__doc__)
        return 2
    repo, token = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_TOKEN")
    if not repo or not token:
        print("GITHUB_REPOSITORY or the token is missing. The owner runs scripts/setup-token.sh once.")
        return 1
    want = json.loads(FILE.read_text(encoding="utf-8"))
    today = datetime.datetime.now(datetime.timezone.utc).date()
    code, record = run(argv[0], GitHub(repo, token), want, today)
    text = record.pop("text")
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as out:
            out.write(text)
    if os.environ.get("SETTINGS_RECORD"):
        Path(os.environ["SETTINGS_RECORD"]).write_text(json.dumps(record, indent=2), encoding="utf-8")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
