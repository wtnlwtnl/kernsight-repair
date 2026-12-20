"""Optional offline browser checks for the bilingual document. Uses local Chromium."""

from __future__ import annotations

import argparse
import csv
import os
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview", action="store_true", help="Regenerate the Chinese PNG preview")
    parser.add_argument("--chromium", default=shutil.which("chromium") or os.getenv("CHROMIUM"))
    args = parser.parse_args()
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            executable_path=args.chromium,
            args=["--disable-dev-shm-usage", "--disable-gpu", "--disable-background-networking"],
        )
        page = browser.new_page(
            viewport={"width": 1280, "height": 1140}, accept_downloads=True, offline=True
        )
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.set_content((HERE / "deadlines.html").read_text(encoding="utf8"), wait_until="load")
        if args.preview:
            page.locator("main").screenshot(path=HERE / "deadlines-preview.png")
        check(page)
        if errors:
            raise AssertionError(errors)
        browser.close()
        print(
            "Checked 96,048 assignment / radius / panel triples, keyboard, CSV and both languages."
        )


def check(page):
    loc = page.locator
    assert loc("#answer strong").inner_text() == "AC"
    loc("#beyond").click()
    assert loc(".stat b").nth(1).inner_text() == "6 / 8"
    loc("#records summary").click()
    loc("#data tr").first.wait_for()
    assert loc("#data tr").count() == 99
    loc('#diagram [data-mask="7"]').click()
    loc('#diagram [data-mask="0"]').press("Enter")
    assert loc("#answer strong").inner_text() == "A"
    assert loc("#data tr").count() == 33
    loc("#language").click()
    loc(".stage").nth(2).click()
    assert loc("#answer strong").inner_text() == "AC"
    with page.expect_download() as out:
        loc("#export").click()
    with out.value.path().open(encoding="utf-8-sig") as file:
        data = list(csv.DictReader(file))
    assert len(data) == 99 and sum(int(row["vote"]) for row in data) == loc(".cell.hit").count()
    assert {row["signed_bp"] for row in data} == {"-927", "927"}
    loc('[data-case="1"]').click()
    loc("#records summary").click()
    assert loc("#answer strong").inner_text() == "AC"
    loc('[data-case="2"]').click()
    loc("#language").click()
    assert loc(".stat b").nth(2).inner_text() == "4 / 8"
    for i in range(3):
        loc(f'[data-case="{i}"]').click()
        page.evaluate("""()=>{for (const phase of ["confirm","held"])
        for(let m=0;m<8;m++)for(let radius=0;radius<=2000;radius++) count(m,phase,radius)}""")
    for width in (320, 360, 370, 425, 600, 768, 795, 820, 1080, 1280, 1920):
        page.set_viewport_size({"width": width, "height": 900})
        for _ in range(2):
            loc("#language").click()
            actual = page.evaluate("document.body.scrollWidth")
            assert actual == width, (width, actual)


if __name__ == "__main__":
    main()
