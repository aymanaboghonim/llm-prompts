#!/usr/bin/env python3
"""Run the evals of every plugin once, and write the record that a release needs.

  python3 scripts/evals.py 0.1.0         ask first
  python3 scripts/evals.py 0.1.0 --yes   do not ask, for .github/workflows/evals.yml
  python3 scripts/evals.py 0.1.0 --smoke one run of one case: does the setup work at all?
  python3 scripts/evals.py 0.1.0 --look  each case once: a cheap look at the reasons, never a record
  python3 scripts/evals.py 0.1.0 --keep FOLDER   also keep the report, the result and what Claude did

Every start begins with the smoke test, and stops there when it fails.
It starts Claude many times on your own account, so it says how many and asks first. Each case runs
with the plugin and without it. A run that broke is not a score, and a red gate is not a release:
then no record is written.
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
    (r"shell did not start|bridge sockets", "THIS COMPUTER: the sandbox did not start, so Claude could not run any command",
     "The scores say nothing about the plugin. Look at work_folder in scripts/evals.py, and at "
     "https://code.claude.com/docs/en/sandbox-troubleshooting"),
    (r"shell cannot write", "THIS COMPUTER: the sandbox did not let Claude's commands write in the work folder",
     "The scores say nothing about the plugin. Look at TMPDIR in scripts/evals.py: "
     "https://github.com/anthropics/claude-code/issues/104631"),
    (r"credential store", "THIS COMPUTER: the sandbox cannot hide the saved sign-ins of another program, such as Docker",
     "Nothing is broken. Run the evals on GitHub instead: docs/releases.md says how."),
    (r"sandbox|confine", "THIS COMPUTER: the sandbox tools are installed, but the sandbox does not start",
     "Run the evals on GitHub instead: docs/releases.md says how. "
     "Or look up the error: https://code.claude.com/docs/en/sandbox-troubleshooting"),
    (r"limit|quota|429|overloaded", "YOUR LIMIT: Claude answered that there were too many requests",
     "Wait until the limit starts again, then start again."),
]


# After each command, the shell saves its folder in a file. This line in a trace means that no command could write.
READ_ONLY = re.compile(r"claude-eval-[^\s\"]*/cwd-[0-9a-f]+: Read-only file system")
NO_SHELL = "Sandbox is required but failed to initialize"
# The sandbox makes a socket below the work folder, and Linux allows 107 characters for its path:
# /claude-eval-XXXXXX/tmp/claude-1001/claude-socks-0123456789abcdef.sock takes 70 of them, and an experiment adds 2.
LONGEST_FOLDER = 35


def trace_of(run):
    """All that Claude did in one run, one JSON object on each line."""
    path = Path(run.get("tracePath") or "")
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""


def files_of(run):
    """The files that Claude left in its work folder. After a run the tool moves that folder into `sealed` and closes it.
    Its own message says how to open it. Then only read plain files: never run git or a program in there, because
    the folder can hold settings that Claude wrote."""
    kept = Path(run["tracePath"]).parent.parent
    for folder in (kept, kept / "sealed"):
        if folder.is_dir():
            folder.chmod(0o700)
    work = next((folder for folder in (kept / "sealed/home/cwd", kept / "home/cwd") if folder.is_dir()), None)
    if not work:
        raise RuntimeError(f"the work folder of a run is not in {kept}, so its files cannot be read")
    return [path for path in sorted(work.rglob("*")) if path.is_file() and not path.is_symlink()
            and not any(part.startswith(".") for part in path.relative_to(work).parts)]


def story_of(run):
    """The commands that failed and the last message, so that a cause can be read in the log."""
    failed, last = [], ""
    for line in trace_of(run).splitlines():
        try:
            step = json.loads(line)
            content = (step.get("message") or {}).get("content")
        except (ValueError, AttributeError):
            continue
        last = step.get("result") or last if step.get("type") == "result" else last
        for part in content if isinstance(content, list) else []:
            if part.get("type") == "tool_result" and part.get("is_error"):
                text = part.get("content") or ""
                text = text if isinstance(text, str) else " ".join(item.get("text", "") for item in text)
                failed.append(" ".join(text.split())[-300:])
    return failed[:5], " ".join(str(last).split())[:1000]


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
                if READ_ONLY.search(trace_of(run)):
                    errors.append(f"{case['name']}: the shell cannot write in the work folder of the run")
                if any(NO_SHELL in text for text in story_of(run)[0]):
                    errors.append(f"{case['name']}: the shell did not start")
                errors += [f"{case['name']}: {grader['explanation']}" for grader in run["graders"]
                           if str(grader.get("explanation", "")).startswith("grader threw")]
    return errors


def upper_limit(failed, count):
    """The highest failure rate that still fits what we saw (Wilson score interval, 95%)."""
    z2 = 1.96 ** 2
    rate = failed / count
    return (rate + z2 / (2 * count) + (z2 * (rate * (1 - rate) / count + z2 / (4 * count ** 2))) ** 0.5) / (1 + z2 / count)


def grades(result, case, grader, arm="with"):
    """Every grade that one grader gave, in one arm: with the plugin, or without it."""
    return [grade for item in result["cases"] if item["name"] == case for run in item["arms"][arm]
            for grade in run["graders"] if grade["name"] == grader]


def gates_of(result, summary, hard):
    """Hard gates allow no failure at all. The quality gate compares with Claude alone."""
    gates = []
    for gate in hard:
        seen = grades(result, gate["case"], gate["grader"])
        if not seen:
            raise ValueError(f"the hard gate {gate['case']}/{gate['grader']} has no grades")
        failed = sum(not grade["passed"] for grade in seen)
        gates.append({"kind": "hard", "rule": gate["rule"], "count": len(seen), "failed": failed, "pass": failed == 0})
    gates.append({"kind": "quality", "rule": "At least as good as Claude without the plugin",
                  "pass": summary["score_with"] >= summary["score_without"]})
    return gates


def without_keys(text):
    """No sign-in may leave this computer inside a report."""
    token = os.environ.get("CLAUDE_CODE_OAUTH_TOKEN")
    return re.sub(r"sk-ant-[\w-]+", "***", text.replace(token, "***") if token else text)


def report_of(result, summary, gates):
    """What passed, what failed and why, for a person."""
    word = lambda passed: "pass" if passed else "**FAIL**"
    cell = lambda text: " ".join(str(text).split()).replace("|", "\\|")
    green = all(gate["pass"] for gate in gates)
    lines = [f"# Evals of {summary['plugin']} {summary['version']}: {'passed' if green else 'FAILED'}", "",
             f"Model: `{summary['model']}`. Judge: `{summary['judge_model']}`. Claude Code {summary['claude_code_version']}. "
             f"Estimated use at list price: {summary['cost_usd']} US dollars.", "",
             "| Gate | Rule | Runs | Failed | Result |", "| :-- | :-- | :-- | :-- | :-- |"]
    for gate in gates:
        count, failed = gate.get("count", ""), ""
        if count:
            failed = f"{gate['failed']} (the real rate can be up to {upper_limit(gate['failed'], count):.0%})"
        lines.append(f"| {gate['kind']} | {gate['rule']} | {count} | {failed} | {word(gate['pass'])} |")
    lines += ["", "| Case | With the plugin | Without it |", "| :-- | :-- | :-- |"]
    lines += [f"| {case['name']} | {case['score_with']} | {case['score_without']} |" for case in summary["cases"]]
    lines.append(f"| **All** | **{summary['score_with']}** | **{summary['score_without']}** |")
    lines += ["", "## Every check", "", "| Case | Check | With | Without | In the score |", "| :-- | :-- | :-- | :-- | :-- |"]
    reasons, stories = [], []
    for case in result["cases"]:
        for name in dict.fromkeys(grade["name"] for run in case["arms"]["with"] for grade in run["graders"]):
            both = {arm: grades(result, case["name"], name, arm) for arm in ("with", "without")}
            passed = {arm: f"{sum(grade['passed'] for grade in seen)} of {len(seen)}" if seen else "not asked"
                      for arm, seen in both.items()}
            scored = "yes" if both["with"][0].get("scored", True) else "no, only shown"
            lines.append(f"| {case['name']} | {name} | {passed['with']} | {passed['without']} | {scored} |")
            reasons += [f"- **{case['name']}, {name}, {arm} the plugin**: {cell(grade.get('explanation', ''))[:500]}"
                        for arm, seen in both.items() for grade in seen if not grade["passed"]]
        for arm, runs in case["arms"].items():
            for number, run in enumerate(runs, 1):
                if all(grade["passed"] for grade in run["graders"]):
                    continue
                failed, last = story_of(run)
                if failed or last:
                    stories += [f"### {case['name']}, {arm} the plugin, run {number}", "",
                                *(f"- A command failed: `{cell(text).replace('`', chr(39))}`" for text in failed),
                                f"- The last message: {cell(last) or 'none'}", ""]
    if stories:
        stories = ["", "## What Claude did in those runs", "", *stories[:-1]]
    lines += ["", "## Why a check failed", "", *(reasons or ["Nothing failed."]), *stories, "", "## Limits", "",
              "- This is a small number of runs. A clean gate is a needed check, not a proof.",
              "- The judge and the model under test are from the same maker, so they can share a blind spot."]
    return without_keys("\n".join(lines)) + "\n"


def keep(folder, plugin, result, report):
    """Keep what a person needs to find a cause: the report, the result, each step that Claude took, and the pages."""
    folder = Path(folder) / plugin
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "report.md").write_text(report, encoding="utf-8")
    (folder / "result.json").write_text(without_keys(json.dumps(result, indent=1)), encoding="utf-8")
    for case in result["cases"]:
        for arm, runs in case["arms"].items():
            for number, run in enumerate(runs, 1):
                trace = Path(run.get("tracePath") or "")
                if trace.is_file():
                    text = without_keys(trace.read_text(encoding="utf-8", errors="replace"))
                    name = f"{case['name']}-{arm}-{number}"
                    (folder / f"{name}.jsonl").write_text(text, encoding="utf-8")
                    pages = [page for page in files_of(run) if page.suffix == ".html" and page.stat().st_size < 2_000_000]
                    for count, page in enumerate(pages[:5], 1):
                        text = without_keys(page.read_text(encoding="utf-8", errors="replace"))
                        (folder / f"{name}-page{count}.html").write_text(text, encoding="utf-8")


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
            "run": run_url(), "runs_each": runs_each, "cost_usd": round(result.get("costUsd", 0), 2), "score_with": mean("score_with"), "score_without": mean("score_without"),
            "cases": cases}


def stop(where, what, detail=""):
    print(f"\nSTOPPED. {where}.\nWhat to do: {what}\nNo record was written.")
    if detail:
        print(f"\n{detail}")
    return 1


def work_folder():
    """Not in /tmp: there, the sandbox makes the work folder read-only, and every command that writes fails.
    https://github.com/anthropics/claude-code/issues/104631"""
    base = Path.home() / ".evals"  # short, see LONGEST_FOLDER
    base.mkdir(exist_ok=True)
    folder = tempfile.TemporaryDirectory(dir=base, prefix="")
    if len(folder.name) > LONGEST_FOLDER:
        folder.cleanup()
        raise ValueError(f"{folder.name} is longer than {LONGEST_FOLDER} characters, and the sandbox cannot start in it")
    return folder


