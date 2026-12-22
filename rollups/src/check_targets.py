"""Offline browser regression for the changing-alert replay. Requires Playwright and Chromium."""

import argparse
import shutil
from pathlib import Path

from playwright.sync_api import sync_playwright

from records import ROOT, check, rows
from reuse import core

SWEEP = """
() => {
 const out=[];
 for(const p of panels){
   const sets=Object.values(menus(p));
   for(const x of p.states)if(x.example)sets.push(x.example.target.map(Number));
   const ids=p.keys.map(v=>v[0]);
   for(const m of [2,3,5,7])sets.push(ids.filter(id=>id%m));
   for(const id of ids)sets.push([id]);
   for(let k=0;k<=p.trail.length;k++){
     const q={...p,trail:p.trail.map((r,i)=>i<k?r:new Proxy(r,{
       get(){throw Error("read future result "+p.pr+" at "+k)}
     }))};
     const results=sets.map(choice=>{
       const r=calculate(q,k,new Set(choice));
       return [r.lower,r.upper];
     });
     if(String(results[0])!==String(p.states[k].gain_on_full_list))throw Error("full list");
     out.push([p.pr,k,sets,results]);
   }
 }
 return out;
}
"""


def verify(page):
    packed = {r["pr"]: r for r in page.evaluate("panels")}
    historical = {int(r["event"]): r for r in rows(ROOT / "results/horizon_reuse.csv")}
    total = 0
    prefixes = page.evaluate(SWEEP)
    for pr, k, subsets, bounds in prefixes:
        panel = packed[pr]
        seen = dict(panel["trail"][:k])
        stop = k == len(panel["trail"])
        for j, (keys, actual) in enumerate(zip(subsets, bounds, strict=True)):
            targets = set(keys)
            data = dict(
                targets={
                    group: [str(key) for key, t, *_ in panel["keys"] if t == i and key in targets]
                    for i, group in enumerate(("primary", "secondary"))
                },
                rows=[
                    {"id": str(member), "counts": counts}
                    | (
                        {"matches": [str(x) for x in seen[member] if x in targets]}
                        if member in seen
                        else {}
                    )
                    for member, counts in panel["rows"]
                ],
            )
            expected = list(core["advise"](data)["additional_bounds"]) if targets else [0, 0]
            check(actual == expected, f"{pr} after {k} steps on {keys}")
            if stop:
                check(actual[0] == actual[1], "not determined at stop")
                if panel["menus"] is not None and j in (1, 2):
                    check(
                        actual[0] == int(historical[pr]["gain5" if j == 1 else "gain20"]),
                        "horizon replay",
                    )
            total += 1
    print(f"{len(packed)} panels, {len(prefixes)} prefixes, {total} bounds checked")


def test(browser, width, screens):
    context = browser.new_context(offline=True, viewport={"width": width, "height": 900})
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda request: errors.append(request.url))
    page.set_content((ROOT / "targets.html").read_text(encoding="utf8"))
    page.set_default_timeout(3000)

    def check_layout(state):
        check(page.evaluate("document.documentElement.scrollWidth<=innerWidth"), f"width {width}")
        for area in (".scroller", "#members"):
            check(
                page.locator(area).first.evaluate("e=>e.scrollWidth<=e.clientWidth+1"),
                f"scroll {width} {area}",
            )
        if screens:
            page.screenshot(path=str(screens / f"change-{width}-{state}.png"), full_page=True)

    if width > 1100:
        verify(page)
    check(page.inner_text("#amount") == "0" and page.inner_text("#number") == "3 / 6", "entry")
    check_layout("early")
    page.click('button[data-action="l"]')
    check(page.inner_text("#amount") == "1" and page.inner_text("#number") == "6 / 6", "late")
    check("397" in page.inner_text("#takeaway") and "2 / 3" in page.inner_text("#full"), "receipt")
    page.click("#lang")
    page.click("#second")
    check(page.inner_text("#amount") == "4" and page.is_visible("#alert"), "ambiguity")
    page.click("#use")
    check(page.inner_text("#amount") == "0 – 1", "two completions")
    check_layout("case")
    page.click("#next")
    check(page.inner_text("#amount") == "0 – 1" and page.is_visible("#alert"), "second challenger")
    page.click("#finish")
    check(page.inner_text("#amount") == "1" and not page.is_visible("#alert"), "resolved")
    page.click("#back")
    page.click('button[data-action="none"]')
    page.locator("#items input").first.click()
    check(page.inner_text("#amount") == "0" and "1 / 18" in page.inner_text("#number"), "checkbox")
    page.select_option("#event", "165760")
    page.click("#finish")
    check(page.inner_text("#amount") == "54", "large")
    check_layout("large")
    page.select_option("#event", "167793")
    check(page.locator("#menus button").count() == 3, "unavailable fits")
    page.click("#lang")
    page.click("#first")
    check(page.inner_text("#amount") == "0" and page.inner_text("#number") == "3 / 6", "return")
    check(not errors, str(errors))
    context.close()
    print(width, "offline navigation passed")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--screens", type=Path)
    p.add_argument("--chrome", default=shutil.which("chromium"))
    a = p.parse_args()
    if a.screens:
        a.screens.mkdir(exist_ok=True, parents=True)
    with sync_playwright() as driver:
        b = driver.chromium.launch(executable_path=a.chrome)
        try:
            for width in (1280, 900, 768, 375, 320):
                test(b, width, a.screens)
        finally:
            b.close()
