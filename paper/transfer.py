"""Supplementary plates for source interventions and lost pairing information."""

from __future__ import annotations

import gzip
import json
from decimal import Decimal

import numpy as np
from rollbacks import (
    DATA,
    GRAY,
    HERE,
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
    read,
)


def lookup(out):
    data = read("lookup/study")
    timing = data["layouts"]["nested"]["assessment"]
    checks = data["checks"]["arms"]
    names = {
        "installed": "Installed",
        "previous": "Parent",
        "focus": "Rollback",
        "rest": "Other edits",
        "owned": "Manager LRU",
        "F": "F",
        "D": "D",
        "DF": "DF",
    }
    p = Plate(513, 181)
    p.text(1, 9, "Binding", 9, bold=True)
    p.mid(175, 9, "Collection + tests (ms)", 9, bold=True)
    for x, s in [(301, "Hits"), (356, "Kept"), (424, "Alive"), (489, "New file")]:
        p.mid(x, 9, s, 9, bold=True)
    p.line(1, 19, 510, 19, NAVY, 0.85)
    x0 = 89
    for i, (arm, name) in enumerate(names.items()):
        t = timing[arm]
        c = checks[arm]
        y = 30 + 17 * i
        ms = t["sum_ms"]
        if arm == "D":
            p.box(0, y - 8, 512, 16, SOFT)
        p.text(2, y, name, 8.9, TEAL if arm == "D" else NAVY, bold=arm == "D")
        p.box(x0, y - 3.4, ms * 0.121, 6.8, TEAL if arm in ("D", "DF") else GRAY)
        p.text(x0 + ms * 0.121 + 4, y, f"{ms:,.0f}", 8.35)
        p.mid(301, y, f"{t['hits'][-1]}/20", 8.6)
        assert len(c["lost"][0]) == len(c["lost"][1]) == 0
        p.mid(356, y, data["checks"]["stable"], 8.6)
        live = [pair[1] for pair in c["reached"]]
        assert live[0] == live[1]
        p.mid(424, y, f"{live[0]}/160", 8.6, RUST if live[0] else NAVY, bold=bool(live[0]))
        seen = all(c["saw_new_file"])
        p.mid(489, y, "Yes" if seen else "No", 8.6, NAVY if seen else RUST, bold=not seen)
    p.line(1, 160, 510, 160, NAVY, 0.8)
    p.text(
        2,
        172,
        "Kept = stable test passes     Alive = retained managers     New file = detected after initial lookup",
        8.35,
        GRAY,
    )
    p.save(out, "manager")


def bench_matrix():
    with gzip.open(DATA / "bench/times.jsonl.gz", "rt") as f:
        groups = {
            q["variant"]: q["programs"]
            for q in map(json.loads, f)
            if q["env"] == "laptop" and q["suite"] == "dacapo"
        }

    def table(key):
        s = groups[key]
        return np.array(
            [[round(Decimal(x) * 1000000) for x in s[n]["ms"]] for n in sorted(s)], dtype=np.int64
        ).T

    chosen = table("scaling_governors")
    ref = 1.5 * np.median(chosen[:16], axis=0)
    after = chosen[38:54]
    current = table("turbo_boost")[38:54].sum(axis=1)
    eligible = (after <= ref).all(axis=1) & (after.sum(axis=1) <= ref.sum())
    need = after.sum(axis=1)
    hit = eligible[:, None] & (5 * need[:, None] < 4 * current[None, :])
    with gzip.open(DATA / "bench/decisions.jsonl.gz", "rt") as f:
        record = next(
            q
            for q in map(json.loads, f)
            if q["env"] == "laptop"
            and q["suite"] == "dacapo"
            and not q["program"]
            and q.get("family") == "TG"
            and q["deployed"] == 1
        )
    failure = record["confirm"]["every"]["failure"]
    assert failure["hit"] and failure["arm"] == 3 and failure["mask"] == 63
    match = failure["witness"]
    assert hit.trace() >= 12 and hit[np.arange(16), match].sum() == failure["votes"] == 9
    return (
        hit,
        np.argsort(current),
        np.argsort(np.where(eligible, need, need.max() + 1), kind="stable"),
        match,
    )


def matching(out):
    hit, columns, rows, match = bench_matrix()
    p = Plate(513, 218)
    margin = 38
    delta = 9.35
    for j, order in enumerate((range(16), match)):
        left = margin + j * 206
        p.text(
            left - 15, 9, ("a   Ordinal pairing", "b   Least favorable pairing")[j], 9.3, bold=True
        )
        top = 25
        p.mid(left - 25, top + delta * 8, "Edit row", 8.7, GRAY, rotation=90)
        for y, yy in enumerate(rows):
            for x, xx in enumerate(columns):
                truth = hit[yy, xx]
                p.box(
                    left + delta * x,
                    top + delta * y,
                    delta - 0.48,
                    delta - 0.48,
                    MINT if truth else HONEY,
                )
                if xx == order[yy]:
                    a = left + (x + 0.47) * delta
                    b = top + (y + 0.47) * delta
                    if truth:
                        p.dot(a, b, TEAL, size=4.6)
                    else:
                        p.line(a - 2, b - 2, a + 2, b + 2, RUST, 1.45)
                        p.line(a + 2, b - 2, a - 2, b + 2, RUST, 1.45)
        for ix in (1, 4, 8, 12, 16):
            p.mid(left + delta * (ix - 0.5), top + delta * 16 + 7, ix, 7.7, GRAY)
            p.text(left - 5, top + delta * (ix - 0.5), ix, 7.7, GRAY, align="right")
        p.mid(left + delta * 8, 194, "Control rank", 8.5, GRAY)
        votes = hit[np.arange(16), list(order)].sum()
        p.mid(
            left + delta * 8,
            208,
            f"{votes} hits out of 16",
            10.4,
            TEAL if votes >= 12 else RUST,
            bold=True,
        )
    p.text(416, 36, "Possible cell", 8.8, bold=True)
    for i, tag in enumerate(("Hit", "Miss")):
        y = 54 + i * 14
        p.box(416, y - 5, 10, 10, (MINT, HONEY)[i])
        p.text(431, y, tag, 8.6)
    p.text(416, 99, "Assigned cells", 8.8, bold=True)
    p.dot(421, 116, TEAL, size=4.6)
    p.text(431, 116, "Hit", 8.6)
    p.line(419, 128, 423, 132, RUST, 1.45)
    p.line(423, 128, 419, 132, RUST, 1.45)
    p.text(431, 130, "Miss", 8.6)
    p.line(416, 153, 507, 153, LINE, 0.8)
    p.text(416, 167, "Required", 8.7, GRAY)
    p.text(416, 184, "12 hits", 11.7, NAVY, bold=True)
    p.save(out, "matching")


def timeline(out):
    with gzip.open(DATA / "physical/physical.jsonl.gz", "rt") as f:
        (record,) = (r for r in map(json.loads, f) if r["case"]["index"] == 27)
    assert record["case"]["ops"] == [1, 3, 5]
    decision = record["decision"]
    assert decision["reports"]["required"]["choices"] == [2] * 8
    cap = decision["limits"][1] / 1e6
    segments = [
        [(value[2][value[1].index(2)][1] / 1e6) for k, value in record["log"] if k == name]
        for name in ("required", "held")
    ]
    assert [len(v) for v in segments] == [26, 200]
    assert [sum(t <= cap for t in values) for values in segments] == [26, 98]
    p = Plate(513, 166)
    p.text(2, 9, "Box blur after rollback (ms)", 9.4, bold=True)
    for x, desc, color, marker in (
        (321, "Within limit", TEAL, "o"),
        (411, "Over limit", RUST, "^"),
    ):
        p.dot(x, 9, color, 4.0, marker)
        p.text(x + 6, 9, desc, 8.3, color, bold=True)
    y = lambda t: 134 - 58 * (t - 1)
    for left, right, desc in ((32, 96, "Confirm"), (112, 508, "Assess on different photographs")):
        p.box(left, y(cap), right - left, y(1) - y(cap), SOFT)
        for tick in [1, 1.5, 2, 2.5]:
            p.line(left, y(tick), right, y(tick), LINE, 0.45)
            if left == 32:
                p.text(25, y(tick), f"{tick:.1f}", 8.5, GRAY, align="right")
        p.line(left, y(cap), right, y(cap), NAVY, 0.76, (0, (3, 2)))
        p.mid((left + right) / 2, 27, desc, 8.7, bold=True)
    for left, right, data, labels in zip(
        (34, 114),
        (94, 506),
        segments,
        ([1, 26], [1, 25, 50, 75, 100, 125, 150, 175, 200]),
        strict=True,
    ):

        def xpos(i, left=left, right=right, data=data):
            return left + (right - left) * i / (len(data) - 1)

        for i, v in enumerate(data):
            assert 1 < v < 2.7
            p.dot(
                xpos(i),
                y(v),
                TEAL if v <= cap else RUST,
                3.4,
                "o" if v <= cap else "^",
                outline="white",
                lw=0.25,
            )
        for idx in labels:
            p.line(xpos(idx - 1), 135, xpos(idx - 1), 138, GRAY, 0.6)
            p.mid(xpos(idx - 1), 145, idx, 8.1, GRAY)
    p.text(417, y(cap) - 8, f"{cap:.3f} ms", 8.5, NAVY, bold=True)
    p.mid(270, 159, "Request position within each period", 8.7)
    p.save(out, "timeline")


def budget(out):
    with gzip.open(DATA / "remaining-budget" / "curves.jsonl.gz", "rt") as f:
        data = [r["curve"] for r in map(json.loads, f) if r["size"] == 33]
    if len(data) != 376:
        raise ValueError("Changed pair cohort")
    p = Plate(513, 176)

    def draw(x0, index, label, step, decimals):
        p.text(x0 - 23, 9, label, 10.3, bold=True)
        p.box(x0 + 170, 21, 53, 116, SOFT)
        for j in range(4):
            y = 135 - 36 * j
            p.text(x0 - 7, y, f"{step * j:g}", 8.4, GRAY, align="right")
            p.line(x0, y, x0 + 185, y, LINE, 0.65)
        last = None
        for n in range(5, 15):
            x = x0 + (n - 5) * 20
            series = [
                sum(r[n - 1][method][index] / r[n - 1]["denominator"] for r in data)
                for method in ("simple", "optimized")
            ]
            p.mid(x, 148, n, 8.6, NAVY if n == 14 else GRAY, bold=n == 14)
            if n < 14:
                if series[0] != series[1]:
                    raise ValueError("New interior cutoff")
                y = 135 - 36 * series[0] / step
                if last:
                    p.line(*last, x, y, GRAY, 1.2)
                p.dot(x, y, GRAY, 4.6)
                last = (x, y)
            else:
                for value, color, shape in zip(series, (RUST, TEAL), ("s", "o"), strict=True):
                    y = 135 - 36 * value / step
                    p.line(*last, x, y, color, 1.3)
                    p.dot(x, y, color, 5.2, shape)
                    p.text(x + 7, y, f"{value:.{decimals}f}", 8.8, color, bold=True)
        p.mid(x0 + 90, 166, "Requests inspected", 8.8)

    draw(26, 1, "Supported reports", 40, 1)
    draw(287, 2, "Unsupported reports", 0.2, 3)
    p.line(254, 0, 254, 171, LINE)
    p.save(out, "budget")


def interleave(out):
    data = read("interleaving/study")
    m = data["summary"]["example"]
    with gzip.open(DATA / "physical/physical.jsonl.gz", "rt") as f:
        original = next(item for item in map(json.loads, f) if item["case"]["index"] == m["index"])
    limit = original["decision"]["limits"][1] / 1e6
    p = Plate(513, 134)
    p.text(1, 7, "(a)  Grouped minus mixed gap (pp)", 9.1, bold=True)
    p.text(265, 7, "(b)  Fixed photo, blur time in case 27 (ms)", 9.1, bold=True)
    p.line(254, 1, 254, 132, LINE)
    gaps = sorted(
        [
            (r["original"]["historical"]["gap"] - r["original"]["mixed"]["gap"]) / 26
            for r in data["rows"]
        ]
    )
    assert len(gaps) == 65

    def y(v):
        return 82 - 1.32 * v

    for v in (-20, 0, 20, 40):
        p.text(18, y(v), str(v).replace("-", "−"), 8.1, GRAY, align="right")
        p.line(22, y(v), 244, y(v), GRAY if v == 0 else LINE, 0.77 if v == 0 else 0.48)
    for i, d in enumerate(gaps):
        x = 23 + i * 3.38
        p.box(x, min(y(d), y(0)), 2.68, abs(y(d) - y(0)), TEAL if d > 0 else RUST, z=3)
    p.text(27, 37, "Smaller gap", 8.7, TEAL, bold=True)
    p.text(27, 47, "with mixing in 38 jobs", 8.2, TEAL)
    p.text(233, 96, "Larger in 26", 8.5, RUST, align="right", bold=True)
    p.mid(132, 124, "65 jobs in order of paired difference", 8.3, GRAY)

    def t(v):
        return 109 - (v - 1) * 30

    for v in (1, 2, 3, 4):
        p.text(276, t(v), str(v), 8.1, GRAY, align="right")
        p.line(282, t(v), 511, t(v), LINE, 0.5)
    p.line(282, t(limit), 511, t(limit), TEAL, 1.1, "--")
    p.text(290, 32, f"Limit   {limit:.3f} ms", 8.4, TEAL, bold=True)
    for i, k in enumerate(m["order"]):
        x = 283 + i * 57.4
        values = [v / 1e6 for v in m["clock"][k]["probe_middle_ns"]]
        assert len(values) == 29 and min(values) >= 1 and max(values) <= 4
        for j, v in enumerate(values):
            p.dot(x + 1.85 * j, t(v), TEAL if v <= limit else NAVY, 2.45)
        if i:
            p.line(x - 3.5, 19, x - 3.5, 112, LINE, 0.78)
        p.mid(
            x + 26,
            124,
            {
                "random": "New first",
                "historical": "Old first",
                "mixed": "Mixed",
                "repeat": "Repeat",
            }[k],
            8.3,
            GRAY,
        )
    p.save(out, "interleave")


