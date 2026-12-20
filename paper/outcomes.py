"""Study figures at IEEE print size with vector text and redundant shape encodings."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from rollbacks import (
    COL,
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
    a = Plate(COL, 151)
    a.text(1, 6, "First alarm", 7.3, bold=True)
    for x, c, s in (
        (68, TEAL, "Supported"),
        (127, "#9fb4c3", "Other"),
        (166, LINE, "Silent"),
        (209, RUST, "Early"),
    ):
        a.box(x, 3.1, 6.0, 6, c)
        a.text(x + 8, 6, s, 7.15)
    a.line(0, 14, 251, 14, NAVY)
    names = (("hunter", "Otava"), ("bayes", "Bayesian"), ("cusum", "CUSUM"), ("time", "Two highs"))
    x0, width = 64, 162
    for pos, x in enumerate((0, 84, 168, 252, 336)):
        a.mid(x0 + width * pos / 4, 144, x, 7.0, GRAY)
    for run, (key, _) in enumerate(PROFILES):
        report = read("otava/" + key)["groups"]["standard/local"]
        for i, (rule, name) in enumerate(names):
            values = report[rule]
            assert values["timely"] + values["early"] + values["absent"] == 336
            yes = values["supported"]
            y = 21 + 30 * i + 8.5 * run
            if not run:
                a.text(1, y + 8.5, name, 7.2, bold=True)
            a.text(56, y, "DRO"[run], 6.8, GRAY, align="right")
            left = x0
            for num, col in (
                (yes, TEAL),
                (values["timely"] - yes, "#9fb4c3"),
                (values["absent"], "#e9eef0"),
                (values["early"], RUST),
            ):
                a.box(left, y - 3.5, num / 336 * width, 7, col)
                left += num / 336 * width
            a.text(250, y, yes, 7.0, TEAL, bold=True, align="right")
    a.line(x0, 137, x0 + width, 137, NAVY, 0.6)
    for j in (1, 2, 3):
        a.line(x0 + width * j / 4, 17, x0 + width * j / 4, 134, WHITE, 0.4, (0, (1.2, 1.4)))
    a.save(out, "detectors")


def fixture(out):
    data = packed("index/observations")["calls"]
    summary = read("index/study")["large"]
    a = Plate(COL, 138)
    labels = ("unittest", "mixed")
    left, span = 59, 149
    names = {0: "Current", 1: "D", 2: "E", 3: "D + E"}
    for pos, key in enumerate(labels):
        y0 = 6 + 64 * pos
        rec = summary[key]
        goal = rec["early"]["limit_ns"]
        a.text(1, y0, "(a)  unittest" if not pos else "(b)  Mixed", 7.4, bold=True)
        a.text(88, y0, f"Ceiling  {goal / 1e9:.3f} s", 7.1, GRAY)
        a.text(250, y0, "Hits", 7.1, bold=True, align="right")
        a.line(0, y0 + 7, COL, y0 + 7, NAVY)
        sample = {}
        for record in data:
            mode, index, config = record["task"]
            if (
                mode != "large"
                or index < 29
                or config[0] != "early"
                or config[3] != key
                or config[1] == "alternative"
            ):
                continue
            sample[index, config[1]] = record["answer"]["ns"]
        for m, name in names.items():
            y = y0 + 14 + 11.5 * m
            hits = 0
            for j in range(20):
                after = sample[29 + j, m]
                before = sample[29 + j, 0]
                hit = after <= goal and 5 * after < 4 * before
                hits += hit
                x = left + (j + 0.5) * span / 20
                if hit:
                    a.box(x - 3.1, y - 3.9, 6.2, 7.8, TEAL)
                else:
                    a.box(x - 3.1, y - 3.9, 6.2, 7.8, HONEY)
                    a.line(x - 1.6, y + 1.65, x + 1.6, y - 1.65, RUST, 0.72)
            assert hits == rec["early"]["held"][str(m)]["hits"]
            chosen = hits > 10 and m == 2
            a.text(1, y, name, 7.2, TEAL if chosen else NAVY, bold=chosen)
            a.text(
                250,
                y,
                f"{hits} / 20",
                7.2,
                TEAL if hits > 10 else GRAY,
                align="right",
                bold=hits > 10,
            )
    for j in (1, 5, 10, 15, 20):
        a.mid(left + (j - 0.5) * span / 20, 131, j, 6.95, GRAY)
    a.text(1, 131, "Request", 7.0, GRAY)
    a.save(out, "fixture")


def context(out):
    report = read("context/study")["all"]
    a = Plate(FULL, 123)
    a.text(1, 6, "(a)   One full panel and two small panels", 7.5, bold=True)
    a.text(250, 24, "Supported patterns", 7.1, align="right")
    a.line(1, 14, 251, 14, NAVY)
    for j, name in enumerate(("Full", "Small 1", "Small 2")):
        a.mid(15 + j * 36, 24, name, 7.1)
    patterns = report["statement"]["counts_full_first_second"]
    items = sorted(patterns.items(), key=lambda x: (-x[1], x[0]))
    assert sum(patterns.values()) == 195 and len(items) == 5
    for i, (pattern, n) in enumerate(items):
        y = 37 + i * 13.7
        if pattern == "011":
            a.box(0, y - 6.4, 251, 12.9, HONEY)
        flags = [v == "1" for v in pattern]
        if sum(flags) > 1:
            a.line(
                15 + 36 * flags.index(True),
                y,
                15 + 36 * (2 - flags[::-1].index(True)),
                y,
                TEAL,
                1.15,
            )
        for j, v in enumerate(flags):
            a.dot(15 + j * 36, y, TEAL if v else WHITE, 5.8, "o", TEAL if v else GRAY, 0.72)
        a.box(120, y - 3.6, 97 * n / 175, 7.2, RUST if pattern == "011" else STEEL)
        a.text(250, y, n, 7.4, RUST if pattern == "011" else NAVY, bold=True, align="right")
    a.dot(7, 110, TEAL, 5.6)
    a.text(14, 110, "Supported", 7.1)
    a.dot(76, 110, WHITE, 5.4, "o", GRAY, 0.7)
    a.text(83, 110, "Not supported", 7.1)
    a.text(250, 110, "195 actions", 7.1, GRAY, align="right")
    a.line(258, 1, 258, 121, LINE, 0.6)
    a.text(266, 6, "(b)   Same calls in two different orders", 7.5, bold=True)
    a.line(266, 14, 512, 14, NAVY)
    g = read("grouping/study")["all"]
    report = g["statement"]
    a.text(266, 24, "Period", 7.1, bold=True)
    a.mid(403, 24, "Time / dedicated", 7.1, bold=True)
    a.text(512, 24, "Disagree", 7.1, align="right", bold=True)

    def pos(x):
        return 357 + 198 * (x - 1)

    for val in (1, 1.15, 1.30, 1.45):
        a.line(pos(val), 31, pos(val), 86, LINE if val > 1 else GRAY, 0.6)
        a.mid(pos(val), 92, f"{val:.2f}", 6.65, GRAY)
    for idx, (name, label) in enumerate(
        (
            ("small_i", "Small, interleaved"),
            ("small_g", "Small, grouped"),
            ("full_i", "38, interleaved"),
            ("full_g", "38, grouped"),
        )
    ):
        y = 37 + idx * 14.2
        if idx == 2:
            a.box(265, y - 6.9, 248, 13.9, HONEY)
        a.text(266, y, label, 7.05, NAVY, bold=idx >= 2)
        timing = g["ratios"][name]
        left, right = pos(timing["current"]), pos(timing["nominee"])
        a.line(left, y, right, y, STEEL, 1.15)
        a.dot(left, y, STEEL, 5.2, outline=WHITE, lw=0.5)
        a.dot(right, y, TEAL, 5.3, "D", WHITE, 0.48)
        a.text(
            509,
            y,
            report["disagreement"][name],
            7.55,
            RUST if idx == 2 else NAVY,
            align="right",
            bold=True,
        )
    a.dot(270, 105, STEEL, 5.4)
    a.text(278, 105, "Current", 7.1)
    a.dot(327, 105, TEAL, 5.2, "D")
    a.text(335, 105, "Edit", 7.1)
    a.text(511, 105, "Same 195 decisions", 7.0, GRAY, align="right")
    a.text(266, 117, "38 variants in groups of eight", 7.05)
    a.text(
        512,
        117,
        f"{report['corrected']} gained, {report['broken']} lost",
        7.1,
        TEAL,
        bold=True,
        align="right",
    )
    a.save(out, "context")


def make(out):
    font()
    targets(out)
    detectors(out)
    fixture(out)
    context(out)


if __name__ == "__main__":
    make(HERE / "build")
