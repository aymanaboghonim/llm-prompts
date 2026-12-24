# Repo settings as code

The settings of this repo live in [`config/repo-settings.json`](../config/repo-settings.json): the description, the topics, the merge options, the security switches, and the rules that protect `main` and the tags. To change a setting, change the file in a pull request.

| When | What runs | Changes GitHub? |
| :-- | :-- | :-- |
| A pull request changes the file | `plan` shows what would change | No |
| The pull request is merged | `apply` sends only what differs, then reads GitHub again to prove it | Yes |
| Every day | `check` fails if someone changed a setting by hand | No |

A difference found by the daily check is reported, not undone, because a person may have had a reason. Start the workflow with `apply` to bring the file back. A ruleset that is not in the file is never deleted by the script.

Try it without changing anything:

```bash
GITHUB_REPOSITORY=aymanaboghonim/agent-groundwork GITHUB_TOKEN="$(gh auth token)" python3 scripts/settings.py plan
```

## The one human step

The normal token of a workflow cannot change settings, so the owner creates one token, once:

```bash
scripts/setup-token.sh --dry-run   # what it will do
scripts/setup-token.sh             # do it
```

GitHub creates these tokens in the browser only. The script does the rest: it creates the environment, opens the page with the form filled in, waits for the token in a hidden prompt, tests it, and saves it.

- The token is for this repo only, and only jobs on `main` can read it.
- It has two write permissions. **Administration** changes the settings. **Contents** is there because GitHub shows the merge settings only to a token that has it.
- It is a strong token: whoever holds it can change this repo. That is why it ends after 180 days (our choice). The daily check fails 14 days before that, and you run the script again.

## The record

Each run writes who started it, the commit, every setting before, and every request with its answer. The full state before and after is kept as a file for 90 days. GitHub also lists each run under Deployments, and the history of the file shows who asked for what.

## Limits

- GitHub stops scheduled workflows in a public repo after 60 days without activity.
- An admin can still change a rule by hand. The daily check finds it, up to a day later.

## Sources

- [Rulesets API](https://docs.github.com/en/rest/repos/rules) and [environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments)
- [Fine-grained tokens, with links that fill in the form](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens)
