# The guard: stop a danger while you work

A review is late. A command that deletes a repo or prints a token does its harm the moment it runs. So a guard reads each command that Claude Code wants to run in this repo, and stops the dangerous ones first.

| What happens | For what | Example |
| :-- | :-- | :-- |
| It never runs | Harm with no way back | `gh repo delete`, printing a token, `rm -rf ~` |
| It waits for you | Harm that is sometimes wanted | merging, a force push, changing secrets or rulesets, `git reset --hard`, running a script straight from the internet |
| Nothing, it is silent | Normal work | `git push`, `make check`, `rm -rf build` |

Before it asks, it tells you the risk and the way back:

> DANGER: Code on main runs with the settings token, and people who install from main get it at once. Way back: A new pull request can take the change back. It cannot take back a token that was stolen.

Editing a workflow does not ask, because the change does nothing until it is merged. If it uses a key or a write permission, the pull request then needs a `Risk:` line. Editing the guard itself does ask, because that works at once.

## Use it in your repo

1. Copy `scripts/guard.py`, `config/danger.json` and the `hooks` part of `.claude/settings.json`.
2. Change `config/danger.json` to your own dangers. Keep the list short: a guard that asks all the time is a guard that nobody reads.
3. Test it. This changes nothing, and works from the folder of the repo:

```bash
echo '{"tool_name":"Bash","tool_input":{"command":"gh repo delete me/x"}}' | python3 scripts/guard.py
```

You should see `"permissionDecision": "deny"` and the reason.

## What it cannot do

- It reads the text of a command. The same act written in another way can pass. It stops mistakes, not a person who wants to get around it.
- It does not see what you type in your own terminal, and other tools do not run it.
- Claude Code ignores the hooks of a folder until you trust that folder. It asks you the first time you open it.
- So it is one layer. The rules on GitHub are the wall: nobody can push to `main`, and the settings token is never on your computer.

Tested: the script and the hook command, with 28 dangerous and 18 normal commands (Python 3, Linux, 2026-12-24). Also tested by a person inside a live session of Claude Code 2.1.347, on Ubuntu in WSL, in auto mode, on the same day: printing a token was refused, and `git reset --hard` stopped and asked, with the risk on the screen.

## Sources

- [Hooks](https://code.claude.com/docs/en/hooks) and [permissions](https://code.claude.com/docs/en/permissions) in Claude Code. The second one also says that a rule on command text is not a security boundary.
- A short explanation of the risk before a person agrees: [OWASP, Human-Agent Trust Exploitation](https://genai.owasp.org/agentic-applications-2026/asi09-human-agent-trust-exploitation/).
- Which commands are on the list is our own choice.