def gates(out):
    with gzip.open(DATA / "questions/cases.jsonl.gz", "rt") as f:
        rows = {(v["series"], v["index"]): v for v in map(json.loads, f)}
    cases = [
        ("discovery", 4, "Discovery 4", "C"),
        ("discovery", 147, "Discovery 147", "A and C"),
        ("original", 513, "Repeat 513", "A or B"),
    ]

    def letters(mask):
        return "".join(c for i, c in enumerate("ABC") if mask >> i & 1) or "None"

    p = Plate(513, 108)
    p.text(0, 7, "Run and job", 8.9, bold=True)
    p.text(90, 7, "Pair needed if", 8.9, bold=True)
    p.mid(305, 7, "Recommended edit by protected set", 8.9, bold=True)
    p.mid(478, 7, "Questions", 8.9, bold=True)
    p.line(0, 16, 512, 16, NAVY, 0.85)
    for j, t in [(453, "Each"), (494, "Group")]:
        p.mid(j, 24, t, 8.2, GRAY)
    order = [0, 1, 2, 4, 3, 5, 6, 7]
    for j, m in enumerate(order):
        p.mid(186 + j * 34, 24, letters(m), 8.45, GRAY)
    for i, (series, idx, name, condition) in enumerate(cases):
        row = rows[series, idx]
        y = 42 + i * 21
        p.text(0, y, name, 8.9, bold=True)
        p.text(90, y, condition, 8.9)
        for j, m in enumerate(order):
            action = row["choices"][m]
            pair = action.bit_count() == 2
            if pair != ((bool(m & 4), m & 5 == 5, bool(m & 3))[i]):
                raise ValueError("Condition does not match")
            x = 186 + j * 34
            bad = m in row["joint"]["unmet"]
            p.box(
                x - 15.4,
                y - 8.2,
                30.8,
                16.4,
                NAVY if pair else MINT,
                edge=RUST if bad else "none",
                lw=1.55,
            )
            p.mid(x, y, letters(action), 8.45, "white" if pair else TEAL, bold=True)
        for j, key in [(453, "depth"), (494, "groups")]:
            p.mid(j, y, str(row[key]), 9)
    p.box(1, 98, 10, 7, NAVY)
    p.text(16, 101.5, "Two edits", 8.25, GRAY)
    p.box(87, 98, 10, 7, MINT)
    p.text(102, 101.5, "One edit", 8.25, GRAY)
    p.box(172, 98, 10, 7, "none", edge=RUST, lw=1.3)
    p.text(188, 101.5, "Choices missed by one best single-stage switch", 8.25, GRAY)
    p.save(out, "gates")


def owners(out):
    """Disaggregated frequency of supported answers, one vote per choice and deployment."""
    with gzip.open(DATA / "ordering" / "cases.jsonl.gz", "rt") as f:
        records = list(map(json.loads, f))
    also = read("waivers/study")
    p = Plate(513, 173)
    styles = [
        ("known", "Known in advance", NAVY, "^", "--"),
        ("ordered", "Pilot order", TEAL, "o", "-"),
        ("original", "Whole rule or anchor", RUST, "s", ":"),
    ]
    for left, (_, label, color, shape, ls) in zip((79, 222, 323), styles, strict=True):
        p.line(left, 7, left + 18, 7, color, 1.25, ls)
        p.dot(left + 9, 7, color, 5, shape, outline="white")
        p.text(left + 23, 7, label, 9, color, bold=True)
    panels = [
        ("discovery", "Discovery", 42, 74, (45, 55, 65)),
        ("linked", "Linked photos", 42, 74, (45, 55, 65)),
        ("paths", "Sakila", 0, 64, (0, 20, 40, 60)),
    ]
    for i, (key, name, low, high, labels) in enumerate(panels):
        subset = [r for r in records if r["series"] == key]
        n = len(subset)
        width = subset[0]["width"]
        left = i * 171 + 28
        p.mid(left + 63, 28, f"{name}   (n = {n})", 9.75, bold=True)

        def x(j, start=left, d=width):
            return start + 126 * j / d

        def y(v, a=low, b=high):
            return 132 - (v - a) * 91 / (b - a)

        for pct in labels:
            p.text(left - 6, y(pct), f"{pct}%", 8.5, GRAY, align="right")
            p.line(left - 1, y(pct), left + 130, y(pct))
        for j in range(width + 1):
            p.mid(x(j), 143, j, 8.4, GRAY)
        p.mid(left + 63, 161, "Deadlines waived", 9)
        for method, _, color, shape, ls in styles:
            data = np.asarray([r[method] for r in subset])
            values = []
            for j in range(width + 1):
                cols = [z for z in range(1 << width) if width - z.bit_count() == j]
                score = data[:, cols] > 0
                values.append(100 * float(score.mean()))
                if method in ("known", "original"):
                    measure = "known_supported" if method == "known" else "base_supported"
                    if score.sum() != also[key]["by_waivers"][str(j)][measure]:
                        raise ArithmeticError("Coverage plot changed")
            for j in range(width):
                p.line(x(j), y(values[j]), x(j + 1), y(values[j + 1]), color, 1.25, ls)
            for j, v in enumerate(values):
                p.dot(x(j), y(v), color, 5, shape, outline="white")
    p.save(out, "owners")


def proj(out):
    doc = read("proj/study")
    with gzip.open(DATA / "proj/launches.jsonl.gz", "rt") as f:
        rows = list(map(json.loads, f))
    action = doc["decision"]["mask"]
    p = Plate(513, 271)
    p.text(0, 7, "a   All view combinations on SQLite 3.41.0", 9.8, bold=True)
    p.text(0, 24, "Views", 8.8, bold=True)
    p.mid(110, 24, "Suite time (s)", 8.8, bold=True)
    p.mid(225, 24, "Job", 8.8, bold=True)
    p.mid(258, 24, "All", 8.8, bold=True)
    x0 = 44
    unit = 1.45
    order = sorted(range(16), key=lambda i: (i.bit_count(), i))
    for value in (0, 20, 40, 60, 80):
        x = x0 + value * unit
        p.line(x, 34, x, 247, LINE, 0.5)
        p.mid(x, 258, str(value), 8.6, GRAY)
    p.line(0, 33, 273, 33, NAVY, 0.7)
    for i, mask in enumerate(order):
        d = doc["held"][mask]
        assert d["mask"] == mask
        y = 42 + 13.1 * i
        if mask == action:
            p.box(0, y - 6, 273, 12, MINT)
        if mask in (1, 3, 7, 15):
            p.line(0, y - 6.5, 273, y - 6.5, LINE, 0.5)
        code = "".join(c for j, c in enumerate("ABCD") if mask >> j & 1)
        color = TEAL if mask == action else NAVY
        p.text(1, y, code or "None", 8.7, color, bold=mask == action)
        totals = [
            sum(v[-1] for v in r["suites"]) / 1000
            for r in rows
            if r["spec"][0] == "assessment" and r["spec"][-1] == mask
        ]
        low, mid, hi = np.percentile(totals, [25, 50, 75])
        assert len(totals) == 20 and np.isclose(mid, d["ms"] / 1000)
        x = x0 + mid * unit
        p.line(x0 + unit * low, y, x0 + unit * hi, y, color, 2.0)
        p.dot(x, y, color, 4.8)
        p.text(191, y, f"{mid:.1f}", 8.5, color, align="right", bold=mask == action)
        for col, key in [(225, "job_hits"), (258, "all_hits")]:
            hits = d[key]
            if not mask:
                p.mid(col, y, "–", 9, GRAY)
                continue
            if hits >= 11:
                p.box(col - 12, y - 5.6, 24, 11.2, TEAL)
            p.mid(col, y, hits, 8.6, "white" if hits >= 11 else GRAY, bold=hits >= 11)
    p.line(284, 0, 284, 268, LINE, 0.8)
    p.text(295, 7, "b   AC · operation tests (s)", 9.8, bold=True)
    cap = doc["decision"]["limits_ms"][1] / 1000

    def level(v):
        return 110 - (v - 7.3) * 20

    for v in (8, 9, 10, 11):
        p.text(309, level(v), v, 8.4, GRAY, align="right")
        p.line(314, level(v), 511, level(v), LINE, 0.45)
    p.line(314, level(cap), 511, level(cap), RUST, 0.95, "--")
    for part, x0, n in [("confirmation", 316, 13), ("assessment", 402, 20)]:
        obs = [
            next(v[-1] for v in r["suites"] if v[0] == "operation") / 1000
            for r in rows
            if r["spec"][0] == part and r["spec"][-1] == action
        ]
        assert len(obs) == n
        step = 5.45
        for j, v in enumerate(obs):
            p.dot(
                x0 + step * j, level(v), TEAL if v <= cap else RUST, 4.2, "o" if v <= cap else "^"
            )
        p.mid(x0 + step * (n - 1) / 2, 23, part.capitalize(), 8.5, NAVY, bold=True)
        p.mid(
            x0 + step * (n - 1) / 2,
            117,
            f"{sum(v <= cap for v in obs)} of {n} within",
            8.6,
            TEAL,
            bold=True,
        )
    p.line(392, 33, 392, 108, GRAY, 0.65)
    p.text(295, 135, f"Dashed limit at {cap:.2f} s. Triangles exceed it.", 8.2, RUST)
    p.line(295, 148, 512, 148, LINE, 0.7)
    p.text(295, 162, "c   Complete patch versus parent", 9.8, bold=True)
    p.text(295, 180, "SQLite", 8.5, bold=True)
    p.mid(400, 180, "Paired time ratio", 8.5, bold=True)
    p.line(465, 191, 465, 268, GRAY, 0.6, "--")
    for i, (key, v) in enumerate(doc["releases"].items()):
        name = f"{key[0]}.{int(key[1:3])}.{int(key[3:5])}"
        y = 198 + 19 * i
        ratio = v["paired_ratio"]
        c = TEAL if i in (1, 2) else GRAY
        p.text(295, y, name, 8.8, c, bold=i in (1, 2))
        p.box(339, y - 3, 126 * ratio, 6, c)
        p.text(509, y, f"{ratio:.3f}", 8.6, c, align="right", bold=i in (1, 2))
    p.save(out, "proj")


def mongo(out):
    data = read("mongo/study")
    all_rows = data["all"]["all"]
    paired = data["paired"]["all"]
    reduced = data["all"]["without_five"]
    p = Plate(513, 199)
    p.text(1, 7, "a   All reviewed windows", 10, bold=True)
    p.mid(216, 7, "Fraction corroborated", 9.3, bold=True)
    p.mid(367, 7, "Balanced accuracy", 9.3, bold=True)
    p.mid(465, 7, "Alert counts", 9.3, bold=True)
    p.dot(5, 28, TEAL, 5)
    p.text(12, 28, "Confirmed", 8.5, TEAL)
    p.dot(71, 28, RUST, 5, "s")
    p.text(78, 28, "Dismissed", 8.5, RUST)
    for col, txt in [(344, "All"), (391, "Drop 5"), (445, "TP"), (491, "FP")]:
        p.mid(col, 28, txt, 8.6, GRAY)
    for cut in [0, 0.25, 0.5, 0.75, 1]:
        x = 148 + cut * 155
        p.mid(x, 28, "100%" if cut == 1 else str(round(cut * 100)), 8, GRAY)
        p.line(x, 38, x, 151, LINE, 0.5)
    p.line(1, 37, 512, 37, NAVY, 0.75)
    spec = [
        ("short_bipec", "BIPeC"),
        ("short_otava", "Otava"),
        ("short_two25", "Two highs, 25%"),
        ("short_two05", "Two highs, 5%"),
        ("median25", "Median, 25%"),
        ("median05", "Median, 5%"),
        ("mw", "Rank sum"),
    ]
    for i, (key, name) in enumerate(spec):
        y = 46 + i * 15.3
        if i == 4:
            p.line(0, y - 7.6, 512, y - 7.6, GRAY, 0.55, "--")
        v = all_rows[key]
        c = 148 + v["confirmed_rate"] * 155
        d = 148 + v["dismissed_rate"] * 155
        p.text(1, y, name, 8.9)
        p.line(c, y - 1, d, y + 1, GRAY, 1.25)
        p.dot(c, y - 1, TEAL, 5.6)
        p.dot(d, y + 1, RUST, 5, "s")
        for x, r in [(344, v), (391, reduced[key])]:
            p.mid(x, y, f"{r['balanced']:.3f}", 8.7, bold=x == 344)
        for x, k in [(445, "tp"), (491, "fp")]:
            p.mid(x, y, f"{v['alert'][k]:,}", 8.6)
    p.line(1, 149, 512, 149, NAVY, 0.75)
    p.text(1, 163, "b   Extra history on the same alerts", 9.7, bold=True)
    p.text(1, 181, f"{paired['alerts']:,} windows from {paired['commits']} revisions", 8.5, GRAY)
    for i, (m, label) in enumerate([("bipec", "BIPeC"), ("otava", "Otava")]):
        x = 230 + i * 148
        p.mid(x + 54, 163, label, 9.2, bold=True)
        for j, (k, n) in enumerate([("short", 36), ("long", 412)]):
            p.mid(x + 18 + j * 74, 177, f"{n} points", 8.1, GRAY)
            p.mid(
                x + 18 + j * 74,
                191,
                f"{paired[k + '_' + m]['balanced']:.3f}",
                9.2,
                TEAL if j else NAVY,
                bold=True,
            )
    p.save(out, "mongo")


def fedora(out):
    projects = read("fedora/study")["projects"]
    p = Plate(513, 245)
    names = {
        "unusable": "Excluded",
        "pilot": "No fit",
        "silent": "Silent",
        "confirmation": "Rejected",
        "assessment": "Lost",
        "supported": "Retained",
    }
    for g, title, x in (
        ("high", "a   More than doubled", 0),
        ("near", "b   Within 5% of the original time", 263),
    ):
        rows = sorted(((v["pair"], k, v) for k, v in projects.items() if v["group"] == g))
        assert [i for i, k, v in rows] == list(range(16))
        p.text(x + 1, 6, title, 9.7, bold=True)
        p.text(x + 1, 23, "Package", 8.4, bold=True)
        p.mid(x + 103, 23, "Δ %", 8.4, bold=True)
        p.text(x + 126, 23, "Outcome", 8.4, bold=True)
        p.mid(x + 215, 23, "Hits out of 20", 8.4, bold=True)
        p.line(x, 31, x + 249, 31, NAVY, 0.75)
        for n in (0, 11, 20):
            z = x + 184 + n * 3
            p.line(z, 32, z, 230, GRAY if n == 11 else LINE, 0.6, "--" if n == 11 else "-")
            p.mid(z, 238, str(n), 8.3, GRAY)
        for i, k, v in rows:
            y = 38 + i * 12.3
            reason = v.get("reason", "unusable")
            c = {"unusable": GRAY, "assessment": RUST, "supported": TEAL}.get(reason, NAVY)
            if reason in ("supported", "assessment"):
                p.box(x, y - 5.7, 173, 11.4, MINT if reason == "supported" else HONEY)
            p.text(x + 1, y, k, 8.25, GRAY if reason == "unusable" else NAVY)
            p.text(
                x + 116,
                y,
                f"{float(v['reported']['change_pct']):.1f}".replace("-", "−"),
                8.25,
                GRAY,
                align="right",
            )
            p.text(x + 126, y, names[reason], 8.25, c, bold=reason in ("supported", "assessment"))
            if reason == "unusable":
                continue
            d, a = (x + 184 + 3 * v["assess"][b]["hits"][-1] for b in ("D", "P"))
            p.line(a, y, d, y, GRAY, 0.9)
            p.dot(d, y, "white", 5.4, "s", GRAY, 0.9)
            p.dot(a, y, TEAL, 3.4 if a == d else 4.6)
    p.save(out, "fedora")


