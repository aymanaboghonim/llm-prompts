#!/usr/bin/env python3
"""Open a built page in a real browser, on every screen size in screens.json, before anyone sees it.

  python3 check_page.py BATCH.json PAGE.html [--shots FOLDER]

It checks that the page has every card, has no script error, does not run off the side of any screen,
has buttons that are large enough, keeps text that is being typed, and saves an answer.
With --shots it also saves a picture per screen, before and after an answer.

Exit code: 0 all passed, 1 a check failed, 3 there is no browser, or it cannot start here, so nothing was checked.
Set CHROME to the path of the browser if it is not found.
"""

import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from build import BatchError, read_batch

HERE = Path(__file__).resolve().parent
TIMEOUT_SECONDS = 40
AT_ONCE = 3
MIN_BUTTON = 44
NAMES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome", "msedge")
PLACES = (
    "/opt/pw-browsers/chromium",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "C:/Program Files/Google/Chrome/Application/chrome.exe",
    "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
)

# Runs inside a copy of the page. The reader's own page never has this code.
PROBE = """<script>
const wait = ms => new Promise(r => setTimeout(r, ms));
async function probe() {
  await wait(50);
  const root = document.documentElement, out = {width: innerWidth, cards: document.querySelectorAll("article").length};
  document.querySelectorAll("details").forEach(d => { d.open = true; });
  await wait(50);
  out.overflow = Math.max(0, root.scrollWidth - innerWidth, document.body.scrollWidth - innerWidth);
  out.outside = [...document.querySelectorAll("body *")].filter(e => {
    const b = e.getBoundingClientRect();
    return b.width && (b.right > innerWidth + 1 || b.left < -1) && !e.closest(".scroll,pre");
  }).slice(0, 5).map(e => e.tagName + "." + e.className);
  out.small = [...document.querySelectorAll("button,summary,label.tog")].filter(e => { const h = e.getBoundingClientRect().height; return h && h < MIN_BUTTON - .5; })
    .slice(0, 5).map(e => e.textContent.trim());
  out.unnamed = [...document.querySelectorAll("button")].filter(e => /^$|\\bundefined\\b/.test(e.textContent.trim())).length;
  const card = [...document.querySelectorAll("article")].find(a => !a.querySelector("[data-word]"));
  if (card) {
    const box = card.querySelector("textarea"), save = card.querySelector("[data-a=comment]");
    box.value = "draft"; box.dispatchEvent(new Event("input", {bubbles: true}));
    document.getElementById("pending").click(); document.getElementById("pending").click();
    out.kept = box.value === "draft";
    save.click(); await wait(50);
    out.saved = card.classList.contains("is-comment");
    card.querySelector("[data-main]").click(); await wait(50);
    out.accepted = card.classList.contains("is-accepted");
  }
  const locked = document.querySelector("[data-word]");
  if (locked) {
    const button = locked.closest("article").querySelector("[data-main]");
    out.locked = button.disabled;
    locked.value = locked.closest(".risk").querySelector("label code").textContent;
    locked.dispatchEvent(new Event("input", {bubbles: true}));
    out.unlocked = !button.disabled;
  }
  out.error = root.dataset.error || "";
  return out;
}
</script>"""


def find_browser():
    wanted = os.environ.get("CHROME")
    if wanted:
        return wanted if Path(wanted).exists() else None
    return next((p for p in map(shutil.which, NAMES) if p), None) or next((p for p in PLACES if Path(p).exists()), None)


def run(browser, folder, *args):
    command = [browser, "--headless", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
               # The check needs no network, so the browser is told to stay off it.
               "--disable-background-networking", "--disable-component-update", "--disable-sync", "--disable-extensions",
               "--allow-file-access-from-files",
               f"--user-data-dir={tempfile.mkdtemp(dir=folder)}", *args]
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        command.insert(1, "--no-sandbox")   # Chromium refuses to start as root, as in a container, without it
    for last in (False, True):   # a browser that hangs while it starts gets one more try
        try:
            return subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                  timeout=TIMEOUT_SECONDS, check=True).stdout
        except subprocess.TimeoutExpired:
            if last:
                raise


def why_it_cannot_start(browser, folder):
    """Open an empty page first, so that a browser that cannot run here is not reported as a broken page."""
    empty = folder / "empty.html"
    empty.write_text("<!DOCTYPE html><p>started</p>", encoding="utf-8")
    try:
        return "" if "started" in run(browser, folder, "--dump-dom", empty.as_uri()) else "it opened an empty page but gave nothing back"
    except (subprocess.SubprocessError, OSError) as error:
        return f"{error}\n{str(getattr(error, 'stderr', '') or '')[-500:]}".strip()


def frame(width, height, name):
    return f'<iframe id="{name}" src="page.html" style="border:0;width:{width}px;height:{height}px"></iframe>'


