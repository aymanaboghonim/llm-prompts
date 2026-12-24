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
| Workflows | An action not pinned to a full commit, missing permissions, no time limit, `pull_request_target` | `make check` |
| Secrets | A key or token anywhere in the git history (gitleaks, pinned by checksum) | `make check` |
| Private names | The name of a client, a private project or a person, in a file, a file name, a branch, a commit or a pull request | `make check` |
| Pull request | A wrong branch name or title, or a review card for another commit | CI |
| Sensitive files | A change to workflows, config, scripts or the guard that does not say its risk in plain words | CI |
| CodeQL | Known security problems in Python and in the workflows | CI |
| Main branch | A direct push, a force push, or a merge with a red check, for everyone | GitHub, from [repo settings](repo-settings.md) |
| Settings | A GitHub setting that no longer matches the file | Weekly check |

Dependabot opens a weekly pull request when an action has a new version, at least seven days after its release.

## While you work

The gates above run on a pull request. [The guard](working-guard.md) stops a dangerous command on your computer, before it runs.

## What is not covered yet

- Evals, licences and sources. They start with the first skill.
- A model can review a change, but that is help, not a gate.

## Why these

- Pinning to a full commit, least permissions and care with `pull_request_target`: [GitHub, secure use of Actions](https://docs.github.com/en/actions/reference/security/secure-use).
- Titles: [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/).
- The review card, the length limit and the time limits are our own choices.