def scales(out):
    base = read("scale/routines")
    parts = read("scale-parts/routines")
    p = Plate(513, 218)
    p.text(0, 7, "Requirements", 9.4, bold=True)
    for i, col in enumerate(("Alarm", "Limits", "Saving")):
        p.mid(16 + 43 * i, 25, col, 8.2, bold=True)
    for i, (name, title) in enumerate(
        (("discovery", "Discovery"), ("original", "Repeat"), ("one", "One call"))
    ):
        x = 132 + 130 * i
        p.text(x, 7, title, 9.4, bold=True)
        primary = base[name + "/standard"]["settings"]
        cells = parts[name + "/standard"]["settings"]
        assert primary["25/25"] == cells["25/25"]
        assert primary["25/5"] == cells["5/5"]
        step = 88 / 300
        for v in (0, 100, 200, 300):
            p.mid(x + step * v, 25, str(v), 8, GRAY)
            p.line(x + step * v, 34, x + step * v, 195, LINE, 0.55)
        for j, (alert, ceiling, saving) in enumerate(
            ((25, 25, 25), (5, 25, 25), (25, 25, 5), (25, 5, 25), (25, 5, 5), (5, 5, 5))
        ):
            cell = cells[f"{ceiling}/{saving}"] if alert == 25 else primary[f"{alert}/{ceiling}"]
            assert alert == 25 or ceiling == saving
            y = 47 + 27 * j
            if i == 0:
                p.mid(16, y, f"{alert}%", 8.9)
                p.mid(59, y, f"{1 + ceiling / 50:.2f}×", 8.9)
                p.mid(102, y, "> 1/5" if saving == 25 else "> 1/21", 8.9)
                if j in (1, 3):
                    p.line(0, y + 13, 512, y + 13, LINE, 0.55)
            fixed = cell["supported"]["fixed"]
            retained = cell["supported"]["rule"]
            issued = cell["issued"]["rule"]
            p.box(x, y - 4.7, step * cell["nominees"], 9.4, MINT)
            p.box(x, y - 4.7, step * retained, 9.4, TEAL)
            p.line(x + fixed * step, y - 6.8, x + fixed * step, y + 6.8, NAVY, 1.45, z=3)
            p.text(x + 122, y, str(retained), 9.8, TEAL, bold=True, align="right")
            assert fixed <= retained <= issued <= cell["nominees"]
    p.line(0, 33, 512, 33, NAVY, 0.8)
    for x, c, text in (
        (80, MINT, "Nominated"),
        (197, TEAL, "Supported rule"),
        (338, NAVY, "Supported fixed action"),
    ):
        if c == NAVY:
            p.line(x + 5, 202, x + 5, 214, NAVY, 1.5)
        else:
            p.box(x, 204, 11, 8, c)
        p.text(x + 17, 208, text, 8.6)
    p.save(out, "scales")


def headroom(out):
    points = read("headroom/points")
    stats = read("headroom/study")["complete"]
    assert len(points) == stats["eligible"] == 244
    high = [p for p in points if p["high_low"]]
    assert len(high) == 6
    example = next(
        p
        for p in high
        if p["step_s"] == 295
        and p["step_budget"] == 300
        and p["seconds"] == 1667
        and p["budget"] == 3600
    )
    p = Plate(513, 225)
    p.text(1, 6, "a   Observed fractions of time limits", 9.7, bold=True)
    p.text(250, 6, "b   Add time to one step", 9.7, bold=True)
    p.line(0, 18, 230, 18, NAVY, 0.72)
    p.line(249, 18, 512, 18, NAVY, 0.72)
    x = lambda v: 31 + 170 * v
    y = lambda v: 173 - 135 * v
    p.text(2, 28, "Largest fraction among steps", 8.2, GRAY)
    p.box(x(0), y(1), x(0.5) - x(0), y(0.8) - y(1), HONEY)
    for prop in (0, 0.25, 0.50, 0.75, 1):
        p.line(x(0), y(prop), x(1), y(prop), LINE, 0.5)
        p.line(x(prop), y(0), x(prop), y(1), LINE, 0.5)
        p.text(x(0) - 5, y(prop), f"{prop:.0%}", 7.8, GRAY, align="right")
        p.mid(x(prop), 184, f"{prop:.0%}", 7.8, GRAY)
    p.line(x(0), y(0), x(1), y(1), STEEL, 0.85, (0, (3, 2)))
    p.mid(x(0.5), 199, "Fraction used by job", 8.5)
    for pt in sorted(points, key=lambda r: (r["step_higher"], r["high_low"])):
        color = RUST if pt["high_low"] else (TEAL if pt["step_higher"] else STEEL)
        p.dot(
            x(pt["seconds"] / pt["budget"]),
            y(pt["step_s"] / pt["step_budget"]),
            color,
            4.9 if pt["high_low"] else 3.8,
            "D" if pt["high_low"] else "o",
            WHITE,
            0.4,
        )
    p.line(
        x(example["seconds"] / example["budget"]) + 4, y(295 / 300), x(0.59), y(0.955), RUST, 0.75
    )
    p.text(x(0.61), y(0.955), "295 / 300 s", 8, RUST, bold=True)
    assert sum(r["step_higher"] for r in points) == 71
    p.dot(16, 216, TEAL, 4.8, "o")
    p.text(24, 216, "71 above diagonal", 8, TEAL, bold=True)
    p.dot(124, 216, RUST, 4.8, "D")
    p.text(132, 216, "6 of these in shading", 8, RUST, bold=True)
    for v, label in ((250, "Longer by"), (393, "Jobs"), (441, "Repos."), (490, "Mean")):
        p.text(v, 33, label, 8.2, bold=True)
    p.line(249, 43, 512, 43, LINE, 0.6)
    for i, size in enumerate((20, 50, 100)):
        v = stats["counts"][f"extra_{size}_margin_2"]
        assert v["jobs"] == sum(r["extra"][i] for r in points)
        yy = 56 + i * 21
        p.text(251, yy, f"{size}%", 8.6, bold=True)
        p.box(299, yy - 4, 83, 8, SOFT)
        p.box(299, yy - 4, 83 * v["jobs"] / 30, 8, RUST if i == 1 else STEEL)
        p.text(414, yy, v["jobs"], 8.6, NAVY, align="right", bold=True)
        p.text(462, yy, v["repositories"], 8.6, align="right")
        p.text(512, yy, f"{v['equal_repo']:.1%}", 8.6, align="right")
    p.line(249, 114, 512, 114, NAVY, 0.72)
    p.text(250, 127, "Where the 25 cases at +50% occurred", 9, bold=True)
    p.text(250, 145, "One repository", 8.6)
    p.text(250, 163, "Another", 8.6)
    p.text(250, 181, "Other 36", 8.6)
    groups = {
        g: [pt for pt in points if pt["group"] == g] for g in sorted({r["group"] for r in points})
    }
    active = sorted(
        ((sum(r["extra"][1] for r in records), len(records)) for records in groups.values()),
        reverse=True,
    )
    assert active[:2] == [(23, 24), (2, 7)] and not active[2][0]
    for j, (k, n) in enumerate([*active[:2], (0, sum(v[1] for v in active[2:]))]):
        yy = 145 + j * 18
        p.box(332, yy - 3.9, 127, 7.8, SOFT)
        if k:
            p.box(332, yy - 3.9, 127 * k / n, 7.8, RUST)
        p.text(511, yy, f"{k} / {n}", 8.6, align="right", bold=True)
    p.text(250, 200, "Mean gives each of 38 repositories the same weight.", 8, GRAY)
    p.text(250, 216, "Bars below use the jobs in each repository group.", 8, GRAY)
    p.save(out, "headroom")


def early_stops(out):
    """Early stops, missing signals and matched changes in support."""
    from itertools import pairwise

    p = Plate(513, 202)
    p.text(1, 7, "a   No change in distribution", 9.6, bold=True)
    p.text(232, 7, "b   Replace two highs with the rank test", 9.6, bold=True)
    p.line(0, 18, 218, 18, NAVY, 0.72)
    p.line(231, 18, 512, 18, NAVY, 0.72)
    series = [v for v in read("rank/noise")["settings"] if v["scale"] == 0.4]
    assert len(series) == 4
    p.text(1, 31, "First alarm in 24 requests (%)", 8.5, GRAY)
    x = lambda v: 24 + 172 * v
    y = lambda v: 157 - 1.8 * v
    for pct in (0, 20, 40, 60):
        p.line(24, y(pct), x(0.9), y(pct), LINE, 0.6)
        p.text(16, y(pct), pct, 8, GRAY, align="right")
    p.line(24, y(5), x(0.9), y(5), GRAY, 0.65, ls=(0, (3, 2)))
    p.text(186, y(5), "5%", 8, GRAY)
    for v in series:
        p.mid(x(v["rho"]), 169, str(v["rho"]), 8, GRAY)
    p.mid(105, 185, "Lag-one correlation of log durations", 8.3)
    for key, color, mark, offset in (
        ("two", RUST, "o", -2),
        ("fixed", STEEL, "s", 9),
        ("rank", TEAL, "D", 0),
    ):
        points = [(x(v["rho"]), y(v["alarms"][key]["yes"] * 100 / v["n"])) for v in series]
        for l, r in pairwise(points):
            p.line(*l, *r, color, 1.35)
        for xx, yy in points:
            p.dot(xx, yy, color, 5.7, mark, WHITE, 0.5)
        p.text(
            185,
            points[-1][1] + offset,
            {"two": "Two", "fixed": "Four", "rank": "Rank"}[key],
            8.2,
            color,
            bold=True,
        )
    p.text(232, 32, "Releases", 8.3, GRAY)
    p.mid(312, 32, "Early", 8.3, GRAY)
    p.mid(367, 32, "Silent", 8.3, GRAY)
    p.mid(448, 32, "Supported rules", 8.3, GRAY)
    for i, (code, label) in enumerate(
        (
            ("discovery", "Discovery"),
            ("original", "Repeat"),
            ("one", "One call"),
            ("paths", "Sakila"),
        )
    ):
        row = read("rank/" + code)["standard"]
        old, new = row["two"], row["rank"]
        yy = 55 + 32 * i
        if i % 2 == 0:
            p.box(231, yy - 14, 282, 29, SOFT)
        p.text(233, yy - 4, label, 8.3, bold=True)
        p.text(233, yy + 6, old["n"], 8, GRAY)
        for xx, key in ((312, "early"), (367, "absent")):
            p.mid(xx, yy, f"{old[key]} → {new[key]}", 8.6)
        p.mid(440, yy - 5, f"{old['boundary']} → {new['boundary']}", 8.7, bold=True)
        p.mid(418, yy + 6, f"+{new['gain']}", 8.3, TEAL, bold=True)
        p.mid(462, yy + 6, f"−{new['loss']}" if new["loss"] else "0", 8.3, RUST, bold=True)
        p.line(491, yy + 10, 491, yy - 10, GRAY, 0.54)
        p.box(491, yy - 6, 1.8 * new["gain"], 12, TEAL, z=2)
        if new["loss"]:
            p.box(491 - 1.8 * new["loss"], yy - 6, 1.8 * new["loss"], 12, RUST, z=2)
    p.text(232, 179, "Each row uses the same releases for both alarms.", 8.2, GRAY)
    p.text(232, 193, "Gains", 8.3, TEAL, bold=True)
    p.text(261, 193, "and", 8.3, GRAY)
    p.text(279, 193, "losses", 8.3, RUST, bold=True)
    p.text(311, 193, "count disagreements on support.", 8.3, GRAY)
    p.save(out, "early-stops")


def error_budget(out):
    from fractions import Fraction
    from itertools import pairwise

    data = read("shadow/proof")["methods"]
    p = Plate(513, 175)
    p.text(1, 7, "a   Risk by time of the true change", 9.6, bold=True)
    p.text(262, 7, "b   Votes required after an alarm", 9.6, bold=True)
    p.line(0, 18, 245, 18, NAVY, 0.72)
    p.line(261, 18, 512, 18, NAVY, 0.72)
    p.text(1, 30, "Probability bound (%)", 8.3, GRAY)
    x = lambda k: 20 + 8.8 * k
    y = lambda v: 136 - 13 * v
    p.box(x(0), y(7), x(24) - 20, y(5) - y(7), HONEY)
    for pct in (0, 2, 4, 5, 7):
        p.text(13, y(pct), pct, 8, GRAY, align="right")
        p.line(20, y(pct), x(24), y(pct), GRAY if pct == 5 else LINE, 0.55)
    for m in (0, 4, 8, 12, 16, 20, 24):
        p.mid(x(m), 147, m, 8, GRAY)
    p.mid(124, 163, "Unchanged requests before change, m", 8.3)
    for method, field, color in (
        ("loose", "R", RUST),
        ("coupled", "F", STEEL),
        ("coupled", "R", TEAL),
    ):
        pts = [(x(i), y(float(Fraction(v)) * 100)) for i, v in enumerate(data[method][field])]
        for left, right in pairwise(pts):
            p.line(*left, *right, color, 1.5)
        for xx, yy in pts:
            p.dot(xx, yy, color, 2.8)
    p.text(23, 53, "Separate 5% tests", 8.4, RUST, bold=True)
    p.text(23, 91, "Coupled", 8.4, TEAL, bold=True)
    p.text(23, 114, "Alarm only", 8.4, STEEL, bold=True)
    p.text(262, 30, "First alarm, t", 8.3, GRAY)
    for i, (lo, hi, co) in enumerate(((8, 16, MINT), (17, 24, SOFT))):
        xa = 361 + 80 * i
        p.box(xa, 23, 72, 70, co)
        p.mid(xa + 36, 32, f"{lo}–{hi}", 9.1, bold=True)
        row = data["coupled"]["choices"][lo - 8]
        for j, desc in enumerate(("One edit", "Two edits")):
            v = row["design"][j]
            p.mid(xa + 36, 50 + 15 * j, f"{v['k']} / {v['n']}", 9.1, bold=True)
            if not i:
                p.text(262, 50 + 15 * j, desc, 8.6)
        p.mid(xa + 36, 82, f"{100 * float(Fraction(row['r'])):.3f}%", 8.5)
    p.text(262, 82, "Largest tail", 8.6)
    p.text(262, 106, "Mean single-condition power at 80% support", 8.3, GRAY)
    for j, (code, label) in enumerate(
        (
            ("coupled", "Coupled"),
            ("constant", "Constant"),
            ("prefix", "Prefix"),
            ("uniform", "Full horizon"),
        )
    ):
        frac = float(Fraction(data[code]["mean_power"]))
        yy = 121 + 14 * j
        p.text(262, yy, label, 8.5, bold=not j)
        p.box(328, yy - 3.5, 143, 7, SOFT)
        p.box(328, yy - 3.5, 143 * frac, 7, TEAL if not j else STEEL)
        p.text(511, yy, f"{100 * frac:.1f}%", 8.6, align="right", bold=not j)
    p.save(out, "error-budget")


