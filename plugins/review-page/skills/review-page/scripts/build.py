#!/usr/bin/env python3
"""Build one review page from a batch file. Standard library only.

  python3 build.py BATCH.json --out PAGE.html

It stops, and writes nothing, when the batch breaks a rule.
The batch format is in references/batch-format.md.
"""

import argparse
import hashlib
import html
import json
import re
import sys
import unicodedata
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
LABELS = ("Standard", "Research", "Official docs", "Best practice", "Measured", "Our choice", "Not sure")
NO_LINK = ("Measured", "Our choice", "Not sure")
KINDS = ("decision", "result", "text")
# A screenshot supports a claim but does not prove it, so it is not in this list.
PROOF = ("ci", "commit", "pull-request", "log", "eval", "file")
MAX_BLOCK = 400_000
# A small safety net for the most common keys. It does not replace a secret scanner.
SECRETS = {
    "a private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "a GitHub token": r"\b(gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})",
    "an AWS key": r"\b(AKIA|ASIA)[A-Z0-9]{16}\b",
    "a Google key": r"\bAIza[A-Za-z0-9_-]{35}",
    "an API key": r"\bsk-[A-Za-z0-9_-]{24,}",
    "a Slack token": r"\bxox[abprs]-[A-Za-z0-9-]{10,}",
}


class BatchError(Exception):
    """Holds every problem found, so that they can be fixed in one go."""


class Reader:
    """Reads the batch and collects problems, each with the place it was found."""

    def __init__(self, folder, lang):
        self.folder, self.lang, self.problems = folder.resolve(), lang, []

    def bad(self, where, message):
        self.problems.append(f"{where}: {message}")

    def obj(self, value, where, required, optional=()):
        if not isinstance(value, dict):
            self.bad(where, "must be an object")
            return {}
        for key in required:
            if key not in value:
                self.bad(where, f"'{key}' is missing")
        for key in value:
            if key not in required and key not in optional:
                self.bad(where, f"unknown key '{key}'")
        return value

    def items(self, value, where):
        if not isinstance(value, list):
            self.bad(where, "must be a list")
            return []
        return value

    def text(self, value, where, prose=True):
        if not isinstance(value, str) or not value.strip():
            self.bad(where, "must be text that is not empty")
            return ""
        if prose and self.lang == "ar" and not starts_arabic(value):
            self.bad(where, "an Arabic page needs lines that start with an Arabic word")
        return value

    def id(self, value, where):
        if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", value) or len(value) > 60:
            self.bad(where, "an id uses a-z, 0-9 and single hyphens, up to 60 characters")
            return ""
        return value

    def url(self, value, where):
        if not isinstance(value, str) or not re.match(r"https://[^\s\"'<>]+$", value):
            self.bad(where, "a link must start with https://")
            return ""
        return value

    def file(self, spec, where):
        """Exact lines of a file inside the batch folder, so that nobody retypes them."""
        spec = self.obj(spec, where, ("path",), ("from", "to"))
        path = (self.folder / str(spec.get("path", ""))).resolve()
        if not path.is_relative_to(self.folder):
            self.bad(where, "the file is outside the folder of the batch")
            return ""
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError) as error:
            self.bad(where, f"cannot read the file ({type(error).__name__})")
            return ""
        first, last = spec.get("from", 1), spec.get("to", len(lines))
        if not (isinstance(first, int) and isinstance(last, int) and 1 <= first <= last <= len(lines)):
            self.bad(where, f"lines {first} to {last} are not in the file, which has {len(lines)}")
            return ""
        return "\n".join(lines[first - 1:last])

    def block(self, value, where):
        """A block of exact text: written in the batch, or taken from a file."""
        text = self.file(value["file"], f"{where}.file") if "file" in value else self.text(value.get("text"), f"{where}.text", prose=False)
        if len(text) > MAX_BLOCK:
            self.bad(where, f"longer than {MAX_BLOCK} characters")
        return text


def starts_arabic(text):
    """True when the first letter is Arabic. Signs and digits before it are fine."""
    for char in text:
        if char.isalpha():
            return unicodedata.name(char, "").startswith("ARABIC")
    return True


