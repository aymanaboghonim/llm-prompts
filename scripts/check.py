#!/usr/bin/env python3
"""Quality gates for this repo. Standard library only, so it runs anywhere.

  python3 scripts/check.py files   check the files in the repo
  python3 scripts/check.py pr      check a pull request (reads the GitHub event file)
  python3 scripts/check.py danger BASE HEAD   which changes between two commits need a warning

Each check returns a list of problems. Any problem makes the command fail.
"""

import fnmatch
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATUSES = ("Code", "Rule", "Planned")


def load_config(root=ROOT):
    return json.loads((root / "config" / "gates.json").read_text(encoding="utf-8"))


def tracked_files(root):
    """Files git knows about, plus new files that are not ignored."""
    out = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=root, capture_output=True, text=True, check=True, timeout=30,
    ).stdout
    return [root / name for name in out.split("\0") if name and (root / name).is_file()]


# --- checks on files -------------------------------------------------------

def check_json(root, files):
    problems = []
    for path in files:
        if path.suffix == ".json":
            try:
                json.loads(path.read_text(encoding="utf-8"))
            except ValueError as error:
                problems.append(f"{path.relative_to(root)}: not valid JSON ({error})")
    return problems


def check_links(root, files):
    """Every relative link in a Markdown file must point to a file that exists."""
    problems = []
    for path in files:
        if path.suffix != ".md":
            continue
        text = re.sub(r"```.*?```", "", path.read_text(encoding="utf-8"), flags=re.S)
        for target in re.findall(r"\]\(([^)\s]+)\)", text):
            if re.match(r"[a-z]+:|#", target):
                continue
            if not (path.parent / target.split("#")[0]).exists():
                problems.append(f"{path.relative_to(root)}: broken link to {target}")
    return problems


def check_workflows(root, config):
    """Actions pinned to a full commit, least permissions, a real time limit."""
    problems = []
    folder = root / ".github" / "workflows"
    for path in sorted([*folder.glob("*.yml"), *folder.glob("*.yaml")]):
        name, text = path.relative_to(root), path.read_text(encoding="utf-8")
        for used in re.findall(r"^\s*(?:-\s*)?uses:\s*([^\s#]+)", text, flags=re.M):
            if not used.startswith("./") and not re.search(r"@[0-9a-f]{40}$", used):
                problems.append(f"{name}: {used} is not pinned to a full commit")
        if not re.search(r"^permissions:", text, flags=re.M):
            problems.append(f"{name}: no top-level permissions")
        if re.search(r"permissions:\s*write-all", text):
            problems.append(f"{name}: write-all permissions are not allowed")
        if re.search(r"\bpull_request_target\b", text):
            problems.append(f"{name}: pull_request_target is not allowed")
        for job, body in jobs(text):
            limit = re.search(r"^    timeout-minutes:\s*(\d+)", body, flags=re.M)
            if not limit:
                problems.append(f"{name}: job {job} has no timeout-minutes")
            elif int(limit[1]) > config.get("job_timeout_exceptions", {}).get(path.name, config["job_timeout_max_minutes"]):
                problems.append(f"{name}: job {job} has a time limit that is too long")
    return problems


def jobs(text):
    """Split a workflow into (job name, job text). Expects two-space indents."""
    parts = re.split(r"^jobs:\s*$", text, maxsplit=1, flags=re.M)
    if len(parts) < 2:
        return []
    found = re.split(r"^  ([\w-]+):\s*$", parts[1], flags=re.M)
    return list(zip(found[1::2], found[2::2]))


def check_pitfalls(root, config):
    """Each mistake has a guard, and a guard that says it is code must exist."""
    path = root / config["pitfalls_file"]
    if not path.exists():
        return [f"{config['pitfalls_file']}: missing"]
    problems, seen = [], set()
    for line in path.read_text(encoding="utf-8").splitlines():
        if not re.match(r"\|\s*P-", line):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) != 6:
            problems.append(f"{path.name}: {cells[0]} has {len(cells)} columns, not 6")
            continue
        key, _, why, guard, status, count = cells
        if key in seen:
            problems.append(f"{path.name}: {key} is there twice")
        seen.add(key)
        if not why or not guard:
            problems.append(f"{path.name}: {key} has no cause or no guard")
        if not status.startswith(STATUSES):
            problems.append(f"{path.name}: {key} status must start with {', '.join(STATUSES)}")
        if status.startswith("Code"):
            files = re.findall(r"`([^`]+)`", status)
            if not files:
                problems.append(f"{path.name}: {key} says Code but names no file")
            problems += [f"{path.name}: {key} names {f}, which does not exist"
                         for f in files if not (root / f).exists()]
        if not count.isdigit():
            problems.append(f"{path.name}: {key} count is not a number")
    return problems or ([] if seen else [f"{path.name}: no rows found"])


