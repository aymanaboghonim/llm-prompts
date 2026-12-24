# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the versions follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

The project started again under a new name, so the versions start again from 0.1.0. The old changelog, up to 2.0.0, is in the tag [`legacy-prompts`](https://github.com/aymanaboghonim/agent-groundwork/blob/legacy-prompts/CHANGELOG.md). Those versions never had a tag of their own.

## Unreleased

### Added

- The first plugin, `review-page`, with the read-only agent `ui-reviewer`.
- A guard that stops dangerous commands while Claude Code works.
- Quality gates in one command, `make check`, on your computer and in CI.
- A check that blocks private names and never prints them.
- Repo settings as code, with a weekly check.
- A log of our own mistakes, and what stops each one.
- An architecture page with three small pictures, and a check that keeps them complete.
- A small docs site, built from the pages of this repo, with a review page to try.
- A release button that stops when a fact is missing: a red check, no notes, or no eval results.
- Evals that run on GitHub when a person starts them, with hard gates, a quality gate and a report that says why a check failed. A run that broke is never counted as a score.
- A runner for the first experiment: the same tasks with the plugin and without it, with hidden sides.
- Forms for issues, and a code of conduct.

### Changed

- The name: `llm-prompts` is now `agent-groundwork`. Old links to the repo still work.
- Only collaborators can open pull requests until 0.4. Issues and discussions are open to everyone.
- The README, the contributing guide and this file are new.

### Removed

- Two old files: the Vite website prompt and the website recreation guide. They are still in the tag `legacy-prompts`.
- Claims without evidence, such as the number of users.
