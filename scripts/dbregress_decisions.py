"""Join three independent records of the same intervention. A test can only veto."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path


def classify(sql, tcl):
    """Distinguish missing coverage from an observed functional failure."""
    allowed = {"untested", "preserved", "veto", "inconclusive"}
    if not {sql, tcl} <= allowed:
        raise ValueError("Unknown functional check")
    if "veto" in (sql, tcl):
        return "veto"
    if sql == tcl == "preserved":
        return "both"
    if "inconclusive" in (sql, tcl):
        return "inconclusive"
    if sql == tcl == "untested":
        return "no-checks"
    return "sql-only" if sql == "preserved" else "tcl-only"


def assess(queries, suites, binding):
    if queries["tests"]:
        chosen = queries["arms"][binding]
        candidate = queries["arms"]["candidate"]
        veto = len(chosen["veto"])
        agreed = min(chosen["status"].get("pass", 0), candidate["status"].get("pass", 0))
        sql = "veto" if veto else "preserved" if agreed == queries["tests"] else "inconclusive"
    else:
        veto = 0
        sql = "untested"
    tests = []
    if suites is None:
        tcl = "untested"
    else:
        files = suites[binding]
        tcl = "veto" if files["veto"] else "preserved" if files["all_preserved"] else "inconclusive"
        for name, entry in files["tests"].items():
            tests.append(
                {
                    "name": name,
                    "comparison": files["comparisons"][name],
                    "new_failures": entry.get("failed", [])
                    if files["comparisons"][name] == "new-failure"
                    else [],
                    "named_passes": entry.get("named_passes", 0),
                }
            )
    return {
        "sql": sql,
        "new_query_failures": veto,
        "tcl": tcl,
        "files": tests,
        "result": classify(sql, tcl),
    }


def decisions(root):
    def read(name):
        return json.loads((root / f"{name}.json").read_text())["cases"]

    timing = read("study")
    sql = read("behavior")
    tests = read("tests")
    scope = read("scope")
    supported = {v["name"] for v in timing if v["supported"]}
    ids = {v["name"] for v in timing}
    if (
        ids != set(sql)
        or not set(tests) <= ids
        or len(ids) != len(timing)
        or set(scope) != supported
        or {n for n, v in sql.items() if "outcome" in v} != supported
    ):
        raise ValueError("Different sets of reported cases")
    entries = {}
    roster = Counter()
    selected = Counter()
    for v in timing:
        key = v["name"]
        row = {
            "status": v["status"],
            "unit_count": v["source_units"],
            "group_count": v["groups"],
            "issued": v["issued"],
            "supported": v["supported"],
            "partial": v["partial"],
            "nomination": v.get("nominee"),
            "checks": sql[key]["tests"],
            "versions": {},
        }
        for binding, measure in v["assessment"].items():
            check = assess(sql[key], tests.get(key), binding)
            row["versions"][binding] = {
                **check,
                "ratio": measure["installed_vs_arm"],
                "hits": measure["hits"],
                "comparisons": measure["pairs"],
            }
            if binding.isdecimal():
                roster[check["result"]] += 1
        if key in supported:
            a = str(row["nomination"])
            item = row["versions"][a]
            if not row["issued"] or a != sql[key]["proposal"] or item["sql"] != sql[key]["outcome"]:
                raise ValueError("Functional and timing decisions refer to different actions")
            final = item["result"]
            kept = bool(scope[key]["after_cpp"])
            row.update(final=final, noncomment_partial=kept)
            selected[final] += 1
            selected["noncomment"] += kept
            selected["both_noncomment"] += kept and final == "both"
        entries[key] = row
    return {"selected": dict(selected), "arms": dict(roster), "cases": entries}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("runs/dbregress"))
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    doc = decisions(args.out)
    path = args.out / "decisions.json"
    if args.verify:
        if json.loads(path.read_text()) != doc:
            raise ValueError("Changed functional or timing evidence")
    else:
        path.write_text(json.dumps(doc, sort_keys=True, indent=2) + "\n")
    print(doc["selected"], doc["arms"])
