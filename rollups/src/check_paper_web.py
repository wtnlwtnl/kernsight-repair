"""Check the article viewer offline in Chromium, including accessible fallback anchors."""

import argparse
import shutil
from pathlib import Path

from playwright.sync_api import sync_playwright


def exercise(b, source, width, js, screens):
    page = b.new_page(viewport={"width": width, "height": 845}, offline=True, java_script_enabled=js)
    problems = []
    page.on("pageerror", lambda e: problems.append(str(e)))
    page.on(
        "request",
        lambda r: problems.append(r.url) if r.url.startswith(("http:", "https:")) else None,
    )
    page.set_content(source, timeout=90000)
    page.set_default_timeout(25000)
    state = page.evaluate("""() => ({
       flow:document.documentElement.scrollWidth-innerWidth,
       broken:[...document.querySelectorAll('figure img')].filter(i=>!i.naturalWidth).map(i=>i.alt),
       math:document.querySelectorAll('math').length,
       overflow:[...document.querySelectorAll("main p, h1, h2, h3, li, figcaption")]
        .filter(e=>e.scrollWidth-e.clientWidth>2).map(e=>e.textContent.slice(0,94)),
       columns:[...document.querySelectorAll('table')].map(t=>t.rows.length)
    })""")
    print(width, "JS", js, state, flush=True)
    if state["flow"] > 0 or state["overflow"] or state["broken"] or not state["math"]:
        raise ValueError("page layout")
    if screens and (js or width == 320):
        page.screenshot(path=str(screens / f"article-{width}.png"))
    if js:
        first = page.locator('a[data-value="rollups"]').first
        first.click()
        if page.locator("#metric").inner_text() != "351":
            raise ValueError("aggregate link")
        page.keyboard.press("Escape")
        page.locator('a[data-value="sign.reads"]').first.click()
        page.locator("#record summary").click()
        if not page.locator("tr.active").count():
            raise ValueError("evidence link")
        if screens:
            page.screenshot(path=str(screens / f"row-{width}.png"))
        page.locator("#details button").click()
        result = page.evaluate("""() => {
           let links=[...document.querySelectorAll("a.fact")],keys=new Set();
           for (let a of links) {
              let r=facts[a.dataset.value];
              if(!r||a.textContent!==r.value)throw Error('index '+a.outerHTML);
              keys.add(r.name)
           }
           return [keys.size,Object.keys(facts).length];
        }""")
        if result[0] != result[1]:
            raise ValueError(("numbers", result))
        page.locator(".zoom").first.click()
        page.locator("#full").click()
        if page.locator("#full").get_attribute("class") != "large":
            raise ValueError("zoom")
        page.keyboard.press("Escape")
        page.locator("#toggle").click()
        if not page.locator("body.plain").count():
            raise ValueError("toggle")
        if width <= 935:
            page.locator("#toc summary").click()
    page.locator('nav a[href="#sec:method"]').click()
    if not page.url.endswith("#sec:method"):
        raise ValueError("internal link")
    if problems:
        raise ValueError(str(problems[:3])[:450])
    page.close()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--page", type=Path, default=Path(__file__).resolve().parents[1] / "read.html")
    p.add_argument("--screens", type=Path)
    opts = p.parse_args()
    contents = opts.page.read_text(encoding="utf8")
    with sync_playwright() as playwright:
        b = playwright.chromium.launch(
            executable_path=shutil.which("chromium"),
            args=["--disable-dev-shm-usage", "--no-sandbox"],
        )
        for w in (1280, 375, 768, 320):
            exercise(b, contents, w, w != 320, opts.screens)
        b.close()


if __name__ == "__main__":
    main()
