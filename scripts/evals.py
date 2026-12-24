#!/usr/bin/env python3
"""Run the evals of every plugin once, and write the record that a release needs.

  python3 scripts/evals.py 0.1.0         ask first
  python3 scripts/evals.py 0.1.0 --yes   do not ask, for .github/workflows/evals.yml

It starts Claude many times on your own account, so it says how many and asks first. Each case runs
with the plugin and without it. A run that broke is not a score: then no record is written.
The settings are in config/plugins.json. Standard library only.
"""

import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# What a broken run says, and what to do about it.
CAUSES = [
    (r"auth|signed in|log ?in", "YOUR ACCOUNT: Claude Code is not signed in", "On your computer, run: claude, then /login. On GitHub, run scripts/setup-evals.sh once. Then start again."),
    (r"credential store", "THIS COMPUTER: the sandbox cannot hide the saved sign-ins of another program, such as Docker",
     "Nothing is broken. Run the evals on GitHub instead: docs/releases.md says how."),
    (r"sandbox|confine", "THIS COMPUTER: the sandbox tools are installed, but the sandbox does not start",
     "Run the evals on GitHub instead: docs/releases.md says how. "
     "Or look up the error: https://code.claude.com/docs/en/sandbox-troubleshooting"),
    (r"limit|quota|429|overloaded", "YOUR LIMIT: Claude answered that there were too many requests",
     "Wait until the limit starts again, then start again."),
]


def cause_of(text):
    for pattern, where, what in CAUSES:
        if re.search(pattern, text, flags=re.I):
            return where, what
    return "THE EVAL: a run broke for a reason that we did not expect", "Open an issue with the text below."


def broken_runs(result):
    """The errors of runs and of judges. The tool gives these a score of 0, which would look like a result."""
    errors = []
    for case in result["cases"]:
        for runs in case["arms"].values():
            for run in runs:
                if run.get("error"):
                    errors.append(f"{case['name']}: {run['error']}")
                errors += [f"{case['name']}: {grader['explanation']}" for grader in run["graders"]
                           if str(grader.get("explanation", "")).startswith("grader threw")]
    return errors


def run_url():
    """The page of the GitHub run that made the record, so that anyone can check it."""
    parts = [os.environ.get(name) for name in ("GITHUB_SERVER_URL", "GITHUB_REPOSITORY", "GITHUB_RUN_ID")]
    return "{}/{}/actions/runs/{}".format(*parts) if all(parts) else None


def summary_of(result, runs_each, judge):
    """The part of the result that goes into the repo: no paths and no text from the runs."""
    plugin = result["suite"]["plugins"][0]
    cases = []
    for case in result["cases"]:
        if set(case["arms"]) != {"with", "without"} or any(len(runs) != runs_each for runs in case["arms"].values()):
            raise ValueError(f"{case['name']} did not run {runs_each} times with the plugin and without it")
        cases.append({"name": case["name"], "score_with": round(case["aggregates"]["score"], 3),
                      "score_without": round(case["aggregates"]["scoreWithout"], 3)})
    if not cases:
        raise ValueError("there were no cases")
    mean = lambda key: round(sum(case[key] for case in cases) / len(cases), 3)
    return {"plugin": plugin["name"], "version": plugin["version"], "date": result["startedAt"][:10],
            "model": result["suite"]["modelOverride"], "judge_model": judge, "claude_code_version": result["claudeVersion"],
            "run": run_url(), "runs_each": runs_each, "score_with": mean("score_with"), "score_without": mean("score_without"),
            "cases": cases}


def stop(where, what, detail=""):
    print(f"\nSTOPPED. {where}.\nWhat to do: {what}\nNo record was written.")
    if detail:
        print(f"\n{detail}")
    return 1


