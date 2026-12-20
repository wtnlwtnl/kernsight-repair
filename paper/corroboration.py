"""Paired evidence from fresh randomized periods and from disjoint sets of edits."""

from __future__ import annotations

import gzip
import json
from collections import Counter

from rollbacks import DATA, GRAY, HERE, LINE, MINT, NAVY, RUST, SOFT, TEAL, WHITE, Plate, font, read
from rows import row, save

METHODS = {
    "rule": "Rule",
    "fixed": "Fixed",
    "switch": "Switch",
    "repeat": "Repeat",
    "required": "Required",
    "eight": "Eight",
}


def periods(out):
    source = read("physical/study")["mixed"]
    summary = source["methods"]
    selected = []
    with gzip.open(DATA / "physical/audit.jsonl.gz", "rt") as f:
        for raw in f:
            item = json.loads(raw)
            if item["group"] == "mixed" and "rule" in item:
                selected.append(item)
    assert len(selected) == source["picks"]
    table = []
    for key, name in METHODS.items():
        values = summary[key]
        fields = []
        for field in ("anchor", "complete", "support", "five", "endpoint"):
            assert sum(x[key][field] for x in selected) == values[field]
            fields.append(values[field])
        table.append(row(name, *fields, f"{values['calls']:,}", f"{values['wall_ns'] / 1e9:.2f}"))
    save(out, "period_rows", table)

    p = Plate(513, 135)
    x0 = 143
    dx = 13
    p.text(1, 7, "Comparator", 8.6, bold=True)
    p.text(x0 - 9, 7, "Other only", 8.6, RUST, bold=True, align="right")
    p.text(x0 + 9, 7, "Rule only", 8.6, TEAL, bold=True)
    p.text(440, 7, "Both", 8.6, bold=True, align="right")
    p.text(509, 7, "Neither", 8.6, bold=True, align="right")
    p.line(x0, 17, x0, 112, GRAY)
    for i, (key, label) in enumerate(list(METHODS.items())[1:]):
        counts = source["rule_vs"][key]
        y = 26 + i * 19
        p.text(1, y, label, 9, bold=i == 0)
        p.line(1, y + 9.5, 510, y + 9.5, LINE, 0.45)
        discord = 0
        for side, raw, color in [(-1, "right_only", RUST), (1, "left_only", TEAL)]:
            same = []
            for d in selected:
                if int(d["rule"]["support"]) - int(d[key]["support"]) == side:
                    same.append(d["rule"]["choices"] == d[key]["choices"])
            assert len(same) == counts[raw]
            discord += sum(same)
            for j, identical in enumerate(sorted(same, reverse=True)):
                p.dot(
                    x0 + side * (j + 0.65) * dx,
                    y,
                    WHITE if identical else color,
                    8.1,
                    "o" if identical else "s",
                    color,
                    1.15,
                )
            if same:
                p.mid(x0 + side * (len(same) + 0.75) * dx, y, len(same), 8.7, color, bold=True)
        assert discord == counts["discord_same"]
        for x, column in [(440, "both"), (509, "neither")]:
            p.text(x, y, counts[column], 9, align="right")
    p.dot(98, 126, WHITE, 8.1, "o", GRAY, 1.15)
    p.text(109, 126, "Identical proposed rule", 8.8)
    p.dot(283, 126, GRAY, 8.1, "s")
    p.text(294, 126, "Different proposals", 8.8)
    p.save(out, "periods")


