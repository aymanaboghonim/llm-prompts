# Pitfalls log

Mistakes we made while building this repo, and what now stops each one.

- One row per **kind** of mistake. If it happens again, raise the count and make the guard stronger.
- A guard is best as code. A written rule is weaker, so the status says which one we have.
- No blame, no names of people, and nothing from private or client work.

| ID | What happened | Why | Guard | Status | Count |
| :-- | :-- | :-- | :-- | :-- | :-- |
| P-01 | A plugin was recommended before its licence was read. The licence turned out to be closed. | The licence was not part of the search steps. | `sources.json` needs a licence for every source, and CI fails without it. | Code: `tests/test_plugins.py` | 1 |
| P-02 | The voice button was tested with a fake microphone only, and failed for the first real user. | A stand-in test was treated as proof. | The "Tested" label is written only after a real run, with the tool, version and date. | Rule | 1 |
| P-03 | A decision was written before searching for an official skill that already did the job. | We looked at one vendor only. | Every new skill lists where we searched. CI fails if the list is empty. | Code: `tests/test_plugins.py` | 1 |
| P-04 | The owner was sent to GitHub to review a pull request, although we had agreed that every pull request gets a review page. | The agreement was written down, but nothing checked it at the moment of asking. | Every pull request description has a `Review card:` line, and CI fails without it. | Code: `tests/test_check.py` | 1 |
| P-05 | The owner was told to expect manual steps for a token and a secret, although the command line could do all of them except one. | We listed the steps before asking which ones a tool can do. | Every step is one of three kinds: automatic, automatic after approval, or human. A human step comes with a script that opens the page, waits and checks the result. | Rule, first example: `scripts/setup-token.sh` | 1 |
| P-06 | A script said nothing when it failed to open the browser, and the owner did not know what the token could do. | The error output was hidden, and the test used a browser that always works. | A human step shows the link and explains what it asks for before it waits, and reports a browser that does not open. | Code: `tests/test_settings.py` | 1 |
| P-07 | The owner was asked to accept two review cards again and again, although the answers were already saved. | The page was not read before each request. | Read the saved answers before asking for one. | Rule | 1 |
| P-08 | The owner got a review card whose accept button said "undefined". | A field was left out of the card, the builder did not check for it, and nobody looked at the finished card. | The browser check fails when a button has no name. | Code: `plugins/review-page/tests/test_review_page.py` | 1 |
| P-09 | The owner was asked to run the evals on their own computer, although GitHub could do it after one approval. It failed there, twice. | We found that our cloud session could not run them, and passed the work to a person without asking what else could run it. | The evals have a workflow. Before a step goes to a person, we look for a machine that can do it. | Rule, first example: `.github/workflows/evals.yml` | 1 |
| P-10 | A failed eval told the owner to install tools that were already installed. | One broad word, "sandbox", was matched to one cause, and the test used an error that we made up. | The test uses the real error text, and each cause has its own advice. | Code: `tests/test_evals.py` | 1 |
| P-11 | The first real evals gave our own plugin 0.72, and Claude without it 1.0. The report had scores but no reasons, and the tasks were too easy to show any benefit. | The plugin was merged with evals that had never run. Nobody independent had looked at the design. | Red gates stop a release, and the report says which check failed and why. An independent agent reviews a design before it runs. The cause of the low score is still open. | Code for the gates: `tests/test_evals.py`. Rule for the design review. | 1 |

**Status**: *Code* means a check blocks it, and names its test. *Rule* means a person or an agent has to remember it. *Planned* means the check is not built yet.
