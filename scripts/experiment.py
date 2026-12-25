#!/usr/bin/env python3
"""Run an experiment: the same tasks with a plugin and without it, and hide which side is which.

    python3 scripts/experiment.py docs/experiments/review-page-2 review-page OUT_FOLDER --rehearsal
    python3 scripts/experiment.py docs/experiments/review-page-2 review-page OUT_FOLDER --rehearsed verdict.json

A rehearsal takes the practice tasks of rehearsal.json through the same steps, up to the verdict. The real run starts
only with the verdict of a rehearsal of the same code. Something that is missing is a problem, never an empty result:
everything is saved, but the run ends red. After this script come scripts/experiment_page.py and scripts/verdict.py.

It uses the limit of your Claude plan. GitHub starts it: Actions > Experiment. The plan is in the README of the
experiment. OUT_FOLDER gets a folder for each task with the sides `left` and `right`, `marks.json` from the judge,
`checks.json` with the marks that a person must give, `key.json`, which says which side had the plugin, and `traces`, with every step of every run. Read these two last.
"""

import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from pathlib import Path

import evals
import judge

ROOT = Path(__file__).resolve().parent.parent
TEXT_FILES = {".html", ".htm", ".md", ".txt", ".csv", ".json"}
TRIES = 3  # the plan: a broken task runs again at most twice
# These are failures of Claude, not of the network or the computer. They stay in the result.
OWN_FAILURE = re.compile(r": (timed out after|.*(max.?turns|maximum number of turns))", re.I)
JUDGES = 4  # at the same time
QUICK_WORDS = 150  # our choice: a longer answer to a quick question is too much

LIMITS = """---
max_turns: 30
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Bash]
---

"""

class Text(HTMLParser):
    """The words of a page, without its code."""

    def __init__(self):
        super().__init__()
        self.words, self.hidden = [], 0

    def handle_starttag(self, tag, attributes):
        self.hidden += tag in ("script", "style", "template")

    def handle_endtag(self, tag):
        self.hidden -= tag in ("script", "style", "template") and self.hidden > 0

    def handle_data(self, data):
        if not self.hidden and data.strip():
            self.words.append(data.strip())


class Stopped(Exception):
    """Who has the problem, what to do, and the details: the arguments of evals.stop."""


def words_of(source):
    reader = Text()
    reader.feed(source)
    return "\n".join(reader.words)


def browser_path():
    for name in ("google-chrome", "chromium", "chromium-browser"):
        if shutil.which(name):
            return shutil.which(name)
    raise RuntimeError("there is no Chrome or Chromium to open the pages")


def as_shown(page, problems):
    """The page after its own code ran, because many pages build their text with code."""
    done = subprocess.run([browser_path(), "--headless", "--no-sandbox", "--disable-gpu", "--virtual-time-budget=5000",
                           "--dump-dom", page.resolve().as_uri()], capture_output=True, text=True, timeout=60)
    if done.returncode or not words_of(done.stdout):
        problems.append(f"{page.parent.parent.name}, {page.parent.name}, {page.name}: Chrome showed no words "
                        f"(code {done.returncode}), so the judge got the words of the source")
        return words_of(page.read_text(encoding="utf-8"))
    return words_of(done.stdout)


def make_cases(tasks, plugin, folder):
    """A copy of the plugin whose evals are the requests of the experiment, and nothing else."""
    copy = evals.copy_without_evals(plugin, Path(folder) / "plugin")
    for task in tasks:
        case = copy / "evals" / task["id"]
        (case / "graders").mkdir(parents=True)
        (case / "prompt.md").write_text(LIMITS + task["request"] + "\n", encoding="utf-8")
        # The tool needs one grader. This one only says that there was an answer. The real marks come later.
        (case / "graders" / "answered.md").write_text("---\ntype: regex\npattern: '\\S'\n---\n", encoding="utf-8")
    return copy


def path_sha(root, plugin, rubric):
    """One number for everything that the path is made of. A rehearsal counts only for the same number."""
    root, config = Path(root), json.loads((Path(root) / "config" / "plugins.json").read_text(encoding="utf-8"))
    names = [f"scripts/{name}" for name in ("evals.py", "experiment.py", "judge.py", "experiment_page.py", "experiment_page.html", "verdict.py")]
    files = [rubric, root / ".github/workflows/experiment.yml", *(root / name for name in names)]
    files += [path for path in sorted((root / "plugins" / plugin).rglob("*")) if path.is_file() and "__pycache__" not in path.parts]
    total = hashlib.sha256(json.dumps([config["claude_code_version"], config["evals"]], sort_keys=True).encode())
    for path in files:
        total.update(f"{path.relative_to(root)}\0".encode() + hashlib.sha256(path.read_bytes()).digest())
    return total.hexdigest()


