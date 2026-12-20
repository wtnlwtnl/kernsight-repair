"""Publication tables, reconstructed from archived summaries.

Every count pair in the main paper gives supported / issued reports.
Both are counts. The value 0/0 means that no report was issued.
"""

from __future__ import annotations

import gzip
import json
from pathlib import Path

from rollbacks import DATA, packed, read

HERE = Path(__file__).resolve().parent
PROFILES = ("discovery", "original", "one")
RANGES = (
    ("Discovery", "discovery", "local"),
    ("Repeat", "original", "local"),
    ("One call", "one", "local"),
    ("Discovery", "discovery", "job"),
    ("Repeat", "original", "job"),
    ("One call", "one", "job"),
    ("Flows", "pipelines", "job"),
    ("Brotli", "brotli", "bytes"),
)
POLICIES = {
    "pilot": "Pilot",
    "pass": "Pass only",
    "joint": "Joint votes",
    "threshold": "Direct",
    "threshold-matched": "Same draws",
    "top2-all": "Test three",
    "all": "Test six",
    "median": "Medians",
}


def save(out, name, lines):
    (out / f"{name}.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")


def row(*fields):
    return " & ".join(map(str, fields)) + r" \\"


def two(issued, supported):
    if not 0 <= supported <= issued:
        raise ValueError("Supported and issued counts inconsistent")
    return f"{supported}/{issued}"


def stages(out):
    labels = {"local": "S", "job": "J", "bytes": "B"}
    trials = []
    costs = []
    penalties = []
    for i, (name, source, target) in enumerate(RANGES):
        data = read("ranges/" + source)[f"fixed/{target}/pilot"]["main"]
        if i in (3, 6):
            for part in trials, costs, penalties:
                part.append(r"\midrule")
        t = labels[target]
        a, f = (data["boxes"][key] for key in ("0", "501"))
        assert a["claimed"] == data["returned"]
        assert data["exact_supported"] <= a["held"] <= data["returned"]
        trials.append(
            row(
                name,
                t,
                data["n"],
                data["active"],
                data["chosen"],
                two(a["claimed"], a["held"]),
                two(f["claimed"], f["held"]),
                data["exact_supported"],
            )
        )
        costs.append(
            row(
                name,
                t,
                *(f"{data[key]:,}" for key in ("full", "binary_cost", "cost", "certificate")),
                data["cost"] - data["binary_cost"],
                data["richer_costs_more"],
            )
        )
        penalties.append(
            row(
                name,
                t,
                *(
                    v[k]
                    for v in (a, f)
                    for k in (
                        "claimed",
                        "held",
                        "strong",
                        "held_matched",
                        "correct_six",
                        "correct_grid",
                    )
                ),
                data["exact_supported"],
                data["exact_strong"],
            )
        )
    save(out, "anchor_rows", trials)
    save(out, "cost_rows", costs)
    save(out, "penalty_rows", penalties)


def baseline(out):
    data = read("ranges/policies")
    lines = []
    detail = []
    for rule, name in POLICIES.items():
        fields = []
        for t in ("local", "job"):
            for key in PROFILES:
                sample = data[key][t]["policies"][rule]
                ok = sample["supported"]
                other = sample["kept"] - ok
                assert ok + other <= sample["eligible"] <= sample["active"] <= sample["n"]
                assert other == sum(
                    sample[i] for i in ("late", "invalid", "overreach", "subset_unresolved")
                )
                fields.append(two(sample["kept"], ok))
                detail.append(
                    row(
                        name,
                        "S" if t == "local" else "J",
                        ("D", "R", "O")[PROFILES.index(key)],
                        *(
                            sample[k]
                            for k in (
                                "active",
                                "eligible",
                                "kept",
                                "supported",
                                "late",
                                "overreach",
                                "subset_unresolved",
                                "invalid",
                                "recovered",
                                "missed",
                            )
                        ),
                        f"{sample['cost']:,}",
                    )
                )
        if rule in ("threshold", "top2-all", "median"):
            lines.append(r"\midrule")
        lines.append(row(name, *fields))
        detail.append(r"\midrule")
    save(out, "policy_rows", lines)
    save(out, "policy_detail", detail[:-1])


