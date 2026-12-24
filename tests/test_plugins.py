"""Each plugin gate gets a broken example on purpose, to prove that it really blocks."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import check_plugins as gate  # noqa: E402

CONFIG = json.loads((ROOT / "config" / "plugins.json").read_text(encoding="utf-8"))
SKILL = "---\nname: demo\ndescription: Does one thing.\n---\n\n## Rules\n\n- [R1] Be careful.\n"
RULE = {"id": "R1", "label": "Our choice", "why": "It helps.", "reviewed": "2026-01-02"}
SEARCH = {"where": "x", "url": "https://example.com", "licence": "MIT", "found": "x", "decision": "x", "date": "2026-01-02"}


class Plugins(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.plugin = self.root / "plugins" / "demo"
        self.write(".claude-plugin/plugin.json", json.dumps({"name": "demo", "version": "0.1.0"}))
        self.write("CHANGELOG.md", "## 0.1.0\n\n- First.\n")
        self.write("skills/demo/SKILL.md", SKILL)
        self.sources()
        self.market("demo")

    def write(self, name, text):
        path = self.plugin / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def sources(self, rules=(RULE,), searched=(SEARCH,)):
        self.write("sources.json", json.dumps({"searched": list(searched), "rules": list(rules)}))

    def market(self, *names):
        path = self.root / ".claude-plugin" / "marketplace.json"
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps({"plugins": [{"name": n, "source": f"./plugins/{n}"} for n in names]}), encoding="utf-8")

    def stops(self, problems, message):
        self.assertIn(message, "\n".join(problems))

    def test_marketplace(self):
        self.assertEqual(gate.check_marketplace(self.root), [])
        self.market("demo", "ghost")
        self.stops(gate.check_marketplace(self.root), "lists ghost")
        self.market()
        self.stops(gate.check_marketplace(self.root), "not listed")
        self.write("CHANGELOG.md", "## 0.0.9\n")
        self.stops(gate.check_marketplace(self.root), "no entry for this version")

    def test_alone(self):
        self.write("a.md", "[ok](./CHANGELOG.md) and ../ is only a word... fine")
        self.write("skills/demo/b.md", "[ok](../../CHANGELOG.md)")
        self.write("a.md", "[ok](./CHANGELOG.md), and so on...")
        self.assertEqual(gate.check_alone(self.plugin, ["other"]), [])
        self.write("a.md", "Run other:tool first.")
        self.stops(gate.check_alone(self.plugin, ["other"]), "uses other")
        self.write("a.md", "python3 ../../shared/tool.py")
        self.stops(gate.check_alone(self.plugin, []), "outside the plugin")
        (self.plugin / "link").symlink_to(self.root)
        self.stops(gate.check_alone(self.plugin, []), "symbolic links")

    def test_imports(self):
        self.write("scripts/one.py", "import json\nimport two\n")
        self.write("scripts/two.py", "")
        self.assertEqual(gate.check_imports(self.plugin, CONFIG), [])
        self.write("scripts/two.py", "from requests import get\n")
        self.stops(gate.check_imports(self.plugin, CONFIG), "imports requests")

    def test_skill_and_sources(self):
        self.assertEqual(gate.check_skills(self.plugin, CONFIG), [])
        for message, text in [
            ("does not work everywhere", SKILL.replace("---\n\n", "model: opus\n---\n\n", 1)),
            ("not the name of its folder", SKILL.replace("name: demo", "name: other")),
            ("a rule has no id", SKILL + "- Another rule.\n"),
            ("R2 is in SKILL.md but not", SKILL + "- [R2] Another rule.\n"),
            ("no '## Rules'", SKILL.replace("## Rules", "## Notes")),
        ]:
            with self.subTest(message):
                self.write("skills/demo/SKILL.md", text)
                self.stops(gate.check_skills(self.plugin, CONFIG), message)
        self.write("skills/demo/SKILL.md", SKILL)
        for message, rules, searched in [
            ("needs a label", [{**RULE, "label": "A blog"}], [SEARCH]),
            ("needs a source and a link", [{**RULE, "label": "Standard"}], [SEARCH]),
            ("needs a reason and the date", [{**RULE, "reviewed": ""}], [SEARCH]),
            ("in sources.json but not in SKILL.md", [RULE, {**RULE, "id": "R9"}], [SEARCH]),
            ("where you searched", [RULE], []),
            ("has no licence", [RULE], [{**SEARCH, "licence": ""}]),
        ]:
            with self.subTest(message):
                self.sources(rules, searched)
                self.stops(gate.check_skills(self.plugin, CONFIG), message)

    def test_example(self):
        self.write("README.md", "\n".join(CONFIG["readme_parts"]))
        self.write("evals/one/prompt.md", "Hello")
        self.stops(gate.check_example(self.plugin, CONFIG), "has no grader")
        self.write("evals/one/graders/a.md", "x")
        self.assertEqual(gate.check_example(self.plugin, CONFIG), [])
        self.write("README.md", "Hello")
        self.stops(gate.check_example(self.plugin, CONFIG), "4. Undo")

    def test_plugin_tests_run_on_their_own(self):
        self.stops(gate.check_tests(self.plugin, CONFIG), "no tests")
        self.write("tests/test_a.py", "import unittest\nclass A(unittest.TestCase):\n    def test(self): pass\n")
        self.assertEqual(gate.check_tests(self.plugin, CONFIG), [])
        (self.root / "shared.txt").write_text("x", encoding="utf-8")
        self.write("tests/test_a.py", "import unittest\nclass A(unittest.TestCase):\n    def test(self): open('../../shared.txt')\n")
        self.stops(gate.check_tests(self.plugin, CONFIG), "fail on their own")

    def test_validation_is_not_skipped_in_silence_in_ci(self):
        with mock.patch.object(gate.shutil, "which", return_value=None):
            self.assertEqual(gate.check_validate(self.root, False), [])
            self.stops(gate.check_validate(self.root, True), "not installed")


if __name__ == "__main__":
    unittest.main()