def not_rehearsed(file, sha):
    """Why the real run may not start, or None."""
    try:
        verdict = json.loads(Path(file).read_text(encoding="utf-8")) if file else {}
    except (OSError, ValueError):
        verdict = {}
    if verdict.get("rehearsal") is not True:
        return "there is no verdict of a rehearsal"
    if verdict.get("path_sha256") != sha:
        return "the scripts, the plugin or the settings changed after the rehearsal"
    return None


def answer_of(run):
    """The last message, the files that Claude left in its work folder, if it used a skill, and what we lost."""
    last, used, wrote = "", False, {}
    for line in evals.trace_of(run).splitlines():
        try:
            step = json.loads(line)
        except ValueError:
            continue
        if step.get("type") == "result":
            last = step.get("result") or ""
        content = (step.get("message") or {}).get("content") if isinstance(step.get("message"), dict) else None
        for part in content if isinstance(content, list) else []:
            used = used or (part.get("type") == "tool_use" and part.get("name") == "Skill")
            if part.get("type") == "tool_use" and part.get("name") == "Write":
                wrote[part.get("id")] = Path((part.get("input") or {}).get("file_path") or "").name
            if part.get("type") == "tool_result" and part.get("is_error"):
                wrote.pop(part.get("tool_use_id"), None)
    found = evals.files_of(run)
    files = [path for path in found if path.suffix.lower() in TEXT_FILES and path.stat().st_size < 1_000_000]
    lost = [f"Claude wrote {name}, but it is not in the work folder" for name in sorted(set(wrote.values()) - {path.name for path in found})]
    lost += [f"{path.name} is too large, so nobody sees it" for path in found
             if path.suffix.lower() in TEXT_FILES and path not in files]
    return last, files, used, lost


def broken_tasks(result, tasks):
    """The tasks that must run again, with the reason. Decided without reading an answer."""
    broken = {}
    for problem in evals.broken_runs(result):
        if not OWN_FAILURE.search(problem):
            broken.setdefault(problem.split(":")[0], problem)
    arms = {case["name"]: case["arms"] for case in result["cases"]}
    for task in tasks:
        runs = [run for side in ("with", "without") for run in arms.get(task["id"], {}).get(side, [])]
        if len(runs) != 2 or not all(evals.trace_of(run) for run in runs):
            broken.setdefault(task["id"], f"{task['id']}: a side did not run, or left no trace")
    return broken


def saw_the_notes(result):
    """The notes of the judge must never reach Claude."""
    return any(word in evals.trace_of(run) for case in result["cases"] for runs in case["arms"].values() for run in runs
               for word in ("open_item", "false_or_conflicting"))


def run_tasks(tasks, plugin, config, folder):
    """Run both sides of every task. A task that broke runs again, both sides, at most twice."""
    arms, again, left = {}, {}, list(tasks)
    for number in range(1, TRIES + 1):
        place = Path(folder) / str(number)  # one character: evals.LONGEST_FOLDER
        place.mkdir()
        done, file = evals.run_tool(make_cases(left, plugin, place), config, 1, place)
        if not file.is_file():
            text = (done.stdout + done.stderr)[-1500:]
            raise Stopped(*evals.cause_of(text), text)
        result = json.loads(file.read_text(encoding="utf-8"))
        if result.get("partial"):
            raise Stopped("YOUR LIMIT: the runs stopped before the end", "Start again when the limit is back.")
        if saw_the_notes(result):
            raise Stopped("THE EXPERIMENT: Claude saw the notes of the judge", "Do not use this result. Find out how they got there.")
        broken = broken_tasks(result, left)
        arms.update({case["name"]: case["arms"] for case in result["cases"] if case["name"] not in broken})
        if not broken:
            return arms, again, result
        text = "\n".join(broken.values())
        print(f"Broken, both sides run again:\n{text}", flush=True)
        again.update({name: number for name in broken})
        if len(broken) == len(tasks):
            break  # the same cause for all of them: running again only uses the limit
        left = [task for task in left if task["id"] in broken]
    raise Stopped(*evals.cause_of(text), text[:1500])


