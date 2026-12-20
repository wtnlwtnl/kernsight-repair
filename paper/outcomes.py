"""Study figures at IEEE print size with vector text and redundant shape encodings."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from rollbacks import (
    COL,
    DATA,
    FULL,
    GRAY,
    HONEY,
    LINE,
    MINT,
    NAVY,
    RUST,
    SOFT,
    STEEL,
    TEAL,
    WHITE,
    Plate,
    font,
    packed,
    read,
)
from source_rows import record

HERE = Path(__file__).resolve().parent
PROFILES = (("discovery", "Discovery"), ("original", "Repeat"), ("one", "One call"))


def targets(out):
    a = Plate(FULL, 146)
    a.text(1, 6, "(a)   Change which deadlines apply", 8, bold=True)
    a.text(243, 6, "(b)   Supported reports as the requirements widen", 8, bold=True)
    a.line(1, 15, 225, 15, NAVY)
    a.line(243, 15, 512, 15, NAVY)
    for block, (target, size, title) in enumerate(
        (
            ("local", "2", "Drop stage limits after a pair was supported"),
            ("job", "1", "Add stage limits after one edit was supported"),
        )
    ):
        y0 = 26 + 58 * block
        a.text(1, y0, title, 7.35, bold=True)
        for j, (key, name) in enumerate(PROFILES):
            ref = read("ranges/" + key)["fixed/" + target + "/pilot"]["by_size"][size]["boxes"][
                "1"
            ]["switch"]
            n = ref["attested_at_anchor"]
            loss = ref["proper_pass"] if not block else ref["full_miss"]
            other = ref["no_majority_reversal"]
            ok = n - loss - other
            assert ref["both"] == 0
            record(
                "f4a_changes",
                series=name,
                original_target=target,
                changes=n,
                reversed=loss,
                inconclusive=other,
                retained=ok,
            )
            y = y0 + 14 + 13 * j
            a.text(1, y, name, 7.2)
            x, w = 47, 124
            a.box(x, y - 5, w * loss / n, 10, HONEY)
            a.box(x + w * loss / n, y - 5, w * other / n, 10, GRAY)
            a.box(x + w * (1 - ok / n), y - 5, w * ok / n, 10, MINT)
            a.mid(x + w * loss / n / 2, y, loss, 7.25, RUST, bold=True)
            a.mid(x + w * (1 - ok / (2 * n)), y, ok, 7.25, TEAL, bold=True)
            a.text(224, y, f"{loss} of {n}", 7.15, align="right")
    for x, col, name in (
        (1, RUST, "Contradicted"),
        (68, TEAL, "Still supported"),
        (157, GRAY, "Tie"),
    ):
        a.box(x, 133, 6, 6, col)
        a.text(x + 10, 136, name, 7.15)
    a.line(235, 0, 235, 144, LINE, 0.5)
    for x, name, color, shape in (
        (256, "Rule", TEAL, "o"),
        (303, "Fixed (stage)", NAVY, "s"),
        (379, "Fixed (job)", RUST, "D"),
    ):
        a.dot(x, 26, color, 4.4, shape)
        a.text(x + 7, 26, name, 7.1, color, bold=True)
    a.text(512, 26, "Out of 336", 7.1, GRAY, align="right")
    for j, (key, name) in enumerate(PROFILES):
        x0 = 262 + j * 86
        vals = packed("ranges/" + key)
        xp = x0 + np.array([0, 15, 29, 43, 57, 71])

        def at_y(v):
            return 112 - 0.261 * v

        a.mid(x0 + 36, 40, name, 7.45, bold=True)
        a.box(x0 - 3, 44, 10, 69, SOFT)
        for v in (0, 100, 200):
            a.line(x0 - 2, at_y(v), xp[-1] + 2, at_y(v), LINE, 0.5)
            if not j:
                a.text(x0 - 5, at_y(v), v, 6.95, GRAY, align="right")
        for target, color, dash, shape in (
            ("job", RUST, (0, (3, 1.6)), "D"),
            ("local", NAVY, (0, (1, 1.5)), "s"),
            ("rule", TEAL, "-", "o"),
        ):
            if target == "rule":
                subset = [r for r in packed("deadlines/" + key) if r["group"] == "standard"]
                levels = [min(r["level"], r["held_level"]) for r in subset if "held_level" in r]
            else:
                subset = [
                    r
                    for r in vals
                    if r["target"] == target
                    and r["primary"]
                    and r["clock"] == "fixed"
                    and r["policy"] == "pilot"
                ]
                assert len(subset) == 336
                levels = [min(r["scope"], r["scope11"]) for r in subset if r.get("compatible")]
            counts = [sum(y >= v for y in levels) for v in (0, 1, 501, 1001, 1501, 2001)]
            if target == "rule":
                d = read("deadlines/" + key)["standard"]["claims"]
                assert counts[:3] == [d[v][1] for v in ("anchor", "all", "five")]
            draw = [sum(y >= v for y in levels) for v in range(1, 2002)]
            for v, count in enumerate([counts[0], *draw]):
                record(
                    "f4b_radius",
                    series=name,
                    policy=target,
                    level=v,
                    radius_pp=(v - 1) / 100 if v else None,
                    supported=count,
                    changes=len(subset),
                )
            a.ax.step(
                xp[1] + np.arange(2001) * 56 / 2000,
                at_y(np.array(draw)),
                where="post",
                c=color,
                lw=0.95,
                linestyle=dash,
                zorder=3,
            )
            a.line(xp[0], at_y(counts[0]), xp[1], at_y(counts[1]), color, 1, dash)
            for x, v in zip(xp, counts, strict=True):
                a.dot(x, at_y(v), color, 3.4, shape, WHITE, 0.22)
        for x, label in zip(xp, ("A", 0, 5, 10, 15, 20), strict=True):
            a.mid(x, 120, label, 7, NAVY if x == xp[0] else GRAY, bold=bool(x == xp[0]))
    a.mid(379, 136, "A = anchor only       Radius in percentage points", 7.1)
    a.save(out, "targets")


def detectors(out):
    a = Plate(COL, 179)
    for x, c, s in (
        (0, TEAL, "Complete"),
        (55, "#83c9b4", "Anchor only"),
        (122, "#97adc0", "Other"),
        (163, "#e9eef0", "Silent"),
        (209, RUST, "Early"),
    ):
        a.box(x, 3.1, 6.0, 6, c)
        a.text(x + 8, 6, s, 7.1)
    a.line(0, 14, COL, 14, NAVY)
    names = (
        ("hunter", "Otava"),
        ("bipec", "BIPeC"),
        ("bayes", "Bayesian"),
        ("cusum", "CUSUM"),
        ("cholesky10", "Correlation"),
        ("time", "Two highs"),
    )
    extra = read("bipec/study")
    x0, width = 60, 151
    for pos, x in enumerate((0, 84, 168, 252, 336)):
        a.mid(x0 + width * pos / 4, 172, x, 7.0, GRAY)
    for run, (key, _) in enumerate(PROFILES):
        report = read("alarm-rules/" + key)["groups"]["standard"]
        for i, (rule, name) in enumerate(names):
            values = extra[key]["groups"]["standard"][rule] if rule == "bipec" else report[rule]
            assert values["timely"] + values["early"] + values["absent"] == 336
            yes = values["anchor"]
            complete = values["boundary"]
            assert complete <= yes <= values["timely"]
            record(
                "f5_alarms",
                series=PROFILES[run][1],
                method=name,
                complete=complete,
                anchor_only=yes - complete,
                other_timely=values["timely"] - yes,
                silent=values["absent"],
                early=values["early"],
            )
            y = 20 + 25.0 * i + 7.25 * run
            if not run:
                a.text(0, y + 7.25, name, 7.0, bold=True)
            a.text(55, y, "DRO"[run], 6.9, GRAY, align="right")
            left = x0
            for num, col in (
                (complete, TEAL),
                (yes - complete, "#83c9b4"),
                (values["timely"] - yes, "#97adc0"),
                (values["absent"], "#e9eef0"),
                (values["early"], RUST),
            ):
                a.box(left, y - 3, num / 336 * width, 6, col)
                left += num / 336 * width
            a.text(229, y, complete, 7.2, TEAL, bold=True, align="right")
            a.text(251, y, yes, 7.2, align="right")
    a.line(x0, 165, x0 + width, 165, NAVY, 0.6)
    for j in (1, 2, 3):
        a.line(x0 + width * j / 4, 17, x0 + width * j / 4, 161, WHITE, 0.4, (0, (1.2, 1.4)))
    a.save(out, "detectors")


def fixture(out):
    """Compare an earlier proposal with the two settings in which it misses the goal."""
    data = packed("index/observations")["calls"]
    summary = read("index/study")["large"]
    full = read("full-setup/study")
    calls = [
        json.loads(row) for row in (DATA / "full-setup/launches.jsonl").read_text().splitlines()
    ]
    sets = []
    for key in ("unittest", "mixed"):
        s = summary[key]["early"]
        times = {}
        for entry in data:
            mode, idx, config = entry["task"]
            if (
                mode == "large"
                and idx >= 29
                and config[0] == "early"
                and config[3] == key
                and config[1] in range(4)
            ):
                times[idx - 29, config[1]] = entry["answer"]["ns"] / 1e9
        sets.append((s["limit_ns"] / 1e9, times, [s["held"][str(a)]["hits"] for a in range(4)]))
    real = {
        (r["spec"][1], r["spec"][3]): sum(r["result"]["ns"][:2]) / 1e9
        for r in calls
        if r["spec"][0] == "comparison"
    }
    sets.append(
        (
            sum(full["limits_s"]),
            real,
            [full["comparison"][v]["hits"][3] for v in ("Installed", "D", "E", "DE")],
        )
    )
    a = Plate(COL, 174)
    names = ("Current", "D", "E", "DE")
    left, dx = 43, 30

    def xpos(v):
        return left + dx * np.log2(2 * v)

    a.text(0, 5, "Version", 7.0, GRAY)
    a.mid(105, 5, "Time / job limit", 7.0, GRAY)
    a.text(217, 5, "Median (s)", 6.9, GRAY, align="right")
    a.text(250, 5, "Hits", 7.0, GRAY, align="right")
    for j, (label, col) in enumerate(zip(("unittest", "Mixed", "Chainer"), sets, strict=True)):
        goal, points, hits = col
        n = len(points) // 4
        height = 13 + j * 49
        a.box(0, height - 2, COL, 9.5, SOFT)
        a.text(3, height + 2.7, f"({chr(j + 97)})  {label}", 7.1, bold=True)
        a.text(
            249,
            height + 2.7,
            f"{n} runs per version     Limit {goal:.2f} s",
            6.95,
            GRAY,
            align="right",
        )
        for tick in (0.5, 1, 2, 4, 8):
            a.line(
                xpos(tick),
                height + 8.4,
                xpos(tick),
                height + 46,
                TEAL if tick == 1 else LINE,
                0.88 if tick == 1 else 0.45,
            )
        for m, name in enumerate(names):
            y = height + 13 + 9.3 * m
            selected = m == 2
            values = np.array([points[i, m] for i in range(n)])
            mask = [5 * t < 4 * points[i, 0] and t <= goal for i, t in enumerate(values)]
            if j == 2:
                for r in calls:
                    if r["spec"][0] == "comparison" and r["spec"][3] == m:
                        i = r["spec"][1]
                        mask[i] &= all(
                            v / 1e9 <= c
                            for v, c in zip(r["result"]["ns"][:2], full["limits_s"], strict=True)
                        )
            assert sum(mask) == hits[m]
            for request, t in enumerate(values):
                record(
                    "f8_fixtures",
                    suite=label,
                    block=request + 1,
                    variant=name,
                    seconds=t,
                    job_limit_seconds=goal,
                    ratio=t / goal,
                    hit=int(mask[request]),
                )
            color = TEAL if hits[m] * 2 > n else RUST
            a.text(1, y, name, 7.35, NAVY, bold=selected)
            for i, t in enumerate(values):
                x = xpos(t / goal)
                assert 34 < x < 173
                a.dot(
                    x,
                    y + ((i % 5) - 2) * 0.84,
                    TEAL if mask[i] else RUST,
                    2.45,
                    "o" if mask[i] else "x",
                    TEAL if mask[i] else RUST,
                    0.64,
                )
            center = xpos(np.median(values) / goal)
            a.line(center, y - 3.7, center, y + 3.7, NAVY, 1.1, z=6)
            a.text(
                217,
                y,
                f"{np.median(values):.3f}" if j < 2 else f"{np.median(values):.1f}",
                7.05,
                NAVY,
                align="right",
            )
            a.text(250, y, str(hits[m]), 7.1, color, align="right", bold=hits[m] * 2 > n)
    for tick, label in zip((0.5, 1, 2, 4, 8), ("0.5", "1", "2", "4", "8"), strict=True):
        a.mid(xpos(tick), 165, label, 6.95, TEAL if tick == 1 else GRAY, bold=tick == 1)
    a.dot(183, 165, TEAL, 3.15)
    a.text(188, 165, "Hit", 7)
    a.dot(217, 165, RUST, 3.6, "x", RUST, 0.85)
    a.text(223, 165, "Miss", 7)
    a.save(out, "fixture")


def context(out):
    a = Plate(FULL, 126)
    a.text(1, 6, "(a)   Adding other variants", 7.6, bold=True)
    a.line(1, 14, 146, 14, NAVY)
    for x, label in zip((14, 46, 79, 143), ("Full", "Small 1", "Small 2", "Jobs")):
        a.text(x, 24, label, 7.0, GRAY, align="center" if x < 140 else "right")
    patterns = read("context/study")["all"]["statement"]["counts_full_first_second"]
    items = sorted(patterns.items(), key=lambda x: (-x[1], x[0]))
    assert sum(patterns.values()) == 195 and len(items) == 5
    for i, (pattern, n) in enumerate(items):
        y = 37 + i * 13.6
        if pattern == "011":
            a.box(0, y - 6.4, 146, 12.9, HONEY)
        flags = [v == "1" for v in pattern]
        record(
            "f6a_patterns",
            full=int(flags[0]),
            small_1=int(flags[1]),
            small_2=int(flags[2]),
            actions=n,
        )
        if sum(flags) > 1:
            a.line(
                14 + 32.5 * flags.index(True),
                y,
                14 + 32.5 * (2 - flags[::-1].index(True)),
                y,
                TEAL,
                1.15,
            )
        for j, v in enumerate(flags):
            a.dot(14 + j * 32.5, y, TEAL if v else WHITE, 5.8, "o", TEAL if v else GRAY, 0.72)
        a.box(96, y - 3.6, 26 * n / 175, 7.2, RUST if pattern == "011" else STEEL)
        a.text(143, y, n, 7.4, RUST if pattern == "011" else NAVY, bold=True, align="right")
    a.dot(5, 108, TEAL, 5.4)
    a.text(11, 108, "Supported", 7.1)
    a.dot(66, 108, WHITE, 5.2, "o", GRAY, 0.7)
    a.text(72, 108, "Not supported", 7.1)
    a.text(1, 121, "Chinook, 195 actions", 7.05, GRAY)
    a.line(153, 2, 153, 123, LINE, 0.7)

    chin, sak = (read(x + "/study")["all"] for x in ("grouping", "schedule"))
    a.text(161, 6, "(b)   Regrouping equal work", 7.6, bold=True)
    a.line(161, 14, 339, 14, NAVY)
    a.text(161, 24, "Database", 7.1, GRAY)
    a.mid(222, 24, "Visit", 7.1, GRAY)
    a.mid(288, 24, "Time / dedicated", 7.1, GRAY)
    a.text(349, 6, "(c)   Disagreement with dedicated", 7.6, bold=True)
    a.line(349, 14, 512, 14, NAVY)
    a.text(350, 24, "Share of decisions", 7.1, GRAY)
    a.mid(478, 24, "Job", 7.1, GRAY)
    a.text(512, 24, "Report", 7.1, GRAY, align="right")

    def tpos(x):
        return 244 + 191 * (x - 1)

    def dpos(x):
        return 350 + 514 * x

    for val in (1, 1.15, 1.30, 1.45):
        a.line(tpos(val), 31, tpos(val), 105, LINE if val > 1 else GRAY, 0.55)
        a.mid(tpos(val), 110.7, f"{val:.2f}", 6.75, GRAY)
    for val in (0, 0.1, 0.2):
        a.line(dpos(val), 31, dpos(val), 105, LINE if val > 0 else GRAY, 0.55)
        a.mid(dpos(val), 110.7, f"{val:.0%}", 6.75, GRAY)

    a.text(161, 36.7, "Chinook", 7.2, bold=True)
    a.text(161, 48.3, "195 actions", 6.85, GRAY)
    a.line(161, 55, 512, 55, LINE, 0.7)
    a.text(161, 62.4, "Sakila", 7.2, bold=True)
    a.text(161, 74.2, "579 actions", 6.85, GRAY)
    for i, (g, key, batch) in enumerate(
        (
            (chin, "full_i", 1),
            (chin, "full_g", 8),
            (sak, "full1", 1),
            (sak, "full2", 2),
            (sak, "full4", 4),
            (sak, "full8", 8),
        )
    ):
        y = 36.7 + i * 11.65 + (2.5 if i > 1 else 0)
        if batch == 1:
            a.box(212, y - 5.5, 301, 11.1, HONEY)
        a.mid(222, y, batch, 7.15, bold=True)
        timing = g["ratios"][key]
        lft, rgt = tpos(timing["current"]), tpos(timing["nominee"])
        a.line(lft, y, rgt, y, STEEL, 1.1)
        a.dot(lft, y, STEEL, 5.3, outline=WHITE, lw=0.45)
        a.dot(rgt, y, TEAL, 5.7, "D", WHITE, 0.42)
        den = g["statement"]["eligible"]
        base, endpoint = (g[k]["disagreement"][key] for k in ("anchor", "statement"))
        record(
            "f6bc_schedules",
            workload="Chinook" if g is chin else "Sakila",
            visit=batch,
            installed_ratio=timing["current"],
            repair_ratio=timing["nominee"],
            actions=den,
            initial_disagreement=base,
            endpoint_disagreement=endpoint,
        )
        a.box(350, y - 3.2, dpos(endpoint / den) - 350, 6.4, RUST if batch == 1 else STEEL)
        a.dot(dpos(base / den), y, WHITE, 4.85, "s", NAVY, 0.65)
        a.mid(478, y, base, 7.05)
        a.text(511, y, endpoint, 7.3, RUST if batch == 1 else NAVY, align="right", bold=True)
    a.dot(165, 121, STEEL, 5.3)
    a.text(172, 121, "Installed", 7.05)
    a.dot(221, 121, TEAL, 5.3, "D")
    a.text(229, 121, "Repair", 7.05)
    a.dot(353, 121, WHITE, 4.85, "s", NAVY, 0.65)
    a.text(360, 121, "Initial goal", 7.05)
    a.box(413, 118.5, 9, 5, STEEL)
    a.text(426, 121, "Reported level", 7.05)
    a.save(out, "context")


def assignments(out):
    table = read("assignment/study")
    a = Plate(COL, 105)

    def x(p):
        return 71 + (p + 10) * 2.57

    def num(p):
        return f"{p:.1f}".replace("-", "−")

    a.text(0, 5, "Comparison", 7.3, bold=True)
    a.mid(122, 5, "Percentage points", 7.2, bold=True)
    a.text(250, 5, "Gain [95% interval]", 7.1, bold=True, align="right")
    a.line(0, 12, COL, 12, NAVY, 0.65)
    for tick in range(-10, 31, 10):
        a.mid(x(tick), 20, str(tick).replace("-", "−"), 6.9, GRAY)
        a.line(x(tick), 26, x(tick), 103, GRAY if tick == 0 else LINE, 0.75 if tick == 0 else 0.4)
    a.line(0, 69, 251, 69, LINE, 0.65, "--")
    for i, (tag, label, y) in enumerate(
        [
            ("rule_fixed", "Rule vs. fixed", 32),
            ("rule_switch", "vs. switch", 47),
            ("rule_repeat", "vs. repeat", 62),
            ("chinook", "Chinook", 79),
            ("sakila", "Sakila", 95),
        ]
    ):
        color = TEAL if i < 3 else STEEL
        g = table[tag]
        a.text(1 if i not in (1, 2) else 17, y, label, 7.2, bold=i not in (1, 2))
        gain = g["net"] * 100 / g["trials"]
        for k in ["99", "95"]:
            v = g["intervals"][k]
            lo, hi = (100 * v[r] / v["denominator"] for r in ("lower", "upper"))
            assert -10 <= lo <= gain <= hi <= 30
            record(
                "f7_intervals",
                contrast=tag,
                trials=g["trials"],
                net=g["net"],
                coverage_percent=k,
                lower_pp=lo,
                gain_pp=gain,
                upper_pp=hi,
            )
            a.line(x(lo), y, x(hi), y, color, 0.64 if k == "99" else 2.45, z=3)
            if k == "99":
                for t in [lo, hi]:
                    a.line(x(t), y - 2, x(t), y + 2, color, 0.65)
        a.dot(x(gain), y, color, 5.9, "o" if i < 3 else "s", WHITE, 0.7)
        a.text(193, y, num(gain), 7.1, color, align="right", bold=True)
        a.text(250, y, f"[{num(lo)}, {num(hi)}]", 7, align="right")
    a.save(out, "assignments")


def selection(out):
    """Counterexample under predictable responses, never presented as timing data."""
    from math import comb

    from kernsight import range_game

    bits = tuple(int(x) for x in "1010110111011")
    n, k = len(bits), 11
    paired = range_game.example(bits, k)
    report = read("order-range/proof")["example"]
    assert report["n"] == n and report["cutoff"] == k
    for i, ((x, y), bit) in enumerate(zip(paired, bits, strict=True), 1):
        record("f9a_scores", request=i, high_observed=bit, observed_bp=x, opposite_bp=y)
    levels = {}
    for bp in range(report["grid"]):
        s = sum(x >= bp for x, y in paired)
        t = sum(y >= bp for x, y in paired)
        record(
            "f9b_levels",
            radius_bp=bp,
            observed=s,
            opposite=t,
            passes=int(s >= k),
            majority=int(s + t > n),
        )
        levels[bp] = (s, t)
    endpoint = max(r for r, (s, _) in levels.items() if s >= k)
    assert endpoint == 282 and levels[endpoint] == (11, 2)
    single = range_game.split_bound(n, {k: 1})
    scan = range_game.split_bound(n, {k: report["grid"]})
    assert list(scan) == report["by_heads"]
    assert sum(single) == report["fixed"] and sum(scan) == report["adaptive"]
    p = Plate(FULL, 129)
    p.text(1, 6, "(a)   One path through the order experiment", 8.2, bold=True)
    p.text(274, 6, "(b)   False reports across all 8,192 paths", 8.2, bold=True)
    p.line(263, 1, 263, 127)
    p.text(1, 21, "Radius", 7.2, GRAY)
    p.mid(74, 21, "Observed", 7.2, TEAL, bold=True)
    p.mid(163, 21, "Unobserved", 7.2, STEEL, bold=True)
    p.mid(233, 21, "Combined", 7.2, GRAY)
    for j, bp in enumerate(range(279, 285)):
        y = 34 + j * 13
        s, t = levels[bp]
        if bp == endpoint:
            p.box(0, y - 6, 256, 12, HONEY, r=1.2)
        tone = RUST if bp == endpoint else NAVY
        p.text(24, y, bp, 7.4, tone, align="right", bold=bp == endpoint)
        for v, x, c in [(s, 34, TEAL), (t, 123, STEEL)]:
            for i in range(n):
                p.box(
                    x + i * 5.2,
                    y - 3.55,
                    4.15,
                    7.1,
                    c if i < v else SOFT,
                    edge=c if i >= v else "none",
                    lw=0.35,
                )
            p.text(x + 78, y, v, 7.3, tone, align="right", bold=bp == endpoint)
        p.mid(233, y, f"{s + t} / 26", 7.3, tone, bold=bp == endpoint)
    p.line(34 + 10.9 * 5.2, 28, 34 + 10.9 * 5.2, 105, NAVY, 0.65, "--", 4)
    p.text(1, 119, "At 282 bp, 11 observed hits pass but 13 of 26 tie.", 7.5, RUST, bold=True)
    p.text(275, 21, "Higher draws", 7.2, GRAY)
    p.text(354, 21, "One fixed radius", 7.2, TEAL, bold=True)
    p.text(449, 21, "Select radius", 7.2, RUST, bold=True)
    for h in range(n + 1):
        record(
            "f9c_paths",
            higher=h,
            paths=comb(n, h),
            fixed_bound=single[h],
            adaptive_attained=scan[h],
        )
        if h < 9:
            assert not scan[h]
            continue
        y = 34 + (h - 9) * 14
        p.mid(298, y, h, 7.4)
        for x, a, c in [(349, single[h], TEAL), (442, scan[h], RUST)]:
            p.box(x, y - 3.2, 45, 6.4, SOFT)
            p.box(x, y - 3.2, 45 * a / 715, 6.4, c)
            p.dot(x + 45 * a / 715, y, c, 3.1)
            p.text(x + 66, y, a, 7.4, c, align="right", bold=True)
    p.line(275, 102, 512, 102)
    p.text(275, 115, "Total", 7.5, bold=True)
    for x, v, c in [(416, sum(single), TEAL), (509, sum(scan), RUST)]:
        p.text(x, 115, f"{v:,}  ({v / 8192:.2%})", 7.5, c, bold=True, align="right")
    p.save(out, "selection")


def make(out):
    font()
    targets(out)
    detectors(out)
    assignments(out)
    fixture(out)
    context(out)
    selection(out)


if __name__ == "__main__":
    make(HERE / "build")
