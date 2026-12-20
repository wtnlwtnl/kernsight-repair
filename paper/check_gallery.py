"""Optional headless test of the local ZIP, its file links and all slider values."""

from __future__ import annotations

import argparse
import csv
import shutil
import tempfile
from pathlib import Path
from zipfile import ZipFile

from redraw import SERIES


def check(browser, folder, width, preview):
    page = browser.new_page(
        viewport={"width": width, "height": 880}, accept_downloads=True, offline=True
    )
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
    # Serve only the explicit gallery files in memory. Browser networking stays off.
    url = "https://figures.test/"
    files = {
        url + p.relative_to(folder).as_posix(): p
        for p in [folder / "index.html", *(folder / "charts").glob("*")]
        if p.is_file()
    }

    def respond(route):
        if route.request.url in files:
            route.fulfill(path=files[route.request.url])
        else:
            errors.append("Unexpected resource " + route.request.url)
            route.abort()

    page.route("**/*", respond)
    page.goto(url + "index.html", wait_until="load")
    assert page.locator("article").count() == 9
    assert page.locator("img").count() == 8
    assert page.evaluate("Array.from(document.images).every(i=>i.complete&&i.naturalWidth>0)")
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    assert page.locator(".panel .scroll").evaluate("e=>e.scrollWidth <= e.clientWidth")
    assert page.locator("a[download]").count() == 33
    for href in page.locator("a").evaluate_all("a=>a.map(e=>e.getAttribute('href'))"):
        if href.startswith("#"):
            assert page.locator(href).count() == 1
        else:
            assert (folder / href).is_file()
    if preview:
        page.screenshot(path=preview / f"gallery-{width}.png")
    page.locator('a[href="#fig4"]').click()
    page.locator('button[data-radius="0"]').click()
    assert page.locator("#values td").all_inner_texts()[:3] == ["115", "123", "156"]
    page.locator("#radius").press("End")
    assert page.locator("#radius").input_value() == "2000"
    page.locator("#radius").press("ArrowLeft")
    assert page.locator("#radius").input_value() == "1999"
    if width > 600:
        with (folder / "charts/f4b_radius.csv").open() as f:
            lookup = {
                (r["series"], r["policy"], int(r["level"])): int(r["supported"])
                for r in csv.DictReader(f)
            }
        expected = [
            [
                lookup[series, policy, i + 1]
                for series in SERIES
                for policy in ("local", "job", "rule")
            ]
            for i in range(2001)
        ]
        assert page.evaluate(
            """(rows)=>{
          const slider=document.getElementById("radius");
          const td=document.querySelectorAll("#values td");
          return rows.every((values,i)=>{
            slider.value=i;
            slider.dispatchEvent(new Event('input'));
            return values.every((v,j)=>Number(td[j].textContent)===v);
          })}""",
            expected,
        )
    page.locator('button[data-radius="500"]').click()
    assert page.locator("#values td").all_inner_texts()[:3] == ["107", "115", "137"]
    if preview:
        page.locator(".panel").screenshot(path=preview / f"control-{width}.png")
    with page.expect_download() as pending:
        page.locator('a[href="charts/f4b_radius.csv"]').click()
    assert pending.value.suggested_filename == "f4b_radius.csv"
    assert not errors, errors
    page.close()


if __name__ == "__main__":
    from playwright.sync_api import sync_playwright

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "source", type=Path, default=Path(__file__).with_name("figures.zip"), nargs="?"
    )
    parser.add_argument("--preview", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work, sync_playwright() as p:
        root = args.source
        if not root.is_dir():
            with ZipFile(root) as z:
                z.extractall(work)
            root = Path(work)
        browser = p.chromium.launch(
            headless=True,
            executable_path=shutil.which("chromium"),
            args=["--disable-dev-shm-usage", "--disable-gpu", "--disable-background-networking"],
        )
        for width in (1200, 375):
            check(browser, root, width, args.preview)
        browser.close()
        print("Verified 8 SVGs, 33 file links, keyboard and all 18,009 cells at 2,001 radii.")
