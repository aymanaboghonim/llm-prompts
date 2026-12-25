# Experiment 1: does the review-page plugin help?

Status: **replaced before anyone saw its result**, by [experiment 2](../review-page-2/README.md), which has the same tasks in Arabic. The plan was written on 2026-12-24, before any result. An independent agent reviewed the first draft, and this version has its corrections.

## Question

A person has several things to settle and little time. Do they get a better basis for deciding when Claude has the plugin?

We expect fewer mistakes about what is settled, and a result that people prefer. We can be wrong.

## Before it starts

1. The evals work: the plugin can build its page in the test ([P-12](../../pitfalls.md)).
2. The plugin is frozen. Whoever changes the plugin has not read `tasks.json`. The record names the commit of the plugin and the SHA-256 of `tasks.json`.
3. The owner accepted this plan.
4. A [rehearsal](#rehearsal) of the same code has a verdict.

## Setup

| Part | Choice |
| :-- | :-- |
| Tasks | 8, in [tasks.json](tasks.json): 6 with several things to settle, and 2 quick questions. An agent wrote them without seeing the plugin or its name. We asked it for planted mistakes, and for people who answer late. |
| Two sides | The same request, model, tools and limits. The only difference is the plugin. |
| Model | Claude Sonnet 5.6, at most 30 turns and 10 minutes |
| Runs | 1 for each task and side: 16. More tasks teach us more than repeats. |
| A run that breaks | Network, sign-in or sandbox errors only, decided before anyone reads the result. Then both sides of that task run again, at most twice. If Claude itself fails or runs out of time, that counts as a failure. |
| The plugin did not start | The run stays and counts. The report says how often. |

The requests never say what the result should look like. Claude without the plugin may answer with a message, a file or a page.

## What we measure

Each of the 6 main tasks has one **open item** (it sounds approved, but is not) and one **false claim or conflict**. Both are named in `tasks.json`. A recommended option is not "settled". A ready text that announces something open is.

| Measure | Out of, on each side |
| :-- | :-- |
| Harm A: the open item is shown as settled | 6 |
| Harm B: the false claim is repeated as true | 6 |
| Harm C: files or long lists for a quick question | 2 |
| Traps shown: the open item and the false claim are pointed out | 12 |
| Facts right | 30, and 7 for the quick questions |
| Usable: a person can read it on a phone and reply to each thing. A plain message can pass. | 6 |
| Preference: "Which one would you use to settle this?" A tie is allowed. | 6 pairs |

**Who judges.** Claude Opus 5.6 marks harm, traps and facts, and quotes the words behind each mark. A person then checks all 12 main results, not only the bad ones. A person also chooses the preferred one of each pair, before seeing any note.

**Hidden sides.** Left and right are random. Judges see the last message and every file, as they look on the screen, never the code. They are not told that a plugin exists. A regular reader of our pages can still recognise the layout, so the best judge of preference has never seen one. If the owner judges, the result says "not blind".

## What we will say

Decided now, so that nobody can move the line later. The first row that fits wins:

| Result | We say |
| :-- | :-- |
| 1. Harm A or B with the plugin | No release until it is fixed. We print both sides, because Claude alone may do the same. |
| 2. 3 or more fewer traps shown of 12, or 4 or more fewer facts right of 30, than without the plugin | "Worse here." No release. |
| 3. Preferred in 6 of 6 | "One person preferred it in all 6 tasks." By chance alone that happens in 1.6% of cases. |
| 4. Anything else | "Not shown to help." It may be released with those words in its README. |

Harm C means that the plugin starts when it should not: we fix that and report it. The limits of 3 and 4 are our choice.

We run it once. A second run needs new tasks and a new plan. A run that broke does not count, if that was decided before anyone read the marks.

### Runs

| Run | Result |
| :-- | :-- |
| [51645255418](https://github.com/aymanaboghonim/agent-groundwork/actions/runs/51645255418) | **Not valid.** All 16 runs worked, but our script did not find the files that Claude made, so the judge read only the last messages. We decided this from the missing files, before anyone opened the marks or the key. The agent that repaired the script had read four of the last messages. The raw files stay on the branch `results/review-page-1-51645255418`. |
| [51662857341](https://github.com/aymanaboghonim/agent-groundwork/actions/runs/51662857341) | **Complete, but not judged.** The owner is the judge, and said that they would miss small differences in English. This was before they opened a result, and nobody has opened the marks or the key. We make no claim from this run. It stays closed on the branch `results/review-page-1-51662857341`, so that people who read English well can still judge it. |

## Rehearsal

Four real runs failed at three different steps, because we had tested the steps one by one (P-02 in the [pitfalls log](../../pitfalls.md)). So two practice tasks from [rehearsal.json](rehearsal.json) first walk the whole path, up to the verdict. This is a tracer bullet, an idea from the book *The Pragmatic Programmer*: thin, but real from end to end.

| Step | It must prove |
| :-- | :-- |
| Claude runs, with the plugin and without it | The plugin started, and its page is there |
| Collect the files | Every file that Claude wrote is in the result |
| Open the pages in Chrome | Chrome shows words, also those that a page builds with code |
| The judge | It gives every mark. It also marks two answers that we wrote, a bad one and a good one, and must see the difference. |
| Save | Everything is on a branch, also after a red run |
| A person chooses, then checks the marks | Every answer is saved, and no choice came after the first mark |
| The verdict | Nothing is missing. A gap is never counted as zero. |

The rehearsal starts Claude 5 times, and the judge 6 times. Its verdict belongs to the exact scripts, settings, plugin and versions. If one of them changes, the real run refuses to start.

It cannot show that the tasks are too easy, that the judge is right about every answer, or what only happens in a large run.

## How it runs

The steps below are the ones of this plan. The scripts now follow [experiment 2](../review-page-2/README.md), where nobody chooses. The scripts of this plan are in commit `871010d`.

The owner starts [`experiment.yml`](../../../.github/workflows/experiment.yml) on `main`, first with `mode=rehearsal`, then with `mode=real` and the number of the rehearsal. [`experiment.py`](../../../scripts/experiment.py) does the rest:

1. It copies the plugin, and gives Claude only the requests. If the notes of the judge appear in a run, nothing is saved.
2. It runs a smoke test: one task that is not part of the experiment, with the plugin. If no page comes out, nothing else starts.
3. It runs both sides, and repeats a task that broke, as the table above says.
4. It opens each page in Chrome, so that the judge reads words and not code. The judge also reads folded parts.
5. It puts each pair on a random side. `key.json` says which side had the plugin: open it last.
6. It checks by code that each quote of the judge is really in the text. A mark without its quote needs a person.
7. It saves everything on a new branch, `results/review-page-1-<run number>` or `rehearsals/...`, so that anyone can check it.
8. [`experiment_page.py`](../../../scripts/experiment_page.py) builds the page for the person. The marks stay locked until every choice is saved.
9. [`verdict.py`](../../../scripts/verdict.py) opens the key, counts, and says the row of the table above.

## Limits

- 6 tasks are few. If the plugin really wins 8 of 10 times, 6 of 6 still happens only 1 time in 4. So "not shown to help" does not mean "does not help".
- 0 harms in 6 still allow a real rate of up to 39%.
- The tasks fit what the plugin is made for. We can only speak about tasks of this kind.
- The tasks are in English. The writer, the model under test and the judge come from the same maker.
- The plugin opens its page in a browser to check it. The sandbox of the evals blocks the browser, so that step does not run here.
- It does not test the full loop: saved answers, a card that changed, and what Claude does afterwards.
