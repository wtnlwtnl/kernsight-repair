"""Publication tables, reconstructed from archived summaries.

A slash has two different uses in the paper. For a range the two
counts are nested (reports, then supported reports). For competing
policies the two counts are disjoint (supported, then other reports).
"""

from __future__ import annotations

from pathlib import Path

from rollbacks import read

HERE = Path(__file__).resolve().parent
PROFILES = ("discovery", "original", "one")
RANGES = (
    ("Discovery", "discovery", "local"),
    ("Repeat", "original", "local"),
    ("One call", "one", "local"),
    ("Discovery", "discovery", "job"),
    ("Repeat", "original", "job"),
    ("One call", "one", "job"),
    ("Linked", "pipelines", "job"),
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


def two(a, b):
    return f"{a}/{b}"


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
                fields.append(two(ok, other))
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
    ("Linked", "pipelines"),
    ("Chinook", "catalog"),
    ("Sakila", "paths"),
    ("DuckDB", "duck"),
    ("Polars", "engine"),
]
OTHER_ENGINE = (("Pairs", "pairs"), ("Larger", "larger"), ("Later", "later"))


def rules(out):
    main = []
    extent = []
    comparisons = []
    costs = []
    for name, key in SOURCES:
        group = "primary" if key == "engine" else "standard"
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
        if key in ("pipelines", "engine"):
            for data in main, extent, costs:
                data.append(r"\midrule")
        main.append(row(name, item["n"], fixed, switch, conditional, two(*c["five"])))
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


def make(out):
    stages(out)
    baseline(out)
    rules(out)


if __name__ == "__main__":
    make(HERE / "build")
