"""Verify the interactive decision page offline using optional Playwright and Chromium."""

from __future__ import annotations

import argparse
import csv
import itertools
import shutil
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

from decision_audit import (
    LEVELS,
    PERCENT,
    ROOT,
    SETS,
    choices,
    menus,
    tasks,
    validate,
    verdicts,
    verify,
)

RUN = """
([id,mode,tests])=>{
 const m=data.find(menu=>menu.event===id&&menu.mode===mode);
 return tests.map(opt=>{
   const {rows,stats,uniform,floor}=compute(m,opt);
   return [stats.map(g=>[g.min,g.ties.slice().sort(),g.ok.slice().sort()]),uniform.slice().sort(),
         floor.map(f=>f.bp),rows.map(r=>r.fails.join(',')+':'+r.missing.slice().sort().join(','))];
 });
}
"""


def scenarios(m):
    target = [k for k in m["order"] if m["keys"][k]["group"] != "protect"]
    scopes = ["all", *target]
    if m["event"] == 162859:
        scopes.append("core")
    if any(m["keys"][k].get("primary") for k in target):
        scopes.append("primary")
    levels = [0, 1, 19, *LEVELS.values(), 257, 10000]
    if m["event"] != 165760:
        levels.append(None)
    for condition, bp in itertools.product(m["tests"], levels):
        for scope in scopes:
            yield dict(condition=condition, bp=bp, scope=scope, rebuilt=False)
        if "rebuild" in m["counts"]:
            yield dict(condition=condition, bp=bp, scope="all", rebuilt=True)
        families = sorted({m["keys"][k]["family"] for k in tasks(m, condition)})
        for f in families:
            if any(m["keys"][k]["family"] != f for k in target):
                yield dict(condition=condition, bp=bp, scope="omit:" + f, rebuilt=False)


def check_grid(page, m):
    options = list(scenarios(m))
    results = page.evaluate(RUN, [m["event"], m["mode"], options])
    for opt, (summaries, uniform, floors, failures) in zip(options, results, strict=True):
        params = dict(opt)
        if opt["scope"].startswith("omit:"):
            params["omit"] = params.pop("scope")[5:]
        out = verdicts(m, **params)
        reference = choices(out)
        ident = f"{m['event']} {m['mode']} {params}"
        verify(reference["uniform"] == uniform, "uniform optimum at " + ident)
        for index, key in enumerate(PERCENT):
            entry = reference[key]
            expected = [entry["cost"], entry["ties"], entry["feasible"]]
            verify(expected == summaries[index], "feasible states at " + ident)
            if opt["bp"] == 20:
                level = floors[index]
                verify(level is not None and level >= 0, "minimum cap")
                at = choices(verdicts(m, **(params | {"bp": level})))[key]["feasible"]
                below = (
                    []
                    if not level
                    else choices(verdicts(m, **(params | {"bp": level - 1})))[key]["feasible"]
                )
                verify(at and not below, "cap boundary at " + ident)
        expected = [
            ",".join(str(len(x)) for x in r["failed"]) + ":" + ",".join(r["missing"])
            for r in sorted(out, key=lambda a: (a["edits"], a["state"]))
        ]
        verify(expected == failures, "failure counts at " + ident)
    print(m["event"], m["mode"], len(options), "settings checked at all three endpoints")


def check_csv(path, m):
    with path.open(newline="", encoding="utf8") as f:
        exported = list(csv.DictReader(f))
    expected = set(itertools.product(m["options"], m["keys"]))
    verify(
        len(exported) == len(expected) and {(r["state"], r["input"]) for r in exported} == expected,
        "export coverage",
    )
    for r in exported:
        name = r["state"]
        k = r["input"]
        verify(m["counts"][name][k] == [int(r["x" + str(i)]) for i in (1, 2, 3)], "exported counts")
        verify(
            m["counts"][m["parent"]][k] == [int(r["ref" + str(i)]) for i in (1, 2, 3)],
            "exported parent",
        )
        x, y = int(r["candidate"]), int(r["base"])
        verify(
            x * 10000 == int(r["left_product"]) and y * 10020 == int(r["right_product"]),
            "exported products",
        )
        verify((x * 10000 <= y * 10020) == bool(int(r["within_limit"])), "exported decisions")


