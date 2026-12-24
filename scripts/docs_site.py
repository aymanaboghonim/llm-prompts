#!/usr/bin/env python3
"""Build the docs site from the pages that are already in this repo, so that nothing is written twice.

  python3 scripts/docs_site.py build    build into _site/, then check it

It copies the pages listed in site/pages.json, points each link to the right place, builds the
example review pages, and runs Zensical. The tools are pinned by checksum, in a folder of their own.
"""

import base64
import hashlib
import io
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import venv
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / ".site-build"
OUT = ROOT / "_site"


def load_pages(root=ROOT):
    return json.loads((root / "site" / "pages.json").read_text(encoding="utf-8"))


def move_links(text, source, config, root=ROOT):
    """Point each relative link to a page of the site, to a picture beside it, or to GitHub.

    Returns the new text and the pictures to copy. Code blocks stay as they are.
    """
    pictures = {}

    def change(match):
        mark, target = match[1], match[2]
        if re.match(r"[a-z]+:|#", target):
            return match[0]
        path, _, part = target.partition("#")
        real = posixpath.normpath(posixpath.join(posixpath.dirname(source), path))
        part = f"#{part}" if part else ""
        if real in config["pages"]:
            new = config["pages"][real] + part
        elif mark.startswith("!"):
            new = "pictures/" + real.replace("/", "-")
            pictures[real] = new
        else:
            kind = "tree" if (root / real).is_dir() else "blob"
            new = f"{config['repo']}/{kind}/main/{real}{part}"
        return f"{mark}({new})"

    # Badges are pictures from other servers. They belong on GitHub, not on the site.
    text = re.sub(r"^\[!\[.*\n", "", text, flags=re.M)
    blocks = re.split(r"(^```.*?^```)", text, flags=re.S | re.M)
    blocks[::2] = [re.sub(r"(!?\[[^\]]*\])\(([^)\s]+)\)", change, block) for block in blocks[::2]]
    return "".join(blocks), pictures


def with_note(text, note):
    """Put a line after the first paragraph, which follows the title."""
    title, first, rest = text.split("\n\n", 2)
    return f"{title}\n\n{first}\n\n{note}\n\n{rest}"


def write_pages(config, folder, root=ROOT):
    pictures = {}
    for source, name in config["pages"].items():
        text, found = move_links((root / source).read_text(encoding="utf-8"), source, config, root)
        if source == config["demo_note"]["page"]:
            text = with_note(text, config["demo_note"]["text"])
        # The change is made on the page in the repo, so the site shows where that is.
        text += f"\n\n[Edit this page on GitHub]({config['repo']}/blob/main/{source})\n"
        (folder / name).write_text(text, encoding="utf-8")
        pictures.update(found)
    for source, name in pictures.items():
        (folder / name).parent.mkdir(exist_ok=True)
        shutil.copy(root / source, folder / name)


def get_mermaid(config, cache):
    """The library that draws the pictures, served from our own site and pinned by checksum."""
    version = config["mermaid"]["version"]
    file = cache / f"mermaid-{version}.min.js"
    if not file.exists():
        url = f"https://registry.npmjs.org/mermaid/-/mermaid-{version}.tgz"
        with urllib.request.urlopen(url, timeout=120) as answer:
            data = answer.read()
        if base64.b64encode(hashlib.sha512(data).digest()).decode() != config["mermaid"]["sha512"]:
            raise SystemExit("mermaid: the checksum is wrong, so nothing was built")
        with tarfile.open(fileobj=io.BytesIO(data)) as archive:
            file.write_bytes(archive.extractfile("package/dist/mermaid.min.js").read())
    return file


def tools(cache):
    """A Python environment with exactly the packages in site/requirements.txt."""
    wanted = (ROOT / "site" / "requirements.txt").read_bytes()
    folder = cache / f"tools-{hashlib.sha256(wanted + sys.version.encode()).hexdigest()[:12]}"
    if not (folder / "ready").exists():
        venv.create(folder, with_pip=True, clear=True)
        subprocess.run([folder / "bin" / "pip", "install", "--quiet", "--disable-pip-version-check", "--require-hashes",
                        "--only-binary", ":all:", "-r", ROOT / "site" / "requirements.txt"], check=True, timeout=240)
        (folder / "ready").touch()
    return folder / "bin"


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids, self.links, self.outside = set(), [], []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.ids.add(attrs.get("id"))
        target = attrs.get("href" if tag in ("a", "link") else "src")
        if target and not target.startswith(("data:", "mailto:", "javascript:")):
            loads = tag in ("script", "img", "iframe") or (tag == "link" and "stylesheet" in attrs.get("rel", ""))
            if loads and re.match(r"(https?:)?//", target):
                self.outside.append(target)
            self.links.append(target)


def check_site(folder, base):
    """Every link inside the site works, and no page loads anything from another server."""
    pages = {}
    for path in folder.rglob("*.html"):
        pages[path] = Links()
        pages[path].feed(path.read_text(encoding="utf-8"))
    problems = [] if pages else ["there are no pages"]
    for path, found in pages.items():
        name = path.relative_to(folder)
        if name.name == "404.html":
            continue
        problems += [f"{name}: loads {url} from another server" for url in found.outside]
        for link in found.links:
            start = folder if link.startswith(base) else path.parent
            link = link.removeprefix(base)
            if re.match(r"[a-z]+:|//", link):
                continue
            target, _, part = link.partition("#")
            file = path if not target and start != folder else (start / target.split("?")[0]).resolve()
            file = file / "index.html" if file.is_dir() else file
            if not file.exists():
                problems.append(f"{name}: broken link to {link}")
            elif part and file in pages and part not in pages[file].ids and not part.startswith("__"):
                problems.append(f"{name}: no part '{part}' in {file.relative_to(folder)}")
    return problems


def build():
    config = load_pages()
    cache = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "agent-groundwork" / "site"
    cache.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(WORK, ignore_errors=True)
    docs = WORK / "docs"
    docs.mkdir(parents=True)
    write_pages(config, docs)
    shutil.copy(ROOT / "site" / "zensical.toml", WORK)
    shutil.copy(ROOT / "site" / "extra.css", docs)
    shutil.copy(get_mermaid(config, cache), docs / "mermaid.min.js")
    for source, name in config["demos"].items():
        (docs / name).parent.mkdir(exist_ok=True)
        subprocess.run([sys.executable, ROOT / "plugins/review-page/skills/review-page/scripts/build.py", ROOT / source, "--out", docs / name],
                       check=True, timeout=60)
    subprocess.run([tools(cache) / "zensical", "build", "--clean", "--strict"], cwd=WORK, check=True, timeout=180)
    shutil.rmtree(OUT, ignore_errors=True)
    shutil.copytree(WORK / "site", OUT)
    base = re.search(r'^site_url = "(.+)"', (WORK / "zensical.toml").read_text(encoding="utf-8"), flags=re.M)[1]
    problems = check_site(OUT.resolve(), base)
    for problem in problems:
        print(f"FAIL  {problem}")
    print(f"{'FAIL' if problems else 'ok  '}  {len(list(OUT.rglob('*.html')))} pages in {OUT.name}/")
    return 1 if problems else 0


if __name__ == "__main__":
    if sys.argv[1:] != ["build"]:
        sys.exit(__doc__)
    sys.exit(build())