def measure(browser, folder, screens):
    """One frame per screen size, so that a phone is a true 360 pixels wide."""
    frames = "".join(frame(w, h, name) for name, (w, h) in screens.items())
    (folder / "all.html").write_text(f"""<!DOCTYPE html><meta charset="utf-8"><body>{frames}<pre id="out"></pre><script>
addEventListener("load", async () => {{
  const out = {{}};
  for (const f of document.querySelectorAll("iframe")) {{
    try {{ out[f.id] = await f.contentWindow.probe(); }} catch (e) {{ out[f.id] = {{error: String(e)}}; }}
  }}
  document.getElementById("out").textContent = JSON.stringify(out);
}});</script>""", encoding="utf-8")
    dom = run(browser, folder, "--virtual-time-budget=20000", "--dump-dom", (folder / "all.html").as_uri())
    found = re.search(r'<pre id="out">(.+?)</pre>', dom, flags=re.S)
    if not found:
        raise RuntimeError("the browser opened the page but gave no result")
    return json.loads(html.unescape(found[1]))


def problems_of(result, cards):
    if "cards" not in result:
        return [f"could not be opened: {result.get('error')}"]
    problems = []
    if result["cards"] != cards:
        problems.append(f"shows {result['cards']} cards, not {cards}")
    if result["error"]:
        problems.append(f"script error: {result['error']}")
    if result["overflow"] or result["outside"]:
        problems.append(f"runs off the side by {result['overflow']}px: {', '.join(result['outside'])}")
    if result["small"]:
        problems.append(f"controls lower than {MIN_BUTTON}px: {', '.join(result['small'])}")
    if result["unnamed"]:
        problems.append(f"has {result['unnamed']} buttons without a name")
    for key, message in (("kept", "lost text that was being typed"), ("saved", "did not save a comment"),
                         ("accepted", "did not save an accept"), ("locked", "a risky card can be accepted without the word"),
                         ("unlocked", "the word does not unlock the button")):
        if result.get(key) is False:
            problems.append(message)
    return problems


def take_shot(browser, folder, name, size, answered, target):
    width, height = size
    tall = max(height, 1500 if width < 1000 else height)   # a phone picture shows more than the first screen
    page = folder / f"{name}-{answered}.html"
    press = """<script>addEventListener("load", () => {
[...document.querySelector("iframe").contentDocument.querySelectorAll("article")].find(a => !a.querySelector("[data-word]"))?.querySelector("[data-main]").click(); });</script>"""
    page.write_text(f'<!DOCTYPE html><body style="margin:0;overflow:hidden">{frame(width, tall, "f")}{press if answered else ""}', encoding="utf-8")
    picture = target / f"{name}-{'after' if answered else 'before'}.png"
    run(browser, folder, f"--window-size={width},{tall}", "--virtual-time-budget=2000", f"--screenshot={picture}", page.as_uri())
    if not picture.exists():
        raise RuntimeError(f"the browser saved no picture for {name}")


def take_shots(browser, folder, screens, target):
    target = target.resolve()
    target.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(AT_ONCE) as pool:
        for job in [pool.submit(take_shot, browser, folder, name, size, answered, target)
                    for name, size in screens.items() for answered in (False, True)]:
            job.result()


def main():
    parser = argparse.ArgumentParser(description="Check a built review page in a real browser.")
    parser.add_argument("batch")
    parser.add_argument("page")
    parser.add_argument("--shots", metavar="FOLDER")
    args = parser.parse_args()
    try:
        cards = len(read_batch(args.batch)["cards"])
        source = Path(args.page).read_text(encoding="utf-8")
    except (BatchError, OSError) as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 1
    browser = find_browser()
    if not browser:
        print("NOT CHECKED: no Chrome or Chromium was found. Set CHROME to its path, or open the page and look at it.", file=sys.stderr)
        return 3
    screens = json.loads((HERE / "screens.json").read_text(encoding="utf-8"))
    failed = False
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        folder = Path(temp)
        reason = why_it_cannot_start(browser, folder)
        if reason:
            print(f"NOT CHECKED: the browser cannot start here. Open the page and look at it.\n{reason}", file=sys.stderr)
            return 3
        (folder / "page.html").write_text(source.replace("</body>", PROBE.replace("MIN_BUTTON", str(MIN_BUTTON)) + "</body>"), encoding="utf-8")
        try:
            for name, result in measure(browser, folder, screens).items():
                problems = problems_of(result, cards)
                failed = failed or bool(problems)
                print(f"{'FAIL' if problems else 'ok  '}  {name} ({screens[name][0]}px)")
                for problem in problems:
                    print(f"      {problem}")
            if args.shots:
                take_shots(browser, folder, screens, Path(args.shots))
                print(f"Pictures: {args.shots}")
        except (subprocess.SubprocessError, RuntimeError) as error:
            detail = str(getattr(error, "stderr", "") or "")[-500:]
            print(f"FAIL  the browser did not finish: {error}\n{detail}", file=sys.stderr)
            return 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