def follow_costs(page, root, width):
    verify(page.locator("#field").is_visible(), "measured workloads")
    verify(page.locator("#workKey option").count() == 31, "workload menu")
    labels = {"A": "drop-a", "B": "drop-b", "C": "drop-c", "D": "drop-d", "R-010": "chosen"}
    n = page.locator("#workTable [data-edit]").count()
    verify(n in (4, 9), "number of decisions")
    page.select_option("#workKey", "10")
    page.select_option("#fieldLevel", "50")
    page.click("#workRaw")
    verify("A (#165458)" in page.inner_text("#fieldHits"), "raw evidence")
    verify(page.inner_text("#workCounts").count("\n") == n, "process counts")
    verify(page.evaluate("document.body.scrollWidth<=innerWidth"), "task overflows viewport")
    page.click("#workRaw")
    page.select_option("#fieldLevel", "20")
    if width != 1360:
        return
    outcomes = page.evaluate("""()=>{
      const a=[];
      for(const input of originalTasks){
        for(const edit of Object.keys(input.counts)){
          if(edit==='parent')continue;
          for(const bp of [10,20,50,100]){
            const v=reading(input,edit,bp);
            a.push([input.key,edit,bp,+v.fits,+v.always,+v.saves,+v.robust]);
          }
        }
      }
      return a;
    }""")
    require = 31 * 4 * n
    computed = {
        (k, d, b): (med, allruns, drops, always) for k, d, b, med, allruns, drops, always in outcomes
    }
    verify(len(outcomes) == len(computed) == require, "all measured outcomes")
    seen = set()
    folders = ["transfer", "removals"] if n == 9 else ["transfer"]
    for name in folders:
        path = root / "repair" / name / "results/effects.csv"
        with path.open(encoding="utf-8") as file:
            for row in csv.DictReader(file):
                version = row["label"] if name == "transfer" else labels[row["edit"]]
                key = int(row["cell"]), version, int(row["cap_bp"])
                j = int(row["mode"] == "range")
                verify(computed[key][j] == int(row["passes"]), "relative to parent")
                if name == "removals" or version == "replacement":
                    flag = "drop" if name == "removals" else "step_drop"
                    verify(computed[key][j + 2] == int(row[flag]), "relative to whole")
                seen.add((*key, j))
    verify(len(seen) == require * 2, "task decisions")
    print(len(seen), "task and cap decisions match released tables")


def visual(page, screens, width):
    verify(page.evaluate("document.body.scrollWidth<=innerWidth"), "viewport overflow")
    if screens:
        page.screenshot(path=str(screens / f"choices-{width}-zh.png"), full_page=True)
    page.select_option("#policy", "replace")
    page.click("#best")
    verify(page.locator("#selection").inner_text().endswith("R-010"), "0.2% link selection")
    page.click("#raw-title")
    verify(page.locator(".measure").count() == 5, "raw count coverage")
    page.click("#lang")
    verify(page.locator("#selection").inner_text() == "State R-010", "translation changes selection")
    page.click("#raw-title")
    page.select_option("#how", "2")
    page.select_option("#source", "object")
    page.click('[data-cap="50"]')
    page.click("#best")
    verify(page.locator("#selection").inner_text() == "State A-110", "switching output mode")
    page.fill("#bp", "73")
    page.press("#bp", "Enter")
    verify(page.locator("#level").inner_text() == "0.73%", "custom cap")
    if screens:
        page.screenshot(path=str(screens / f"choices-{width}-en.png"), full_page=True)
    for e in page.evaluate("events"):
        if e == 165760:
            continue
        page.click(f'[data-event="{e}"]')
        verify(page.locator("#field").is_hidden(), "unrelated case")
        page.select_option("#source", "rebuild")
        page.click('[data-cap="null"]')
        page.select_option("#how", "0")
        page.click("#next")
        page.click("#prev")
        verify(page.locator("#level").inner_text() == "Varies", "service mode")
        verify(page.evaluate("document.body.scrollWidth<=innerWidth"), "quartet overflow")
        if screens:
            page.screenshot(path=str(screens / f"choices-{width}-{e}.png"), full_page=True)


def exercise(browser, args, folder, width):
    context = browser.new_context(offline=True, viewport=dict(width=width, height=895))
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.on("request", lambda r: errors.append(r.url))
    page.set_content(args.file.read_text(encoding="utf8"))
    verify(not errors, str(errors))
    verify(page.evaluate("events") == args.events, "published events")
    if width == 1360:
        for event in args.events:
            for m in menus(args.root, event):
                if not args.raw_only:
                    validate(m, args.root / SETS[event][0] / "results")
                check_grid(page, m | {"order": list(m["keys"])})
        with page.expect_download() as download:
            page.click("#export")
        path = folder / "comparison.csv"
        download.value.save_as(path)
        check_csv(path, next(m for m in menus(args.root, 165760) if m["mode"] == "link"))
    follow_costs(page, args.root, width)
    visual(page, args.screens, width)
    verify(not errors, str(errors))
    context.close()
    print(width, "visual controls, viewport and offline checks passed")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--chrome", default=shutil.which("chromium"))
    p.add_argument("--file", type=Path, default=ROOT / "interventions.html")
    p.add_argument("--root", type=Path, default=ROOT)
    p.add_argument("--screens", type=Path)
    p.add_argument("--events", type=int, nargs="+", default=list(SETS))
    p.add_argument(
        "--raw-only",
        action="store_true",
        help="Omit the separate comparison with generated CSV tables",
    )
    a = p.parse_args()
    if a.screens:
        a.screens.mkdir(exist_ok=True, parents=True)
    with sync_playwright() as driver, tempfile.TemporaryDirectory() as folder:
        b = driver.chromium.launch(executable_path=a.chrome)
        try:
            for width in [1360, 375]:
                exercise(b, a, Path(folder), width)
        finally:
            b.close()
