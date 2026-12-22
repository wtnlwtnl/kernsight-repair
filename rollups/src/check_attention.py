"""Compare all offline traces and single-fault replays with the independent Python tables."""

import argparse
import json
import shutil
from pathlib import Path

from playwright.sync_api import sync_playwright

from records import ROOT, check, rows

JS = """
() => {
  const steps=[],stress=[],intervals=[],goals=[],reserves=[];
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
    for(const policy of ["display","capacity","path"]){
      const done=simulate(p,"none",false,Infinity,"exact",policy);
      const answer=simulate(p,"none",false,Infinity,"sign",policy);
      goals.push([p.pr,policy,answer.steps.length,done.steps.length]);
      for(let i=0;i<=done.steps.length;i++){
        const access=new Set(done.steps.slice(0,i).map(r=>r.pr));
        const answers={hits:new Proxy(p.answers.hits,{
          get(table,name){
            if(!access.delete(+name))throw Error("gain read undisclosed detail "+name);
            return table[name];
          }
        })};
        const part=simulate({...p,answers},"none",false,i,"exact",policy);
        if(access.size||done.steps[i]?.pr!==part.next?.pr)throw Error("gain order leak");
        const snapshot=transcript(p.keys,part.rows,part.steps);
        const revealed=snapshot.rows.filter(r=>"matches" in r);
        if(revealed.length!==i||revealed.some(r=>!part.seen.has(+r.id)))throw Error("snapshot leak");
        const {best,low,high,unionHigh}=part.interval;
        intervals.push([p.pr,policy,i,part.steps[i-1]?.pr||0,part.owner.size,unionHigh,best,low,high]);
      }
    }
    for(const [goal,policy,name] of [["sign","display","gain"],["exact","capacity","amount"],["union","capacity","union"]]){
      const stop=simulate(p,"none",false,Infinity,goal,policy);
      for(let i=0;i<=stop.steps.length;i++){
        const permitted=new Set(stop.steps.slice(0,i).map(r=>r.pr));
        const answers={hits:new Proxy(p.answers.hits,{
          get(table,k){
            if(!permitted.delete(+k))throw Error("reserve read unopened detail "+k);
            return table[k];
          }
        })};
        const part=simulate({...p,answers},"none",false,i,goal,policy);
        const keep=reserve(part,split(p.keys));
        if(permitted.size)throw Error("reserve prefix incomplete");
        for(const [kind,planned] of [["reserve",keep],["one_count",relaxedReserve(part,split(p.keys),false)],["one_row",relaxedReserve(part,split(p.keys),true)]]){
          reserves.push([p.pr,name,i,kind,planned.length,planned.sort((x,y)=>x-y).join(" ")]);
        }
      }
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
  return {steps,stress,intervals,goals,reserves};
}
"""


def verify(page):
    observations = page.evaluate(JS)
    planned = {
        (
            int(d["event"]),
            d["question"],
            int(d["opened"]),
            kind,
            int(d[kind]),
            " ".join(sorted(d[lists].split(), key=int)),
        )
        for d in rows(ROOT / "results/reserve_steps.csv")
        for kind, lists in (
            ("reserve", "rows"),
            ("one_count", "one_count_rows"),
            ("one_row", "one_row_rows"),
        )
    }
    check(
        len(planned) == len(observations["reserves"]) == 3 * 665
        and set(map(tuple, observations["reserves"])) == planned,
        "wrong remaining views",
    )
    shown = {
        (int(d["event"]), d["order"], int(d["matched"]))
        for d in rows(ROOT / "results/display_replay.csv")
        if d["rule"] == "until_zero"
    }
    check(len(shown) == len(observations["steps"]) == 79, "panel count")
    check(set(map(tuple, observations["steps"])) == shown, "event detail order")
    fields = ("opened", "member", "known_union", "possible_union", "observed_best", "low", "high")
    intervals = {
        (int(q["event"]), q["policy"], *(int(q[k] or 0) for k in fields))
        for q in rows(ROOT / "results/gain_steps.csv")
    }
    check(
        len(observations["intervals"]) == len(intervals) == 711
        and set(map(tuple, observations["intervals"])) == intervals,
        "inspection envelopes",
    )
    goals = {
        (int(q["event"]), name, int(q[name + "_sign"]), int(q[name + "_exact"]))
        for q in rows(ROOT / "results/gain_panels.csv")
        for name in ("path", "capacity", "display")
    }
    check(
        len(observations["goals"]) == len(goals) == 237
        and set(map(tuple, observations["goals"])) == goals,
        "inspection costs",
    )
    print("Verified", len(intervals), "intervals and", len(goals), "paired stopping outcomes")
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
    check("5" in page.inner_text("#reserveLabel"), "starting budget")
    page.click("#reserveLabel")
    check(page.inner_text("#reserveRows").count("#") == 5, "reserve list")
    page.click("#reserveLabel")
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
    page.select_option("#goal", "sign")
    check("[0, 64]" in page.inner_text("#rangeBox"), "starting envelope")
    check(page.is_disabled("#fault") and page.is_disabled("#belief"), "trusted only")
    page.click("#finish")
    check(
        page.locator("#log tbody tr").count() == 2 and "[31, 58]" in page.inner_text("#rangeBox"),
        "sign decision",
    )
    with page.expect_download() as data:
        page.click("#export")
    file = data.value
    check(file.suggested_filename == "triage-165760-2.json", "receipt")
    expected = json.loads((ROOT / "triage-example.json").read_text(encoding="utf8"))
    check(json.loads(file.path().read_text(encoding="utf8")) == expected, "transcript example")
    page.click("#reveal")
    check(
        [q.inner_text() for q in page.locator(".caps b").all()] == ["2", "5", "5"],
        "hindsight witnesses",
    )
    check("0" in page.inner_text("#reserveLabel"), "gain settled")
    page.click("#reserveLabel")
    check(
        page.inner_text("#singleNeed") == "0" and page.inner_text("#staleNeed") == "22",
        "conditional reserve",
    )
    page.click("#reserveLabel")
    capture("gain")
    page.select_option("#policy", "path")
    page.click("#finish")
    check(page.locator("#log tbody tr").count() == 3, "path order")
    page.select_option("#goal", "exact")
    page.click("#lang")
    page.click("#finish")
    check("G = 54" in page.inner_text("#rangeBox"), "exact decision")
    capture("exact")
    page.click("#lang")
    page.select_option("#goal", "union")
    check(not page.is_disabled("#fault"), "faults restored")
    page.select_option("#fault", "165458/zero")
    page.click("#finish")
    page.click("#reveal")
    check("76" in page.inner_text("#audit h2"), "blank fault")
    page.click("#lang")
    check(page.inner_text("h1") == "When can we stop reading?", "language")
    check(not page.is_visible("#reserveBox"), "wrong fault model")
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
