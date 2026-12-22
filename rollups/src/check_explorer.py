"""Optional offline Playwright check. Requires a local Chromium browser."""

from __future__ import annotations

import argparse
import csv
import shutil
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

from records import ROOT, check, rows

JS = """
() => {
  const entries=[];
  for (const domain of Object.keys(floor)){
    for(const event of data){
      const q=panel(event,domain);
      if (!q.d)continue;
      const obj={domain,id:q.id,d:q.d,best:q.best,union:q.u,gain:q.gain};
      if (domain==="exact"){
        obj.prefix={};
        obj.stops={};
        obj.prs={};
        for(const order of ["path","churn","roster",...priorOrders]){
          const rec=ordered(q,order);
          obj.prs[order]=rec.map(r=>q.members[r.i].id);
          obj.prefix[order]=rec.map(r=>r.total);
          for(const rule of ["first","one_more",...(order==="path"?["tier"]:[]),"all"]){
            const end=stopAt(q,rec,rule);
            obj.stops[rule==="all"?"all":order+"_"+rule]=[end,rec[end-1].total];
          }
        }
      }
      entries.push(obj);
    }
  }
  return entries;
}
"""


GAPS = """
() => {
  const panels=[],witnesses=[];
  for(const view of ["original","cycles","architecture"]){
    marginSeries(view).forEach((results,t)=>{
      const rule=cutoffs[t];
      for(const r of results){
        const e=data.find(item=>item.id===r.id), common=[r.id,view,rule];
        panels.push([...common,r.n,r.minimum,e.members[r.best].id,
          r.hits.filter(m=>m===r.minimum).length,(r.pair||[]).map(x=>x.key.id).join(" ")]);
        if(!r.pair)continue;
        e.members.forEach((m,j)=>{
          const {key,rivals,count}=r.pair.find(row=>row.rivals[j]>=0), i=rivals[j];
          witnesses.push([...common,m.id,r.hits[j],key.id,key.benchmark,
            view==="architecture"?key.arm.id:(view==="cycles"?key.id:""),
            e.members[i].id,count[j][0],count[i][0],count[j][1]??"",count[i][1]??""]);
        });
      }
    });
  }
  return [panels,witnesses];
}
"""


def check_gaps(payload):
    for filename, cols, actual in [
        ("margins", "keys minimum candidate ties cells", payload[0]),
        (
            "margin_examples",
            "candidate misses cell benchmark other_cell challenger value challenger_value aux_value aux_challenger",
            payload[1],
        ),
    ]:
        keys = ["event", "view", "rule", *cols.split()]
        expected = [
            tuple(row[k] for k in keys)
            for row in rows(ROOT / f"results/{filename}.csv")
            if row["view"] != "later"
        ]
        check(sorted(expected) == sorted(tuple(map(str, a)) for a in actual), filename)
        print(len(expected), filename, "match the independent offline display")


def inspect_margin(page, short, dump):
    check(page.locator("#margin").is_visible(), "direct margin visible")
    check("26 / 73" in page.inner_text("#marginChart button[aria-pressed=true]"), "direct margin")
    check("32 / 158" in page.inner_text("#marginResult"), "misses")
    check("1,679,355,855" in page.inner_text("#contrast"), "reading")
    check("165569" in page.inner_text("#contrast"), "challenger")
    page.select_option("#firstPR", "165569")
    check("165458" in page.inner_text("#contrast"), "reversed challenge")
    page.click('#marginChart [data-bp="flags"]')
    check("54 / 158" in page.inner_text("#marginResult"), "original alert rule")
    page.click('#marginChart [data-bp="20"]')
    page.select_option("#measure", "architecture")
    check("20 / 96" in page.inner_text("#marginResult"), "common targets")
    check("1,710,690,518" in page.inner_text("#contrast"), "other target")
    if dump:
        filename = (
            ("mobile" if short else "desktop") + "-" + page.locator("html").get_attribute("lang")
        )
        page.locator("#margin").screenshot(path=str(dump / (filename + ".png")))
    page.select_option("#measure", "cycles")
    check("23 / 158" in page.inner_text("#marginResult"), "cycle margin")
    check("13 / 73" in page.inner_text("#marginChart button[aria-pressed=true]"), "cycle count")
    check("1,045,108,804" in page.inner_text("#contrast"), "cycle reading")
    check(
        page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"),
        "mobile comparison",
    )
    page.select_option("#measure", "original")
    page.click('#marginChart [data-bp="100"]')
    check("4 / 73" in page.inner_text("#marginChart button[aria-pressed=true]"), "strict result")
    page.click('#marginChart [data-bp="20"]')