def split(out):
    data = read("consistency")
    p = Plate(513, 252)
    gap = 151
    step = 13.6
    for i, (key, name) in enumerate(
        [("discovery", "Discovery"), ("original", "Repeat"), ("one", "One call")]
    ):
        piece = data["removal"][key]
        samples = {frozenset(r["keys"]): r for r in piece["halves"]}
        all_keys = frozenset.union(*samples)
        assert len(samples) == 70 and all(r["n"] == 24 for r in samples.values())
        center = 140 + i * gap
        p.mid(center, 7, name, 10.1, bold=True)
        for j, comparator in enumerate(("fixed", "switch")):
            y = 27 + j * 110
            if not i:
                p.text(0, y + 22, "Over", 9, GRAY)
                p.text(0, y + 35, comparator, 9.5, bold=True)
            f = comparator + "_gain"
            # a is the smaller difference, b the larger. Count each unordered partition once.
            points = Counter(
                tuple(sorted((a[f], samples[all_keys - g][f])))
                for g, a in samples.items()
                if min(all_keys) in g
            )
            assert sum(points.values()) == 35
            low, high = (0, 8) if not j else (-2, 7)
            bottom, top = (0, 5) if not j else (-2, 2)
            assert all(bottom <= a <= top and low <= b <= high for a, b in points)
            start = center - step * (high - low) / 2
            for b in range(low, high + 1):
                p.mid(start + step * (b - low), y - 9, b, 8.2, GRAY, bold=not b)
            for a in range(top, bottom - 1, -1):
                cy = y + 4 + (top - a) * step
                p.mid(start - 12, cy, a, 8.2, GRAY, bold=not a)
                for b in range(max(a, low), high + 1):
                    value = points[a, b]
                    cx = start + step * (b - low)
                    color = TEAL if a > 0 else (RUST if a < 0 else NAVY)
                    p.box(
                        cx - 6.3,
                        cy - 6.3,
                        12.6,
                        12.6,
                        color if value else (MINT if a > 0 else SOFT),
                    )
                    if value:
                        p.mid(cx, cy, value, 8.1, WHITE, bold=True)
            wins = sum(v for (a, b), v in points.items() if a > 0)
            assert wins == piece["partitions"][comparator]["both_positive"]
            p.mid(
                center,
                y + (89 if j == 0 else 75),
                f"Both positive in {wins} / 35",
                8.8,
                TEAL,
                bold=True,
            )
    p.line(0, 226, 513, 226)
    p.mid(
        256,
        240,
        "Horizontal    Larger net gain across the halves           Vertical    Smaller net gain",
        9.1,
    )
    p.save(out, "split")

    lines = []
    for key, name in [
        ("repeat", "Repeat"),
        ("one", "One call"),
        ("all", "All three"),
        ("held", "Physical"),
    ]:
        item = data["paired"][key]["boundary"]
        lines.append(row(name, item["joint"], item["same"], item["joint_vary"], item["same_vary"]))
    save(out, "repeat_rows", lines)


def table_operations(out):
    results = read("operations/study")
    room = []
    counts = []
    for agg, label in (("equal", "Counts"), ("normalized", "Normalized")):
        for size in (2, 3):
            group = results[agg + str(size)]
            assert group["n"] == 4096
            eligible = group["eligible"]
            room.append(
                row(
                    label,
                    size,
                    *[eligible[k] for k in ("anchor", "some_rule", "one_or_fixed", "fixed")],
                )
            )
            answers = group["expectation"]["answers"]
            cells = []
            for k in ("fixed", "switch", "boundary"):
                item = answers[k]
                cells.append(f"{item['true']:.3f} / {item['false']:.3f}")
            counts.append(row(label, size, *cells))
    save(out, "op_room", room)
    save(out, "op_counts", counts)


def detector_tables(out):
    sources = (("D", "discovery"), ("R", "original"), ("O", "one"), ("S", "paths"))
    rows = []
    for code, source in sources:
        d = read("otava/" + source)["groups"]["standard/job" if code == "S" else "standard/local"]
        if code != "D":
            rows.append(r"\midrule")
        for key, name in (
            ("job", "Otava total"),
            ("hunter", "Otava any"),
            ("bayes", "Bayesian"),
            ("cusum", "CUSUM"),
            ("time", "Two highs"),
            ("aligned", "Plan and time"),
        ):
            if key not in d:
                continue
            v = d[key]
            assert v["total"] == v["early"] + v["absent"] + v["timely"]
            assert v["supported"] <= v["retained"] <= v["proposed"] <= v["timely"]
            rows.append(
                row(
                    code,
                    name,
                    v["early"],
                    v["absent"],
                    v["timely"],
                    f"{v['lag_median']:g}",
                    v["proposed"],
                    v["retained"],
                    v["supported"],
                    f"{v['cost']:,}",
                )
            )
    save(out, "detector_rows", rows)
    c = read("catalog/study")["primary"]["decisions"]
    p = read("paths/study")["groups"]["standard"]["decisions"]
    ranks = []
    for a, b, label in (
        ("plan", "aligned", "Plan and timing"),
        ("time", "projection", "Timing"),
        ("static", "static", "Lost uses"),
        ("order", "order", "Schema order"),
        ("first", "first", "First only"),
    ):
        x, y = c[a], p[b]
        ranks.append(
            row(
                label,
                x["kept"],
                x["positive"],
                x["supported5"],
                f"{x['cost']:,}",
                y["kept"],
                y["supported"],
                y["five_ok"],
                f"{y['cost']:,}",
            )
        )
    save(out, "rank_rows", ranks)


