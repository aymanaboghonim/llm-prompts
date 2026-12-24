#!/usr/bin/env python3
"""Stop a private name, such as a client or a secret project, before it becomes public.

  python3 scripts/private-names.py repo          files, file names, branch and new commits
                                                 (in CI also the title and text of the pull request)
  python3 scripts/private-names.py text < file   any text before you send it

The rule is public. The names are not: they live outside the repo, one name on each line, in
~/.config/agent-groundwork/private-names.txt, and for CI in the secret PRIVATE_NAMES.
A finding says where, and which line of the list. It never prints the name.
No list means stop. If you have no private names, make an empty file.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIST = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "agent-groundwork" / "private-names.txt"


def load_names():
    """The text of the list, or None when there is no list."""
    if os.environ.get("PRIVATE_NAMES"):
        return os.environ["PRIVATE_NAMES"]
    if os.environ.get("GITHUB_ACTIONS") or not LIST.exists():
        return None
    return LIST.read_text(encoding="utf-8")


def patterns(text):
    """(line number, pattern) for each name. 'Blue Fox' also finds blue-fox, blue_fox and BlueFox."""
    found = []
    for number, line in enumerate(text.splitlines(), 1):
        words = re.split(r"[\s_-]+", line.strip())
        if not line.strip() or line.strip().startswith("#"):
            continue
        body = r"[\s_-]*".join(re.escape(word) for word in words if word)
        if len("".join(words)) < 4:  # a very short name would be found inside normal words
            body = rf"(?<![^\W_]){body}(?![^\W_])"
        found.append((number, re.compile(body, re.I)))
    return found


def search(place, text, names):
    return [f"{place}{f', line {row}' if row else ''}: the name on line {number} of your list"
            for row, line in enumerate(text.splitlines(), 1 if "\n" in text else 0)
            for number, pattern in names if pattern.search(line)]


def git(root, *args):
    return subprocess.run(["git", *args], cwd=root, capture_output=True, check=True,
                          timeout=60).stdout.decode("utf-8", errors="replace")


def search_repo(root, names, base="origin/main", head="HEAD", branch=None):
    problems = []
    for number, name in enumerate(git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard").split("\0")):
        path = root / name
        if not name or not path.is_file():
            continue
        hits = search("x", name, names)
        problems += [f"a file name (file {number + 1} of git ls-files){hit[1:]}" for hit in hits]
        data = path.read_bytes()
        if b"\0" not in data[:8000]:
            place = f"file {number + 1} of git ls-files" if hits else name
            problems += search(place, data.decode("utf-8", errors="replace") + "\n", names)
    branch = branch or git(root, "rev-parse", "--abbrev-ref", "HEAD").strip()
    problems += search("the branch name", branch, names)
    try:
        commits = git(root, "rev-list", f"{base}..{head}").split()
    except subprocess.CalledProcessError:
        return problems + [f"the commits were not checked, because {base} is not here. Run: git fetch origin main"]
    for commit in commits:
        message = git(root, "log", "-1", "--format=%an %ae%n%B", commit)
        shown = git(root, "show", "--format=", "--unified=0", "-m", commit)
        added = [line for line in shown.splitlines()
                 if not line.startswith(("-", "diff --git ", "rename from ", "copy from "))]
        if search("x", "\n".join([message, *added]) + "\n", names):
            problems.append(f"commit {commit[:7]}: a private name in its message or its changes. "
                            "Rewrite the commit before you push, because a later fix leaves it in the history")
    return problems


def main(argv):
    if argv not in (["repo"], ["text"]):
        print(__doc__)
        return 2
    pull = None
    if argv == ["repo"] and os.environ.get("GITHUB_EVENT_NAME") == "pull_request":
        pull = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))["pull_request"]
        if pull["user"]["login"] == "dependabot[bot]":
            print("skipped  GitHub gives no secrets to Dependabot. The run on main checks this after the merge.")
            return 0
    text = load_names()
    if text is None:
        print("FAIL  Private names: there is no list, so nothing was checked.\n"
              "      The owner runs scripts/setup-private-names.sh once.\n"
              f"      If you have no private names: mkdir -p {LIST.parent} && touch {LIST}")
        return 1
    names = patterns(text)
    if argv == ["text"]:
        problems = search("the text", sys.stdin.read() + "\n", names)
    elif pull:
        problems = search_repo(ROOT, names, pull["base"]["sha"], pull["head"]["sha"], pull["head"]["ref"])
        problems += search("the pull request title", pull["title"], names)
        problems += search("the pull request text", (pull.get("body") or "") + "\n", names)
    else:
        problems = search_repo(ROOT, names)
    print(f"{'FAIL' if problems else 'ok  '}  Private names ({len(names)} on the list)")
    for problem in problems:
        print(f"      {problem}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