def carryover(out):
    from fractions import Fraction as F

    p = Plate(513, 195)
    item = read("carryover/proof")["13"]
    p.text(1, 7, "a   Why 11 votes can fail", 9.5, bold=True)
    p.text(221, 7, "b   Why 12 votes suffice", 9.5, bold=True)
    p.line(0, 17, 209, 17, NAVY, 0.75)
    p.line(220, 17, 512, 17, NAVY, 0.75)
    p.text(1, 30, "Even votes", 8.5, GRAY)
    p.text(208, 30, "Mass in units of 1/128", 8.2, GRAY, align="right")
    q = {(i, j): int(F(v) * 128) for i, j, v in item["minus_one"]["masses"]}
    assert sum(q.values()) == 128 and sum(v for (i, j), v in q.items() if i + j >= 11) == 10
    for j in range(7):
        y = 145 - j * 15.6
        p.text(11, y, j, 8.0, GRAY, align="right")
        for i in range(8):
            x = 29 + 23.2 * i
            n = q.get((i, j))
            late = i + j >= 11
            p.box(
                x - 11,
                y - 7,
                22,
                14,
                RUST if n and late else HONEY if late else MINT if n else SOFT,
            )
            if n:
                p.mid(x, y, n, 8.2, WHITE if late else NAVY, bold=True)
            if j == 0:
                p.mid(x, 163, i, 8.1, GRAY)
    p.mid(110, 179, "Odd votes", 8.4, GRAY)
    p.text(221, 30, "Bound on the false-report probability (%)", 8.5, GRAY)
    x0, x1 = 244, 504
    X = lambda x: x0 + (x1 - x0) * (float(x) - 0.5) / 6
    Y = lambda y: 145 - 18 * y
    for v in (0, 2, 4, 5):
        p.text(236, Y(v), v, 8.2, GRAY, align="right")
        p.line(
            x0, Y(v), x1, Y(v), RUST if v == 5 else LINE, 0.68, ls=(0, (3, 1.8)) if v == 5 else "-"
        )
    peak = max(F(w["bound"]) for w in item["intervals"])
    for interval in item["intervals"]:
        l, r = [X(F(interval[k])) for k in ("left", "right")]
        bound = F(interval["bound"])
        y = Y(100 * bound)
        p.box(l + 0.5, y, r - l - 1, Y(0) - y, TEAL if bound == peak else MINT, z=3)
        p.line(l + 0.25, y, r - 0.25, y, TEAL, 1.4, z=4)
        p.mid((l + r) / 2, 155, interval["split"], 8.3, NAVY, bold=True)
        if bound == peak:
            p.mid((l + r) / 2, y + 11, f"{float(bound) * 100:.2f}", 7.9, WHITE, bold=True)
    p.text(x1 - 1, Y(5) - 8, "5% limit", 8.4, RUST, bold=True, align="right")
    p.text(234, 155, "u", 8.7, NAVY, bold=True, align="right")
    for v in (0.5, 2, 3.5, 5, 6.5):
        p.line(X(v), 162, X(v), 166, GRAY, 0.5)
        p.mid(X(v), 173, v, 8.2, GRAY)
    p.line(x0, 162, x1, 162, GRAY, 0.6)
    p.mid((x0 + x1) / 2, 188, "Mean odd votes under the null", 8.6, GRAY)
    p.save(out, "carryover")


def db_history(out):
    p = Plate(513, 254)
    measurements = read("dbregress/study")["cases"]
    overview = read("dbregress/decisions")["cases"]
    labels = [
        "Join order",
        "ORDER BY LIMIT",
        "View coroutine",
        "JSON snippet",
        "Covering index",
        "FTS3",
        "Scalar subquery",
        "File size hint",
        "MIN / MAX",
        "Pushdown",
        "LEFT JOIN",
        "In-memory insert",
    ]
    assert [v["name"].split("-")[0] for v in measurements] == [
        "join",
        "orderby",
        "view",
        "json",
        "covering",
        "fts3",
        "scalar",
        "fcntl",
        "minmax",
        "pushdown",
        "leftjoin",
        "inmemory",
    ]
    x1 = 204
    x2 = 304
    x3 = 403
    p.text(1, 7, "Case", 8.6, GRAY, bold=True)
    for x, t in [
        (109, "Units"),
        (145, "Groups"),
        (180, "Alarm"),
        (252, "Confirmation"),
        (350, "Assessment"),
        (423, "Ratio"),
        (485, "Kept"),
    ]:
        p.mid(x, 7, t, 8.5, GRAY, bold=True)
    p.line(0, 17, 512, 17, NAVY, 0.68)
    for i, (label, v) in enumerate(zip(labels, measurements, strict=True)):
        y = 28 + 18.5 * i
        a = overview[v["name"]]
        if i % 2 == 0:
            p.box(0, y - 9, 512, 18, SOFT)
        p.text(2, y, label, 8.2, bold=v["issued"])
        p.mid(109, y, a["unit_count"], 8.4)
        p.mid(145, y, a["group_count"], 8.4)
        at = v["alarm"]["index"]
        p.mid(180, y, "–" if at is None else str(at - 22), 8.5)
        if a["nomination"] is None:
            p.text(x1 + 4, y, "No alarm" if at is None else "No proposal", 8.5, GRAY)
            continue
        chosen = a["versions"][str(a["nomination"])]
        confirm = v["confirmation"]
        assert len(confirm["rule"]["votes"][-1]) == 1
        for x, n, yes, k in [
            (x1, confirm["n"], confirm["rule"]["votes"][-1][0], confirm["cut"]),
            (x2, chosen["comparisons"], chosen["hits"][-1], 11),
        ]:
            tone = TEAL if yes >= k else RUST
            p.box(x, y - 3.1, 52, 6.2, LINE)
            p.box(x, y - 3.1, 52 * yes / n, 6.2, tone, z=2)
            p.line(x + 52 * k / n, y - 5.4, x + 52 * k / n, y + 5.4, NAVY, 0.96, z=4)
            p.text(x + 55, y, f"{yes}/{n}", 8.1, tone, bold=True)
        p.text(x3 + 43, y, f"{chosen['ratio'][0]:,.2f}", 8.5, align="right")
        p.mid(
            485,
            y,
            ("Yes" if a["noncomment_partial"] else "No") if a["supported"] else "–",
            8.6,
            STEEL if a.get("noncomment_partial") else GRAY,
            bold=a.get("noncomment_partial", False),
        )
    p.line(0, 242, 512, 242, LINE, 0.6)
    p.save(out, "db-history")


def self_updates(out):
    p = Plate(513, 212)
    p.text(1, 7, "a   From slow code to three fast paths", 9.5, bold=True)
    p.text(247, 7, "b   When only A and C are slow", 9.5, bold=True)
    p.line(0, 18, 232, 18, NAVY, 0.7)
    p.line(246, 18, 513, 18, NAVY, 0.7)
    cases = read("self/study")["wall"]["cases"]
    last = cases["7"]
    p.text(1, 32, "Fast paths", 8.2, GRAY)
    p.text(71, 32, "Median job (ms)", 8.2, GRAY)
    p.text(164, 32, "Hits in 20", 8.2, GRAY)

    def at(i):
        return 43 + 107 * (i & 1) + 38 * ((i >> 1) & 1), 185 - 86 * ((i >> 2) & 1) - 40 * (
            (i >> 1) & 1
        )

    for v in range(8):
        for bit in (1, 2, 4):
            if v & bit:
                continue
            p.line(
                *at(v),
                *at(v | bit),
                STEEL if bit != 2 else GRAY,
                0.9,
                ls="-" if bit != 2 else (0, (3, 2)),
            )
    names = ("–", "A", "B", "AB", "C", "AC", "BC", "ABC")
    for i, label in enumerate(names):
        x, y = at(i)
        val = round(last["median_job_ms"][str(i)])
        votes = last["assessment"][str(i)]["hits"][7] if i else 0
        c = TEAL if votes >= 11 else NAVY
        p.box(
            x - 35,
            y - 11,
            70,
            22,
            MINT if votes >= 11 else WHITE,
            edge=TEAL if votes >= 11 else LINE,
            r=2.5,
            z=4,
        )
        p.text(x - 31, y, label, 8, c, bold=True)
        p.text(x + 11, y, f"{val:,}", 8.2, c, align="right")
        p.text(x + 30, y, votes, 8.3, c, bold=True, align="right")
    with gzip.open(DATA / "self/requests.jsonl.gz", "rt") as f:
        held = [
            r
            for r in map(json.loads, f)
            if r["spec"]["transition"] == 5 and r["spec"]["phase"] == "assess"
        ]
    assert len(held) == 20
    p.text(247, 32, "Lagged analysis (ms)", 8.2, GRAY)
    x = lambda j: 280 + 11.45 * j
    y = lambda v: 176 - 0.427 * v
    for v in (0, 100, 200, 300):
        p.line(273, y(v), 506, y(v), LINE, 0.6)
        p.text(266, y(v), v, 8, GRAY, align="right")
    for k in (1, 5, 10, 15, 20):
        p.mid(x(k - 1), 187, k, 8, GRAY)
    p.mid(387, 202, "New requests in time order", 8.3)
    cap = cases["5"]["limits"][2] / 1e6
    p.line(273, y(cap), 506, y(cap), NAVY, 0.75, ls=(0, (3, 2)))
    for j, row in enumerate(held):
        t = {a["arm"]: a["observation"]["wall"][2] / 1e6 for a in row["values"]}
        p.line(x(j), y(t[1]), x(j), y(t[5]), GRAY, 0.72)
        p.dot(x(j), y(t[1]), RUST, 5.5, "o", WHITE, 0.45)
        p.dot(x(j), y(t[5]), TEAL, 5.4, "s", WHITE, 0.45)
    for start, txt, marker, c in ((368, "A", "o", RUST), (396, "AC", "s", TEAL)):
        p.dot(start, 32, c, 5.5, marker)
        p.text(start + 6, 32, txt, 8.3, c, bold=True)
    p.line(430, 32, 442, 32, NAVY, 0.7, ls=(0, (3, 2)))
    p.text(446, 32, f"Limit {cap:.0f}", 8.2)
    p.save(out, "self-updates")


def downstream(out):
    """New attempts on the two workloads nominating both source edits."""
    p = Plate(513, 210)
    trials = read("downstream/study")["packages"]
    with gzip.open(DATA / "downstream/launches.jsonl.gz", "rt") as f:
        obs = list(map(json.loads, f))
    assert len(obs) == 2624
    p.text(1, 7, "a   Installed test time (seconds)", 9.5, bold=True)
    p.text(305, 7, "b   Hits per 40 blocks", 9.5, bold=True)
    p.line(0, 18, 295, 18, NAVY, 0.75)
    p.line(305, 18, 513, 18, NAVY, 0.75)
    x = lambda i: 25 + (i - 0.5) * 264 / 320
    z = lambda m: 316 + (m + 0.5) * 185 / 8
    for m in range(2):
        p.mid(x(80 + m * 160), 30, ("Confirmation", "Assessment")[m], 8.3, GRAY)
    for j, (label, c, marker) in enumerate(
        (("P, total", TEAL, "o"), ("PV, all stages", RUST, "s"))
    ):
        p.dot(327 + 80 * j, 30, c, 5.6, marker)
        p.text(335 + 80 * j, 30, label, 8.6, c, bold=True)
    for row, name in enumerate(("flake8-import-order", "keyrings-alt")):
        values = [
            sum(r["result"]["ns"][:2]) / 1e9 for r in obs if r["spec"][-2:] == [name, "installed"]
        ]
        assert len(values) == 320 and max(values) < 2.7
        base = 101 + 76 * row
        y = lambda t, base=base: base - (t - 0.5) * 21
        h = lambda n, base=base: base - 1.79 * n
        p.text(1, base - 56, name, 8.6, bold=True)
        p.line(x(160.5), y(0.5), x(160.5), y(2.7), GRAY, 0.7, (0, (3, 2)))
        p.line(408.5, h(0), 408.5, h(26), GRAY, 0.7, (0, (3, 2)))
        for tick in (0.5, 1.5, 2.5):
            p.line(25, y(tick), 289, y(tick), LINE, 0.5)
            p.text(19, y(tick), tick, 7.5, GRAY, align="right")
        for tick in (0, 10, 20):
            p.line(316, h(tick), 501, h(tick), LINE, 0.6)
            p.text(311, h(tick), tick, 7.8, GRAY, align="right")
        for i, v in enumerate(values):
            p.dot(x(1 + i), y(v), STEEL, 1.8, "o")
        parts = trials[name]["phases"]
        bands = parts["confirm"]["chunks"] + parts["assess"]["chunks"]
        for m, b in enumerate(bands):
            first, last = m * 40, (m + 1) * 40
            med = np.median(values[first:last])
            p.line(x(first + 2), y(med), x(last - 1), y(med), NAVY, 1.5, z=7)
            a = b["hits"]["P"][0]
            both = b["hits"]["PV"][3]
            p.line(z(m) - 2.6, h(a), z(m) + 2.6, h(both), GRAY, 0.85)
            p.dot(z(m) - 2.6, h(a), TEAL, 5.5, "o", WHITE, 0.5)
            p.dot(z(m) + 2.6, h(both), RUST, 5.4, "s", WHITE, 0.5)
    for k in (1, 80, 160, 240, 320):
        p.mid(x(k), 188, k, 8, GRAY)
    for k in range(8):
        p.mid(z(k), 188, k + 1, 8, GRAY)
    p.mid(154, 202, "Block in time order", 8.3)
    p.mid(408, 202, "Group of 40", 8.3)
    p.save(out, "downstream")


