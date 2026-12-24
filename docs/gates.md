# Quality gates

If code can check a rule, code blocks it. We do not rely on anyone remembering, and that includes us.

Run everything on your computer (Linux on x86_64; the secret scan does not run on other systems yet) with one command:

```bash
make check
```

You should see `OK` from the tests, a list of checks that all say `ok`, and `no leaks found`. CI runs the same command on every pull request. To run it before each push too, turn it on once in your clone: `make setup`.

The check for private names needs a list. [How it works, and what to do if you have none](private-names.md).

| Gate | Blocks | Where |
| :-- | :-- | :-- |
| Tests | A gate that no longer blocks. Each one has a broken example on purpose. | `make check` |
| Files | Broken JSON, broken relative links, a pitfall without a guard | `make check` |
| Architecture | A plugin or a workflow that is in no picture of the [architecture page](architecture/README.md) | `make check` |
| Workflows | An action not pinned to a full commit, missing permissions, no time limit, `pull_request_target` | `make check` |
| Plugins | A plugin that needs a file outside its folder, an extra library, or another plugin without saying so | `make check` |
| Rules and sources | A rule without a label and a source, or a skill that does not say where we searched first | `make check` |
| Examples | A plugin without a copy-paste example, a way to undo it, or evals | `make check` |
| Pages | A review page that breaks on one of nine screen sizes, loses text, or hides an answer | `make check`, with Chrome or Chromium |
| Secrets | A key or token anywhere in the git history (gitleaks, pinned by checksum) | `make check` |
| Private names | The name of a client, a private project or a person, in a file, a file name, a branch, a commit or a pull request | `make check` |
| Pull request | A wrong branch name or title, or a review card for another commit | CI |
| Dangerous changes | A change that can open the repo, use a key, or switch off the guard, and does not say its risk in plain words. Only these get a warning on the review page too: a warning on every change is one that nobody reads. | CI |
| CodeQL | Known security problems in Python and in the workflows | CI |
| Main branch | A direct push, a force push, or a merge with a red check, for everyone | GitHub, from [repo settings](repo-settings.md) |
| Settings | A GitHub setting that no longer matches the file | Weekly check |

Dependabot opens a weekly pull request when an action has a new version, at least seven days after its release.

## While you work

The gates above run on a pull request. [The guard](working-guard.md) stops a dangerous command on your computer, before it runs.

## What is not covered yet

- Evals call a model and cost money, so they run by hand before a release. CI only checks that they exist, and [the release button](releases.md) stops without their results.
- CI checks that a source has a link. It does not check that the source says what we wrote.
- A plugin that changed but kept its version number.
- A model can review a change, but that is help, not a gate.

## Why these

- Pinning to a full commit, least permissions and care with `pull_request_target`: [GitHub, secure use of Actions](https://docs.github.com/en/actions/reference/security/secure-use).
- Titles: [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/).
- The review card, the length limit and the time limits are our own choices.
