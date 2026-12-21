"""Check the local, network-disabled reviewer index against the released CSV."""

import argparse
import csv
import shutil
from pathlib import Path

from playwright.sync_api import sync_playwright

from records import ROOT, check


def test(browser, files, width, height, screen):
    page = browser.new_page(viewport={"width": width, "height": height}, offline=True)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    article = (ROOT / "number-index.html").read_text(encoding="utf8")
    page.set_content(article)
    rows = page.locator("#hits button")
    check(rows.count() == len(files), "coverage")
    check(page.locator("#shown").text_content() == "351", "first example")
    for text in ("165760", "25.51", "sign.reads", "3,225", "-0.0074", "unavailable-term"):
        page.fill("#search", text)
        if text == "unavailable-term":
            check(rows.count() == 0 and page.is_visible("#none"), "empty result")
            continue
        check(rows.count() and not page.is_visible("#none"), "filter " + text)
        check(page.evaluate("document.documentElement.scrollWidth<=innerWidth"), "overflow")
    page.get_by_role("button", name="Clear filters").click()
    check(rows.count() == len(files), "reset")
    page.select_option("#sections", "RQ1")
    check(rows.count() == sum("RQ1" in z["section"].split(" | ") for z in files), "section")
    page.get_by_role("button", name="Clear filters").click()
    views = page.evaluate("""() => Array.from(document.querySelectorAll("#hits button"),b=>{
        b.click();
        const el=x=>document.getElementById(x);
        return [el('name').textContent,el('shown').textContent,el('raw').textContent,
                el('source').href,el('criteria').textContent,
                Array.from(el('usage').children, link=>link.textContent).join(' '),
                el('definition').textContent,el('sha').textContent,
                document.documentElement.scrollWidth<=innerWidth &&
                el("detail").scrollWidth<=el("detail").clientWidth+1 &&
                b.scrollWidth<=b.clientWidth+1];
    })""")
    for row, view in zip(files, views, strict=True):
        source = row["source"] + ("?plain=1#L" + row["line"] if row["line"] else "")
        check(view[3].endswith("/rollups/" + source), "source " + row["name"])
        check(view[:3] == [row[x] for x in ("name", "value", "raw")], "reading")
        check(
            view[4:8]
            == [
                row["filters"] or "entire table",
                row["used"],
                row["definition"],
                row["table_sha256"],
            ],
            "location",
        )
        check(view[8], "width " + row["name"])
    page.get_by_role("button", name="Clear filters").click()
    page.locator("[data-key='gain']").click()
    check(page.locator("#shown").text_content() == "31", "primary gain")
    if screen:
        screen.mkdir(exist_ok=True, parents=True)
        page.screenshot(path=screen / f"index-{width}.png", full_page=True)
    page.close()
    page = browser.new_page(viewport={"width": width, "height": height}, offline=True)
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.evaluate("location.hash='sign.reads'")
    page.set_content(article)
    check(page.locator("#shown").text_content() == "85", "direct hash link")
    check(not errors, str(errors))
    page.close()
    print("Verified", width, "px and", len(views), "inputs", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screens", type=Path)
    parser.add_argument("--chrome", default=shutil.which("chromium"))
    opts = parser.parse_args()
    with (ROOT / "number-index.csv").open(encoding="utf8", newline="") as f:
        fields = list(csv.DictReader(f))
    with sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=opts.chrome)
        try:
            for x, y in ((1240, 840), (375, 812), (320, 710)):
                test(browser, fields, x, y, opts.screens)
        finally:
            browser.close()
