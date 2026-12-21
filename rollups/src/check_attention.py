"""Compare all offline traces and single-fault replays with the independent Python tables."""

import argparse
import shutil
from pathlib import Path

from playwright.sync_api import sync_playwright

from records import ROOT, check, rows

JS = """
() => {
  const steps=[],stress=[];
  for(const p of panels){
    const s=simulate(p,"none",false,Infinity);
    steps.push([p.pr,s.steps.map(r=>r.pr).join(" "),s.owner.size]);
    // A proxy throws on every access to an unopened row, at every prefix.
    for(let budget=0;budget<=s.steps.length;budget++){
      const allowed=new Set(s.steps.slice(0,budget).map(r=>r.pr));
      const answers={hits:new Proxy(p.answers.hits,{
        get(table,name){
          if(!allowed.delete(+name))throw Error("read hidden detail "+name);
          return table[name];
        }
      })};
      const q=simulate({...p,answers},"none",false,budget);
      if(allowed.size||(s.steps[budget]?.pr)!==q.next?.pr)throw Error("selection leak");
    }
    for(const r of p.rows){
      if(!r.counts||!sum(r.counts)) continue;
      for(const part of ["zero",0,1]){
        if(part!=="zero"&&!r.counts[part])continue;
        const key=r.pr+"/"+part;
        const f=simulate(p,key,false,Infinity);
        const safer=simulate(p,key,true,Infinity);
        if(safer.owner.size!==s.owner.size)throw Error("robust policy");
        stress.push([p.pr,key,+f.alarm,s.owner.size-f.owner.size,f.steps.length]);
      }
    }
  }
  return {steps,stress};
}
"""


def verify(page):
    observations = page.evaluate(JS)
    shown = {
        (int(d["event"]), d["order"], int(d["matched"]))
        for d in rows(ROOT / "results/display_replay.csv")
        if d["rule"] == "until_zero"
    }
    check(len(shown) == len(observations["steps"]) == 79, "panel count")
    check(set(map(tuple, observations["steps"])) == shown, "event detail order")
    cases = set()
    for d in rows(ROOT / "results/certificate_stress.csv"):
        label = {"both": "zero", "primary": "0", "secondary": "1"}[d["part"]]
        cases.add(
            (
                int(d["event"]),
                d["member"] + "/" + label,
                int(d["detect"]),
                int(d["after_fallback"]),
                int(d["opens"]),
            )
        )
    check(len(cases) == len(observations["stress"]) == 539, "stress denominator")
    check(cases == set(map(tuple, observations["stress"])), "single-fault outcomes")
    print(
        "Verified",
        len(shown),
        "traces and",
        len(cases),
        "faults, including prefix information barriers",
    )


def test(browser, screen, storage):
    errors = []
    context = browser.new_context(viewport=screen, offline=True)
    page = context.new_page()
    page.set_default_timeout(12000)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: errors.append(r.url) if not r.url.startswith("file:") else None)
    page.set_content((ROOT / "attention.html").read_text(encoding="utf8"))
    check(not errors, str(errors))
    width = screen["width"]
    if width > 600:
        verify(page)

    def capture(name):
        check(
            page.evaluate("document.documentElement.scrollWidth <= innerWidth"),
            f"overflow {width} {name}",
        )
        if storage:
            page.screenshot(path=str(storage / f"attention-{width}-{name}.png"), full_page=True)

    check(page.locator("#which option").count() == 79, "cohorts")
    check("#165458" in page.inner_text("#message"), "opening suggestion")
    check(page.locator("#reveal").count() == 0, "truth withheld")
    capture("start")
    page.click("#step")
    check(page.inner_text("#remaining") == "77", "81 hits")
    page.click("#finish")
    check(
        page.inner_text("#remaining") == "23" and page.locator("#log tbody tr").count() == 5,
        "five inspections",
    )
    check(page.is_disabled("#step"), "stopped")
    page.click("#back")
    check(page.inner_text("#remaining") == "25" and page.locator("#reveal").count() == 0, "undo")
    page.click("#finish")
    page.click("#reveal")
    check([n.inner_text() for n in page.locator(".caps b").all()] == ["4", "5", "24"], "minima")
    capture("five")
    page.select_option("#fault", "165458/zero")
    page.click("#finish")
    page.click("#reveal")
    check("76" in page.inner_text("#audit h2"), "blank fault")
    page.click("#lang")
    check(page.inner_text("h1") == "When can we stop reading?", "language")
    capture("stale")
    page.select_option("#belief", "cautious")
    page.click("#finish")
    check(
        page.inner_text("#remaining") == "23" and page.locator("#log tbody tr").count() == 24,
        "one stale",
    )
    page.select_option("#belief", "trusted")
    page.select_option("#fault", "164217/1")
    page.click("#finish")
    check(
        "contradicts" in page.inner_text("#message") and page.locator("#log tbody tr").count() == 24,
        "detected",
    )
    page.select_option("#which", "166004")
    check("?" in page.inner_text("#summaries"), "missing header")
    page.select_option("#which", "167793")
    page.click("#finish")
    check(
        page.inner_text("#remaining") == "5" and page.locator("#log tbody tr").count() == 2,
        "later week",
    )
    page.select_option("#which", "162046")
    check(page.is_disabled("#step") and page.locator("#reveal").count() == 1, "empty union")
    page.click("#reveal")
    check(page.inner_text("#remaining") == "2", "empty result")
    capture("none")
    check(not errors, str(errors))
    context.close()
    print("Offline interaction verified at", screen)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--chrome", default=shutil.which("chromium"))
    p.add_argument("--screens", type=Path)
    a = p.parse_args()
    if a.screens:
        a.screens.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as driver:
        b = driver.chromium.launch(executable_path=a.chrome)
        try:
            for size in (dict(width=1360, height=860), dict(width=375, height=812)):
                test(b, size, a.screens)
        finally:
            b.close()