def alarm_boundary(out):
    data = [
        read("alarm-rules/" + source)["groups"]["standard"]
        for source in ("discovery", "original", "one", "paths")
    ]
    extra = read("bipec/study")
    for src, table in zip(("discovery", "original", "one", "paths"), data, strict=True):
        grouped = extra[src]["groups"]["standard"]
        assert grouped["time"]["boundary"] == table["time"]["boundary"]
        table["bipec"] = grouped["bipec"]
        table["total"] = grouped["total"]
    labels = (
        ("job", "Otava total"),
        ("hunter", "Otava any"),
        ("total", "BIPeC total"),
        ("bipec", "BIPeC any"),
        ("bayes", "Bayesian"),
        ("cusum", "CUSUM"),
        ("time", "Two highs"),
        ("cholesky10", "Log-Cholesky 10"),
        ("euclidean10", "Log-Euclidean 10"),
        ("cholesky20", "Log-Cholesky 20"),
        ("euclidean20", "Log-Euclidean 20"),
        ("aligned", "Plan and time"),
        ("timing_rank", "Time rank"),
        ("schema_rank", "Schema rank"),
    )
    cells = []
    for key, label in labels:
        if key in {"cholesky10", "aligned"}:
            cells.append(r"\midrule")
        values = []
        for d in data:
            if key not in d:
                values.extend(["--", "--"])
                continue
            a = d[key]
            assert a["boundary"] <= a["issued"] <= a["timely"] <= a["n"]
            values.extend([f"{a['boundary']}/{a['issued']}", f"{a['calls']:,}"])
        cells.append(row(label, *values))
    save(out, "alarm_boundary", cells)


def example_order(out):
    a = Plate(513, 119)
    a.text(0, 7, "An illustrative block of eight requests", 10.2, bold=True)
    for j, (letter, variant, color) in enumerate(
        (("X", "Installed", NAVY), ("Y", "Repair", TEAL), ("Z", "Other", RUST))
    ):
        x = 295 + j * 79
        a.box(x, 0, 14, 14, color)
        a.mid(x + 7, 7, letter, 8.5, WHITE, bold=True)
        a.text(x + 18, 7, variant, 8.6)
    a.text(0, 26, "Inputs per visit", 9, GRAY)
    a.text(106, 26, "Execution order", 9, GRAY)
    a.line(184, 26, 507, 26, GRAY, 0.7)
    for offset in (-2.5, 2.5):
        a.line(501, 26 + offset, 508, 26, GRAY, 0.7)
    for j, size in enumerate((1, 2, 4, 8)):
        row_order = [
            (v, t + 1)
            for start in range(0, 8, size)
            for v in range(3)
            for t in range(start, start + size)
        ]
        y = 42 + 22 * j
        a.text(1, y, size, 10.5, bold=True)
        a.text(17, y, "input" if size == 1 else "inputs", 9)
        for k, (variant, number) in enumerate(row_order):
            x = 106 + k * 16.95
            a.box(
                x,
                y - 8.6,
                16.95 - (1.7 if (k + 1) % size == 0 else 0.27),
                17.2,
                (NAVY, TEAL, RUST)[variant],
            )
            a.mid(x + 7.8, y, "XYZ"[variant] + str(number), 8.05, WHITE)
    a.save(out, "visits")