def main(arguments, root=ROOT, ask=input):
    agreed = "--yes" in arguments
    arguments = [argument for argument in arguments if argument != "--yes"]
    if len(arguments) != 1 or not re.fullmatch(r"\d+\.\d+\.\d+", arguments[0]):
        print(__doc__)
        return 2
    version = arguments[0]
    config = json.loads((root / "config" / "plugins.json").read_text(encoding="utf-8"))["evals"]
    plugins = sorted(path.parent.parent for path in root.glob("plugins/*/.claude-plugin/plugin.json"))
    if not shutil.which("claude"):
        return stop("THIS COMPUTER: the command claude is not here", "Install Claude Code, then start again.")
    if sys.platform.startswith("linux"):
        missing = [name for name, tool in (("bubblewrap", "bwrap"), ("socat", "socat")) if not shutil.which(tool)]
        if missing:
            return stop(f"THIS COMPUTER: {' and '.join(missing)} is missing, and the evals need a sandbox",
                        f"Run: sudo apt install {' '.join(missing)}. Then start again.")
    count = sum(len(list(plugin.glob("evals/*/prompt.md"))) for plugin in plugins) * config["runs"] * 2
    print(f"This starts Claude ({config['model']}) {count} times on your account, half with the plugin and half without.\n"
          f"A stronger model ({config['judge_model']}) grades the answers that code cannot check.\n"
          f"It stops by itself at about {config['max_cost_usd']} US dollars of use for each plugin. "
          f"It writes one file: docs/releases/{version}.json")
    if os.environ.get("ANTHROPIC_API_KEY"):
        if agreed:
            return stop("YOUR ACCOUNT: ANTHROPIC_API_KEY is set, so the runs would cost real money", "Remove it, then start again.")
        print("CAREFUL: ANTHROPIC_API_KEY is set, so these runs cost real money, not the limit of your plan.")
    reply = "yes" if agreed else ""
    for _ in range(3):
        if reply:
            break
        reply = ask("Go on? Type yes: ").strip().lower()
    if reply != "yes":
        return stop("YOU: the answer was not yes", "Nothing was started. Start again when you want.")

    records = []
    for plugin in plugins:
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "result.json"
            print(f"\n{plugin.name}: running. This can take many minutes.", flush=True)
            try:
                done = subprocess.run(
                    ["claude", "plugin", "eval", str(plugin), "--model", config["model"],
                     "--judge-model", config["judge_model"], "--runs", str(config["runs"]),
                     "--concurrency", str(config["concurrency"]), "--max-cost-usd", str(config["max_cost_usd"]),
                     "--allow-tools", *config["allow_tools"], "--trust-plugin", "--no-publish", "--threshold", "0",
                     "--json", str(file), "--output-dir", str(Path(folder) / "out")],
                    cwd=folder, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                    timeout=config["timeout_minutes"] * 60)
            except subprocess.TimeoutExpired:
                return stop(f"THE EVAL: {plugin.name} took more than {config['timeout_minutes']} minutes", "Start again.")
            if not file.is_file():
                text = (done.stdout + done.stderr)[-1500:]
                return stop(*cause_of(text), text)
            result = json.loads(file.read_text(encoding="utf-8"))
        errors = broken_runs(result)
        if errors:
            return stop(*cause_of(errors[0]), f"{len(errors)} problems. The first one: {errors[0][:600]}")
        if result.get("partialReason") == "auth_failed":
            return stop(*CAUSES[0][1:])
        if result.get("partial"):
            return stop("YOUR LIMIT: the cost ceiling was reached", "Raise max_cost_usd in config/plugins.json, or stop here.")
        try:
            records.append(summary_of(result, config["runs"], config["judge_model"]))
        except (KeyError, TypeError, ValueError, IndexError) as error:
            return stop("THE EVAL: the result is not complete", "Open an issue with the text below.", repr(error))

    text = json.dumps({"evals": records}, indent=2) + "\n"
    target = root / "docs" / "releases" / f"{version}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    print(f"\nDone. The record is in docs/releases/{version}.json:\n\n{text}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (KeyboardInterrupt, EOFError):
        sys.exit(stop("YOU: stopped by hand", "Start again when you want."))