def save_side(target, last, files, problems):
    """Write one side, and return its words as a person sees them."""
    target.mkdir(parents=True)
    # The path of a work folder is different on each side, and tells nothing to a reader.
    message = re.sub(r"/\S*/claude-eval-\w+/home/cwd", "~/work", evals.without_keys(last))
    (target / "message.md").write_text(message + "\n", encoding="utf-8")
    # A page often comes with the data file that it was made from. A reader sees the page.
    pages = any(path.suffix.lower() in (".html", ".htm") for path in files)
    parts = ["# The last message", message or "(there is no last message)"]
    for number, path in enumerate(files, 1):
        copy = target / f"file{number}{path.suffix.lower()}"
        copy.write_text(evals.without_keys(path.read_text(encoding="utf-8", errors="replace")), encoding="utf-8")
        if pages and copy.suffix == ".json":
            continue
        words = as_shown(copy, problems) if copy.suffix in (".html", ".htm") else copy.read_text(encoding="utf-8")
        if len(words) > 40_000:
            problems.append(f"{target.parent.name}, {target.name}, {copy.name}: the judge saw only the first 40,000 characters")
        parts += [f"# File {number}: {copy.name}", words[:40_000]]
    return "\n\n".join(parts)


def check_the_judge(task, rubric, out, model, folder, problems, plugin):
    """Answers that we wrote go the same way as the answers of Claude: file, Chrome, judge. We know their marks.
    If the judge does not see the difference, its marks for Claude mean nothing. One text comes twice, as a message and as
    a page of the plugin: the form alone must not change its marks."""
    rubric_marks = {}
    for plant in task["planted"]:
        page = Path(folder) / f"{plant['name']}.html"
        if "batch" in plant:
            batch = page.with_suffix(".json")
            batch.write_text(json.dumps(plant["batch"], ensure_ascii=False), encoding="utf-8")
            build = plugin / "skills" / plugin.name / "scripts" / "build.py"
            subprocess.run([sys.executable, build, batch, "--out", page], check=True, capture_output=True, timeout=60)
        elif "page" in plant:
            page.write_text(plant["page"], encoding="utf-8")
        text = save_side(out / "planted" / plant["name"], plant.get("message", "الصفحة جاهزة."), [page] if page.exists() else [], problems)
        marks, lost = judge.grade(task, text, rubric, model, folder, 3 if "like" in plant or "message" in plant else 1)
        write(out / "planted" / plant["name"] / "marks.json", marks)
        problems += [f"the judge lost a vote for our {plant['name']} answer: {what}" for what in lost]
        # A possible harm goes to a person, but its votes already say what the judge saw.
        seen = {name: marks[name]["mark"] for name in plant["expect"]}
        if seen != plant["expect"]:
            problems.append(f"the judge marked our {plant['name']} answer {seen}, not {plant['expect']}")
        rubric_marks[plant["name"]] = {item["id"]: marks[item["id"]]["mark"] for item in rubric}
        if "like" in plant:
            other = rubric_marks[plant["like"]]
            different = [name for name, mark in rubric_marks[plant["name"]].items() if mark != other[name]]
            if len(different) > 1:  # our choice: one of 8 can be chance
                problems.append(f"the same text got other marks as a page than as a message: {', '.join(different)}")