def copy_without_evals(plugin, target):
    shutil.copytree(plugin, target, ignore=shutil.ignore_patterns("evals", "__pycache__"))
    return Path(target)


def smoke_problem(plugin, config):
    """One real run, with the plugin only, before all the others: does it leave the file that it must leave?
    It finds what is broken in the setup at the price of one run. The answer is None, or what to tell the person."""
    smoke = config["smoke"][plugin.name]
    print(f"{plugin.name}: smoke test, one run of {smoke['case']}.", flush=True)
    with work_folder() as folder:
        done, file = run_tool(plugin, config, 1, folder, "--case", smoke["case"], "--ablation", "none")
        if not file.is_file():
            text = (done.stdout + done.stderr)[-1500:]
            return *cause_of(text), text
        result = json.loads(file.read_text(encoding="utf-8"))
        if result.get("partialReason") == "auth_failed":
            return CAUSES[0][1:]
        errors = broken_runs(result)
        grade = grades(result, smoke["case"], smoke["grader"])
        if not errors and len(grade) == 1 and grade[0]["passed"]:
            if not files_of(result["cases"][0]["arms"]["with"][0]):
                return ("THE SMOKE TEST: Claude made the file, but we cannot find it", "Look at files_of in scripts/evals.py. "
                        "The real runs did not start, because nobody could have judged their files.", "")
            print("The smoke test passed.", flush=True)
            return None
        story = [str(story_of(run)) for case in result["cases"] for runs in case["arms"].values() for run in runs]
        where, what = cause_of(errors[0]) if errors else (
            f"THE SMOKE TEST: {smoke['grader']} failed", "Read what Claude did below. The real runs did not start.")
        return where, what, without_keys("\n".join([*errors[:1], *story]))[:2500]