def forks(out):
    """Conditional risk on the last 50 positions per fork in TT-MDE."""
    d = read("ttmde/study")["results"]
    with gzip.open(DATA / "ttmde/votes.json.gz", "rt") as f:
        r = json.load(f)["records"][75]
    assert r["bench"].endswith("CountTest.serial_lazy_jdk") and r["params"] == {
        "megamorphicWarmupLevel": "3"
    }
    votes = [int(h, 16) >> 50 for h in r["votes"]["all20"]]
    assert [h.bit_count() for h in votes] == [0, 0, 0, 50, 50]
    p = Plate(513, 165)
    p.text(1, 7, "a   One case at 20% saving", 9.5, bold=True)
    p.text(235, 7, "b   Null tables with risk above 5%", 9.5, bold=True)
    p.line(0, 18, 218, 18, NAVY, 0.75)
    p.line(235, 18, 513, 18, NAVY, 0.75)
    p.text(2, 30, "Fork", 8, GRAY)
    p.mid(118, 30, "Retained iteration", 8.5, GRAY)
    p.text(217, 30, "Hits", 8, GRAY, align="right")
    for i, h in enumerate(votes):
        y = 46 + 16 * i
        p.mid(11, y, i + 1, 8.6)
        for j in range(50):
            p.box(37 + 3 * j, y - 5.6, 2.65, 11.2, TEAL if (h >> j) & 1 else LINE)
        p.text(214, y, h.bit_count(), 8.4, align="right")
    for j in [0, 9, 19, 29, 39, 49]:
        p.mid(38.5 + 3 * j, 125, 51 + j, 8, GRAY)
    p.line(49, 94, 49 + 3 * 26, 94, WHITE, 1.6)
    for j in (49, 49 + 3 * 26):
        p.line(j, 90.5, j, 97.5, WHITE, 1.4)
    p.mid(108, 146, "A 26-position draw in fork 4", 8.55, bold=True)
    p.mid(108, 158, "26 hits, table fraction 100/250", 8.5)
    y = lambda n: 121 - n * 0.323
    for n in (0, 50, 100, 150, 200, 250):
        p.text(256, y(n), n, 8.1, GRAY, align="right")
        p.line(262, y(n), 510, y(n), LINE)
    for j, (gain, c, mark) in enumerate(((20, TEAL, "o"), (5, RUST, "s"))):
        frames = d[f"last{gain}"]["all"]["segments"]
        tables = frames["1"]["ordinary"]["null"]["cases"]
        p.dot(258 + 134 * j, 29, c, 5, mark)
        p.text(265 + 134 * j, 29, f"{gain}%  (N = {tables:,})", 8.65, c, bold=True)
        previous = None
        for i, b in enumerate((1, 2, 3, 4, 5, 6, 13, 26)):
            n = frames[str(b)]["ordinary"]["null"]["exceeds"]
            assert frames[str(b)]["chunk"]["null"]["exceeds"] == 0
            u = 270 + 32 * i + j * 4
            if previous:
                p.line(*previous, u, y(n), c, 1.3)
            p.dot(u, y(n), c, 5.7, mark, WHITE, 0.6)
            previous = (u, y(n))
            if i in (6, 7):
                p.text(u - 6, y(n) - 6, n, 8, c, bold=True, align="right")
            if not j:
                p.mid(u + 2, 134, b, 8.4, GRAY)
    p.mid(383, 151, "Consecutive positions per start", 8.7)
    p.save(out, "forks")


def guard_comparison(out):
    """Separate speed on the view from the number of fully protected requests."""
    panels = read("guarded/layout")["layouts"]
    p = Plate(513, 161)
    p.text(1, 8, "Declared key", 9.3, bold=True)
    p.mid(273, 8, "Time on the view, installed / edited", 9.3, bold=True)
    p.mid(481, 8, "Retain", 9.3, bold=True)
    p.line(0, 19, 513, 19, NAVY, 0.75)
    x = lambda v: 132 + np.log10(v / 0.5) * 90
    for j in (0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000):
        c = GRAY if j == 1 else LINE
        p.line(x(j), 34, x(j), 151, c, 0.9 if j == 1 else 0.45)
        p.mid(x(j), 27, j, 7.7, c if j == 1 else GRAY, bold=j == 1)
    for i, (name, label, note) in enumerate(
        [
            ("alias", "INTEGER", "Rowid alias"),
            ("index", "INT", "Unique index"),
            ("without", "INTEGER", "Without rowid"),
        ]
    ):
        y = 54 + 39 * i
        panel = panels[name]["time"]
        p.text(1, y - 7, label, 8.6, bold=True)
        p.text(1, y + 8, note, 8.5, GRAY)
        for m, (edit, legend, c, mark) in enumerate(
            [("guard", "G", TEAL, "o"), ("fixed", "Upstream", RUST, "s")]
        ):
            a = panel[edit]
            assert a["valid"] == len(a["ledger"]) == 20
            z = y + 7 * (2 * m - 1)
            p.text(123, z, legend, 8.25, c, align="right", bold=True)
            cases = sorted(a["ledger"], key=lambda r: r["token"])
            for j, row in enumerate(cases):
                assert 0.5 < row["ratio"] <= 1000
                p.dot(x(row["ratio"]), z + (j % 5 - 2) * 1.85, c, 4.25, mark, WHITE, 0.32)
            loc = x(a["ratio"])
            p.line(loc, z - 5.9, loc, z + 5.9, NAVY, 1.45, z=8)
            p.text(501, z, f"{a['retained']} / 20", 8.7, c, align="right", bold=True)
        p.line(0, y + 19, 513, y + 19, LINE, 0.55)
    p.save(out, "guard_comparison")


def order_panels(out):
    d = read("order-game/study")["mixed"]
    with gzip.open(DATA / "order-game/audit.jsonl.gz", "rt") as f:
        audit = {r["index"]: r["policies"] for r in map(json.loads, f)}
    p = Plate(513, 196)
    p.text(1, 7, "a   Four gains at the cutoff", 9.5, bold=True)
    p.text(270, 7, "b   Two lost decisions", 9.5, bold=True)
    p.line(0, 18, 258, 18, NAVY, 0.75)
    p.line(269, 18, 513, 18, NAVY, 0.75)
    p.text(1, 31, "ID", 8.4, GRAY)
    p.mid(109, 31, "Confirmation votes", 8.6, GRAY)
    p.mid(218, 31, "BSDS minima", 8.6, GRAY)
    for j, header in enumerate(("Pair", "One", "Miss", "Miss")):
        p.mid(51 + j * 38, 46, header, 8.25)
    for j in range(2):
        p.mid(199 + j * 39, 46, ("First", "Last")[j], 8.25)
    idx = sorted(d["average_minus"]["sum"]["bsds"]["gain"])
    assert len(idx) == 4 and not d["average_minus"]["sum"]["bsds"]["loss"]
    for i, setting in enumerate(idx):
        r = audit[setting]["rule"]
        assert len(r["votes"]) == 4 and min(r["votes"]) == 11
        assert r["columns"] == audit[setting]["switch"]["columns"]
        y = 65 + 22 * i
        p.text(1, y, setting, 8.9)
        for j, n in enumerate(r["votes"]):
            a = 51 + 38 * j
            p.box(a - 17, y - 9.7, 34, 19.4, TEAL if n == 11 else MINT)
            p.mid(a, y, n, 9.35, WHITE if n == 11 else NAVY, bold=n == 11)
        for j, order in enumerate(("first", "last")):
            p.mid(199 + 39 * j, y, min(r["assess"]["bsds"][order]["votes"]), 9.1)
    p.line(0, 150, 258, 150, LINE, 0.55)
    p.text(1, 164, "11 of 13", 9, TEAL, bold=True)
    p.text(49, 164, "Joint calculation passes", 8.75)
    p.text(1, 181, "12 of 13", 9, NAVY, bold=True)
    p.text(49, 181, "Adding the bounds requires one more", 8.55)
    p.text(269, 31, "Strategy", 8.4, GRAY)
    p.mid(378, 31, "Votes", 8.4, GRAY)
    p.mid(461, 31, "BSDS minima", 8.4, GRAY)
    x = lambda n: 408 + n * 0.47
    for n in [0, 101, 200]:
        p.mid(x(n), 46, n, 8.25)
        p.line(x(n), 54, x(n), 157, LINE if n != 101 else GRAY, 0.6, (0, (3, 2)))
    for i, (setting, other) in enumerate([(136, "fixed"), (156, "switch")]):
        for j, method in enumerate(["rule", other]):
            r = audit[setting][method]
            y = 65 + 55 * i + 22 * j
            lab = {"rule": "Rule", "fixed": "Fixed", "switch": "Switch"}[method]
            p.text(270, y, f"{setting}     {lab}", 8.8)
            c = TEAL if j else RUST
            w = min(r["votes"])
            p.mid(378, y, f"{w} / 13", 8.8, c, bold=True)
            h = r["assess"]["bsds"]
            m = [min(h[o]["votes"]) for o in ("first", "last")]
            p.line(x(m[0]), y - 3, x(m[1]), y + 3, c, 0.85)
            p.dot(x(m[0]), y - 3, c, 6, "o", WHITE, 0.55)
            p.dot(x(m[1]), y + 3, c, 6, "s", WHITE, 0.55)
    p.line(269, 104, 513, 104, LINE, 0.55)
    for i, (label, mark) in enumerate([("Installed first", "o"), ("Installed last", "s")]):
        p.dot(287 + i * 120, 178, GRAY, 5.9, mark)
        p.text(296 + i * 120, 178, label, 8.55)
    p.save(out, "order_panels")


def serial_budget(out):
    d = read("serial/proof")
    p = Plate(513, 153)
    p.text(1, 7, "a   How soon can a vote pattern trigger?", 9.25, bold=True)
    p.text(247, 7, "b   Worst charge by unchanged prefix", 9.25, bold=True)
    p.line(0, 18, 235, 18, NAVY, 0.75)
    p.line(247, 18, 513, 18, NAVY, 0.75)
    x = lambda f: 85 + 13.1 * f
    p.line(x(5), 35, x(5), 135, NAVY, 0.9, (0, (2, 2)), z=2)
    p.mid(x(5), 28, "5%", 8.25)
    for i, (name, title) in enumerate(
        [
            ("seven", "7 in a row"),
            ("nine_of_ten", "9 of 10"),
            ("eight", "8 in a row"),
            ("ten_of_eleven", "10 of 11"),
            ("serial", "Either"),
            ("two_gaps", "+ 11 of 13"),
        ]
    ):
        y = 42 + 17 * i
        a, b = d["alarm"][name]
        v = 100 * a / b
        c = RUST if v > 5 else TEAL
        p.text(1, y, title, 8.5, bold=i == 4)
        p.box(85, y - 4.5, x(v) - 85, 9, c)
        p.text(190, y, f"{v:.2f}%", 8.5, c, bold=i == 4)
    p.mid(112, 146, "Fair votes, first crossing within 24", 8.2)
    p.box(276, 25, 7, 7, STEEL)
    p.text(288, 28, "Early alarm", 8.4)
    p.box(373, 25, 7, 7, TEAL)
    p.text(385, 28, "Timing claim", 8.4)
    f = lambda m: 276 + 9.34 * m
    g = lambda q: 120 - 15.7 * q
    for i in range(6):
        p.line(266, g(i), 510, g(i), NAVY if i == 5 else LINE, 0.7, (0, (2, 2)) if i == 5 else "-")
        p.text(262, g(i), f"{i}%", 8.1, GRAY, align="right")
    for m, (a, b) in enumerate(d["risk_by_m"]):
        early = d["prefix_counts"][m]["0"] * 100 / (2**m)
        assert 0 <= early <= 100 * a / b
        boundary = g(early)
        p.box(f(m) - 3.55, boundary, 7.1, 120 - boundary, STEEL)
        p.box(f(m) - 3.55, g(100 * a / b), 7.1, boundary - g(100 * a / b), TEAL)
        if not m % 4:
            p.mid(f(m), 130, m, 8.2, GRAY)
    p.mid(387, 146, "Unchanged requests (m)", 8.5)
    p.save(out, "serial_budget")


def matched_native(out):
    d = read("serial-images/study")["mixed"]["procedures"]
    pts = []
    with gzip.open(DATA / "serial-images/decisions.jsonl.gz", "rt") as f:
        for rec in map(json.loads, f):
            a = rec["procedures"]["serial"]
            if not a["issued"]:
                continue
            sides = a["assessment"]["large"]["sides"]
            pts.append(tuple(min(s[key] for s in sides) for key in ("default_all", "default_job")))
    assert len(pts) == 49 and sum(yes > 50 for yes, _ in pts) == 45
    p = Plate(513, 181)
    for x, s in [(0, "a   Which two changes to try?"), (269, "b   Same repair on larger inputs")]:
        p.text(x + 1, 7, s, 9.4, bold=True)
        p.line(x, 18, x + 242, 18, NAVY, 0.75)
    p.text(1, 31, "Ranking", 8.5, GRAY)
    p.mid(148, 31, "Of 115 timely alarms", 8.4, GRAY)
    p.mid(234, 31, "Calls", 8.4, GRAY)
    for i, (which, label) in enumerate(
        (
            ("time", "Stage time"),
            ("excess", "Excess"),
            ("paired", "Paired gap"),
            ("top2", "Projection"),
        )
    ):
        r = d[which]
        kept = r["membership"]["all_in_top_two"]
        survived = r["two_sizes"]
        y = 48 + 24 * i
        p.text(1, y, label, 8.7, bold=i == 3)
        p.line(78, y, 208, y, LINE, 0.7)
        p.line(78, y, 78 + kept, y, STEEL, 1.7)
        p.dot(78 + kept, y, STEEL, 5.2, "s")
        p.text(83 + kept, y, kept, 8.1, STEEL)
        p.dot(78 + survived, y, TEAL, 6)
        p.text(
            72 + survived,
            y,
            survived,
            8.3,
            TEAL,
            bold=True,
            align="right",
            bbox={"facecolor": WHITE, "edgecolor": "none", "pad": 0.3},
        )
        p.mid(234, y, f"{r['cost']:,}", 8.5)
    for y, c, sh, label in [
        (147, STEEL, "s", "All reversed changes in the first two"),
        (168, TEAL, "o", "Supported at both image sizes"),
    ]:
        p.dot(5, y, c, 5.8, sh)
        p.text(14, y, label, 8.5)

    def height(c):
        return 135 - 0.91 * c

    x0 = 293
    p.box(x0, height(50), 218, 45.5, HONEY)
    for tick in (0, 25, 50, 75, 100):
        y = height(tick)
        p.text(287, y, tick, 8.1, GRAY, align="right")
        p.line(x0, y, 511, y, RUST if tick == 50 else LINE, 0.65, "--" if tick == 50 else "-")
    p.text(269, 31, "Lower hit count across the two orders (of 100)", 8.4, GRAY)
    for i, (all_, job) in enumerate(sorted(pts)):
        x = x0 + 4.4 * (i + 0.8)
        p.line(x, height(job), x, height(all_), GRAY, 0.78)
        p.dot(x, height(job), WHITE, 3.65, "s", STEEL, 0.8)
        p.dot(x, height(all_), TEAL if all_ > 50 else RUST, 3.95)
    p.text(381, height(13), "Four fail with stage limits", 8.1, RUST, bold=True)
    p.mid(403, 147, "49 reports, ordered by stage-constrained hits", 8.3)
    p.dot(284, 168, WHITE, 5, "s", STEEL, 0.9)
    p.text(292, 168, "Job only", 8.5)
    p.dot(365, 168, TEAL, 5.4)
    p.text(373, 168, "Job and all stages", 8.5)
    p.save(out, "matched_native")


