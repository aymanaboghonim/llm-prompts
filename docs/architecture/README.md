# Architecture

Three small pictures, from far to near. They show what is here today, not what is planned.

Brown is ours and does something. Cream with a brown edge is a file or a branch. Green is a person or the start. Grey-cream is somebody else's tool.

## 1. The big picture

```mermaid
flowchart TB
  D(["<b>You</b><br/>a developer"])
  CC["<b>Claude Code</b><br/>runs the plugins"]
  G["<b>agent-groundwork</b><br/>plugins, checks, settings"]
  A["<b>Claude artifacts</b><br/>keep the page and your answers"]
  GH["<b>GitHub</b><br/>hosts the code, runs the checks"]
  D -->|"ask for a review page"| CC
  D -->|"read and copy"| G
  CC -->|"install a plugin"| G
  CC -.->|"save a page, if you have them"| A
  G -->|"lives on"| GH
  classDef person fill:#dfe8d0,stroke:#4f5d2a,color:#2b3318,stroke-width:1.5px
  classDef own fill:#7a4a24,stroke:#5a3417,color:#fff8ec,stroke-width:2px
  classDef ext fill:#f3ece0,stroke:#a08a6c,color:#3b3127,stroke-width:1px
  class D person
  class G own
  class CC,GH,A ext
```

Claude artifacts are optional. Without them, a review page is an HTML file on your computer.

## 2. What works on your computer

```mermaid
flowchart TB
  CC["<b>Claude Code</b>"]
  M["<b>marketplace.json</b><br/>the list of plugins"]
  P["<b>review-page</b><br/>plugin: a skill and a reviewer"]
  GU["<b>guard.py</b><br/>stops a dangerous command"]
  DA["<b>danger.json</b><br/>what is dangerous, and why"]
  CC -->|"finds a plugin"| M
  M --> P
  CC -->|"asks before it acts"| GU
  GU --> DA
  classDef own fill:#7a4a24,stroke:#5a3417,color:#fff8ec,stroke-width:2px
  classDef data fill:#f3e6d3,stroke:#7a4a24,color:#3b3127,stroke-width:1.5px
  classDef ext fill:#f3ece0,stroke:#a08a6c,color:#3b3127,stroke-width:1px
  class P,GU own
  class M,DA data
  class CC ext
```

A plugin uses nothing outside its own folder, because people install the folder alone. The guard is not part of a plugin yet, so you copy it. It runs in this repo when Claude Code works here.

## 3. How a change gets in

```mermaid
flowchart TB
  PR(["<b>A pull request</b>"])
  CI["<b>ci.yml</b><br/>tests, links, secrets, names"]
  CQ["<b>codeql.yml</b><br/>known security problems"]
  O(["<b>The owner</b><br/>reads the review card"])
  MA["<b>main</b><br/>nobody can push to it"]
  SI["<b>site.yml</b><br/>updates the docs site"]
  RS["<b>repo-settings.yml</b><br/>applies the settings file"]
  PR --> CI & CQ
  CI & CQ -->|"all green"| O
  O -->|"accepts"| MA
  MA --> SI & RS
  MA -->|"the owner starts it"| RE["<b>release.yml</b><br/>makes the tag and the notes"]
  MA -->|"a person starts it"| EV["<b>evals.yml</b><br/>does a plugin really help?"]
  MA -->|"a person starts it"| EX["<b>experiment.yml</b><br/>the same tasks, both ways"]
  classDef person fill:#dfe8d0,stroke:#4f5d2a,color:#2b3318,stroke-width:1.5px
  classDef own fill:#7a4a24,stroke:#5a3417,color:#fff8ec,stroke-width:2px
  classDef data fill:#f3e6d3,stroke:#7a4a24,color:#3b3127,stroke-width:1.5px
  class PR,O person
  class CI,CQ,SI,RS,RE,EV,EX own
  class MA data
```

Before the pull request, `make check` runs the same checks as `ci.yml` on your computer. After it, GitHub refuses the merge when a check is red, for everyone. `site.yml` and `repo-settings.yml` run only when a file that they use has changed. `evals.yml`, `experiment.yml` and `release.yml` run only when a person starts them.

## Why it is built like this

| Choice | Why | What it costs |
| :-- | :-- | :-- |
| One repo, one folder for each plugin | One place for the checks. Each plugin still works alone. | A small fix in one plugin waits for the checks of all of them |
| Checks in Python with its standard library | Almost nothing to install, and fewer outside packages to trust | We write some parts that a library would give us |
| The same `make check` here and in CI | A problem is found before the push | It still downloads two tools: gitleaks, and Claude Code in CI |
| Rules as data in `config/` | A limit changes without touching code | One more file to know |
| Three small pictures | Each one answers one question. Deeper ones get old fast. | Details are in the page of each part |

## Kept true by code

`make check` fails when a plugin or a workflow exists and its name is not in a picture on this page. It does not check the arrows. A person does that in the review.

## Source

The idea to start from far away and come closer is from the [C4 model](https://c4model.com/diagrams). We do not follow its notation: in C4, the second level shows only things that run or store data. The colors, and a picture of the flow, are our own choice.
