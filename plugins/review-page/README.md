# review-page

Ask your agent for one page with everything that needs your answer. Accept or comment on each card. The agent reads your answers and does the work.

![A review page with one decision card, and a list of the cards beside it](docs/page.png)

Use it when there are several decisions to make, finished work to sign off, or exact wording to approve. For one quick question, a normal reply is faster.

## Try it

You need Claude Code and Python 3.10 or later. It takes about five minutes, and changes nothing outside the page and its batch file.

### 1. Install

```bash
claude plugin marketplace add aymanaboghonim/agent-groundwork
claude plugin install review-page@agent-groundwork
```

### 2. Ask

Open Claude Code in any folder and paste this:

```text
I am planning a small notes app. Make me a review page with three decisions:
where to store the notes, whether to add login now, and which system to support first.
Recommend one option for each, with your sources.
```

### 3. What you should see

One page with three cards. Each has a recommendation, the other options, and sources with a label such as "Official docs" or "Not sure". When you accept a card, the whole card changes color and says "Accepted".

- **With Claude artifacts**, you get a private link and your answers are saved for the agent. Write "done" when you finish.
- **Without them**, you get an HTML file. Press "Copy answers" at the end and paste them to the agent.

### 4. Undo

```bash
claude plugin uninstall review-page@agent-groundwork
claude plugin marketplace remove agent-groundwork
```

Then delete the page and its batch file.

**It did not work?** [Tell us what happened](https://github.com/aymanaboghonim/agent-groundwork/issues/new?title=review-page%200.1.2%3A%20the%20example%20did%20not%20work).

## See it without an agent

From a copy of this repo:

```bash
cd plugins/review-page
python3 skills/review-page/scripts/build.py examples/storage.json --out page.html
```

Open `page.html` in a browser. [The same page in Arabic](examples/storage.ar.json) reads right to left.

## What it does for you

- **Nothing is approved by accident.** An answer belongs to one version of a card. If the card changes, it asks again.
- **You see what is not proven.** A claim without evidence says "Unverified".
- **Risky steps slow you down.** The accept button stays locked until you type the name of what changes.
- **Your text is safe.** What you type is kept in your browser until you save it.
- **One page for every screen**, from a small phone to a 27 inch monitor, also turned to portrait, in English or Arabic, with five color themes.
- **Decisions stay with the code**, as one Markdown file each, if you want that.

## Where it works

| Part | Status |
| :-- | :-- |
| Page as a local file | Tested in Chromium on Linux, by our automatic check. Other browsers should work |
| Saved answers | Claude only. Tested by a person on claude.ai, 2026-12-24 |
| Dictation | Claude only. Not tested yet in this version |
| The skill in Claude Code | Should work. No full run by a person yet |
| The skill in other agents that read `SKILL.md` | Should work, with the local file |

## Inside

- [The skill](skills/review-page/SKILL.md) and [the batch format](skills/review-page/references/batch-format.md).
- `ui-reviewer`: a read-only agent that looks at pictures of a finished page and reports what is wrong.
- [The source of every rule](sources.json), and what we looked at before we built this.

MIT licence.