def tar_hits(out):
    cases = {r["name"]: r for r in read("language/study")["cases"]}
    jobs = [
        ("scipy-2018-package", "SciPy 2018, members", 4),
        ("pandas-2018-package", "pandas 2018, members", 0),
        ("seaborn-2026-whole", "Seaborn 2026, whole", 6),
        ("seaborn-2026-chunks", "Seaborn 2026, chunks", 0),
    ]
    p = Plate(513, 108)
    p.text(1, 9, "Workload", 9, bold=True)
    for col, k in enumerate([1, 2, 4, 3, 5, 6, 7]):
        label = "".join(c for i, c in enumerate("ABC") if k & (1 << i))
        x = 121 + col * 56
        p.mid(x + 25, 9, label, 9, bold=True)
        for row, (name, title, selected) in enumerate(jobs):
            job = cases[name]
            assert bool(selected) == job["issued"]
            hits = job["assessment"][str(k)]["hits"][-1]
            y = 20 + row * 22
            if col == 0:
                p.text(1, y + 7.5, title, 8.8)
            p.box(x, y, 50, 15, SOFT)
            if hits:
                p.box(x, y, 50 * hits / 20, 15, MINT if hits > 10 else HONEY)
            p.line(x + 25, y + 1, x + 25, y + 14, LINE, 0.7)
            if k == selected:
                p.box(x, y, 50, 15, "none", edge=TEAL, lw=1.35)
            p.text(
                x + 45,
                y + 7.5,
                hits,
                8.6,
                TEAL if hits > 10 else GRAY,
                bold=hits > 10,
                align="right",
            )
    p.save(out, "tar_hits")