def check_architecture(root, config):
    """Every plugin and every workflow is in a picture. The arrows are for a person to check."""
    path = root / config["architecture_file"]
    if not path.exists():
        return [f"{config['architecture_file']}: missing"]
    pictures = "\n".join(re.findall(r"```mermaid\n(.*?)```", path.read_text(encoding="utf-8"), flags=re.S))
    shown = set(re.findall(r"<b>([^<]+)</b>", pictures))
    folder = root / ".github" / "workflows"
    real = [p.parent.parent.name for p in (root / "plugins").glob("*/.claude-plugin/plugin.json")]
    real += [p.name for p in [*folder.glob("*.yml"), *folder.glob("*.yaml")]]
    return [f"{config['architecture_file']}: {name} is in no picture" for name in sorted(real) if name not in shown]


def check_files(root, config):
    files = tracked_files(root)
    return {
        "JSON files are valid": check_json(root, files),
        "Relative links work": check_links(root, files),
        "Workflows are safe": check_workflows(root, config),
        "Every pitfall has a guard": check_pitfalls(root, config),
        "The architecture page shows every part": check_architecture(root, config),
    }


# --- checks on a pull request ----------------------------------------------

def changes(base, head, root=ROOT):
    """The files between two commits. A workflow comes with its changed lines, because one line there can open a door."""
    diff = lambda *more: subprocess.run(["git", "diff", "--no-renames", *more], cwd=root, capture_output=True, text=True,
                                        check=True, timeout=30).stdout
    names = [name for name in diff("--name-only", "-z", f"{base}...{head}").split("\0") if name]
    return {name: re.findall(r"^[+-](?![+-]{2} )(.*)", diff("--unified=0", f"{base}...{head}", "--", name), flags=re.M)
            if name.startswith(".github/workflows/") else [] for name in names}


def danger(changed, config):
    """What can open the repo, use a key, or switch off the guard. A warning on every pull request is a warning that
    nobody reads, so everything else goes without one."""
    rules, found = config["dangerous"], []
    for name, lines in changed.items():
        if any(fnmatch.fnmatch(name, glob) for glob in rules["files"]):
            found.append(name)
        elif any(re.search(rules["workflow_lines"], line) for line in lines if not line.strip().startswith("#")):
            found.append(f"{name} (a key, a write permission or an environment)")
    return found


def check_pr(pull, config, changed=None):
    branch, title, body = pull["head"]["ref"], pull["title"], pull.get("body") or ""
    types = "|".join(config["branch_types"])
    is_bot = (pull["user"]["login"] == "dependabot[bot]"
              and branch.startswith(tuple(config["bot_branch_prefixes"])))
    results = {"Branch name": [], "Title": [], "Review card": [], "Dangerous changes": []}
    if is_bot:
        return results
    if not re.fullmatch(rf"({types})/[a-z0-9]+(-[a-z0-9]+)*", branch):
        results["Branch name"].append(f"use <type>/<short-name>, with a type from: {types}")
    if not re.match(rf"({types})(\([a-z0-9-]+\))?!?: \S", title):
        results["Title"].append(f"use <type>: <what changed>, with a type from: {types}")
    if len(title) > config["title_max_length"]:
        results["Title"].append(f"longer than {config['title_max_length']} characters")
    card = f"pr{pull['number']}-{pull['head']['sha'][:7]}"
    if not re.search(rf"^Review card: {card}\s*$", body, flags=re.M):
        results["Review card"].append(
            f"the description needs the line 'Review card: {card}'. "
            "The owner reviews this exact commit on the review page, so a new commit needs a new card")
    said = re.search(r"^Risk: (.+?)\s*$", body, flags=re.M)
    found = danger(changed or {}, config)
    if found and not (said and len(said[1]) >= 20):
        results["Dangerous changes"].append(
            f"{', '.join(found)}: this can open the repo, use a key, or switch off a guard. The description needs a line "
            "'Risk: <what can go wrong, in plain words>'")
    return results


# --- report ----------------------------------------------------------------

def report(results):
    lines = ["| Check | Result |", "| :-- | :-- |"]
    for name, problems in results.items():
        lines.append(f"| {name} | {'failed' if problems else 'passed'} |")
        print(f"{'FAIL' if problems else 'ok  '}  {name}")
        for problem in problems:
            print(f"      {problem}")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as out:
            out.write("\n".join(lines) + "\n\n")
    return 1 if any(results.values()) else 0


def main(argv):
    config = load_config()
    if argv == ["files"]:
        return report(check_files(ROOT, config))
    if argv == ["pr"]:
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
        pull = event["pull_request"]
        return report(check_pr(pull, config, changes(pull["base"]["sha"], pull["head"]["sha"])))
    if argv[:1] == ["danger"] and len(argv) == 3:  # for the review page: only these pull requests get a warning
        print("\n".join(danger(changes(*argv[1:]), config)))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
