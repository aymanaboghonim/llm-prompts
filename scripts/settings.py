#!/usr/bin/env python3
"""Keep the GitHub settings of this repo equal to config/repo-settings.json.

  python3 scripts/settings.py plan    show what would change, change nothing
  python3 scripts/settings.py check   fail if GitHub differs from the file
  python3 scripts/settings.py apply   change GitHub, then read it again to prove it

A dangerous value in the file, such as a new name or no protection for main, stops every
mode before anything is sent. It needs GITHUB_REPOSITORY and GITHUB_TOKEN. It never deletes a ruleset: one that is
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
# Only these can change from the file. A new name, private, or archived is never done by a script.
ALLOWED = {
    "description", "homepage", "default_branch", "is_template", "has_issues", "has_wiki", "has_projects",
    "has_discussions", "allow_squash_merge", "allow_merge_commit", "allow_rebase_merge", "allow_auto_merge",
    "allow_update_branch", "delete_branch_on_merge", "squash_merge_commit_title", "squash_merge_commit_message",
    "pull_request_creation_policy", "security_and_analysis"}
NEEDED_RULES = {"deletion", "non_fast_forward", "pull_request", "required_status_checks"}
UNREADABLE = "(this token cannot read it)"
MISSING = "(not there)"

# Every failure names one place to look and one thing to do. Nobody has to guess.
CAUSES = {
    "token-missing": ("THE TOKEN: it is not there",
                      "Run scripts/setup-token.sh."),
    "token-refused": ("THE TOKEN: GitHub refuses it. It ended, or somebody deleted it",
                      "Run scripts/setup-token.sh to make a new one. The settings themselves are not the problem."),
    "token-permission": ("THE TOKEN: it works, but a permission or this repo is missing from it",
                         "Run scripts/setup-token.sh, and keep Administration and Contents as read and write."),
    "token-ends-soon": ("THE TOKEN: it still works, but it ends soon",
                        "Run scripts/setup-token.sh before that day. Nothing is broken yet."),
    "github-down": ("GITHUB OR THE NETWORK: no good answer",
                    "Not our problem. Look at https://www.githubstatus.com and run the workflow again later."),
    "github-limit": ("GITHUB: too many requests in a short time",
                     "Wait an hour and run the workflow again."),
    "file-refused": ("OUR FILE: GitHub does not accept a value in config/repo-settings.json",
                     "Read the answer of GitHub below, and fix the file in a pull request."),
    "file-dangerous": ("OUR FILE: it asks for something dangerous, so nothing was sent",
                       "Fix config/repo-settings.json in a pull request. If the change is really wanted, do it by hand."),
    "settings-differ": ("THE SETTINGS: GitHub is not equal to the file, and the token is fine",
                        "If the change on GitHub is wanted, put it in the file. If not, start the workflow with 'apply'. "
                        "Two things are for a person: remove an extra ruleset, and change the rules of the environment."),
    "script": ("OUR SCRIPT: an error that we did not expect",
               "Open an issue with the text below."),
}


class Trouble(Exception):
    def __init__(self, cause, detail=""):
        super().__init__(detail)
        self.cause, self.detail = cause, detail


def cause_of(status, limited=False):
    """Which kind of problem an HTTP answer means, or None when it is not a problem."""
    if status < 400:
        return None
    if status == 401:
        return "token-refused"
    if status == 429 or (status == 403 and limited):
        return "github-limit"
    if status in (403, 404):
        return "token-permission"
    return "github-down" if status >= 500 else "file-refused"


class GitHub:
    """A very small client. Every request has a time limit."""

    def __init__(self, repo, token):
        self.base = f"{os.environ.get('GITHUB_API_URL', 'https://api.github.com')}/repos/{repo}"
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
            answer = error.read().decode(errors="replace")[:300]
            limited = error.headers.get("x-ratelimit-remaining") == "0" or "retry-after" in error.headers
            cause = cause_of(error.code, limited)
            if cause in ("token-refused", "github-limit", "github-down"):
                raise Trouble(cause, f"{method} {path or '/'}: HTTP {error.code} {answer}") from None
            return error.code, answer
        except OSError as error:  # no connection, or no answer in time
            raise Trouble("github-down", f"{method} {path or '/'}: {error}") from None


def dangers(want):
    """What the file must never ask for, even when a pull request with it was merged by mistake."""
    found = [f"repo.{key} is not a setting that the script may change" for key in want["repo"] if key not in ALLOWED]
    for status in want["repo"].get("security_and_analysis", {}).items():
        if status[1].get("status") != "enabled":
            found.append(f"{status[0]} must stay enabled")
    found += [f"{name} must stay on" for name, on in want["switches"].items() if not on]
    if want["actions_workflow"] != {"default_workflow_permissions": "read", "can_approve_pull_request_reviews": False}:
        found.append("the normal token of a workflow must stay read only")
    for rule in want["rulesets"]:
        if rule.get("bypass_actors") != []:
            found.append(f"the ruleset '{rule['name']}' must have no bypass")
    protects = [rule for rule in want["rulesets"]
                if rule["target"] == "branch" and rule["enforcement"] == "active"
                and "~DEFAULT_BRANCH" in rule["conditions"]["ref_name"]["include"]
                and not rule["conditions"]["ref_name"]["exclude"]
                and NEEDED_RULES <= {item["type"] for item in rule["rules"]}]
    if not protects:
        found.append("no active ruleset protects main")
    return found


def read_environment(github, want):
    """Who can use the settings token. GitHub does not document the bypass field, so it may be absent."""
    path = f"/environments/{want['name']}"
    status, body = github.call("GET", path)
    listed_status, listed = github.call("GET", f"{path}/deployment-branch-policies?per_page=100")
    if status != 200 or listed_status != 200:
        return {"branches": UNREADABLE, "admins_can_bypass": UNREADABLE}
    return {"branches": sorted(item["name"] for item in listed["branch_policies"]),
            "admins_can_bypass": body.get("can_admins_bypass", want["admins_can_bypass"])}


def read(github, want):
    """The settings on GitHub now, in the same shape as the file."""
    status, repo = github.call("GET")
    if status != 200:
        raise Trouble(cause_of(status), f"Reading the repo: HTTP {status} {repo}")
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
    now["environment"] = read_environment(github, want["environment"])
    status, body = github.call("GET", "/actions/permissions/workflow")
    now["actions_workflow"] = {
        key: body.get(key, UNREADABLE) if status == 200 else UNREADABLE
        for key in want["actions_workflow"]}
    status, listed = github.call("GET", "/rulesets?includes_parents=false&per_page=100")
    if status != 200:
        raise Trouble(cause_of(status), f"Reading the rulesets: HTTP {status} {listed}")
    for item in listed:
        status, full = github.call("GET", f"/rulesets/{item['id']}")
        if status != 200:
            raise Trouble(cause_of(status), f"Reading the ruleset {item['name']}: HTTP {status} {full}")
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
    rows += [(f"environment.{key}", now["environment"][key], want["environment"][key])
             for key in ("branches", "admins_can_bypass") if differs(want["environment"][key], now["environment"][key])]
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


def apply(github, want, now, rows, sent):
    """Send only what differs. Each request and its answer goes into the list `sent`."""
    changed = {name for name, _, _ in rows}

    def send(method, path, body=None):
        status, answer = github.call(method, path, body)
        sent.append({"request": f"{method} {path or '/'}", "status": status})
        if status not in (200, 201, 202, 204):
            sent[-1]["error"] = answer
            raise Trouble(cause_of(status), f"{method} {path or '/'}: HTTP {status} {answer}")

    repo = {key: value for key, value in want["repo"].items() if f"repo.{key}" in changed}
    if repo:
        send("PATCH", "", repo)
    if "topics" in changed:
        send("PUT", "/topics", {"names": want["topics"]})
    for name, on in want["switches"].items():
        if f"switches.{name}" in changed:
            send("PUT" if on else "DELETE", f"/{name}")
    if any(name.startswith("actions_workflow.") for name in changed):
        send("PUT", "/actions/permissions/workflow", want["actions_workflow"])
    for rule in want["rulesets"]:
        name = f"ruleset.{rule['name']}"
        if any(row == name or row.startswith(name + ".") for row in changed):
            have = now["rulesets"].get(rule["name"])
            send("PUT" if have else "POST", f"/rulesets/{have['id']}" if have else "/rulesets", rule)


def days_left(ends, today):
    """Days until the token stops working. GitHub sends a date such as 2027-06-22 10:00:00 UTC."""
    return (datetime.date.fromisoformat(ends[:10]) - today).days if ends else None


def cell(value, limit=160):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    text = text.replace("|", "\\|").replace("\n", " ")
    return text if len(text) <= limit else text[:limit - 3] + "..."


def summary(mode, rows, sent, left, cause, detail):
    lines = [f"## Repo settings: {mode}", ""]
    if cause:
        lines += [f"- Where is the problem: **{CAUSES[cause][0]}**", f"- What to do: {CAUSES[cause][1]}"]
    else:
        lines.append("- No problem found")
    if detail:
        lines.append(f"- Details: {cell(detail, 600)}")
    lines += [f"- Who: {os.environ.get('GITHUB_ACTOR', 'local run')}, "
              f"event: {os.environ.get('GITHUB_EVENT_NAME', 'none')}",
              f"- Commit: {os.environ.get('GITHUB_SHA', 'local')}"]
    if left is not None:
        lines.append(f"- The token ends in {left} days")
    if rows:
        lines += ["", "| Setting | On GitHub before | In the file |", "| :-- | :-- | :-- |"]
        lines += [f"| {cell(name)} | {cell(have)} | {cell(want)} |" for name, have, want in rows]
    if sent:
        lines += ["", "| Request | Answer |", "| :-- | :-- |"]
        lines += [f"| {item['request']} | {item['status']} {cell(item.get('error', ''))} |" for item in sent]
    return "\n".join(lines) + "\n"


def run(mode, github, want, today):
    """Return (exit code, record). The record holds the full state before and after."""
    now, after, rows, sent, cause, detail = None, None, [], [], None, ""
    try:
        if dangers(want):
            raise Trouble("file-dangerous", "; ".join(dangers(want)))
        now = after = read(github, want)
        rows = compare(want, now)
        if mode == "apply" and rows:
            apply(github, want, now, rows, sent)
            after = read(github, want)
        left_over = compare(want, after)
        if mode == "plan":
            detail = f"{len(rows)} settings differ or cannot be read. Nothing was changed."
        elif left_over:
            unreadable = [name for name, have, _ in left_over if UNREADABLE in json.dumps(have)]
            cause = "token-permission" if unreadable else "settings-differ"
            detail = ", ".join(unreadable or [name for name, _, _ in left_over])
    except Trouble as trouble:
        cause, detail = trouble.cause, trouble.detail
    except Exception as error:  # still write the record, then fail
        cause, detail = "script", f"{type(error).__name__}: {error}"
    left = days_left(github.token_ends, today)
    if not cause and mode != "plan" and left is not None and left < want["token"]["warn_days"]:
        cause = "token-ends-soon"
    return (1 if cause else 0), {
        "mode": mode, "cause": cause, "detail": detail, "before": now, "after": after, "requests": sent,
        "text": summary(mode, rows, sent, left, cause, detail)}


def main(argv):
    if len(argv) != 1 or argv[0] not in ("plan", "check", "apply"):
        print(__doc__)
        return 2
    repo, token = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_TOKEN")
    if not repo:
        print("GITHUB_REPOSITORY is not set, for example: owner/name")
        return 2
    want = json.loads(FILE.read_text(encoding="utf-8"))
    today = datetime.datetime.now(datetime.timezone.utc).date()
    if token:
        code, record = run(argv[0], GitHub(repo, token), want, today)
    else:
        code, record = 1, {"cause": "token-missing", "text": summary(argv[0], [], [], None, "token-missing", "")}
    text = record.pop("text")
    print(text)
    if code and os.environ.get("GITHUB_ACTIONS"):  # shows the cause at the top of the run
        print(f"::error title={CAUSES[record['cause']][0]}::{CAUSES[record['cause']][1]}")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as out:
            out.write(text)
    if os.environ.get("SETTINGS_RECORD"):
        Path(os.environ["SETTINGS_RECORD"]).write_text(json.dumps(record, indent=2), encoding="utf-8")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