def offerings(out):
    p = Plate(513, 163)
    for i, (cohort, title) in enumerate(
        (("order-game", "(a)   Order trial"), ("serial-images", "(b)   Paired monitor"))
    ):
        left = 24 + 259 * i
        p.text(left - 19, 7, title, 9.3, bold=True)
        trial = read("order-range/" + cohort)
        rows = [x for x in trial["records"] if x.get("level")]
        current = next(r for r in trial["groups"].values() if r["all"]["cases"] == 120)["all"]

        def x(bp, left=left):
            return left + bp / 9

        def y(v):
            return 119 - 2.20 * v

        for a in (0, 10, 20, 30, 40):
            p.text(left - 5, y(a), a, 8.3, GRAY, align="right")
            p.line(left, y(a), x(2000), y(a), LINE, 0.6)
        for bp in (0, 500, 1000, 1500, 2000):
            p.mid(x(bp), 130, bp // 100 if bp else "0+", 8.2, GRAY)
        for name, c, ls in (("adaptive", TEAL, "-"), ("union", STEEL, "--")):
            ext = [
                min(
                    r["radii"][name],
                    min(q["joint"] if q["valid"] else -1 for q in r["held"]["bsds"]),
                )
                for r in rows
            ]
            cuts = [1] + [v + 1 for v in sorted(set(ext)) if 1 <= v < 2000] + [2000]
            if cuts[-2] == 2000:
                cuts.pop()
            counts = [sum(v >= cut for v in ext) for cut in cuts]
            p.ax.step(
                [x(t) for t in cuts], [y(a) for a in counts], where="post", color=c, lw=1.6, ls=ls
            )
            p.dot(x(500), y(sum(t >= 500 for t in ext)), c, 5, outline=WHITE)
            p.text(
                x(2000) - 1,
                y(counts[-1]) + (-8 if name == "adaptive" else 8),
                counts[-1],
                8.1,
                c,
                bold=True,
                align="right",
            )
        fixed = current["extra"]["full_fixed"]["bsds"]["five"]
        only = current["extra"]["only_five"]["bsds"]["five"]
        p.line(x(500), y(0), x(500), y(only), LINE, 0.65)
        p.dot(x(500), y(fixed), RUST, 5, "s", WHITE, 0.6)
        p.dot(x(500), y(only), RUST, 5.8, "^", WHITE, 0.6)
        p.text(x(1300), y(24), "Range", 8.5, TEAL, bold=True)
        p.text(x(1280), y(7), "Union", 8.5, STEEL, bold=True)
    p.mid(114, 152, "Radius in percentage points", 8.7, GRAY)
    p.dot(239, 152, RUST, 6, "s")
    p.text(247, 152, "Add a fixed question", 8.5)
    p.dot(374, 152, RUST, 6, "^")
    p.text(382, 152, "Ask that question alone", 8.5)
    p.save(out, "offerings")


def masking(out):
    """Exact distribution plots for CppPerf. No missing row keys are imputed."""
    d = read("cppperf/study")
    with gzip.open(DATA / "cppperf/clocks.jsonl.gz", "rt") as f:
        (row,) = [r for r in map(json.loads, f) if r["new"].startswith("5752c0bc")]
    (api,) = [r[2:] for r in row["tests"] if r[0] == "api"]
    p = Plate(513, 170)
    p.text(1, 9, "(a)   Removing a cache optimization", 9.5, bold=True)
    p.text(275, 9, "(b)   Commits with a majority overlap", 9.5, bold=True)
    p.line(1, 19, 251, 19, NAVY)
    p.line(275, 19, 512, 19, NAVY)
    p.mid(154, 33, "Time / optimized median", 8.2, GRAY)

    def scale(x):
        return 66 + 180 * (x - 0.6) / 1.4

    for x in [0.75, 1, 1.25, 1.5, 1.75, 2]:
        p.line(
            scale(x),
            46,
            scale(x),
            146,
            RUST if x == 1.5 else LINE,
            1 if x == 1.5 else 0.55,
            ls="--" if x == 1.5 else "-",
        )
        p.mid(scale(x), 157, f"{x:g}", 8, RUST if x == 1.5 else GRAY)
    for col, (name, group) in enumerate((("Suite", [t[1:] for t in row["suite"]]), ("api", api))):
        center = 68 + 54 * col
        p.text(1, center, name, 8.3, bold=True)
        for y, times, v, color in (
            (center - 11, group[1], "New", TEAL),
            (center + 11, group[0], "Old", RUST),
        ):
            vals = sorted(np.asarray(times) / np.median(group[1]))
            p.text(63, y, v, 8.3, color, align="right")
            for i, x in enumerate(vals):
                p.dot(scale(x), y + ((i * 7) % 11 - 5) * 1.48, color, 2.8, outline=WHITE, lw=0.18)
            p.line(
                scale(np.median(vals)), y - 8.2, scale(np.median(vals)), y + 8.2, NAVY, 1.25, z=7
            )
    p.text(275, 32, "Perturbation", 8.4, GRAY, bold=True)
    p.mid(409, 32, "Backout", 8.4, TEAL, bold=True)
    p.mid(481, 32, "Forward", 8.4, RUST, bold=True)
    for i, (k, label) in enumerate(
        [
            ("150_150", "As recorded"),
            ("clock", "Clocks ±5 ms"),
            ("omitted", "Missing readings"),
            ("both", "Both"),
        ]
    ):
        y = 55 + 26 * i
        p.text(275, y, label, 8.6, bold=i == 3)
        for x, key, c in ((377, "backout", TEAL), (451, "forward", RUST)):
            n = d[key]["masked"][k]["every"]
            p.box(x, y - 5, 43, 10, SOFT)
            p.box(x, y - 5, 43 * n / 15, 10, c)
            p.text(x + 60, y, n, 9, c, align="right", bold=True)
    p.line(275, 146, 512, 146, LINE)
    p.text(275, 158, "All 347 commits, including 13 without test records", 8.05, GRAY)
    p.save(out, "masking")


def quiet(out):
    ref = read("neutral/proof")
    fees = ref["charges"]["priority"]
    profiles = ref["scenarios"]["intermittent"]
    p = Plate(513, 166)
    labels = [("a", "Joint upper bound   (%)"), ("b", "Detected by this input   (%)")]
    for j, (part, title) in enumerate(labels):
        base = 264 * j
        p.text(base + 1, 10, "(" + part + ")", 9, TEAL, bold=True)
        p.text(base + 20, 10, title, 9, bold=True)
        x = base + 25
        p.mid(x + 108, 158, "Unchanged inputs" if not j else "Inputs since change", 8, GRAY)

        def scale(t, x=x):
            return x + 9 * t

        def height(q, j=j):
            return 129 - (q / 100 if j else (q - 3.7) / 1.8) * 90

        if not j:
            p.box(x, height(5.5), 216, height(5) - height(5.5), HONEY)
        for v in (0, 25, 50, 75, 100) if j else (4, 4.5, 5, 5.5):
            y = height(v)
            p.line(x, y, x + 216, y, RUST if v == 5 else LINE, 0.7, ls="--" if v == 5 else "-")
            p.text(x - 5, y, f"{v:g}", 7.3, RUST if v == 5 else GRAY, align="right")
        for t in range(0, 25, 4):
            p.mid(scale(t), 139, t, 7.3, GRAY)
        for n, k in enumerate(("immediate" if not j else "binary", "revised")):
            color = (RUST if not j else STEEL) if not n else TEAL
            start = x + (103 if n else 0)
            p.line(start, 25, start + 15, 25, color, 1.5)
            p.dot(start + 7.5, 25, color, 4 if not n else 3, "s" if not n else "o")
            p.text(start + 20, 25, k.capitalize(), 7.6, color, bold=True)
            if j:
                values = [0, *np.cumsum([100 * a / b for a, b in profiles[k]["first"]])]
            else:
                values = [100 * a / b for a, b in fees[k]["fees"]]
            for i, v in enumerate(values):
                if i:
                    p.line(
                        scale(i - 1),
                        height(values[i - 1]),
                        scale(i),
                        height(v),
                        color,
                        1.3,
                        z=3 + n * 2,
                    )
                p.dot(
                    scale(i),
                    height(v),
                    color,
                    4.1 if not n else 3.7,
                    "s" if not n else "o",
                    WHITE,
                    0.4,
                    z=4 + n * 2,
                )
            if j:
                v = values[12]
                p.text(
                    scale(12) + 6, height(v) - (8 if not n else -2), f"{v:.1f}", 8, color, bold=True
                )
            elif not n:
                p.text(scale(8) + 9, height(5.42), "5.315", 7.7, color, bold=True)
    p.line(254, 3, 254, 159)
    p.save(out, "quiet")


def rationale(out):
    """Each mark represents a literal timeout, never an observed duration."""
    cases = [
        ("curl", "c33174d4", ["Windows tests"]),
        ("flox", "7ae8ea1b", ["Integration test", "Integration test"]),
        ("cocotb", "eb1e9236", ["Windows build", "Windows tests", "Linux tests"]),
    ]
    data = {}
    with gzip.open(DATA / "workflow-history/transitions.jsonl.gz", "rt") as f:
        for r in map(json.loads, f):
            if r["strict"]:
                data.setdefault(r["commit"][:8], []).append(r)
    p = Plate(513, 165)
    p.text(1, 9, "Project", 9.0, bold=True)
    p.text(69, 9, "Step", 9.0, bold=True)
    p.mid(190, 9, "Before", 9.0, bold=True)
    p.mid(233, 9, "After", 9.0, bold=True)

    def anchor(t):
        return 271 + 1.9 * t

    for t in (0, 30, 60, 90, 120):
        x = anchor(t)
        p.mid(x, 10, f"{t}m" if t == 120 else t, 8.2, GRAY)
        p.line(x, 20, x, 161, LINE, 0.6, ":")
    p.line(0, 19, 512, 19, NAVY, 0.8)
    i = 0
    for repo, key, labels in cases:
        if i:
            p.line(0, 21 + 23.7 * i, 511, 21 + 23.7 * i, LINE, 0.63)
        p.text(1, 33 + 23.7 * i, repo, 9.5, bold=True)
        rows = [
            (o["outer"], v)
            for o in sorted(data[key], key=lambda s: s["outer"])
            for v in o["strict"]
        ]
        for label, (job, (_, kind, old, new, _)) in zip(labels, rows, strict=True):
            y = 33 + 23.7 * i
            p.text(69, y, label, 8.9)
            p.mid(190, y, "—" if old is None else old, 9, GRAY)
            p.mid(233, y, "—" if new is None else new, 9.3, TEAL if new else GRAY, bold=True)
            p.line(anchor(0), y, anchor(job), y, LINE, 2)
            p.line(anchor(job), y - 6, anchor(job), y + 6, NAVY, 1.9)
            if job != 120:
                p.text(anchor(job) + 6, y, job, 8.2, NAVY, bold=True)
            if old is not None:
                p.dot(anchor(old), y - 2.7, WHITE, 6.5, "o", STEEL, lw=1.3)
            if new is not None:
                p.dot(anchor(new), y + 2.7 if old is not None else y, TEAL, 6.6, "D")
            assert kind in ("add", "remove", "increase")
            i += 1
    assert i == 6
    p.save(out, "rationale")


def package_limits(out):
    """Nested filters are displayed as counts, separately for each orientation."""
    stats = read("serial-packages/audit")
    ordered = ["tomli-w", "node-semver", "pathvalidate"]
    assert {k for k, r in stats.items() if r["confirmation"] and r["confirmation"]["pass"]} == set(
        ordered
    )
    p = Plate(513, 155)
    p.text(1, 9, "Package", 9.2, bold=True)
    p.mid(107, 9, "Control", 9.2, bold=True)
    headings = [
        (145, "Saving", "saving"),
        (271, "+ Job limit", "job"),
        (397, "+ Both stages", "both"),
    ]
    for x, heading, _ in headings:
        p.mid(x + 51, 9, heading, 9.3, bold=True)
        for i in (0, 11, 20):
            p.mid(x + i * 4.5, 25, i, 8.1, NAVY if i == 11 else GRAY, bold=i == 11)
            p.line(
                x + i * 4.5,
                33,
                x + i * 4.5,
                151,
                NAVY if i == 11 else LINE,
                0.85 if i == 11 else 0.55,
                ls="--" if i == 11 else "-",
            )
    p.line(0, 17, 511, 17, NAVY, 0.85)
    for i, name in enumerate(ordered):
        y = 45 + i * 39.8
        p.text(1, y + 8.7, name, 9, bold=True)
        if i:
            p.line(0, y - 11, 511, y - 11, LINE, 0.6)
        rows = stats[name]["assessment"]
        for j, order in enumerate(["First", "Last"]):
            line_y = y + j * 17.4
            p.mid(107, line_y, order, 8.6, GRAY)
            row = rows[j]
            assert row["n"] == 20 and row["cutoff"] == 11 and stats[name]["choices"] == [1] * 4
            for x, _, k in headings:
                n = row["arms"]["1"]["counts"][k]
                color = TEAL if n >= 11 else RUST
                xx = x + 4.5 * n
                p.line(x, line_y, xx, line_y, color, 2.0)
                p.dot(xx, line_y, color, 6, "o" if n >= 11 else "s")
                p.mid(x + 105, line_y, n, 8.5, color, bold=True)
    p.save(out, "package-limits")


def fresh_signs(out):
    """A real post hoc delay example and two complete release funnels."""
    with gzip.open(DATA / "neutral-images/decisions.jsonl.gz", "rt") as f:
        rows = list(map(json.loads, f))
    (item,) = [s for s in rows if s["spec"]["index"] == 89 and s["spec"]["load"] == "mixed_sizes"]
    p = Plate(513, 211)
    p.text(0, 7, "a   A mixed stream", 9.5, bold=True)
    p.text(119, 7, "10 unchanged jobs", 8.8, GRAY)
    s = item["spec"]
    assert s["m"] == 10 and item["immediate"] == 23
    assert (
        not item["procedures"]["binary"]["signal"] and item["procedures"]["revised"]["signal"] == 24
    )
    assert item["procedures"]["revised"]["policy"] == [2, 3] * 4

    def point(t):
        return 86 + (t - 1) * 17.8

    p.line(point(10.5), 2, point(10.5), 83, RUST, 1.0, ls="--")
    p.text(point(11) - 5, 7, "New release", 9, RUST, bold=True)
    p.text(point(23), 7, "Cross   Act", 8.6, TEAL, bold=True, align="center")
    for i, label in enumerate(["Request", "Input", "Pressure", "Run of +"]):
        p.text(1, 24 + 16 * i, label, 8.7, GRAY)
    run = 0
    for t, v in enumerate(item["timing"], 1):
        x = point(t)
        p.mid(x, 24, t, 8.5, TEAL if t >= 23 else GRAY, bold=t >= 23)
        small = t in s["small"]
        size = 4.8 if small else 9
        p.box(x - size / 2, 40 - size / 2, size, size, GRAY if small else NAVY)
        col = {-1: RUST, 0: GRAY, 1: TEAL}[v]
        p.mid(x, 56, {-1: "−", 0: "·", 1: "+"}[v], 11, col, bold=True)
        if v < 0:
            run = 0
        if v > 0:
            run += 1
        if run:
            if run >= 8:
                p.box(x - 7, 65, 14, 14, MINT, r=1.4)
            p.mid(x, 72, run, 9, TEAL if v else GRAY, bold=v == 1)
    p.line(0, 86, 512, 86, NAVY, 0.75)
    study = read("neutral-images/study")
    names = [("binary", "Binary"), ("revised", "Revised"), ("run", "Eight"), ("known", "Known")]
    for j, (key, title) in enumerate(
        [("full", "b   Full size"), ("mixed_sizes", "c   Mixed sizes")]
    ):
        left = 263 * j
        p.text(left, 100, title, 9.5, bold=True)
        for i, (method, name) in enumerate(names):
            x = left + 83 + 47 * i
            col = TEAL if method == "revised" else NAVY
            p.mid(x, 115, name, 8.9, col, bold=True)
            r = study[key]["mixed"]["procedures"][method]
            for u, (lab, count) in enumerate(
                [
                    ("Timely", r["timely"]),
                    ("Proposed", r["nominated"]),
                    ("Issued", r["issued"]),
                    ("BSDS500", r["tests"]["bsds"]["both"]),
                    ("Both sets", r["two_sizes"]),
                ]
            ):
                y = 134 + u * 17
                if not i:
                    p.text(left + 1, y, lab, 8.9)
                p.box(x - 21, y - 5.5, 42 * count / 120, 11, MINT if method == "revised" else SOFT)
                p.mid(x, y, count, 9, col, bold=method == "revised")
        p.line(left, 123, left + 248, 123, LINE, 0.6)
    p.save(out, "fresh-signs")


def batch_yield(out):
    """Different denominators for finite laws and physical later-order checks."""
    from fractions import Fraction

    p = Plate(513, 192)
    intervals = read("batch/intervals")["strata"]
    panels = read("batch/images")
    p.text(0, 8, "a   Per-release test across 4,096 trials", 9.8, bold=True)
    p.text(259, 8, "b   Held / issued in 120 image mixtures", 9.8, bold=True)
    p.line(247, 1, 247, 190, LINE, 0.6)
    p.text(0, 27, "Mean false fraction (%)", 9, GRAY)
    p.mid(207, 27, "E[true]", 9, GRAY)
    x0 = 70
    for v in range(0, 21, 5):
        x = x0 + v * 5
        p.mid(x, 47, v, 8.4, TEAL if v == 5 else GRAY, bold=v == 5)
        p.line(
            x,
            55,
            x,
            188,
            TEAL if v == 5 else LINE,
            0.85 if v == 5 else 0.55,
            ls="--" if v == 5 else "-",
        )
    for j, (name, label) in enumerate(
        [
            ("equal2", "Counts / 2"),
            ("equal3", "Counts / 3"),
            ("normalized2", "Cost / 2"),
            ("normalized3", "Cost / 3"),
        ]
    ):
        y = 70 + 33 * j
        doc = intervals[name]["point"]["enclosures"]

        def midpt(k, doc=doc):
            l, h = map(Fraction, doc[k])
            assert h - l < Fraction(1, 10**14)
            return float((l + h) / 2)

        val = midpt("false_fraction") * 100
        x = x0 + val * 5
        p.text(0, y, label, 8.6, bold=True)
        p.line(x0, y, x, y, RUST, 1.5)
        p.dot(x, y, RUST, 5)
        p.mid(x, y - 9, f"{val:.1f}", 8.7, RUST, bold=True)
        p.mid(207, y, f"{midpt('true'):.2f}", 9.2, bold=True)
    p.text(259, 27, "At each selected endpoint on BSDS500", 9, GRAY)
    for j, (panel, title) in enumerate(
        [
            ("previous", "Earlier"),
            ("full/binary", "Full"),
            ("mixed_sizes/binary", "Mix"),
            ("mixed_sizes/revised", "Mix + signs"),
        ]
    ):
        x = 340 + 47 * j
        p.mid(x, 47, title, 8.25, GRAY, bold=True)
        for i, (key, label) in enumerate(
            [
                ("point", "Per release"),
                ("bonferroni", "Bonferroni"),
                ("harmonic", "Harmonic"),
                ("strongest", "Strongest"),
                ("filled", "Filled"),
            ]
        ):
            y = 69 + i * 26.8
            if j == 0:
                p.text(259, y, label, 8.55, TEAL if key == "filled" else NAVY, bold=key == "filled")
            d = panels[panel]["2001"][key]["totals"]
            a, b = d["exact"]["bsds"], d["issued"]
            p.mid(
                x, y - 2, f"{a} / {b}", 8.7, TEAL if key == "filled" else NAVY, bold=key == "filled"
            )
            p.line(x - 18, y + 7, x + 18, y + 7, LINE, 0.65)
            p.line(x - 18, y + 7, x - 18 + 36 * b / 60, y + 7, RUST, 2.7)
            p.line(
                x - 18,
                y + 7,
                x - 18 + 36 * a / 60,
                y + 7,
                TEAL if key == "filled" else NAVY,
                2.7,
                z=3,
            )
    p.line(0, 36, 237, 36, LINE, 0.6)
    p.line(259, 36, 512, 36, LINE, 0.6)
    p.line(259, 55, 512, 55, NAVY, 0.7)
    p.save(out, "batch-yield")


def balance_limit(out):
    """Analytical ceiling on simultaneous success and every observed endpoint."""
    from fractions import Fraction

    p = Plate(513, 173)
    p.text(0, 8, "a   Both single edits meet the job limits", 9.5, bold=True)
    p.text(263, 8, "b   All 24 two-deadline cases", 9.5, bold=True)
    p.line(253, 1, 253, 171, LINE, 0.65)
    p.text(1, 26, "H / R", 9, GRAY)
    for j, label in enumerate(("Nominal", "Five points")):
        x = 81 + 76 * j
        color = (NAVY, TEAL)[j]
        p.line(x, 26, x + 14, 26, color, 1.6, ls="--" if j else "-")
        p.text(x + 18, 26, label, 8.6, color, bold=True)

    def left(x):
        return 28 + (x - 1.10) * 149

    def height(y):
        return 139 - 112 * (y - 0.40)

    for v in (0.4, 0.6, 0.8, 1, 1.2):
        p.text(21, height(v), f"{v:.1f}", 8.25, GRAY, align="right")
        p.line(
            27, height(v), left(2.5), height(v), RUST if v == 1 else LINE, 0.85 if v == 1 else 0.5
        )
    for x in (1.25, 1.50, 1.75, 2, 2.25, 2.50):
        p.mid(left(x), 149, f"{x:.2f}", 8.25, GRAY)
    p.mid(131, 166, "Installed time / reference", 8.7, GRAY)
    for j in (0, 1):
        a = Fraction(4 + j, 20)
        c = Fraction(30 - j, 20)
        top = c / (1 - a)
        h = top * (1 - 2 * a)
        x0, x1, x2 = map(left, (1.1, float(top), 2.5))
        y0, y1, y2 = map(height, (float(1 - 2 * a) * 1.1, float(h), float(2 * c) - 2.5))
        color = (NAVY, TEAL)[j]
        ls = "--" if j else "-"
        p.line(x0, y0, x1, y1, color, 1.4, ls=ls)
        p.line(x1, y1, x2, y2, color, 1.4, ls=ls)
        p.dot(x1, y1, WHITE, 4.9, outline=color, lw=1)
        p.mid(x1, y1 + (-10 if j == 0 else 16), f"{float(h):.3f}", 8.7, color, bold=True)
    p.text(31, height(1) - 8, "Exact return", 8.3, RUST, bold=True)
    p.line(28, height(1), 28, height(0.4), LINE, 0.5)
    with gzip.open(DATA / "balance/cases.jsonl.gz", "rt") as f:
        cases = [u for u in map(json.loads, f) if u.get("pairs")]
    assert len(cases) == 24 and sum(u["radius"] >= 500 for u in cases) == 15
    p.dot(271, 26, TEAL, 5.3)
    p.text(278, 26, "Held at endpoint", 8.5, TEAL, bold=True)
    p.dot(388, 26, RUST, 5, "s")
    p.text(395, 26, "Fell short there", 8.5, RUST, bold=True)
    x = 289
    for v in (0, 5, 10, 15):
        y = 139 - v * 6
        p.text(278, y, v, 8.25, GRAY, align="right")
        p.line(
            284,
            y,
            512,
            y,
            NAVY if v == 5 else LINE,
            0.75 if v == 5 else 0.55,
            ls="--" if v == 5 else "-",
        )
    x = 289
    for name, expected in (("First", 5), ("Repeat", 10), ("1", 1), ("Images", 8)):
        label = {"discovery": "First", "original": "Repeat", "one": "1"}
        group = [u for u in cases if label.get(u["prior"]["series"], "Images") == name]
        assert len(group) == expected
        start = x
        for u in sorted(group, key=lambda r: r["radius"]):
            width = u["radius"]
            kept = "held" in u["panels"][str(width)]
            y = 139 - width * 0.06
            p.line(x, 139, x, y, LINE, 1.15)
            p.dot(x, y, TEAL if kept else RUST, 5.2, "o" if kept else "s")
            x += 8.62
        p.mid((start + x - 8.62) * 0.5, 150, name, 8.45, NAVY, bold=True)
        x += 6
    p.mid(398, 166, "Reported radius (percentage points)", 8.7, GRAY)
    p.save(out, "balance-limit")


def flag_replay(out):
    """Average the exact stopping distributions, weighting each program equally."""
    from fractions import Fraction

    data = read("flag-runs/study")
    archive = read("flag-runs/input")["programs"]
    with gzip.open(DATA / "flag-runs/paths.json.gz", "rt") as f:
        counts = json.load(f)["counts"]
    assert len(counts) == 600

    def sample(program, policy, h=12):
        row = counts[f"first/{policy}/{h}/{program}"]
        total = sum(row)
        return (
            Fraction(sum(row[1 : h + 1]), total),
            Fraction(sum(row[h + 1 :]), total),
            Fraction(row[0], total),
        )

    p = Plate(513, 176)
    p.line(274, 1, 274, 173, LINE, 0.7)
    p.text(0, 9, "a   First stop across six programs", 9.6, bold=True)
    p.text(284, 9, "b   Timely alarms by program", 9.6, bold=True)
    fills = (RUST, TEAL, LINE)
    for u, c, label in zip((0, 62, 132), fills, ("Early", "Timely", "Silent"), strict=True):
        p.box(u, 22, 11, 7, c)
        p.text(u + 15, 25.5, label, 8.5, GRAY)
    p.text(266, 25.5, "Timely", 8.4, GRAY, align="right")
    names = (
        ("first", "First flag"),
        ("two", "Two flags"),
        ("paired_shape", "8 or 10/11"),
        ("joint", "Greedy"),
        ("minimax", "Minimax"),
        ("band19", "Band 19"),
    )
    for j, (policy, label) in enumerate(names):
        y = 44 + 19 * j
        means = [
            sum(v) / len(archive) for v in zip(*(sample(k, policy) for k in archive), strict=True)
        ]
        assert (
            sum(means) == 1
            and abs(float(means[1]) - data["means"]["first"][policy]["12"]["timely"]) < 1e-8
        )
        p.text(0, y, label, 8.6)
        x = 58
        for v, c in zip(means, fills, strict=True):
            dx = 174 * float(v)
            p.box(x, y - 5.3, dx, 10.6, c)
            x += dx
        p.text(266, y, f"{float(means[1]) * 100:.1f}", 8.7, TEAL, bold=True, align="right")
    for x, label in ((58, "0"), (145, "50"), (232, "100%")):
        p.line(x, 149, x, 153, GRAY, 0.65)
        p.mid(x, 163, label, 8.4, GRAY)
    p.line(58, 149, 232, 149, GRAY, 0.65)

    legend = (
        (289, "joint", "Greedy", NAVY, "s"),
        (359, "minimax", "Minimax", TEAL, "o"),
        (438, "band19", "Band 19", RUST, "^"),
    )
    for u, _, name, c, marker in legend:
        p.dot(u, 25.5, c, 5.3, marker)
        p.text(u + 7, 25.5, name, 8.5, c, bold=True)

    def xx(v):
        return 342 + 155 * float(v)

    for j in range(5):
        x = xx(j / 4)
        p.line(x, 34, x, 149, LINE, 0.65)
        p.mid(x, 163, str(25 * j) + ("%" if j == 4 else ""), 8.4, GRAY)
    labels = {
        "curl": "cURL",
        "openssl": "OpenSSL",
        "sqlite": "SQLite",
        "zstd": "Zstandard",
        "jq": "jq",
        "ffmpeg": "FFmpeg",
    }
    order = sorted(archive, key=lambda k: sample(k, "joint")[1], reverse=True)
    for j, program in enumerate(order):
        y = 44 + j * 19
        p.text(284, y, labels[program], 8.6)
        for dy, (_, key, _, color, marker) in zip((-4.4, 0, 4.4), legend, strict=True):
            x = xx(sample(program, key)[1])
            p.dot(x, y + dy, color, 5.0, marker, outline=WHITE, lw=0.35)
    p.save(out, "flag-replay")


def local_votes(out):
    """Joint job-hit and stage-miss counts in approvals and their reassessments."""
    from collections import Counter

    panels = [[], []]
    with gzip.open(DATA / "locality/cases.jsonl.gz", "rt") as fh:
        for x in map(json.loads, fh):
            if x.get("radius", -1) < 0:
                continue
            a = x["audit"]["0"]
            panels[0].append(a["decision"])
            if "held" in a:
                panels[1].append(a["held"])
    assert list(map(len, panels)) == [269, 256]
    p = Plate(513, 166)
    p.text(1, 8, "How many job hits also miss the stage deadline?", 9.7, bold=True)
    p.text(511, 8, "Counts of stage–rule pairs", 8.7, GRAY, align="right")
    x0 = 136
    dx = 26
    for j in range(15):
        p.mid(x0 + j * dx, 26, str(j) if j < 14 else "≥14", 8.7, GRAY)
    for i, items in enumerate(panels):
        rows = (Counter(), Counter())
        k = 7 if not i else 2
        for entry in items:
            s = entry["screen"]
            assert s["threshold"] == k
            for j in range(len(s["singles"][0]["late"])):
                count = max((t["late"][j] for t in s["singles"] if t["active"]), default=0)
                rows[s["required"] >> j & 1][min(14, count)] += 1
        if not i:
            assert [sum(t.values()) for t in rows] == [593, 236]
        else:
            assert sum(v for j, v in rows[0].items() if j >= k) == 42
        y = 48 + 64 * i
        p.text(1, y - 3, ("Confirm", "Later")[i], 9, bold=True)
        p.text(1, y + 12, ("10 of 13", "Majority")[i], 8.6, GRAY)
        p.line(1, y - 14, 512, y - 14, LINE, 0.65)
        for it, t in enumerate(rows):
            color = (STEEL, TEAL)[it]
            p.text(62, y + it * 22, ("Unneeded", "Essential")[it], 8.4, color, bold=True)
            for j in range(15):
                v = t[j]
                yy = y + it * 22
                x = x0 + j * dx
                e = color if j < k or it else RUST
                p.box(
                    x - 11.6,
                    yy - 9.5,
                    23.2,
                    19,
                    SOFT if not v else (HONEY if e == RUST else MINT if it else "#E1E9F1"),
                    r=1,
                )
                if v:
                    p.mid(x, yy, v, 9, e, bold=True)
                else:
                    p.mid(x, yy, "·", 9, GRAY)
        xi = x0 + (k - 0.5) * dx
        p.line(xi, y - 11, xi, y + 35, NAVY, 1.25)
        p.line(xi, y + 35, xi + 46, y + 35, NAVY, 0.85)
        p.text(xi + 50, y + 35, f"At least {k}", 8.25, NAVY, bold=True)
    p.save(out, "local-votes")


def copy_columns(out):
    """Clock-by-order comparison in the upstream copy benchmark."""
    data = {r["name"]: r for r in read("copy-phases/study")["conditions"]}
    col = (STEEL, TEAL, NAVY)
    p = Plate(513, 198)
    p.text(1, 8, "Driver and flags", 9.2, bold=True)
    p.text(112, 8, "Internal saving (%)", 9.2, bold=True)
    for i, action in enumerate(("S", "L", "SL")):
        y = 8
        p.dot(229 + 32 * i, y, col[i], 5, ("s", "o", "^")[i])
        p.text(235 + 32 * i, y, action, 8.6, col[i], bold=True)
    p.mid(374, 8, "All stages", 9.2, bold=True)
    p.mid(467, 8, "Full launch", 9.2, bold=True)
    for x in (374, 467):
        for k, label in enumerate(("S", "L", "SL")):
            p.mid(x + (k - 1) * 29, 25, label, 8.55, col[k], bold=True)

    def xp(v):
        return 108 + (v + 12) * 2.09

    rows = ("debug/stock", "debug/checked", "opt/stock", "opt/checked")
    for j, key in enumerate(rows):
        if j % 2 == 0:
            p.box(0, 33 + 40 * j, 511, 40, SOFT)
    for v in (0, 20, 40, 60, 80):
        x = xp(v)
        p.mid(x, 25, v, 8.5, RUST if v == 20 else GRAY)
        p.line(x, 33, x, 193, RUST if v == 20 else LINE, 0.7, ls="--" if v == 20 else "-")
    for j, key in enumerate(rows):
        c = data[key]
        y = 53 + 40 * j
        name = ("Debug", "Debug", "−O2", "−O2")[j]
        p.text(2, y - 7, name, 8.9, bold=True)
        p.text(2, y + 7, key.split("/")[-1], 8.6, GRAY)
        for side in (0, 1):
            t = c["clock"]["orders"][side]["by_arm"]
            yy = y + 8.5 * (2 * side - 1)
            p.text(96, yy, ("First", "Last")[side], 8.4, GRAY, align="right")
            for k, action in enumerate(("S", "L", "SL")):
                x = xp(100 * t[action]["median_saving"])
                p.dot(x, yy + (k - 1) * 4.2, col[k], 4.1, ("s", "o", "^")[k])
                votes = c["assessment"][side]["hits"][action][-1]
                for pos, n in ((374, votes), (467, t[action]["elapsed_job"])):
                    p.mid(pos + (k - 1) * 29, yy, n, 8.8, col[k], bold=n >= 11)
    p.line(326, 2, 326, 193, LINE)
    p.line(420, 2, 420, 193, LINE)
    p.line(0, 33, 511, 33, NAVY, 0.75)
    p.line(0, 193, 511, 193, NAVY, 0.75)
    p.save(out, "copy-columns")


def flag_stages(out):
    """First-exhausted stage on all native mixtures, including silence."""
    s = read("flag-images/study")["mixed"]
    p = Plate(513, 180)
    colors = (RUST, "#becbd3", "#8da4bb", STEEL, TEAL)
    for label, x, c in zip(
        ("Early", "Silent", "No proposal", "Rejected", "Supported"),
        (1, 75, 157, 267, 380),
        colors,
        strict=True,
    ):
        p.box(x, 2, 11, 10, c)
        p.text(x + 16, 7, label, 9, c if c in (RUST, STEEL, TEAL) else NAVY, bold=True)
    p.text(1, 28, "Alarm rule", 9, bold=True)
    for x, j in ((382, "Early"), (419, "Lag"), (459, "Kept"), (498, "±5")):
        p.mid(x, 28, j, 9, bold=True)
    start, unit = 117, 1.93
    for v in (0, 30, 60, 90, 120):
        x = start + v * unit
        p.mid(x, 28, v, 8.65, GRAY)
        p.line(x, 35, x, 174, LINE, 0.56, z=0)
    keys = ("joint", "minimax", "band19", "late", "unpriced", "simple", "filtered", "clock_band19")
    labels = (
        "Low count first",
        "Minimax",
        "Floor 19",
        "Floor 24",
        "No price",
        "Two high flags",
        "Paired, filtered",
        "Chronological 19",
    )
    for i, (k, label) in enumerate(zip(keys, labels, strict=True)):
        r = s["procedures"][k]
        y = 44 + i * 17 + 4 * (i >= 4) + 4 * (i == 7)
        if i in (4, 7):
            p.line(0, y - 10, 512, y - 10, LINE, 0.65)
        p.text(1, y, label, 8.85, TEAL if i == 2 else NAVY, bold=i == 2)
        held = r["tests"]["bsds"]["both"]
        parts = (
            r["early"],
            r["silent"],
            r["timely"] - r["nominated"],
            r["nominated"] - r["issued"],
            held,
        )
        assert sum(parts) == s["n"] == 120
        at = start
        for count, c in zip(parts, colors, strict=True):
            if not count:
                continue
            w = count * unit
            p.box(at, y - 6, w - 0.45, 12, c)
            if w > 19:
                p.mid(
                    at + w / 2 - 0.25,
                    y,
                    count,
                    8.1,
                    WHITE if c in (STEEL, TEAL, RUST) else NAVY,
                    bold=c == TEAL,
                )
            at += w
        for x, v in (
            (382, r["early"]),
            (419, f"{r['median_lag']:g}"),
            (459, held),
            (498, r["five"]),
        ):
            p.mid(
                x,
                y,
                v,
                8.9,
                TEAL if x == 459 else RUST if x == 382 and v else NAVY,
                bold=x == 459 or i == 2,
            )
    p.save(out, "flag-stages")


def sql_crossings(out):
    """Necessary bound and the 28 paired index settings at all six profiles."""
    p = Plate(513, 176)
    p.text(1, 7, "a   Both edits can hit alone", 9.45, bold=True)
    p.text(174, 7, "b   Simultaneous job hits in 13 requests at 500 bp", 9.45, bold=True)
    x = lambda v: 24 + 67 * (v - 1)
    y = lambda s: 149 - 81 * s
    for val in (0, 0.5, 1, 1.5):
        p.line(x(1), y(val), x(2.9), y(val), LINE, 0.6)
        p.text(19, y(val), f"{val:g}", 8.5, RUST if val == 1 else GRAY, align="right")
    for val in (1, 1.5, 2, 2.5):
        p.line(x(val), y(0), x(val), y(1.5), LINE, 0.6)
        p.mid(x(val), 159, f"{val:g}", 8.5, GRAY)
    p.text(5, 21, "H / R", 8.45, bold=True)
    p.mid(89, 170, "Installed time  I / R", 8.45, bold=True)
    apex = 29 / 15
    p.ax.fill([x(1), x(apex), x(2.9), x(1)], [y(0.5), y(29 / 30), y(0), y(0)], color=MINT, zorder=0)
    p.line(x(1), y(0.5), x(apex), y(29 / 30), TEAL, 1.5, "--")
    p.line(x(apex), y(29 / 30), x(2.9), y(0), TEAL, 1.5)
    p.line(x(1), y(1), x(2.9), y(1), RUST, 1.05)
    p.dot(x(apex), y(29 / 30), WHITE, 4, "o", TEAL, 1)
    p.mid(90, 44, "Pair at reference", 8.4, RUST, bold=True)
    p.mid(90, 55, "with equal, additive gains", 7.7, RUST)
    p.mid(76, 112, "Both job", 8.4, TEAL, bold=True)
    p.mid(76, 123, "tests pass", 8.4, TEAL, bold=True)
    p.line(x(1), y(0), x(2.9), y(0), GRAY, 0.9)
    p.line(x(1), y(0), x(1), y(1.5), GRAY, 0.9)
    p.line(163, 19, 163, 168, LINE, 0.7)
    cells = {}
    with gzip.open(DATA / "balance-sql" / "audit.jsonl.gz", "rt") as f:
        for doc in map(json.loads, f):
            s = doc["spec"]
            if s["control"]:
                continue
            q = doc["wall"]
            r = q["alternatives"].get("boundary", {})
            cells[s["bonus"], s["skew"], s["pair"]] = (
                q["known"]["500"]["jobs"],
                r.get("crossing_map") and r["kept_five"],
            )
    assert len(cells) == 168

    def style(count):
        return (
            SOFT
            if count == 0
            else "#cedce4"
            if count < 3
            else "#90aec0"
            if count < 7
            else STEEL
            if count < 10
            else TEAL
        )

    p.text(175, 26, "Skew", 8.7, bold=True)
    p.mid(354, 26, "Index pair in schema order", 8.65, GRAY)
    p.mid(500, 26, "Total", 8.55, bold=True)
    for i in range(2):
        p.text(174, 41 + i * 60, ("No third gain", "Target gain of 30%")[i], 8.7, bold=True)
        for j, z in enumerate((0, 25, -25)):
            cy = 55 + 14 * j + i * 60
            p.text(175, cy, ("0", "+.25", "−.25")[j], 8.4, bold=not j)
            tot = 0
            for col in range(28):
                cx = 210 + 9.81 * col
                count, kept = cells[30 * i, z, col]
                tot += count
                p.box(cx - 4.4, cy - 6, 8.8, 12, style(count))
                if kept:
                    p.dot(cx, cy, WHITE, 4.7, "D")
            p.mid(500, cy, tot, 8.7, bold=not j)
    for k, label in enumerate(("0", "1–2", "3–6", "7–9", "10–13")):
        at = 175 + k * 46
        p.box(at, 158, 9, 10, style([0, 1, 3, 7, 10][k]))
        p.text(at + 13, 163, label, 8.15)
    p.box(418, 157, 10, 12, TEAL)
    p.dot(423, 163, WHITE, 4.7, "D")
    p.text(432, 163, "Rule supported", 8.15, TEAL, bold=True)
    p.save(out, "sql-crossings")


def make(out, *, plots=True):
    if plots:
        font()
        lookup(out)
        matching(out)
        timeline(out)
        budget(out)
        interleave(out)
        gates(out)
        owners(out)
        proj(out)
        mongo(out)
        fedora(out)
        scales(out)
        headroom(out)
        early_stops(out)
        error_budget(out)
        carryover(out)
        db_history(out)
        self_updates(out)
        downstream(out)
        forks(out)
        guard_comparison(out)
        order_panels(out)
        serial_budget(out)
        matched_native(out)
        tar_hits(out)
        offerings(out)
        masking(out)
        quiet(out)
        rationale(out)
        package_limits(out)
        fresh_signs(out)
        batch_yield(out)
        balance_limit(out)
        flag_replay(out)
        local_votes(out)
        copy_columns(out)
        flag_stages(out)
        sql_crossings(out)


if __name__ == "__main__":
    make(HERE / "build")
