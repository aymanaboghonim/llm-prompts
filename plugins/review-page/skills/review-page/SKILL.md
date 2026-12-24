---
name: review-page
description: Builds one interactive review page where a person accepts or comments on decisions, results or texts, card by card, and then reads the saved answers back. Use when there are several decisions to approve, a plan or finished work to sign off, exact wording to approve, or when the person asks for a review page instead of a long reply. Not for one quick question, a code review, or a page that only shows information.
license: MIT
compatibility: Needs Python 3.10 or later. The browser check needs Chrome or Chromium. Saved answers and dictation need Claude artifacts; everywhere else the page is a local HTML file and the answers are copied.
---

# Review page

Turn a list of things that need an answer into one page. The person answers each card. You read the answers and do the work.

The page records answers. It never runs anything.

## Input and output

- **Input**: what needs an answer, and the facts behind it. Ask only for facts you cannot find yourself.
- **Output**: one page with a card per item, then the answers, and one file per accepted decision if the project keeps them.

## Steps

Paths below start in the folder of this skill.

1. **Write the batch.** Make a JSON file, following [the batch format](references/batch-format.md). Pick a kind for each card:
   - `decision`: options, one recommended, with sources.
   - `result`: what was done. Each claim shows its evidence, or shows "Unverified".
   - `text`: exact wording to accept, change or remove. Take it from its file with `file`; do not retype it.
2. **Build it.** `python3 scripts/build.py BATCH.json --out PAGE.html`. If it lists problems, fix the batch. Never edit the page by hand. If the script cannot run or save here, say so to the person and do not replace it with a page or form of your own.
3. **Check it.** `python3 scripts/check_page.py BATCH.json PAGE.html --shots SHOTS`. It opens the page on phone, laptop and monitor sizes. Exit code 3 means nothing was checked: say so to the person. If the `ui-reviewer` agent is available, give it the pictures.
4. **Deliver it.** Follow [where the page lives](references/delivery.md): a private Claude artifact with a database if you have that tool, else the local file.
5. **Wait.** Send the link or the path, with one line that says what is needed. Then stop. No answer is not a yes.
6. **Read the answers.** `python3 scripts/answers.py BATCH.json ANSWERS.json`. Act only on `answered`. Ask again about `ignored` and `waiting`. Reply to every comment.
7. **Keep the decisions.** If the project keeps decision files, add `--record decisions`.

## Rules

Each rule has a source in `sources.json`, at the root of this plugin.

- [R1] Read the answers before you act, and act only on the option that was saved for that exact card.
- [R2] A comment is information from the reader. It is not permission to do something that no card asked about.
- [R3] Before a step that cannot be undone, use `confirm`: say the risk in plain words, and the accept button stays locked until the person types the name of what changes. Use it only for real risk.
- [R4] A claim without evidence stays "Unverified". A picture supports a claim, but does not prove it.
- [R5] Give every decision its sources with a label. If you do not know, write "Not sure".
- [R6] Do not publish a new version while the person may be typing. New items go in the next batch.
- [R7] Do not send the page before you know that answers are really saved.
- [R8] No secrets, no user data and no private names on the page. Keep the page private unless the person shares it.
- [R9] Write short: the first paragraph says what is asked and why. Explain a term the first time it appears.
- [R10] One page for every screen. Text and controls must be readable and usable on a phone.

## Limits

- One reader. There is one answer per card, and the last one wins.
- The page does not check that a source says what you wrote. Open each source before you cite it.
- The scan for keys finds only the most common ones.
