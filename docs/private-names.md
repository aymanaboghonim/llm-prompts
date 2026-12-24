# Private names

**The rule:** never write the name of a private project, a client, or a person who did not agree. Write what it is instead, for example "a real project" or "a client in health care".

A rule in a file cannot hold the names, because the file is public. So the rule is here, and the names stay with you:

| What | Where |
| :-- | :-- |
| The rule and the check | This repo |
| The names | A file on your computer, `~/.config/agent-groundwork/private-names.txt`, one name on each line |
| A copy for CI | The GitHub secret `PRIVATE_NAMES` |

When it finds a name, it says where, and which line of your list. It never prints the name:

```text
FAIL  Private names (4 on the list)
      README.md, line 12: the name on line 2 of your list
```

`Blue Fox` also finds `blue-fox`, `blue_fox` and `BlueFox`.

## Start

**You have no private names.** The check stops when there is no list, so that a missing list never looks like a pass. Make an empty one, from any folder:

```bash
mkdir -p ~/.config/agent-groundwork && touch ~/.config/agent-groundwork/private-names.txt
```

**You own a copy of this repo.** Run this from its folder. It asks for the names, and saves both copies:

```bash
REPO=you/your-repo scripts/setup-private-names.sh
```

**Before you send a text somewhere else**, such as an issue:

```bash
python3 scripts/private-names.py text < draft.md
```

## What it cannot do

- It finds a name that is written. It does not see a text that describes the project without its name, or a name inside an image.
- Commits that are already on `main` are not checked again. The files are.
- GitHub gives no secrets to pull requests from forks, so the check fails there and the owner runs it. It is skipped for Dependabot, and runs on `main` after the merge.
- People who can push a branch to this repo could read the secret with a workflow of their own. Give that right only to people who may know the names.
- We do not store a hash of the names, because a short name is easy to guess from its hash.

The design is our own choice. How GitHub handles secrets: [using secrets in GitHub Actions](https://docs.github.com/actions/security-guides/using-secrets-in-github-actions).