def read_card(r, raw, where):
    raw = r.obj(raw, where, ("id", "kind", "title", "context"),
                ("warning", "options", "claims", "text", "table", "code", "sources", "confirm", "accept"))
    kind = raw.get("kind")
    if kind not in KINDS:
        r.bad(f"{where}.kind", f"must be one of: {', '.join(KINDS)}")
    card = {
        "id": r.id(raw.get("id"), f"{where}.id"), "kind": kind, "title": r.text(raw.get("title"), f"{where}.title"),
        "context": [r.text(p, f"{where}.context") for p in r.items(raw.get("context"), f"{where}.context")],
        "options": [], "claims": [], "sources": [],
    }
    if not card["context"]:
        r.bad(f"{where}.context", "needs at least one paragraph")
    for key in ("warning", "accept"):
        if key in raw:
            card[key] = r.text(raw[key], f"{where}.{key}")
    for i, o in enumerate(r.items(raw.get("options", []), f"{where}.options")):
        at = f"{where}.options[{i}]"
        o = r.obj(o, at, ("id", "title", "text"), ("recommended",))
        card["options"].append({"id": r.id(o.get("id"), f"{at}.id"), "title": r.text(o.get("title"), f"{at}.title"),
                                "text": r.text(o.get("text"), f"{at}.text"), "recommended": o.get("recommended") is True})
    ids = [o["id"] for o in card["options"]]
    if len(set(ids)) != len(ids):
        r.bad(f"{where}.options", "two options have the same id")
    if card["options"] and sum(o["recommended"] for o in card["options"]) != 1:
        r.bad(f"{where}.options", "exactly one option must be recommended")
    for i, x in enumerate(r.items(raw.get("claims", []), f"{where}.claims")):
        card["claims"].append(read_claim(r, x, f"{where}.claims[{i}]"))
    for i, x in enumerate(r.items(raw.get("sources", []), f"{where}.sources")):
        card["sources"].append(read_source(r, x, f"{where}.sources[{i}]"))
    if kind == "decision" and not (card["options"] and card["sources"]):
        r.bad(where, "a decision needs options and sources. A source can be 'Our choice' or 'Not sure'")
    if kind == "result" and not card["claims"]:
        r.bad(where, "a result needs claims")
    if (kind == "text") != ("text" in raw):
        r.bad(where, "a card has a 'text' block when, and only when, its kind is text")
    if "text" in raw:
        card["text"] = r.block(r.obj(raw["text"], f"{where}.text", (), ("text", "file")), f"{where}.text")
    if "table" in raw:
        card["table"] = read_table(r, raw["table"], f"{where}.table")
    if "code" in raw:
        at = f"{where}.code"
        value = r.obj(raw["code"], at, ("title",), ("text", "file", "diff"))
        card["code"] = {"title": r.text(value.get("title"), f"{at}.title"), "diff": value.get("diff") is True, "text": r.block(value, at)}
    if "confirm" in raw:
        at = f"{where}.confirm"
        value = r.obj(raw["confirm"], at, ("word", "risks"))
        risks = [r.text(x, f"{at}.risks") for x in r.items(value.get("risks"), f"{at}.risks")]
        if not risks:
            r.bad(f"{at}.risks", "say what can go wrong")
        card["confirm"] = {"word": r.text(value.get("word"), f"{at}.word", prose=False).strip(), "risks": risks}
    # An answer is saved with this value, so an answer to an older text never counts for the new one.
    card["rev"] = hashlib.sha256(json.dumps(card, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]
    return card


def read_claim(r, raw, where):
    raw = r.obj(raw, where, ("text",), ("means", "evidence"))
    claim = {"text": r.text(raw.get("text"), f"{where}.text"), "evidence": []}
    if "means" in raw:
        claim["means"] = r.text(raw["means"], f"{where}.means")
    verified = False
    for i, e in enumerate(r.items(raw.get("evidence", []), f"{where}.evidence")):
        at = f"{where}.evidence[{i}]"
        e = r.obj(e, at, ("type", "name"), ("url", "excerpt"))
        if e.get("type") not in (*PROOF, "screenshot"):
            r.bad(f"{at}.type", f"must be one of: {', '.join((*PROOF, 'screenshot'))}")
        if "url" not in e and "excerpt" not in e:
            r.bad(at, "needs a link or an excerpt")
        item = {"name": r.text(e.get("name"), f"{at}.name", prose=False)}
        if "url" in e:
            item["url"] = r.url(e["url"], f"{at}.url")
        if "excerpt" in e:
            item["excerpt"] = r.text(e["excerpt"], f"{at}.excerpt", prose=False)
        claim["evidence"].append(item)
        verified = verified or e.get("type") in PROOF
    claim["verified"] = verified
    return claim


def read_source(r, raw, where):
    raw = r.obj(raw, where, ("label", "text"), ("name", "url"))
    if raw.get("label") not in LABELS:
        r.bad(f"{where}.label", f"must be one of: {', '.join(LABELS)}")
    elif raw["label"] not in NO_LINK and not ("name" in raw and "url" in raw):
        r.bad(where, f"'{raw['label']}' needs the name of the source and its link")
    source = {"label": raw.get("label"), "text": r.text(raw.get("text"), f"{where}.text")}
    if "name" in raw:
        source["name"] = r.text(raw["name"], f"{where}.name", prose=False)
    if "url" in raw:
        source["url"] = r.url(raw["url"], f"{where}.url")
    return source


def read_table(r, raw, where):
    raw = r.obj(raw, where, ("head", "rows"))
    head = [r.text(x, f"{where}.head", prose=False) for x in r.items(raw.get("head"), f"{where}.head")]
    rows = []
    for i, row in enumerate(r.items(raw.get("rows"), f"{where}.rows")):
        cells = [r.text(x, f"{where}.rows[{i}]", prose=False) for x in r.items(row, f"{where}.rows[{i}]")]
        if len(cells) != len(head):
            r.bad(f"{where}.rows[{i}]", f"has {len(cells)} cells, not {len(head)}")
        rows.append(cells)
    return {"head": head, "rows": rows}


def read_batch(path):
    """Return the checked batch, or raise BatchError with every problem."""
    path = Path(path)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise BatchError(f"{path}: cannot be read as JSON ({error})") from error
    lang = raw.get("lang") if isinstance(raw, dict) else None
    languages = sorted(p.stem for p in (SKILL / "labels").glob("*.json"))
    r = Reader(path.parent, lang)
    raw = r.obj(raw, "batch", ("id", "lang", "title", "summary", "cards"))
    if lang not in languages:
        r.bad("lang", f"must be one of: {', '.join(languages)}")
    batch = {"id": r.id(raw.get("id"), "id"), "lang": lang, "title": r.text(raw.get("title"), "title"),
             "summary": [r.text(x, "summary") for x in r.items(raw.get("summary"), "summary")],
             "cards": [read_card(r, c, f"cards[{i}]") for i, c in enumerate(r.items(raw.get("cards"), "cards"))]}
    if not batch["cards"]:
        r.bad("cards", "needs at least one card")
    ids = [c["id"] for c in batch["cards"]]
    for repeated in sorted({i for i in ids if i and ids.count(i) > 1}):
        r.bad("cards", f"two cards have the id '{repeated}'")
    everything = "\n".join(strings(batch))
    for name, pattern in SECRETS.items():
        if re.search(pattern, everything):
            r.bad("batch", f"it seems to hold {name}. Take it out before you build the page")
    if r.problems:
        raise BatchError("\n".join(r.problems))
    return batch


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, (dict, list)):
        for item in value.values() if isinstance(value, dict) else value:
            yield from strings(item)


