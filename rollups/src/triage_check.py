"""Replay the data-free adviser with a new document after each permitted lookup."""

from __future__ import annotations

import argparse
import json
import runpy
from pathlib import Path

from attention import dataset
from records import ROOT, check, rows

advise = runpy.run_path(str(ROOT / "triage.py"))["advise"]
ORDERS = {"path": "given", "display": "total", "capacity": "capacity"}
TRUST = {"trusted": "verified", "one_row": "one-row", "one_count": "one-count"}


def initial(panel):
    targets = {"primary": [], "secondary": []}
    names = {}
    for key, second, *parts in panel["keys"]:
        names[key] = str(key) + " | " + " / ".join(map(str, parts))
        targets["secondary" if second else "primary"].append(names[key])
    records = [
        dict(id=str(r["pr"]), counts=None if r["counts"] is None else list(r["counts"]))
        for r in panel["rows"]
    ]
    return dict(targets=targets, rows=records), names


def check_endpoints(state, result):
    values = result["completions"]
    if result["assumption_failed"]:
        check(values is None, "no witness under an inconsistent assumption")
        return
    lo, hi = result["additional_bounds"]
    u, v = result["union_bounds"]
    check(
        (values["minimum"]["additional"], values["maximum"]["additional"]) == (lo, hi)
        and values["minimum"]["union"] == u
        and max(row["union"] for row in values.values()) == v,
        "wrong endpoint",
    )
    for example in values.values():
        fill = example["hypothetical"]
        expected = {r["id"] for r in state["rows"] if "matches" not in r}
        check(set(fill) == expected, "incorrect hidden roster")
        rows = [r if "matches" in r else dict(r, matches=fill[r["id"]]) for r in state["rows"]]
        verified = advise(state | dict(rows=rows), trust=result["trust"])
        check(
            not verified["assumption_failed"]
            and verified["additional_bounds"] == [example["additional"]] * 2
            and verified["union_bounds"] == [example["union"]] * 2,
            "infeasible example",
        )


def walk(panel, goal, trust="verified", order=None, fault=None):
    state, names = initial(panel)
    pending = {r["id"]: r for r in state["rows"]}
    if fault is not None:
        counts = pending[fault["member"]]["counts"]
        if fault["kind"] == "blank":
            counts[:] = [0, 0]
        else:
            counts[int(fault["part"] == "secondary")] -= 1
    previous = None
    for _ in range(len(pending) + 1):
        result = advise(state, goal, trust, order, witnesses=True)
        check_endpoints(state, result)
        yield result, state, previous
        if result["stop"]:
            return
        previous = result["next"]
        row = pending.pop(previous)
        # This is the only point at which the driver opens the detailed record.
        row["matches"] = [names[k] for k in panel["answers"]["hits"][int(previous)]]
    raise ValueError("unresolved after full observation")


def check_all(example):
    source = ROOT / "results"
    data = {str(p["pr"]): p for p in dataset()}
    traces = {(r["event"], r["policy"], int(r["opened"])): r for r in rows(source / "gain_steps.csv")}
    for event, panel in data.items():
        for policy, order in ORDERS.items():
            for result, state, prev in walk(panel, "amount", order=order):
                q = traces.pop((event, policy, result["opened"]))
                check(
                    (prev or "") == q["member"]
                    and result["best_observed"] == int(q["observed_best"])
                    and result["additional_bounds"] == [int(q["low"]), int(q["high"])]
                    and result["union_bounds"] == [int(q["known_union"]), int(q["possible_union"])],
                    "prefix interval",
                )
                if event == "165760" and order == "total" and result["opened"] == 2:
                    check(state == example, "example changed")
    check(not traces, "missed a prefix")
    print("All 711 count-based prefixes including the two-open example")
    n = 0
    for r in rows(source / "display_replay.csv"):
        if r["rule"] != "until_zero":
            continue
        steps = list(walk(data[r["event"]], "union"))
        check(
            " ".join(step[2] for step in steps[1:]) == r["order"]
            and len(steps[-1][0]["matched_keys"]) == int(r["attainable"]),
            "union",
        )
        n += 1
    check(n == 79, "missing union")
    n = 0
    for r in rows(source / "sign_panels.csv"):
        steps = list(walk(data[r["event"]], "gain", TRUST[r["mode"]]))
        check(
            " ".join(step[2] for step in steps[1:]) == r["inspected"]
            and steps[-1][0]["additional_exists"] == bool(int(r["positive"])),
            "gain",
        )
        n += 1
    check(n == 237, "missing gain")
    print("All 79 union and 237 binary decisions, including both allowances")
    n = 0
    for r in rows(source / "sign_faults.csv"):
        steps = list(walk(data[r["event"]], "gain", TRUST[r["mode"]], fault=r))
        last = steps[-1][0]
        check(
            last["opened"] == int(r["details"])
            and bool(last["observed_excess"]) == bool(int(r["detected"]))
            and last["assumption_failed"] == bool(int(r["fallback"]))
            and last["additional_exists"] == bool(int(r["positive"]) ^ int(r["wrong"])),
            "underreported summary",
        )
        n += 1
    check(n == 1078, "missing trial")
    print("All 1078 original and protected decisions on altered summaries")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="also save the two-open case as a JSON document")
    args = parser.parse_args()
    if args.output:
        p = next(p for p in dataset() if p["pr"] == 165760)
        for result, state, _ in walk(p, "gain"):
            if result["stop"]:
                args.output.write_text(
                    json.dumps(state, ensure_ascii=True, indent=2) + "\n", encoding="utf8"
                )
    check_all(json.loads((ROOT / "triage-example.json").read_text(encoding="utf8")))