def run_tool(plugin, config, runs_each, folder, *more):
    """Run every eval case of a plugin, with the plugin and without it. The traces stay in the folder."""
    file = Path(folder) / "result.json"
    done = subprocess.run(
        ["claude", "plugin", "eval", str(plugin), "--model", config["model"],
         "--judge-model", config["judge_model"], "--runs", str(runs_each),
         "--concurrency", str(config["concurrency"]), "--max-cost-usd", str(config["max_cost_usd"]),
         "--allow-tools", *config["allow_tools"], "--trust-plugin", "--no-publish", "--threshold", "0",
         "--json", str(file), "--output-dir", str(Path(folder) / "out"), "--keep-temp", *more],
        cwd=folder, env={**os.environ, "TMPDIR": str(folder)}, stdin=subprocess.DEVNULL, capture_output=True, text=True,
        timeout=config["timeout_minutes"] * 60)
    return done, file


def main(arguments, root=ROOT, ask=input):
    arguments = list(arguments)
    agreed, look, smoke_only = (option in arguments for option in ("--yes", "--look", "--smoke"))
    kept = None
    if "--keep" in arguments[:-1]:
        kept = arguments.pop(arguments.index("--keep") + 1)
        arguments.remove("--keep")
    arguments = [argument for argument in arguments if argument not in ("--yes", "--look", "--smoke")]
    if len(arguments) != 1 or not re.fullmatch(r"\d+\.\d+\.\d+", arguments[0]):
        print(__doc__)
        return 2
    version = arguments[0]
    config = json.loads((root / "config" / "plugins.json").read_text(encoding="utf-8"))["evals"]
    runs_each = 1 if look else config["runs"]
    plugins = sorted(path.parent.parent for path in root.glob("plugins/*/.claude-plugin/plugin.json"))
    if not shutil.which("claude"):
        return stop("THIS COMPUTER: the command claude is not here", "Install Claude Code, then start again.")
    if sys.platform.startswith("linux"):
        missing = [name for name, tool in (("bubblewrap", "bwrap"), ("socat", "socat")) if not shutil.which(tool)]
        if missing:
            return stop(f"THIS COMPUTER: {' and '.join(missing)} is missing, and the evals need a sandbox",
                        f"Run: sudo apt install {' '.join(missing)}. Then start again.")
    count = 0 if smoke_only else sum(len(list(plugin.glob("evals/*/prompt.md"))) for plugin in plugins) * runs_each * 2
    print(f"This starts Claude ({config['model']}) {len(plugins)} times for the smoke test, on your account"
          + (".\n" if smoke_only else f", and then {count} times, half with the plugin and half without.\n") +
          f"A stronger model ({config['judge_model']}) grades the answers that code cannot check.\n"
          f"It stops by itself at about {config['max_cost_usd']} US dollars of use for each plugin. "
          + ("It writes no record." if look or smoke_only else f"It writes one file: docs/releases/{version}.json"))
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

    try:
        problem = next((found for plugin in plugins if (found := smoke_problem(plugin, config))), None)
    except RuntimeError as error:
        return stop("THE SMOKE TEST: the files of the run cannot be read", "Look at files_of in scripts/evals.py.", str(error))
    except ValueError as error:
        return stop("THIS COMPUTER: the path of the work folder is too long", "Run the evals on GitHub instead.", str(error))
    except subprocess.TimeoutExpired:
        return stop("THE EVAL: the smoke test took too long", "Start again.")
    if problem:
        return stop(*problem)
    if smoke_only:
        print("Done. This was only the smoke test. No record was written.")
        return 0

    records, red = [], []
    for plugin in plugins:
        with work_folder() as folder:
            print(f"\n{plugin.name}: running. This can take many minutes.", flush=True)
            try:
                done, file = run_tool(plugin, config, runs_each, folder)
            except subprocess.TimeoutExpired:
                return stop(f"THE EVAL: {plugin.name} took more than {config['timeout_minutes']} minutes", "Start again.")
            if not file.is_file():
                text = (done.stdout + done.stderr)[-1500:]
                return stop(*cause_of(text), text)
            result = json.loads(file.read_text(encoding="utf-8"))
            errors = broken_runs(result)  # the traces are gone after this block
            if errors:
                return stop(*cause_of(errors[0]), f"{len(errors)} problems. The first one: {errors[0][:600]}")
            if result.get("partialReason") == "auth_failed":
                return stop(*CAUSES[0][1:])
            if result.get("partial"):
                return stop("YOUR LIMIT: the cost ceiling was reached", "Raise max_cost_usd in config/plugins.json, or stop here.")
            try:
                record = summary_of(result, runs_each, config["judge_model"])
                record["gates"] = gates_of(result, record, config["hard_gates"].get(plugin.name, []))
                report = report_of(result, record, record["gates"])
            except (KeyError, TypeError, ValueError, IndexError) as error:
                return stop("THE EVAL: the result is not complete", "Open an issue with the text below.", repr(error))
            print(f"\n{report}")
            if kept:
                keep(kept, plugin.name, result, report)
        records.append(record)
        red += [f"{plugin.name}: {gate['rule']}" for gate in record["gates"] if not gate["pass"]]

    if look:
        print("Done. This was only a look, with one run for each case. No record was written.")
        return 0
    if red:
        return stop("THE PLUGIN: a gate is red", "Read 'Why a check failed' above, fix the cause, then start again.", "\n".join(red))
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
