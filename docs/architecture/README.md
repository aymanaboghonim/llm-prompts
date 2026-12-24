# Architecture

Two pictures, from far to near. They show what is here today, not what is planned.

## 1. The big picture: who uses it, and what it talks to

```mermaid
flowchart TB
  D["<b>Developer</b><br/>[Person]<br/>installs a plugin or copies a check"]
  O["<b>Owner</b><br/>[Person]<br/>reviews and accepts each change"]
  CC["<b>Claude Code</b><br/>[External system]<br/>runs the plugins"]
  G["<b>agent-groundwork</b><br/>[This repo]<br/>plugins, checks and settings"]
  GH["<b>GitHub</b><br/>[External system]<br/>hosts the code, runs the workflows"]
  A["<b>Claude artifacts</b><br/>[External system]<br/>can hold a review page and its answers"]
  D -->|"asks for a review page"| CC
  D -->|"reads, copies, opens issues<br/>[HTTPS]"| G
  O -->|"accepts pull requests"| G
  CC -->|"downloads plugins<br/>[git]"| G
  CC -->|"publishes a page, reads the answers"| A
  G -->|"is hosted and checked by"| GH
  classDef person fill:#0b4f8a,stroke:#0b4f8a,color:#fff
  classDef own fill:#1168bd,stroke:#0b4f8a,color:#fff
  classDef ext fill:#6b6b6b,stroke:#555,color:#fff
  class D,O person
  class G own
  class CC,GH,A ext
```

Claude artifacts are optional. Without them, a review page is an HTML file on the developer's computer.

## 2. The parts inside

```mermaid
flowchart TB
  CC["<b>Claude Code</b><br/>[External system]"]
  GH["<b>GitHub settings</b><br/>[External system]"]
  subgraph S["agent-groundwork"]
    direction TB
    M["<b>Marketplace</b><br/>[JSON]<br/>.claude-plugin/marketplace.json"]
    P["<b>review-page</b><br/>[Plugin]<br/>one skill and one read-only agent"]
    GU["<b>Guard</b><br/>[Python hook]<br/>scripts/guard.py"]
    C["<b>Checks</b><br/>[Python and shell]<br/>make check"]
    CF["<b>Config</b><br/>[JSON]<br/>config/"]
    W1["<b>ci.yml</b><br/>[Workflow]"]
    W2["<b>codeql.yml</b><br/>[Workflow]"]
    W3["<b>repo-settings.yml</b><br/>[Workflow]"]
  end
  CC -->|"reads the list"| M
  M -->|"points to"| P
  CC -->|"asks before a command or an edit"| GU
  GU -->|"reads the dangers"| CF
  C -->|"tests"| P
  C -->|"reads the limits"| CF
  W1 -->|"runs on each pull request"| C
  W2 -->|"scans the code and the workflows"| C
  W3 -->|"reads the settings"| CF
  W3 -->|"applies them after a merge"| GH
  classDef own fill:#1168bd,stroke:#0b4f8a,color:#fff
  classDef ext fill:#6b6b6b,stroke:#555,color:#fff
  class M,P,GU,C,CF,W1,W2,W3 own
  class CC,GH ext
  style S fill:transparent,stroke:#888
```

A plugin uses nothing outside its own folder, because people install the folder alone. The guard and the checks protect this repo. They are not part of a plugin yet, so you copy them.

## How a change gets in

1. A branch, and `make check` on the computer.
2. A pull request. `ci.yml` and `codeql.yml` run on it, and the owner reads a review card for that exact version.
3. A squash merge. GitHub refuses it when a check is red, for everyone.
4. If the settings changed, `repo-settings.yml` applies them and reads GitHub again to prove it.

## Why it is built like this

| Choice | Why | What it costs |
| :-- | :-- | :-- |
| One repo, one folder for each plugin | One place for the checks. Each plugin still works alone. | A small fix in one plugin waits for the checks of all of them |
| Checks in Python with its standard library | Almost nothing to install, and fewer outside packages to trust | We write some parts that a library would give us |
| The same `make check` here and in CI | A problem is found before the push | It still downloads two tools: gitleaks, and Claude Code in CI |
| Rules as data in `config/` | A limit changes without touching code | One more file to know |
| Two pictures only | They are enough to find your way. Deeper ones get old fast. | Details are in the page of each part |

## Kept true by code

`make check` fails when a plugin or a workflow exists and its name is not in a picture on this page. It does not check the arrows. A person does that in the review.

## Source

The idea of the two levels is from the [C4 model](https://c4model.com/diagrams). In C4, level 2 shows only things that run or store data. We also show the marketplace file and the config, because they are what people look for here. That is our own choice.
