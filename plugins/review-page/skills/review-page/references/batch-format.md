# Batch format

One JSON file per page. Unknown keys are errors, so a typing mistake cannot hide.

```json
{
  "id": "storage-v1",
  "lang": "en",
  "title": "Where should the app keep its notes?",
  "summary": ["What this page is about, in one or two lines."],
  "cards": []
}
```

- `id`: small letters, digits and hyphens. A new batch gets a new id.
- `lang`: `en` or `ar`. In Arabic, every line starts with an Arabic word, so that it reads right to left; English terms inside the line are fine. To add a language, add a file to `labels/`.

All text is plain text. Only `` `code` `` and `**bold**` are formatted. HTML is shown as text.

## Every card

| Key | Needed | What it is |
| :-- | :-- | :-- |
| `id` | yes | Never reuse it for something else |
| `kind` | yes | `decision`, `result` or `text` |
| `title` | yes | What the person agrees to if they accept |
| `context` | yes | A list of paragraphs. The first one always shows, the others are folded |
| `warning` | no | Always shows. Use it for what would surprise the person |
| `sources` | for decisions | See below |
| `table` | no | `{"head": [...], "rows": [[...]]}`, folded |
| `code` | no | `{"title": "...", "text": "..."}` or `"file"`, folded. `"diff": true` colors a diff |
| `confirm` | no | `{"word": "...", "risks": ["..."]}`. Accept is locked until the word is typed |
| `accept` | no | Another name for the accept button, such as "Merge it" |

## By kind

- **decision**: `options`, each with `id`, `title` and `text`. Exactly one has `"recommended": true`. The person can accept it or choose another one.
- **result**: `claims`, each with `text`, and if useful `means` (what it means for the person). `evidence` is a list of `{"type", "name", "url" or "excerpt"}`. The types `ci`, `commit`, `pull-request`, `log`, `eval` and `file` count as evidence. A `screenshot` alone does not.
- **text**: `{"text": "..."}`, or `{"file": {"path": "draft.md", "from": 3, "to": 9}}` to take exact lines from a file in the folder of the batch.

## Sources

`{"label", "text", "name", "url"}`. The label is one of:

| Label | Means | Link |
| :-- | :-- | :-- |
| `Standard` | A formal standard, such as WCAG | needed |
| `Research` | A published, reviewed study | needed |
| `Official docs` | The owner of the tool says it | needed |
| `Best practice` | A known practice from a named owner or expert | needed |
| `Measured` | We measured it | if there is one |
| `Our choice` | We picked it; say why | no |
| `Not sure` | We do not know; say so | no |

## Answers

Each answer is `{"status", "option", "comment", "rev", "at"}`. `status` is `accepted`, `comment` or `rejected` (texts only). `rev` is the version of the card: if you change a card, its old answer stops counting and the page asks again.
