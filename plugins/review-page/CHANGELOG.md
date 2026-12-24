# Changelog

## 0.1.2

- When a browser is installed but cannot start, the browser check says "NOT CHECKED" with exit code 3. It used to report a broken page.
- When the build script cannot run, the agent says so. It does not write its own page instead.

## 0.1.1

- The browser check now covers 24 and 27 inch monitors turned to portrait, nine sizes in all.
- Larger text on a 27 inch monitor in portrait.
- Clearer Arabic wording for "paste".
- The browser check stops a page that has a button without a name.

## 0.1.0

- First version: decision, result and text cards, in English and Arabic.
- Saved answers with Claude artifacts, or a local page with "Copy answers".
- A browser check on seven screen sizes, from a small phone to a 27 inch monitor.
- `ui-reviewer`, a read-only agent that looks at the pictures.