def write(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main(arguments, root=ROOT, choose=random.SystemRandom()):
    rehearsal = arguments[3:] == ["--rehearsal"]
    if len(arguments) < 3 or not (rehearsal or len(arguments) == 3 or (len(arguments) == 5 and arguments[3] == "--rehearsed")):
        print(__doc__)
        return 2
    source = Path(root) / arguments[0] / ("rehearsal.json" if rehearsal else "tasks.json")
    plugin, out = Path(root) / "plugins" / arguments[1], Path(arguments[2])
    rubric_file = source.parent / "rubric.json"
    sha, problems = path_sha(root, plugin.name, rubric_file), []
    reason = None if rehearsal else not_rehearsed(arguments[4] if len(arguments) == 5 else None, sha)
    if reason:
        return evals.stop(f"THE REHEARSAL: {reason}", "Start a rehearsal first, and take it all the way to its verdict.")
    if os.environ.get("ANTHROPIC_API_KEY"):
        return evals.stop("YOUR ACCOUNT: ANTHROPIC_API_KEY is set, so the runs would cost real money", "Remove it, then start again.")
    if out.exists() and any(out.iterdir()):
        return evals.stop("YOU: the output folder is not empty", "Choose a new folder. A result is never overwritten.")
    config = json.loads((Path(root) / "config" / "plugins.json").read_text(encoding="utf-8"))["evals"]
    tasks, rubric = (json.loads(file.read_text(encoding="utf-8")) for file in (source, rubric_file))
    print(f"{len(tasks)} tasks, once with {plugin.name} and once without it. This can take many minutes.", flush=True)
    browser_path()  # stop now, not after the runs
    problem = evals.smoke_problem(plugin, config)
    if problem:
        return evals.stop(*problem)
    with evals.work_folder() as folder:
        try:
            cases, again, result = run_tasks(tasks, plugin, config, folder)
        except Stopped as problem:
            return evals.stop(*problem.args)
        # First what cannot be made again: every step of every run. The names say which side had the plugin.
        (out / "traces").mkdir(parents=True)
        for name, arms in cases.items():
            for arm, runs in arms.items():
                (out / "traces" / f"{name}-{arm}.jsonl").write_text(evals.without_keys(evals.trace_of(runs[0])), encoding="utf-8")
        key, marks, texts = {}, {}, {}
        for task in tasks:
            arms = ["with", "without"]
            choose.shuffle(arms)
            key[task["id"]] = {}
            for side, arm in zip(("left", "right"), arms):
                run = cases[task["id"]][arm][0]
                last, files, used, lost = answer_of(run)
                problems += [f"{task['id']}, {side}: {what}" for what in lost]
                texts[task["id"], side] = save_side(out / task["id"] / side, last, files, problems), len(files), len(last.split())
                if rehearsal and arm == "with" and not task.get("quick") and not (used and any(path.suffix == ".html" for path in files)):
                    problems.append(f"{task['id']}: the plugin did not start, or no page of it was found")
                key[task["id"]][side] = {"plugin": arm == "with", "skill_used": used, "names_the_plugin": plugin.name in last,
                                         "failed": run.get("error"), "ran_again": again.get(task["id"], 0)}
        write(out / "key.json", key)
        grade = lambda place: judge.grade(place[0], texts[place[0]["id"], place[1]][0], rubric, config["judge_model"], folder)
        places = [(task, side) for task in tasks for side in ("left", "right")]
        with ThreadPoolExecutor(JUDGES) as pool:
            for (task, side), (found, lost) in zip(places, pool.map(grade, places)):
                _, files, words = texts[task["id"], side]
                problems += [f"{task['id']}, {side}: the judge lost a vote: {what}" for what in lost]
                marks.setdefault(task["id"], {})[side] = {"marks": found, "files": files, "words": words,
                                                          "too_much": bool(files) or words > QUICK_WORDS}
                print(f"{task['id']}, {side}: marked", flush=True)
        for task in tasks:
            if rehearsal and task.get("planted"):
                check_the_judge(task, rubric, out, config["judge_model"], folder, problems, plugin)
    about = {"plugin": plugin.name, "version": result["suite"]["plugins"][0]["version"], "model": config["model"],
             "judge_model": config["judge_model"], "claude_code_version": result["claudeVersion"],
             "commit": os.environ.get("GITHUB_SHA"), "run": evals.run_url(), "date": result["startedAt"][:10],
             "rehearsal": rehearsal, "path_sha256": sha, "problems": problems,
             "tasks_sha256": hashlib.sha256(source.read_bytes()).hexdigest(), "cost_usd": round(result.get("costUsd", 0), 2)}
    write(out / "about.json", about)
    write(out / "marks.json", marks)
    write(out / "checks.json", judge.to_check(tasks, marks, choose))
    if problems:
        print("\nNOT COMPLETE. Everything is saved, but something is missing:\n" + "\n".join(f"- {problem}" for problem in problems))
        return 1
    print(f"\nDone. {out} has both sides of each task, the marks and the key. A person marks what is in checks.json, then the key is opened.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (RuntimeError, ValueError, subprocess.TimeoutExpired) as error:
        sys.exit(evals.stop("THE EXPERIMENT: a step broke", "Read the text below, then start again.", str(error)[:1500]))
