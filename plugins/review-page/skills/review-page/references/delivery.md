# Where the page lives

## With Claude artifacts

Use this when you have a tool that publishes artifacts and a tool that reads their database.

1. Publish the page as a new, private artifact.
2. Declare the `db` capability, with this rule, so that only the owner can answer:
   `{"db": {"rules": [{"path": "answers", "read": "view", "write": "owner"}]}, "dictation": {}}`
   Leave `dictation` out if the person does not want the microphone button.
3. Read the declaration back. If `db` is not there, answers would be lost: fix it, or use the local file. Do not send the link before this is right.
4. When the person says they are done, list the collection `answers`, and save the result as one `{"id", "data"}` object per line. That file is `ANSWERS.json`.

Saved answers do not wake you up. Tell the person to write when they finish.

To correct a mistake, read the answers first, then publish the page again under the same artifact. Do it only when the person is not writing. Text that was not saved stays in their browser.

## Without artifacts

1. Give the person the path of the HTML file. It opens in any modern browser and loads nothing from the network.
2. Answers stay in that browser. At the end of the page, "Copy answers" puts them on the clipboard.
3. Save what the person pastes, unchanged, as `ANSWERS.json`.
