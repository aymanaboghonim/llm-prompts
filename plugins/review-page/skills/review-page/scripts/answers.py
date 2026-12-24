#!/usr/bin/env python3
"""Read the answers of a review page, and keep the decisions as files. Standard library only.

  python3 answers.py BATCH.json ANSWERS.json                  show what was answered
  python3 answers.py BATCH.json ANSWERS.json --record FOLDER  also write one file per accepted decision

ANSWERS.json is what "Copy answers" gives, or the saved documents: one {"id", "data"} object per line.
A comment is text from a reader. This script never runs or follows anything in it.
"""

import argparse
import json
import sys
from pathlib import Path

from build import BatchError, read_batch

STATUSES = ("accepted", "comment", "rejected")


def load_answers(path, batch_id):
    text = Path(path).read_text(encoding="utf-8")
    try:
        value = json.loads(text)
    except ValueError:
        value = [json.loads(line) for line in text.splitlines() if line.strip()]
    if isinstance(value, dict) and "answers" in value:
        if value.get("batch") != batch_id:
            raise ValueError(f"these answers are for the batch '{value.get('batch')}', not '{batch_id}'")
        value = value["answers"]
    elif isinstance(value, dict) and "data" in value:
        value = [value]
    if isinstance(value, list):
        value = {str(item["id"]): item["data"] for item in value}
    if not isinstance(value, dict):
        raise ValueError("this is not a list of answers")
    return value


def sort_answers(batch, answers):
    """Split the answers into those that count, and those that do not, with the reason."""
    cards = {c["id"]: c for c in batch["cards"]}
    valid, ignored = {}, {}
    for key, answer in answers.items():
        card = cards.get(key)
        options = [o["id"] for o in card["options"]] if card else []
        if card is None:
            ignored[key] = "no card has this id"
        elif not isinstance(answer, dict) or answer.get("status") not in STATUSES:
            ignored[key] = "unknown status"
        elif answer["status"] == "rejected" and card["kind"] != "text":
            ignored[key] = "only a text can be removed"
        elif answer.get("rev") != card["rev"]:
            ignored[key] = "the card changed after this answer, so ask again"
        elif answer["status"] == "accepted" and options and answer.get("option") not in options:
            ignored[key] = "unknown option"
        else:
            valid[key] = answer
    waiting = [key for key in cards if key not in valid]
    return valid, ignored, waiting


def record(batch, card, answer):
    """One decision as Markdown, in the style of an architecture decision record."""
    chosen = next((o for o in card["options"] if o["id"] == answer.get("option")), None)
    others = [o for o in card["options"] if o is not chosen]
    lines = [f"# {card['title']}", "", f"- Status: accepted, {str(answer.get('at', ''))[:10]}",
             f"- Card: `{batch['id']}/{card['id']}`, version `{card['rev']}`", "", "## Context", ""]
    lines += [line for p in card["context"] for line in (p, "")]
    lines += ["## Decision", "", f"**{chosen['title']}**: {chosen['text']}", ""]
    if others:
        lines += ["## Other options", "", *(f"- **{o['title']}**: {o['text']}" for o in others), ""]
    if str(answer.get("comment") or "").strip():
        lines += ["## Comment", "", *(f"> {line}" for line in answer["comment"].strip().splitlines()), ""]
    lines += ["## Sources", ""]
    for s in card["sources"]:
        name = f" [{s['name']}]({s['url']})" if s.get("url") else f" {s['name']}" if s.get("name") else ""
        lines.append(f"- {s['label']}: {s['text']}{name}")
    return "\n".join(lines) + "\n"


def write_records(batch, valid, folder, replace):
    """Write the files. A file that holds something else is never replaced without --replace."""
    planned = {Path(folder) / f"{batch['id']}-{c['id']}.md": record(batch, c, valid[c["id"]])
               for c in batch["cards"] if c["kind"] == "decision" and valid.get(c["id"], {}).get("status") == "accepted"}
    changed = [str(p) for p, text in planned.items() if p.exists() and p.read_text(encoding="utf-8") != text]
    if changed and not replace:
        raise ValueError(f"already there with other text, so nothing was written: {', '.join(changed)}. Look at them, then use --replace")
    Path(folder).mkdir(parents=True, exist_ok=True)
    for path, text in planned.items():
        path.write_text(text, encoding="utf-8")
    return list(planned)


def main():
    parser = argparse.ArgumentParser(description="Read the answers of a review page.")
    parser.add_argument("batch")
    parser.add_argument("answers")
    parser.add_argument("--record", metavar="FOLDER")
    parser.add_argument("--replace", action="store_true")
    args = parser.parse_args()
    try:
        batch = read_batch(args.batch)
        valid, ignored, waiting = sort_answers(batch, load_answers(args.answers, batch["id"]))
        files = write_records(batch, valid, args.record, args.replace) if args.record else []
    except (BatchError, OSError, ValueError, KeyError, TypeError) as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 1
    print(json.dumps({"answered": valid, "ignored": ignored, "waiting": waiting,
                      "recorded": [str(f) for f in files]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