def preparation(out):
    d = read("preparation/study")
    panels = (
        ("Original", d["original"]["proposed"]),
        ("Shared", d["changes"]["shared"]["order"]),
        ("Separate", d["changes"]["separate"]["order"]),
    )
    a = Plate(513, 168)
    a.text(0, 7, "Hits on confirmation requests", 10.7, bold=True)
    a.dot(275, 7, TEAL, 7)
    a.text(284, 7, "Control earlier", 9.3)
    a.dot(395, 7, RUST, 6.6, shape="s")
    a.text(403, 7, "Repair earlier", 9.3)
    a.line(0, 18, 513, 18, NAVY)
    a.text(1, 30, "Edits", 8.9, GRAY)
    a.text(39, 30, "Input", 8.9, GRAY)
    a.text(132, 30, "Picks", 8.9, GRAY, align="right")
    for tick in range(5):
        x = 152 + 48 * tick
        a.mid(x, 30, f"{tick * 25}%", 8.9, GRAY)
        a.line(x, 39, x, 165, LINE, 0.6)
    for x, label in ((421, "Control leads"), (510, "Repair leads")):
        a.text(x, 30, label, 8.9, GRAY, align="right")
    for i, (key, label) in enumerate((("one", "One"), ("two", "Two"))):
        a.text(1, 50 + 66 * i, label, 9.1, bold=True)
        for j, (name, grouped) in enumerate(panels):
            y = 50 + 66 * i + 20.6 * j
            a.text(39, y, name, 9.3)
            g = grouped[key]
            a.text(132, y, g["n"], 9.2, align="right")
            hits = [g[x + "_first"] for x in ("current", "candidate")]
            assert sum(n for _, n in hits) == g["n"] * (26 if i == 0 else 13)
            x0, x1 = [152 + 192 * h / n for h, n in hits]
            a.line(x0, y, x1, y, GRAY, 1.3)
            for ix, ((h, n), x, color, form) in enumerate(
                zip(hits, (x0, x1), (TEAL, RUST), ("o", "s"))
            ):
                a.dot(x, y, color, 7.5, shape=form, outline=WHITE, lw=0.6)
                a.text(421 + ix * 89, y, f"{h}/{n}", 9.3, color, align="right")
    a.line(0, 103, 513, 103, LINE, 0.9)
    a.save(out, "preparation")


def reports(out):
    d = read("reports/reports")
    rows = []
    for unit in d["units"]:
        if not unit["timely"]:
            continue
        case = unit["intervention"]
        policy = case["policies"]["joint"]
        key = policy["choice"]
        if not key:
            continue
        votes = case["evidence"]
        result = votes["reference"][key]
        observed = case["behavior"]
        n = observed["witnesses"]
        lost = observed["losses"][key]
        outcome = "Timing" if not policy["confirmed"] else f"{lost} / {n}" if n else "Unknown"
        project = unit["project"].split("/")[-1]
        rows.append(
            row(
                "SymPy" if project == "sympy" else project,
                unit["issue"],
                unit["name"].capitalize(),
                {"previous": "P", "focus": "A"}[key],
                votes["screen"][key]["joint"],
                votes["audit"][key]["joint"],
                f"{result['control_ns'] / 1e6:,.1f}",
                f"{result['median_ns'] / 1e6:,.1f}",
                result["timely"],
                outcome,
            )
        )
    assert len(d["units"]) == 13 and len(rows) == 8
    save(out, "report_rows", rows)


def schedule(out):
    results = read("schedule/study")["all"]
    rows = []
    keys = (
        ("dedicated", "Dedicated"),
        ("replicate", "Replicate"),
        ("small1", "Small, 1"),
        ("small8", "Small, 8"),
        ("full1", "Full, 1"),
        ("full2", "Full, 2"),
        ("full4", "Full, 4"),
        ("full8", "Full, 8"),
    )
    for name, label in keys:
        if name in ("small1", "full1"):
            rows.append(r"\midrule")
        metrics = [results[x] for x in ("anchor", "statement", "five")]
        assert [m["eligible"] for m in metrics] == [579, 579, 142]
        rows.append(
            row(
                label,
                *(f"{m['support'][name]} / {m['disagreement'][name]}" for m in metrics),
                results["replicate_target"]["disagreement"][name],
                *(f"{results['ratios'][name][key]:.3f}" for key in ("current", "nominee")),
            )
        )
    save(out, "schedule_rows", rows)


def fixture_index(out):
    rows = []
    names = ["--", "D", "E", "DE"]

    def cell(y):
        value = y["median_ns"] / 1e9
        return f"{value:.3f} ({y['hits']})"

    for name, sample in read("index/study")["large"].items():
        for key, year in (("early", 2019), ("later", 2020)):
            d = sample[key]
            kept = [names[d["methods"][m]["after_veto"]] for m in ("split", "simultaneous")]
            rows.append(
                row(
                    name,
                    year,
                    f"{d['limit_ns'] / 1e9:.3f}",
                    *(cell(d["held"][i]) for i in ("0", "1", "2", "3")),
                    *kept,
                )
            )
    save(out, "fixtures_rows", rows)


def make(out, *, plots=True):
    alarm_boundary(out)
    detector_tables(out)
    reports(out)
    schedule(out)
    fixture_index(out)
    table_operations(out)
    if not plots:
        return
    font()
    example_order(out)
    preparation(out)
    periods(out)
    split(out)


if __name__ == "__main__":
    make(HERE / "build")
