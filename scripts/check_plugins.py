#!/usr/bin/env python3
"""Quality gates for the plugins. Standard library only.

  python3 scripts/check_plugins.py                     check every plugin, and run its tests in a copy on its own
  python3 scripts/check_plugins.py --require-validate  also fail when Claude Code is not installed (used in CI)

Claude Code copies only the folder of a plugin to the user's computer. So each plugin has to work alone.
"""

import ast
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from check import report

ROOT = Path(__file__).resolve().parent.parent
TEXT = (".md", ".json", ".py", ".sh", ".html", ".js", ".yaml", ".yml")


def files_of(plugin):
    return [p for p in sorted(plugin.rglob("*")) if "__pycache__" not in p.parts and "results" not in p.relative_to(plugin).parts]


def frontmatter(text):
    """The keys at the top of a SKILL.md or an agent, as {key: value}."""
    found = re.match(r"---\n(.*?)\n---\n", text, flags=re.S)
    return dict(re.findall(r"^([\w-]+):[ \t]*(.*)$", found[1], flags=re.M)) if found else {}


def check_marketplace(root):
    """Every plugin folder is listed once, and every listed folder exists under the same name."""
    path = root / ".claude-plugin" / "marketplace.json"
    if not path.exists():
        return ["marketplace.json is missing"]
    listed = {p["name"]: p["source"] for p in json.loads(path.read_text(encoding="utf-8"))["plugins"]}
    problems = []
    for folder in plugins(root):
        manifest = folder / ".claude-plugin" / "plugin.json"
        data = json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else {}
        if data.get("name") != folder.name:
            problems.append(f"{folder.name}: plugin.json is missing or has another name")
        if not re.fullmatch(r"\d+\.\d+\.\d+", data.get("version", "")):
            problems.append(f"{folder.name}: plugin.json needs a version such as 0.1.0")
        changes = folder / "CHANGELOG.md"
        if not changes.exists() or f"## {data.get('version')}\n" not in changes.read_text(encoding="utf-8"):
            problems.append(f"{folder.name}: CHANGELOG.md has no entry for this version")
        if listed.pop(folder.name, None) != f"./plugins/{folder.name}":
            problems.append(f"{folder.name}: not listed in marketplace.json with its folder")
    return problems + [f"marketplace.json lists {name}, which has no folder" for name in listed]


