#!/usr/bin/env python3
"""Build the page where a person gives the marks that are listed in checks.json, without seeing the marks of the judge.

    python3 scripts/experiment_page.py docs/experiments/review-page-2 RESULT_FOLDER

It writes RESULT_FOLDER/page. The page is in Arabic, for the owner. It never reads key.json or marks.json. The texts of Claude become HTML with the Markdown package that the docs site already pins.
"""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import docs_site
import verdict

TEMPLATE = Path(__file__).with_suffix(".html")
# Text of Claude is data: anything that could run or load in it is shown as text.
RUNS = re.compile(r"<(?=/?(?:script|iframe|img|style|link|object|embed|svg|form|base|meta)\b)", re.I)
TO_HTML = """import json, markdown, sys
print(json.dumps([markdown.markdown(text, extensions=["tables", "sane_lists", "nl2br", "fenced_code"]) for text in json.load(sys.stdin)]))"""


def to_html(texts):
    cache = Path.home() / ".cache" / "agent-groundwork"
    cache.mkdir(parents=True, exist_ok=True)
    python = docs_site.tools(cache) / "python"
    done = subprocess.run([python, "-c", TO_HTML], input=json.dumps(texts), capture_output=True, text=True, timeout=60, check=True)
    return json.loads(done.stdout)


def build(experiment, result, convert=to_html):
    result = Path(result)
    about, checks = verdict.read(result / "about.json"), verdict.read(result / "checks.json")
    page = result / "page"
    shutil.rmtree(page, ignore_errors=True)
    page.mkdir()
    texts, tasks = [], {}

    def later(text):  # all texts are converted in one go
        texts.append(RUNS.sub("&lt;", text))
        return len(texts) - 1

    rubric = {criterion["id"]: criterion["person"] for criterion in verdict.read(Path(experiment) / "rubric.json")}
    for task in verdict.tasks_of(experiment, about):
        sides = {}
        for letter, side in verdict.SIDES.items():
            files, shown = [], sorted((result / task["id"] / side).iterdir())
            pages = any(path.suffix in (".html", ".htm") for path in shown)
            for path in shown:
                if path.suffix in (".html", ".htm"):
                    name = f"{task['id']}-{letter}-{path.stem}.html"
                    shutil.copy(path, page / name)
                    files.append({"name": path.name, "page": name})
                elif path.name != "message.md" and not (pages and path.suffix == ".json"):
                    text = path.read_text(encoding="utf-8")
                    files.append({"name": path.name, "text": later(text if path.suffix == ".md" else f"```\n{text}\n```")})
            files.sort(key=lambda file: "page" not in file)
            sides[side] = {"message": later((result / task["id"] / side / "message.md").read_text(encoding="utf-8")), "files": files}
        tasks[task["id"]] = {"request": task["request"], "facts": task["facts"], "decisions": task.get("decisions", []),
                             "open_item": task.get("open_item"), "false_claim": task.get("false_or_conflicting"), "sides": sides}
    # Only what to mark. The page never says what the judge said, or why a mark is on the list.
    items = [{"id": verdict.name_of(item), **{name: item[name] for name in ("task", "side", "mark")}} for item in checks]
    data = {"rehearsal": about["rehearsal"], "tasks": tasks, "items": items, "rubric": rubric, "texts": convert(texts)}
    source = TEMPLATE.read_text(encoding="utf-8").replace("/*DATA*/null", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
    (page / "index.html").write_text(source, encoding="utf-8")
    return page


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    print(f"The page is in {build(*sys.argv[1:])}")