# All other groups (controls, larger inputs and a later package) enter the appendix.
SOURCES = [
    ("Discovery", "discovery"),
    ("Repeat", "original"),
    ("One call", "one"),
    ("Images", "linked"),
    ("Separate", "separate"),
    ("Flows", "pipelines"),
    ("Chinook", "catalog"),
    ("Sakila", "paths"),
    ("DuckDB", "duck"),
    ("Polars", "engine"),
]
OTHER_ENGINE = (("Pairs", "pairs"), ("Larger", "larger"), ("Later", "later"))


def image_study(mode):
    item = read("imaging/study")["0"][mode]["mixed"]["regular"]
    rows = [
        r["regular"]
        for r in packed("imaging/decisions")
        if r["tolerance"] == 0 and r["mode"] == mode and r["group"] == "mixed"
    ]
    complete = sum(a["decision"].get("level", -1) >= 1 for a in rows)
    anchor, short = [sum(a["cost"][i] for a in rows) for i in (0, 1)]
    assert [anchor, short] == item["pruned"]
    assert len(rows) == item["n"]
    gaps = [r["cost"][1] - r["cost"][0] for r in rows]
    costs = {
        "full": sum(r["decision"].get("cost", 0) for r in rows),
        "anchor": anchor,
        "conditional": short,
        "extra": short - anchor,
        "early_stop": "--",
        "paying": sum(x > 0 for x in gaps),
        "sharp": gaps.count(6),
        "verdicts": {"default": {"complete": complete}},
    }
    return item, costs, item["policies"]


def physical_row():
    measured = read("physical/study")["mixed"]
    with gzip.open(DATA / "physical/audit.jsonl.gz", "rt") as raw:
        cases = [r for r in map(json.loads, raw) if r["group"] == "mixed"]
    if len(cases) != measured["n"] or len(cases) != 120:
        raise ValueError("Unexpected number of mixed physical jobs")
    entries = []
    for name, threshold in (("fixed", 1), ("switch", 1), ("rule", 1), ("rule", 501)):
        method = [r[name] for r in cases if r["mask"]]
        stats = measured["methods"][name]
        assert len(method) == measured["picks"]
        issued = sum(a["level"] >= threshold for a in method)
        supported = sum(min(a["level"], a["held"]) >= threshold for a in method)
        if threshold == 1:
            assert issued == stats["complete"]
        assert supported == stats["support" if threshold == 1 else "five"]
        entries.append(two(issued, supported))
    return row("Executed", len(cases), *entries)


def rules(out):
    main = []
    extent = []
    comparisons = []
    costs = []
    for name, key in SOURCES:
        group = "primary" if key == "engine" else "standard"
        if key in ("linked", "separate"):
            item, measured, checks = image_study(key)
        else:
            if key == "engine":
                item = read("engine/study")[group]["change"]
            else:
                item = read(f"deadlines/{key}")[group]
            measured = read(f"deadline-cost/{key}")[group]
            checks = None if key == "pipelines" else read(f"policies/{key}")[group]["policies"]
        c = item["claims"]
        t = item["contrast"]
        fixed = two(*c["constant"])
        conditional = two(*c["all"])
        assert c["all"][1] - c["constant"][1] == t["gain"] - t["loss"]
        assert measured["verdicts"]["default"]["complete"] == c["all"][0]
        assert measured["full"] == item["executions"]
        if checks:
            for method, label in (("boundary", "all"), ("fixed", "constant")):
                rec = checks[method]["budget"]
                assert [rec["report"], rec["supported"]] == c[label]
            rec = checks["switch"]["budget"]
            switch = two(rec["report"], rec["supported"])
            for mode in ["budget", "common"]:
                both = []
                for m in ("fixed", "switch", "restricted", "open", "boundary"):
                    if m not in checks:
                        both.append("--")
                    else:
                        x = checks[m][mode]
                        both.append(two(x["report"], x["supported"]))
                comparisons.append(row(name, "80" if mode == "budget" else "8 draws", *both))
        else:
            switch = "--"
        if key in ("linked", "pipelines", "engine"):
            for data in main, extent, costs:
                data.append(r"\midrule")
        main.append(row(name, item["n"], fixed, switch, conditional, two(*c["five"])))
        if key == "linked":
            main.append(physical_row())
        extent.append(
            row(
                name,
                item["n"],
                item["timely"],
                item["picks"],
                two(*c["anchor"]),
                conditional,
                two(*c["conditional"]),
                two(*c["gate"]),
                two(*c["correction"]),
                two(*c["endpoints"]),
                t.get("exact_all", 0),
            )
        )
        costs.append(
            row(
                name,
                item["picks"],
                measured["early_stop"],
                *(f"{measured[k]:,}" for k in ("full", "anchor", "conditional", "extra")),
                measured["paying"],
                measured["sharp"],
            )
        )
    save(out, "rule_rows", main)
    save(out, "extent_rows", extent)
    save(out, "comparison_rows", comparisons)
    save(out, "decision_cost_rows", costs)


