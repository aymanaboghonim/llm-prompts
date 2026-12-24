# agent-groundwork

A review page and safety checks for people who build with AI coding agents. Each one comes with an example you can copy and run.

[![CI](https://github.com/aymanaboghonim/agent-groundwork/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/aymanaboghonim/agent-groundwork/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

> **Status: work in progress, before 0.1.0.** What is below works today, and this repo runs the checks on itself. The first plugin is here. More are planned.

## Try one in a minute

An agent can run a command that has no way back. The guard reads each command first. This example only asks the guard a question. It deletes nothing. You need `git` and Python 3.

```bash
git clone https://github.com/aymanaboghonim/agent-groundwork.git
cd agent-groundwork
echo '{"tool_name":"Bash","tool_input":{"command":"gh repo delete me/x"}}' | python3 scripts/guard.py
```

You should see `"permissionDecision": "deny"`, the risk in plain words, and the way back. To remove it, delete the folder.

## Install the first plugin

`review-page` turns a long list of questions from your agent into one page. You accept or comment on each card, and the agent reads your answers. You need Claude Code and Python 3.10 or later.

```bash
claude plugin marketplace add aymanaboghonim/agent-groundwork
claude plugin install review-page@agent-groundwork
```

You should see `Successfully installed plugin`. Then try [the example](plugins/review-page/README.md#2-ask), which also says how to remove it.

![A review page with one decision card, and a list of the cards beside it](plugins/review-page/docs/page.png)

## What works today

| What | What it does for you | Start here |
| :-- | :-- | :-- |
| Review page (plugin) | One page for decisions, results and texts that need your answer, in English or Arabic | [review-page](plugins/review-page/README.md) |
| Guard | Stops a dangerous command before Claude Code runs it, or asks you first and explains the risk | [Working guard](docs/working-guard.md) |
| Quality gates | One command checks tests, workflows, links and secrets, on your computer and in CI | [Gates](docs/gates.md) |
| Private names | Blocks the name of a client or a private project before it becomes public, and never prints it | [Private names](docs/private-names.md) |
| Repo settings as code | Keeps GitHub settings in a file, applies them after a merge, and tells you when someone changed them by hand | [Repo settings](docs/repo-settings.md) |
| Release button | Makes the tag and the notes, and stops when a check is red or a fact is missing | [Releases](docs/releases.md) |
| Docs site | Built from the pages of this repo, and stops on a broken link | [Docs site](docs/docs-site.md) |
| Pitfalls log | Our own mistakes, and what now stops each one | [Pitfalls](docs/pitfalls.md) |

Each page also says what is not covered. To see how the parts fit together, open the [architecture page](docs/architecture/README.md).

## What comes next

| Version | Planned |
| :-- | :-- |
| 0.1 | The first tagged version of what is here |
| 0.2 | Skills for the start of a project, and a skill that records a short demo video, with an agent that reviews it |
| 0.3 | CI guards you can add to your own repo |
| 0.4 | Safety tests for agents |

This is a plan, not a promise. The [changelog](CHANGELOG.md) says what is done.

## Why this exists

- **Code blocks, people decide.** An instruction can be forgotten, by a person or by an agent. If code can check a rule, code checks it.
- **Say where a rule comes from.** We link the source, or say that it is our own choice.
- **We use it on ourselves.** Every pull request here passes the same checks.

## Use these too

We build only what is missing. These already do their job well, so we point to them:

| Project | By | Good for | Licence |
| :-- | :-- | :-- | :-- |
| [Official Claude plugins](https://github.com/anthropics/claude-plugins-official) | Anthropic | Code review, security guidance, writing skills | Apache 2.0 for most. Some plugins differ, so read the licence of each one. |
| [awesome-copilot](https://github.com/github/awesome-copilot) | GitHub and its community | Agents, skills and instructions for Copilot | MIT |
| [agents-cli](https://github.com/google/agents-cli) | Google | Building and deploying agents with ADK | Apache 2.0 |
| [gitleaks](https://github.com/gitleaks/gitleaks) | Zachary Rice and contributors | Finding secrets in git history. Our secret check runs it. | MIT |

Licences checked on 2026-12-24. This project is independent. None of these owners endorses it.

## The old prompts

This repo was a library of prompts named `llm-prompts`. Two of them stay in [`prompts/`](prompts/README.md) until they become skills. The rest is kept in the tag [`legacy-prompts`](https://github.com/aymanaboghonim/agent-groundwork/tree/legacy-prompts).

## Help and ideas

- Something did not work: [open an issue](https://github.com/aymanaboghonim/agent-groundwork/issues/new/choose).
- A question or an idea: [start a discussion](https://github.com/aymanaboghonim/agent-groundwork/discussions).
- A security problem: [report it in private](SECURITY.md).
- You want to change something: [read this first](CONTRIBUTING.md).

Made by [Ayman Aboghonim](https://github.com/aymanaboghonim). [MIT licence](LICENSE).
