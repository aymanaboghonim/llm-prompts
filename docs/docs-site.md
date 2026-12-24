# The docs site

The site is built from the pages that are already in this repo. Nothing is written twice, so the site cannot say something else than GitHub. To change a page, change the file in the repo.

Build it on your computer, from the folder of the repo (Python 3.12 or later, and a network the first time):

```bash
make site
```

You should see `ok` and the number of pages. Open `_site/index.html` through a small server: `python3 -m http.server --directory _site`, then http://localhost:8000. To undo, delete the folders `_site` and `.site-build`.

| What | Where |
| :-- | :-- |
| Which pages are on the site | [`site/pages.json`](../site/pages.json) |
| The menu and the look | [`site/zensical.toml`](../site/zensical.toml) and [`site/extra.css`](../site/extra.css) |
| The steps | [`scripts/docs_site.py`](../scripts/docs_site.py) |

The build stops when a link is broken, when a page loads anything from another server, or when a tool does not match its checksum. A test fails when a plugin or a guide is missing from the site.

## Why these

- [Zensical](https://github.com/zensical/zensical) makes the pages. It is from the makers of Material for MkDocs, which gets no new features, and it has an MIT licence. It is still a beta, so we pin the version.
- [Mermaid](https://github.com/mermaid-js/mermaid) draws the pictures. We serve it from our own site, so no other server sees who reads a page.
- [GitHub's own actions](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages) publish the site. The job that can publish runs no code from this repo.

## Not covered

- The site shows the latest `main`, not one page for each version.
- The build finds a page that loads something from another server. It does not find a script that calls one later. We looked for that in a browser on 2026-12-24 and found none.
- Search and the menu need JavaScript. The text does not.