def validate(rows_in_page):
    expected = {}
    for file in ("signals", "counter"):
        for row in rows(ROOT / f"results/{file}.csv"):
            domain = row["domain"]
            if file == "counter":
                if domain != "flag" or row["definition"] != "both" or not int(row["d"]):
                    continue
                domain = "cycles"
            elif domain not in ("exact", "bp10", "bp20", "bp50", "primary"):
                continue
            expected[domain, int(row["event"])] = row
    lookup = {(r["domain"], r["id"]): r for r in rows_in_page}
    check(lookup.keys() == expected.keys() and len(rows_in_page) == len(expected), "eligibility")
    for key, row in expected.items():
        for field in ("d", "best", "union", "gain"):
            check(lookup[key][field] == int(row[field]), f"{key} {field}")
    nstop = nbudget = 0
    for r in rows(ROOT / "results/stop.csv"):
        if r["policy"] == "random_first":
            continue
        expected_pair = [int(r[k]) for k in ("queries", "matched")]
        actual = lookup["exact", int(r["event"])]["stops"][r["policy"]]
        check(actual == expected_pair, "stopping rule")
        nstop += 1
    for r in rows(ROOT / "results/prefix.csv"):
        for order in ("path", "roster", "churn"):
            actual = lookup["exact", int(r["event"])]["prefix"][order][int(r["queries"]) - 1]
            check(actual == int(r[order]), "prefix match count")
            nbudget += 1
    matched = 0
    for row in rows(ROOT / "results/prior_bounds.csv"):
        if row["complete"] != "1" or row["left"].startswith("raw"):
            continue
        q = lookup["exact", int(row["event"])]
        a, b = row["left"], row["right"]
        k = int(row["queries"])
        for rule, name in [(a, "left_set"), (b, "right_set")]:
            check(q["prs"][rule][:k] == [int(x) for x in row[name].split()], "prior recommendation")
        change = q["prefix"][a][k - 1] - q["prefix"][b][k - 1]
        check(change == int(row["low"]) == int(row["high"]), "prior coverage")
        matched += 1
    check(matched == 73 * 7 * 4, "prior cases")
    direct = 0
    for row in rows(ROOT / "results/chronology_pairs.csv"):
        if (
            row["complete"] != "1"
            or row["window"] != "main"
            or any(rule in ("timed", "eligible_warning") for rule in (row["left"], row["right"]))
        ):
            continue
        q = lookup["exact", int(row["event"])]
        a, b = row["left"], row["right"]
        check(
            (q["prs"][a][0], q["prs"][b][0]) == (int(row["left_pr"]), int(row["right_pr"])),
            "new priority choice",
        )
        check(
            q["prefix"][a][0] - q["prefix"][b][0] == int(row["low"]) == int(row["high"]),
            "new priority gain",
        )
        direct += 1
    check(direct == 11 * 73, "new priority checks")
    print(matched, "fixed review priority comparisons and", direct, "chronology checks")
    print(len(expected), "panels,", nstop, "stopping decisions,", nbudget, "prefix checks")