def palette_css(config):
    def rule(selector, p):
        colors = "".join(f"--{k}:{v};" for k, v in p.items() if k != "scheme")
        return f"{selector}{{color-scheme:{p['scheme']};{colors}}}"
    light, dark = (config["palettes"][config["auto"][k]] for k in ("light", "dark"))
    return "\n".join([
        rule(":root", light), f"@media(prefers-color-scheme:dark){{{rule(':root', dark)}}}",
        rule(":root[data-theme=light]", light), rule(":root[data-theme=dark]", dark),
        *(rule(f":root[data-pal={name}][data-pal]", p) for name, p in config["palettes"].items())])


def render(batch):
    template = (SKILL / "templates" / "page.html").read_text(encoding="utf-8")
    colors = json.loads((SKILL / "templates" / "palettes.json").read_text(encoding="utf-8"))
    labels = json.loads((SKILL / "labels" / f"{batch['lang']}.json").read_text(encoding="utf-8"))
    data = {"batch": batch["id"], "cards": batch["cards"], "labels": labels, "auto": colors["auto"],
            "palettes": {name: p["bg"] for name, p in colors["palettes"].items()}}
    values = {
        "LANG": batch["lang"], "DIR": labels["dir"], "TITLE": html.escape(batch["title"]),
        "SUMMARY": "\n".join(f"<p>{html.escape(line)}</p>" for line in batch["summary"]),
        "PALETTES": palette_css(colors),
        # "<" is written as an escape, so no text in a card can close the script.
        "DATA": json.dumps(data, ensure_ascii=False).replace("<", "\\u003c"),
    }
    # One pass: a value that itself holds a {{NAME}} is never filled in again.
    return re.sub(r"\{\{([A-Z]+)\}\}", lambda m: values[m[1]], template)


def main():
    parser = argparse.ArgumentParser(description="Build one review page from a batch file.")
    parser.add_argument("batch")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    try:
        batch = read_batch(args.batch)
    except BatchError as error:
        print(f"The batch has problems, so no page was written:\n{error}", file=sys.stderr)
        return 1
    Path(args.out).write_text(render(batch), encoding="utf-8")
    unverified = sum(not c["verified"] for card in batch["cards"] for c in card["claims"])
    print(f"{args.out}: {len(batch['cards'])} cards, {unverified} unverified claims")
    return 0


if __name__ == "__main__":
    sys.exit(main())
