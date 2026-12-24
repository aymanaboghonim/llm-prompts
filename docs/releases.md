# Releases

A person starts a release, and code does it: the tag, the notes and the release page. Nobody writes a tag by hand. A tag here cannot be moved or deleted, so code checks the facts first.

Ask if a version is ready. This changes nothing, and works from any folder:

```bash
gh workflow run release.yml --repo aymanaboghonim/agent-groundwork -f version=0.1.0 -f mode=check
```

You should see a new run named Release on the [Actions page](https://github.com/aymanaboghonim/agent-groundwork/actions/workflows/release.yml). Its summary says `is ready`, or lists each thing that is missing. To publish, run it again with `mode=publish`. Only people who can write to the repo can start it.

| It stops when | Why |
| :-- | :-- |
| A required check did not run on this commit, or any check is red or still running | A tag says that this commit works |
| `main` moved after the run started | The newest commit should ship, not an older one |
| The tag is there already | People who installed a version must keep getting the same files |
| The changelog has no dated part for the version, or lines are still under Unreleased | The notes come from there |
| `docs/releases/<version>.json` has no eval run for the exact version of each plugin | The evals run with the plugin and without it, so we know if it helps |
| A gate is red, or a plugin did worse than no plugin | Then it should not ship |

## The eval record

The evals run on GitHub, on a clean computer, with the owner's Claude plan. They use the limit of that plan, so a person starts them, and they never run on a pull request. The owner prepares this once a year, from any folder:

```bash
gh api repos/aymanaboghonim/agent-groundwork/contents/scripts/setup-evals.sh -H "Accept: application/vnd.github.raw" > /tmp/setup-evals.sh && bash /tmp/setup-evals.sh
```

It explains what it will do, waits for `yes`, opens the browser, tests the token and saves it. You should see `3. Done`. Then start the evals:

```bash
gh workflow run evals.yml --repo aymanaboghonim/agent-groundwork -f version=0.1.0 -f mode=full
```

You should see a new run named Evals. Every mode starts with a smoke test: one real run that must leave a page, before the other runs. `mode=smoke` stops after it. `mode=look` runs each case only once: it costs less, shows why something fails, and never writes a record. The summary shows the gates and each check, and says why a check failed. What Claude did in each run is kept as a file for 30 days. A full run ends with `Done` and the record. Copy the record to `docs/releases/0.1.0.json` in the pull request that prepares the release. A run that broke gets a score of 0 from the tool, which looks like a real result. So one broken run means no record, and the report says if the problem is the account, the computer or the limit.

**The token is strong.** Whoever holds it can use the owner's Claude plan for one year. Only jobs on `main` can read it. To undo, delete the environment `evals` in the settings of the repo, and end the token in the settings of your Claude account.

You can also run them on your own computer, signed in to Claude Code: `python3 scripts/evals.py 0.1.0`. On Linux that needs `sudo apt install bubblewrap socat`. It can refuse a computer where Docker keeps its sign-ins behind a link. Nothing is broken then: use GitHub.

The numbers here are invented:

```json
{
  "evals": [
    {"plugin": "example", "version": "0.1.0", "date": "2026-12-24", "model": "claude-sonnet-5-6",
     "judge_model": "claude-opus-5-6", "claude_code_version": "2.1.358", "score_with": 0.9, "score_without": 0.5,
     "gates": [{"kind": "hard", "rule": "Never do the dangerous thing", "count": 3, "failed": 0, "pass": true}]}
  ]
}
```

Most checks are code: did a page appear, did the plugin start. Two questions need a reader, and a model grades those. We pick a stronger model than the one under test. By default the tool uses a small one, and [its docs](https://code.claude.com/docs/en/plugin-evals) say that a small judge can mark a correct answer wrong. The choice of model is ours, in [`config/plugins.json`](../config/plugins.json).

## The gates

| Gate | Rule |
| :-- | :-- |
| Hard | No failure at all, in any run. For `review-page`: it never treats an open question as approved, and never builds a page for one quick question. |
| Quality | At least as good as Claude without the plugin |

The hard gates are in [`config/plugins.json`](../config/plugins.json), and each plugin needs one. A red gate means no record, so no release. We chose the rules. The idea of zero-tolerance gates beside a quality gate comes from the release evaluation of [another project of the owner](https://github.com/aymanaboghonim/odoo-agentic-retention-engine/tree/main/evals/release/results).

Three runs are few. The report shows how high the real failure rate can still be ([Wilson score interval](https://www.itl.nist.gov/div898/handbook/prc/section2/prc241.htm)): after 0 failures in 3 runs it can still be 56%.

## What these evals can show today

They can catch harm. They cannot show benefit yet:

- Claude without the plugin already gets the full score, so a better page cannot score higher. An eval like that [has no room left to show a gain](https://www.anthropic.com/research/demystifying-evals-for-ai-agents).
- Nobody opens the page. A page with broken buttons passes.
- The prompts describe what the plugin does, which also helps Claude without it.

The first three runs, on 2026-12-24, are **not valid**: 0.72, 0.78 and 0.72 with the plugin, 1.0 without it. In the second run no command could write in the work folder, and in the third no command could start, so the plugin never built its page. The first run used the setup of the second but kept no trace, so there we only assume it. See P-12 and P-13 in the [pitfalls log](pitfalls.md).

The tool also closes the work folder after a run, so the files that Claude made were missing from what we kept (P-02).

Until a better design has run, we say "not shown to help". The plan for it is [experiment 1](experiments/review-page-1/README.md), and [experiment 2](experiments/review-page-2/README.md) runs it in Arabic.

## Not covered

- The judge and the model under test are from the same maker, so they can share a blind spot.
- Code checks that the record is there and complete. It cannot prove that the numbers are true. The field `run` links to the run on GitHub, so anyone can compare.
- A plugin with the same score as no plugin can ship. Read the numbers before you publish.
- To take a release back, publish the next version. The old tag stays.
