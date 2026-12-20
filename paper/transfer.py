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


if __name__ == "__main__":
    make(HERE / "build")