def check_alone(plugin, others):
    """No path or link out of the folder, and no silent use of another plugin."""
    problems = []
    needs = json.loads((plugin / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")).get("dependencies", [])
    needs = {n if isinstance(n, str) else n.get("name") for n in needs}
    for path in files_of(plugin):
        name = path.relative_to(plugin)
        if path.is_symlink():
            problems.append(f"{plugin.name}/{name}: symbolic links are not allowed")
            continue
        if path.suffix not in TEXT or not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        if name.parts[0] != "tests":   # tests hold broken paths on purpose
            for used in re.findall(r"(?<![\w./])(?:\.\.?/)+[\w./-]*", text):
                if not (path.parent / used).resolve().is_relative_to(plugin.resolve()):
                    problems.append(f"{plugin.name}/{name}: {used} is outside the plugin")
        for other in others:
            if other not in needs and re.search(rf"(?<![\w-]){re.escape(other)}:[a-z]", text):
                problems.append(f"{plugin.name}/{name}: uses {other}, which is not in its dependencies")
    return problems


def check_imports(plugin, config):
    """Scripts use the standard library and files of their own plugin, unless the config allows more."""
    scripts = [p for p in files_of(plugin) if p.suffix == ".py"]
    known = set(sys.stdlib_module_names) | {p.stem for p in scripts} | set(config["allowed_imports"].get(plugin.name, []))
    problems = []
    for path in scripts:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""] if isinstance(node, ast.ImportFrom) else []
            problems += [f"{plugin.name}/{path.relative_to(plugin)}: imports {n}" for n in names if n and n.split(".")[0] not in known]
    return problems


def check_skills(plugin, config):
    """The top of each skill works in every tool, and each rule has an id that sources.json explains."""
    problems, used = [], []
    skills = sorted(plugin.glob("skills/*/SKILL.md"))
    for path in skills:
        text, name = path.read_text(encoding="utf-8"), f"{plugin.name}/{path.parent.name}"
        top = frontmatter(text)
        problems += [f"{name}: the key '{k}' does not work everywhere" for k in top if k not in config["frontmatter_keys"]]
        if top.get("name") != path.parent.name:
            problems.append(f"{name}: the name is not the name of its folder")
        if not 1 <= len(top.get("description", "")) <= 1024:
            problems.append(f"{name}: the description needs 1 to 1024 characters")
        if len(text.splitlines()) > config["skill_max_lines"]:
            problems.append(f"{name}: longer than {config['skill_max_lines']} lines")
        rules = re.search(r"^## Rules\n(.*?)(?=^## |\Z)", text, flags=re.M | re.S)
        if not rules:
            problems.append(f"{name}: no '## Rules' section")
        for line in re.findall(r"^- .*", rules[1] if rules else "", flags=re.M):
            found = re.match(r"- \[(R\d+)\] ", line)
            if found:
                used.append(found[1])
            else:
                problems.append(f"{name}: a rule has no id: {line[:60]}")
    return problems + check_sources(plugin, config, used)


def check_sources(plugin, config, used):
    path = plugin / "sources.json"
    if not path.exists():
        return [f"{plugin.name}: sources.json is missing"]
    data, problems = json.loads(path.read_text(encoding="utf-8")), []
    if not data.get("searched"):
        problems.append(f"{plugin.name}: sources.json does not say where you searched before you built this")
    for entry in data.get("searched", []):
        problems += [f"{plugin.name}: a searched source has no {key}" for key in ("where", "url", "licence", "found", "decision", "date") if not entry.get(key)]
    ids = [rule.get("id") for rule in data.get("rules", [])]
    problems += [f"{plugin.name}: rule {i} is in SKILL.md but not in sources.json" for i in used if i not in ids]
    problems += [f"{plugin.name}: rule {i} is in sources.json but not in SKILL.md" for i in ids if i not in used]
    problems += [f"{plugin.name}: rule {i} is there twice" for i in sorted({i for i in used if used.count(i) > 1} | {i for i in ids if ids.count(i) > 1})]
    for rule in data.get("rules", []):
        name = f"{plugin.name}: rule {rule.get('id')}"
        if rule.get("label") not in config["labels"]:
            problems.append(f"{name} needs a label: {', '.join(config['labels'])}")
        elif rule["label"] not in config["labels_without_link"] and not (rule.get("source") and str(rule.get("url")).startswith("https://")):
            problems.append(f"{name} is '{rule['label']}', so it needs a source and a link")
        if not rule.get("why") or not re.fullmatch(r"\d{4}-\d\d-\d\d", str(rule.get("reviewed"))):
            problems.append(f"{name} needs a reason and the date of its last review")
    return problems


def check_example(plugin, config):
    path = plugin / "README.md"
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    problems = [f"{plugin.name}: README.md has no part '{part.strip()}'" for part in config["readme_parts"] if part not in text]
    if not list(plugin.glob("evals/*/prompt.md")):
        problems.append(f"{plugin.name}: no eval cases")
    for case in plugin.glob("evals/*/prompt.md"):
        if not list(case.parent.glob("graders/*.md")):
            problems.append(f"{plugin.name}: the eval {case.parent.name} has no grader")
    return problems


def check_tests(plugin, config):
    """Run the tests of the plugin in a copy, far from the rest of the repo."""
    with tempfile.TemporaryDirectory() as temp:
        copy = Path(temp) / plugin.name
        shutil.copytree(plugin, copy, symlinks=True, ignore=shutil.ignore_patterns("__pycache__", "results"))
        if not list(copy.glob("tests/test_*.py")):
            return [f"{plugin.name}: no tests"]
        done = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=copy,
                              capture_output=True, text=True, timeout=config["test_timeout_seconds"])
        last = done.stderr.strip().splitlines()[-1:] or ["no output"]
        print(f"      {plugin.name}, tests on their own: {last[0]}")
        return [f"{plugin.name}: its tests fail on their own\n{done.stderr[-3000:]}"] if done.returncode else []


def check_validate(root, required):
    tool = shutil.which("claude")
    if not tool:
        print("      Claude Code is not installed, so its own validation did not run")
        return ["Claude Code is not installed"] if required else []
    problems = []
    for target in (root, *plugins(root)):
        done = subprocess.run([tool, "plugin", "validate", "--strict", str(target)], capture_output=True, text=True, timeout=120)
        if done.returncode:
            problems.append(f"{target.name}: {(done.stdout + done.stderr)[-2000:]}")
    return problems


def plugins(root):
    return [p for p in sorted((root / "plugins").glob("*")) if p.is_dir()]


def check_all(root, config, required):
    found = plugins(root)
    each = lambda check: [problem for p in found for problem in check(p)]  # noqa: E731
    results = {"Marketplace and plugins match": check_marketplace(root)}
    if results["Marketplace and plugins match"]:
        return results   # the other checks read these files
    return {
        **results,
        "Each plugin works alone": each(lambda p: check_alone(p, [o.name for o in found if o != p])),
        "Scripts need nothing extra": each(lambda p: check_imports(p, config)),
        "Every rule has a source": each(lambda p: check_skills(p, config)),
        "Every plugin has an example and evals": each(lambda p: check_example(p, config)),
        "Plugin tests pass on their own": each(lambda p: check_tests(p, config)),
        "Claude Code accepts the plugins": check_validate(root, required),
    }


if __name__ == "__main__":
    settings = json.loads((ROOT / "config" / "plugins.json").read_text(encoding="utf-8"))
    sys.exit(report(check_all(ROOT, settings, "--require-validate" in sys.argv[1:])))
