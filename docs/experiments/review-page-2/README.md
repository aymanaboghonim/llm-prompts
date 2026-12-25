# Experiment 2: the same question, in Arabic

Status: **not started**. The plan was written on 2026-12-24, before any result.

[Experiment 1](../review-page-1/README.md) has the question, the setup, the measures and the lines of the verdict. They are the same here. Only this is different:

| Part | Experiment 1 | Experiment 2 |
| :-- | :-- | :-- |
| Language of the requests, the notes and the facts | English | Egyptian Arabic, with technical words in English |
| Who judges | Not said in which language they read best | The owner, who reads Arabic best |

## Why

The owner is the judge. They said that they would miss small differences in English. They said it before they opened a result of experiment 1, and nobody has opened its marks or its key. So this change cannot favour a side.

Experiment 1 says that a second run needs new tasks, so that nobody learns from the first result. Here there was no result to learn from, so the tasks stay the same.

## The translation

- An agent translated [tasks.json](tasks.json). It saw only the English tasks: not the plugin, not its name, and no result.
- A test checks that both files have the same tasks, facts and numbers.
- The agent listed 14 places where the Arabic may read a little differently. Examples: "happy with deleting them in principle" became a slightly cooler phrase, and "2 trips" became one word, because Arabic has a form for two. Both sides get the same words.
- The owner has not checked the translation before the run, because the notes show the planted mistakes.

## Rehearsal

A new language is a new path: other letters, and a page that reads from right to left. So the two practice tasks are in Arabic too ([rehearsal.json](rehearsal.json)), and they go through every step again, up to the verdict.

## Runs

None yet.

## Limits

The [limits of experiment 1](../review-page-1/README.md#limits) stay, except the language. And two more:

- The owner knows how our pages look, so the result says "not blind".
- The tasks were written in English first. A person who thinks in Arabic might ask in another way.
