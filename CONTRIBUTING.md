# Contributing

Thank you for your interest. A skill or a hook becomes part of what an agent does on someone's computer, so we open the doors in steps:

| When | What is open |
| :-- | :-- |
| Now | [Issues](https://github.com/aymanaboghonim/agent-groundwork/issues) and [discussions](https://github.com/aymanaboghonim/agent-groundwork/discussions) |
| After 0.4 | Pull requests: fixes, docs, and better versions of what is here |
| After 1.0 | New skills, after an issue where we agree on the idea |

Until 0.4, GitHub lets only collaborators open a pull request here. Open an issue and say what you found.

## A useful issue

- What you ran, copied as it is.
- What you expected, and what you saw.
- Your system, and the tool with its version, for example Claude Code 2.1 on Ubuntu 24.04.

Remove keys, tokens and private names first. For a security problem, use the [private report](SECURITY.md).

## How a change is made here

These are the rules we follow ourselves.

1. Make a branch named by its type, such as `fix/broken-link`. The types are `feat`, `fix`, `docs`, `ci`, `refactor`, `test` and `chore`.
2. Run `make setup` once, and `make check` before you push. [What the checks do](docs/gates.md).
3. Open a pull request and fill in the template. If it can open the repo, use a key or switch off a guard, say the risk in plain words. CI tells you when.
4. The owner reviews it and merges it. Nobody pushes to `main`, and that includes the owner.

A new part needs an example that people can copy, what they should see, how to undo it, and what was tested. Text or code from someone else needs its source and a licence that allows it.

You may use an AI tool. Say so, and understand what you send.

## Be kind

The [code of conduct](CODE_OF_CONDUCT.md) is short. Please read it.