def test(browser, screen, folder, dump):
    context = browser.new_context(viewport=screen, offline=True)
    errors = []
    page = context.new_page()
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda r: errors.append(r.url) if not r.url.startswith("file:") else None)
    page.set_content((ROOT / "explorer.html").read_text(encoding="utf8"))
    check(not errors, str(errors))
    short = screen["width"] <= 560
    page.set_default_timeout(5000)
    if not short:
        validate(page.evaluate(JS))
        check_gaps(page.evaluate(GAPS))
    check(page.inner_text("#ratio") == "31 / 73", "initial ratio")
    check(page.inner_text("#heading") == "#165760", "initial selection")
    inspect_margin(page, short, dump)
    check("35 / 158" in page.inner_text("#counter"), "first match")
    if dump:
        page.screenshot(path=str(dump / f"{screen['width']}-zh.png"), full_page=True)
    page.select_option("#order", "latest_heading")
    check("38.93%" in page.inner_text("#priorAll"), "older revision")
    page.select_option("#order", "eligible_mode")
    check("30.13%" in page.inner_text("#priorAll"), "bot priority")
    page.select_option("#order", "overlap")
    check("37.22%" in page.inner_text("#priorAll"), "first mean")
    check("21/158" in page.inner_text("#priorPair"), "review choice")
    check("35/158" in page.inner_text("#priorPair"), "path comparator")
    check(page.locator("#priorPair .down").count() == 1, "review decrease")
    if dump:
        page.screenshot(path=str(dump / f"{screen['width']}-overlap.png"), full_page=True)
    page.click("#nextCase")
    check(
        page.inner_text("#heading") != "#165760" and page.locator("#budget").input_value() == "1",
        "next event",
    )
    page.select_option("#domain", "bp20")
    check(page.locator("#margin").is_hidden(), "incompatible alert rule")
    check(
        page.locator("#order").input_value() == "path" and not page.locator("#priorBox").is_visible(),
        "scope",
    )
    for domain in ("bp10", "bp20", "bp50", "cycles", "primary", "exact"):
        page.select_option("#domain", domain)
        check(
            page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"),
            f"horizontal scrolling at {screen}, {domain}",
        )
        if domain == "cycles":
            check(page.inner_text("#ratio") == "0 / 16", "cycle denominator")
    page.fill("#search", "165458")
    page.click('#events [data-id="165760"]')
    page.click("#lang")
    check(page.inner_text("h1") == "Beyond the first match", "translation")
    inspect_margin(page, short, dump)
    page.click('#rules [data-rule="tier"]')
    check("135 of 158" in page.inner_text("#counter"), "tier match")
    check(page.locator("#budget").input_value() == "13", "tier budget")
    page.select_option("#order", "roster")
    page.click('#rules [data-rule="one_more"]')
    check(page.locator("#budget").input_value() == "3", "roster budget")
    page.select_option("#where", "missing")
    check(page.locator("#table tbody tr").count() == 79, "remaining evidence")
    page.click('#curve [data-pos="1"]')
    check(page.locator("#table tbody tr").count() == 135, "first roster step")
    page.select_option("#where", "1")
    page.click("summary")
    check(page.locator("#members tbody tr").count() == 24, "member roster")
    if dump:
        page.screenshot(path=str(dump / f"{screen['width']}-en.png"), full_page=True)
    with page.expect_download() as download:
        page.click("#csv")
    target = folder / "check.csv"
    download.value.save_as(target)
    with target.open(encoding="utf8") as f:
        records = list(csv.DictReader(f))
    check(len(records) == 54 * 25 and all(r["group"] == "additional" for r in records), "CSV")
    check(len({r["cell"] for r in records}) == 54, "selected configuration count")
    check(all(r["order"] == "roster" for r in records), "export order")
    expected = {
        (r["member"], r["cell"]): (r["base"], r["value"])
        for r in rows(ROOT / "tries/measurements.csv")
        if r["event"] == "165760" and r["cell"] in {x["cell"] for x in records}
    }
    actual = {
        (r["variant"], r["cell"]): (r["review_instructions_parent"], r["review_instructions"])
        for r in records
        if r["review_instructions"]
    }
    check(actual == expected and bool(expected), "export review values")
    check(not errors, str(errors))
    context.close()
    print("Offline rendering, controls and CSV validated at", screen)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--chrome", default=shutil.which("chromium"))
    p.add_argument("--screens", type=Path)
    args = p.parse_args()
    if args.screens:
        args.screens.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as driver, tempfile.TemporaryDirectory() as folder:
        b = driver.chromium.launch(executable_path=args.chrome)
        try:
            for size in (dict(width=1360, height=860), dict(width=375, height=812)):
                test(b, size, Path(folder), args.screens)
        finally:
            b.close()


if __name__ == "__main__":
    main()
