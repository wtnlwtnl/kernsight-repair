"""Exercise the paper's embedded vector figures and the source links with networking off."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import shutil
from pathlib import Path
from urllib.parse import unquote, urlsplit

from playwright.sync_api import sync_playwright

from figure_reader import OPEN, main
from records import ROOT, check


def inspect(browser, folder, width, height, shots):
    page = browser.new_page(viewport=dict(width=width, height=height), offline=True, locale="en-US")
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on(
        "request",
        lambda r: errors.append(r.url[:100]) if r.url.startswith(("http:", "https:")) else None,
    )
    f = folder / "figures.html"
    data = json.loads(f.read_text(encoding="utf8").split(OPEN, 1)[1].split("</script>", 1)[0])
    page.set_content(f.read_text(encoding="utf8"), wait_until="load")
    page.set_default_timeout(30000)

    def ready(n, code):
        page.wait_for_function(
            """([n,l])=>document.documentElement.lang===l &&
            document.getElementById("selector").value===String(n) &&
            document.getElementById("art").complete && document.getElementById("art").naturalWidth>0""",
            arg=[n, "zh-CN" if code else "en"],
        )

    for lang in [0, 1]:
        page.locator("#chinese" if lang else "#english").click()
        if lang:
            ready(len(data), lang)
        for entry in data:
            n = entry["n"]
            if width > 960:
                page.locator("#chapters a").nth(n - 1).click()
            else:
                page.locator("#selector").select_option(str(n))
            ready(n, lang)
            obj = page.evaluate("""()=>{
                const f=x=>document.querySelector(x), img=f("#art");
                return {
                    head:f("h1").textContent,
                    label:img.alt,
                    src:img.getAttribute("src"),
                    save:f("#save").getAttribute("href")===img.getAttribute("src"),
                    pick:f("#chapters [aria-current]").getAttribute("href"),
                    links:[...document.querySelectorAll("#inputs a")].map(a=>a.getAttribute("href")),
                    pdf:f("#pdf").getAttribute("href"),
                    bounds:document.documentElement.scrollWidth<=innerWidth+1 &&
                      f("#frame").scrollWidth<=f("#frame").clientWidth+1 && img.height>=60,
                    prev:f("#prev").disabled,next:f("#next").disabled
                }
            }""")
            check(
                obj["head"] == entry["words"][lang] and entry["words"][lang + 2] in obj["label"],
                "figure text",
            )
            check(obj["pick"] == "#" + ("zh" if lang else "en") + "-" + str(n), "active entry")
            check(
                obj["links"] == [row[0] for row in entry["files"]] and obj["pdf"] == entry["pdf"],
                "links",
            )
            check(obj["prev"] == (n == 1) and obj["next"] == (n == len(data)), "navigation boundary")
            check(obj["bounds"] and obj["save"], f"fit or save error on {n} at {width}")
            check(
                hashlib.sha256(base64.b64decode(obj["src"].split(",", 1)[1])).hexdigest()
                == entry["svgHash"],
                "wrong artwork",
            )
            if shots and (n == 1 or (lang and n == 4)):
                page.screenshot(path=str(shots / f"fig-read-{width}-{lang}-{n}.png"), full_page=True)
    page.locator("#prev").click()
    ready(len(data) - 1, 1)
    page.keyboard.press("ArrowLeft")
    ready(len(data) - 2, 1)
    page.locator("#next").click()
    ready(len(data) - 1, 1)
    page.locator("#zoom").click()
    check(
        page.evaluate(
            "document.querySelector('#frame').scrollWidth>document.querySelector('#frame').clientWidth"
        ),
        "zoom",
    )
    page.locator("#zoom").click()
    page.locator("#data summary").click()
    check(page.evaluate("document.documentElement.scrollWidth<=innerWidth+1"), "data drawer")
    for link in page.locator("a:not([download])").evaluate_all(
        "links=>links.map(x=>x.getAttribute('href'))"
    ):
        url = urlsplit(link)
        base = folder if url.path == "figure-index.csv" else ROOT
        check(not url.scheme and (base / unquote(url.path)).exists(), f"unknown link {link}")
    check(not errors, str(errors))
    page.close()
    print(width, "px /", 2 * len(data), "figure views, controls and source links passed", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--folder", type=Path, default=ROOT)
    p.add_argument("--screens", type=Path)
    args = p.parse_args()
    main(args.folder, False)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=shutil.which("chromium"), args=["--no-sandbox", "--disable-dev-shm-usage"]
        )
        for w, h in [(1366, 880), (1024, 768), (720, 900), (375, 805), (320, 720)]:
            inspect(browser, args.folder.resolve(), w, h, args.screens)
        browser.close()
