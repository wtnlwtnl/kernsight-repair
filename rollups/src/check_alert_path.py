"""Independent UI checks for all 158 configurations. Uses optional Playwright and Chromium."""

from __future__ import annotations

import json
import shutil
from itertools import product

from playwright.sync_api import sync_playwright

from records import ROOT, check

READ_CONTROLS = """
() => {
 const results=[];
 for (const item of study.data){
    const out={};
    for (const limit of [10,20,50,100]){
       for (const rule of ['median','range']){
          const values={};
          for(const v of VERSIONS){
             const q=costState(item, v, limit, rule);
             if(q) values[v]=q.verdict;
          }
          out[limit+rule]=values;
       }
    }
    results.push([item.cell,out]);
 }
 return results;
}
"""


def decisions(page):
    data = page.evaluate("study.data")
    check(len(data) == len({d["cell"] for d in data}) == 158, "configuration list")
    check(sum(bool(d["measurements"]) for d in data) == 58, "local sample")
    values = dict(page.evaluate(READ_CONTROLS))
    paths = page.evaluate(
        "[...new Set(study.data.flatMap(d => Object.keys(d.measurements).map(v=>rawPath(d,v))))]"
    )
    for p in paths:
        check((ROOT / p).is_file(), f"missing observation at {p}")
    checks = page.evaluate("study.probes")
    for tag, record in checks.items():
        check((ROOT / record["path"]).is_file(), f"missing checks for {tag}")
        check(
            len(set(record["passed"])) == (3 if tag.startswith("drop-") else 4),
            f"fixture change {tag}",
        )
    checked = 0
    for d in data:
        m = d["measurements"]
        for cap, rule in product((10, 20, 50, 100), ("median", "range")):
            result = values[d["cell"]][str(cap) + rule]
            check(set(result) == set(m) - {"parent"}, "wrong set of edits")
            for label, answer in result.items():
                tested, original = m[label], m["parent"]
                if rule == "median":
                    tested, original = tested[1:2], original[1:2]
                accept = [(a - b) * 10000 <= b * cap for a in tested for b in original]
                check(
                    answer == int(all(accept)) - int(not any(accept)),
                    f"incorrect limit in {d['cell']} for {label} {rule} {cap} {answer} {tested=} {original=} {accept=}",
                )
                checked += 1
    print(checked, "cost decisions checked across all tasks and settings", flush=True)


def check_paths(page):
    entries = page.evaluate(
        """() => {
        const links=new Set(); const rows=[];
        for(const item of study.data){
          current=item;refresh();
          for(const a of document.querySelectorAll("a"))links.add(a.getAttribute("href"));
          rows.push([+document.getElementById("alert").value,
              document.querySelectorAll("#members details tbody tr").length,
              document.querySelectorAll("#cost tbody tr").length,
              Object.keys(item.measurements).length]);
        }
        return [Array.from(links),rows];
        }"""
    )
    links, rows = entries
    check(len({i for i, *_ in rows}) == 158, "unselectable configuration")
    check(
        sum(m == 11 for _, _, _, m in rows) == 31 and sum(m == 5 for _, _, _, m in rows) == 27,
        "version counts",
    )
    check(all(m == 24 and n == max(z - 1, 0) for _, m, n, z in rows), "table rows")
    for link in links:
        if link.startswith("https://github.com/rust-lang/rust/"):
            continue
        path = (ROOT / link.split("#")[0]).resolve()
        check(path.is_relative_to(ROOT) and path.is_file(), f"broken link {link}")


def layout(page, width, language):
    page.set_viewport_size({"width": width, "height": 890})
    page.evaluate("lang=>{en=lang==='en';current=valid(195);setup();}", language)
    page.select_option("#cap", "50")
    page.select_option("#mode", "range")
    for key in (195, 283, 286, 301, 25, 186, 1477):
        page.select_option("#alert", str(key))
        page.wait_for_function("k=>current.cell===k", arg=key)
        check(
            page.locator("#controls").is_visible() == page.evaluate("present(current)"),
            "inapplicable threshold",
        )
        page.evaluate("() => document.querySelectorAll('details').forEach(d=>d.open=true)")
        for h in (1, 10, 20):
            page.select_option("#post", str(h))
            page.locator("#cursor").press("End")
            check(
                page.evaluate("+document.getElementById('cursor').value") == 23 + h, "history length"
            )
            bad = page.evaluate(
                """() => {
                const bad=[...document.querySelectorAll('table,section,main,button,svg,body')].
                  filter(x=>x.getBoundingClientRect().right>innerWidth+1 || x.getBoundingClientRect().left< -1);
                const svg=document.getElementById('graph'),box=svg.getBoundingClientRect();
                for(const x of svg.querySelectorAll('text')){
                   const b=x.getBoundingClientRect();
                   if(b.right>box.right+1 || b.left<box.left-1)bad.push(x);
                }
                return bad.map(e=>e.tagName+': '+e.textContent.slice(0,30));
                }"""
            )
            check(not bad, f"overflow at {width} {language} {key} {h} {bad}")
    page.click("#language")
    check(
        page.evaluate("current.cell") == 1477 and page.evaluate("en") == (language == "zh"),
        "language switch lost selection",
    )
    print("Layout", width, language, flush=True)


def downloads(page):
    page.click('#examples button[data-key="283"]')
    page.wait_for_function("current.cell===283")
    for button in ("export", "report"):
        with page.expect_download() as started:
            page.locator("#" + button).click()
        item = started.value
        check("165760-283" in item.suggested_filename, "download name")
        content = item.path().read_text(encoding="utf-8")
        if button == "export":
            check(json.loads(content) == page.evaluate("snapshot()"), "JSON differs")
        else:
            check(
                "issue-58319" in content and "164217" in content and "fuse" in content,
                "report missing evidence",
            )


def run(text, strict=True):
    errors = []
    with sync_playwright() as p:
        b = p.chromium.launch(
            executable_path=shutil.which("chromium"), args=["--disable-dev-shm-usage"]
        )
        page = b.new_page(locale="zh-CN", accept_downloads=True, offline=True)
        page.set_default_timeout(8500)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on(
            "request",
            lambda r: errors.append(r.url) if r.url.startswith(("https:", "http:")) else None,
        )
        page.set_content(text)
        decisions(page)
        if strict:
            check_paths(page)
        for width, lang in (
            (1160, "en"),
            (822, "zh"),
            (602, "en"),
            (375, "zh"),
            (320, "en"),
            (320, "zh"),
        ):
            layout(page, width, lang)
        downloads(page)
        check(not errors, repr(errors[:5]))
        b.close()
    print("No external requests or browser errors")


if __name__ == "__main__":
    run((ROOT / "trace.html").read_text(encoding="utf-8"))