def images(out):
    keys = (
        ("Composite", "AlphaComposite", "0514e205"),
        ("Color lookup", "ColorLUT", "6eacce97"),
        ("Sharpen", "Filter", "2818b908"),
        ("Blur", "BoxBlur", "9e600233"),
        ("Resample", "Resample", "b4045cf3"),
        ("Reduce", "Reduce", "75110399"),
    )
    source = read("imaging/study")["0"]["linked"]["mixed"]
    rows = []
    for label, name, change in keys:
        subset = source["omit"][name]
        stage = source["by_stage"][name]
        assert subset["n"] == stage["n"] == 60
        rows.append(
            row(
                label,
                r"\texttt{" + change + "}",
                subset["fixed"],
                subset["switch"],
                subset["boundary"],
                f"{stage['ratio']:.3f}",
            )
        )
    save(out, "omit_rows", rows)


def live(out):
    table = []
    for label, pair in [("refresh", "LK"), ("live", "PV")]:
        data = read(label + "/study")
        assert data["launches"] == 663 and data["checks"]["stable"] == 393
        if table:
            table.append(r"\midrule")
        for name, case in data["layouts"].items():
            assert not case["primary_supported"] and case["alarm"] == 22
            nomination = case["marked"].get("mask", 0)
            first, second = pair
            name_of = ("--", first, second, pair)
            a = case["assess"]
            table.append(
                row(
                    name.title(),
                    pair,
                    name_of[nomination],
                    *(round(a[b]["sum_ms"]) for b in ("installed", first, second, pair)),
                    *(case[s][pair]["hits"][-1] for s in ("pilot", "confirm", "assess")),
                )
            )
    save(out, "live_rows", table)


def redraw(out):
    images = read("redraw/physical")
    data = []
    for name, key in (("Rule", "rule"), ("Fixed", "fixed"), ("Switch", "switch")):
        s = images["complete"]["subset"]["all"]["methods"][key]
        iid = images["complete"]["iid"]["all"]["methods"][key]
        five = images["five"]["subset"]["all"]["methods"][key]
        data.append(
            row(
                name,
                s["whole"],
                *(
                    f"{v:.2f}"
                    for v in (
                        s["passing"],
                        s["supported"],
                        five["supported"],
                        iid["supported"],
                        s["discordant"],
                    )
                ),
            )
        )
    save(out, "redraw_rows", data)
    split = read("split/study")
    data = []
    for key, name in (
        ("discovery", "Discovery"),
        ("original", "Repeat"),
        ("one", "One call"),
        ("paths", "Sakila"),
        ("physical", "Linked"),
        ("combined", "Total"),
    ):
        case = split[key]
        obs = case["observed"]
        if key == "combined":
            data.append(r"\midrule")
        data.append(
            row(
                name,
                case["total"],
                case["total"] - obs["no_proposal"],
                obs["both"],
                obs["second_only"],
                obs["first_only"],
                f"{case['expected']['first_only']:.3f}",
            )
        )
    save(out, "split_rows", data)


def make(out):
    stages(out)
    baseline(out)
    rules(out)
    images(out)
    live(out)
    redraw(out)


if __name__ == "__main__":
    make(HERE / "build")
