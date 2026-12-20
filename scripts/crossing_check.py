"""Independent recount of every conjunctive two-edit decision in Supplement S75.

Use only the Python standard library. Inputs are the four observed versions
on each ticket for a frozen rule, with confirmation and later assessment.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import itertools
import json
from collections import Counter
from fractions import Fraction
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / "results/balance/crossings.jsonl.gz"


def read(path=SOURCE):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return list(map(json.loads, f))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def tolerances(row, scale, action):
    """Largest integer bp of a hit on each of the eight sets, allowing negative bp."""
    x = row["times"][str(action)]
    start = sum(row["times"]["0"])
    current = sum(x)
    total = sum(scale)
    upper = (8_000 * start - 10_000 * current - 1) // start
    job = min(upper, (15_000 * total - 10_000 * current) // total)
    # Using floor of the full slack also works for non-integer reference medians.
    caps = [(15_000 * a - 10_000 * b) // a for a, b in zip(scale, x, strict=True)]
    return [
        min([job] + [cap for j, cap in enumerate(caps) if mask & (1 << j)]) for mask in range(8)
    ]


def analyze(case, phase):
    first = phase == "confirm"
    data = case[phase]
    n = len(data)
    k = case["k"] if first else n // 2 + 1
    choices = case["choices"]
    ab = choices[7]
    singles = sorted({a for a in choices if a != ab})
    require(
        len(singles) == 2
        and len(choices) == 8
        and all(a.bit_count() == 1 for a in singles)
        and singles[0] | singles[1] == ab,
        "Not a two-edit policy",
    )
    arms = sorted(set(choices))
    require(all(case["guard"][str(a)] for a in arms), "Guard failure")
    require(n == 13 and k == 10 if first else n in (20, 100, 200), "Unexpected sample")
    require(len({r["id"] for r in data}) == n, "Repeated ticket")
    scale = [Fraction(a) * 2 / 3 for a in case["limits"]]
    require(len(scale) == 3 and min(scale) > 0, "Missing limits")
    rows = []
    for row in data:
        require(sorted(row["order"]) == [0, *arms], "Missing timing")
        for a in (0, *arms):
            v = row["times"][str(a)]
            require(
                len(v) == 3 and all(type(i) is int and i > 0 for i in v) and row["valid"][str(a)],
                "Invalid output or duration",
            )
        rows.append({a: tolerances(row, scale, a) for a in arms})

    def radius(j, arm):
        clauses = [sorted((r[arm][j] for r in rows), reverse=True)[k - 1]]
        if arm == ab:
            for b in singles:
                # A miss at the easier corner -r means slack < -r.
                clauses.append(sorted((-r[b][j] - 1 for r in rows), reverse=True)[k - 1])
        return min(clauses)

    evidence = [{a: radius(j, a) for a in arms} for j in range(8)]
    endpoint = min(2000, min(evidence[j][a] for j, a in enumerate(choices)))
    if first:
        require(endpoint == case["endpoint"], "Stored radius disagrees")
    forces = [
        (i, j)
        for i, j in itertools.combinations(range(3), 2)
        if choices[1 << i] != ab and choices[1 << j] != ab and choices[(1 << i) | (1 << j)] == ab
    ]
    require(bool(forces) and endpoint >= 0, "Missing supported crossing")
    i, j = forces[0]
    a, b = choices[1 << i], choices[1 << j]
    require({a, b} == set(singles), "The choices must differ")
    durations = []
    total = sum(scale)
    for t, item in zip(rows, data, strict=True):
        x, y, z, w = [sum(item["times"][str(m)]) for m in (0, a, b, ab)]
        u = abs(y - z)
        e = y + z - x - w
        joint = min(t[a][0], t[b][0])
        four = min(
            t[a][1 << i],
            t[b][1 << j],
            -t[a][(1 << i) | (1 << j)] - 1,
            -t[b][(1 << i) | (1 << j)] - 1,
        )
        five = min(four, t[ab][(1 << i) | (1 << j)])
        require(five <= four <= joint, "Bad witness ordering")
        for r in {0, 396, 397, 500, endpoint, case["endpoint"], 2000}:
            h = w + e + u
            g, c = Fraction(2000 + r, 10000), Fraction(15000 - r, 10000)
            require(
                (h < (1 - 2 * g) * x and h <= 2 * c * total - x) == (joint >= r),
                "Job identity disagrees",
            )
            if joint >= r:
                require(h * (1 - g) < total * c * (1 - 2 * g), "Necessary condition violated")
        durations.append(
            {
                "ticket": item["id"],
                "I": x,
                "A": y,
                "B": z,
                "W": w,
                "reference": str(total),
                "residual": e,
                "imbalance": u,
                "jobs_bp": joint,
                "four_bp": four,
                "five_bp": five,
            }
        )
    for nterms, key in ((2, "jobs_bp"), (4, "four_bp"), (5, "five_bp")):
        require(
            sum(w[key] >= endpoint for w in durations) >= nterms * k - (nterms - 1) * n,
            "Intersection bound failed",
        )
    return {"endpoint": endpoint, "times": durations, "evidence": evidence, "trigger": [i, j, a, b]}


def switches(case, x, y):
    ab = case["choices"][7]
    best = 8
    for a in set(case["choices"]):
        for i in range(3):
            loss = 0
            for j in range(8):
                action = ab if j & (1 << i) else a
                loss += min(x["evidence"][j][action], y["evidence"][j][action]) < 0
            best = min(best, loss)
    return best


def export(rows, out):
    with out.open("x", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def run(records, *, csv_file=None):
    stats = Counter()
    rows = []
    names = set()
    print("Series            ID     Issued bp     Held bp   Five-point job hits")
    for case in records:
        name = case["series"]
        idx = case["index"]
        require((name, idx) not in names, "Repeated case")
        names.add((name, idx))
        x, y = (analyze(case, p) for p in ("confirm", "assess"))
        require(switches(case, x, y) == 2, "Best individual switch changed")
        level = x["endpoint"]
        held = y["endpoint"]
        stats["confirmed"] += 1
        stats["held_endpoint"] += held >= level
        count = None
        if level >= 500:
            stats["at_500"] += 1
            stats["held_500"] += held >= 500
            both = [r for r in x["times"] if r["jobs_bp"] >= 500]
            count = len(both)
            stats["joint_500"] += count
            stats["fast_500"] += sum(r["W"] < Fraction(r["reference"]) for r in both)
        for panel, e in (("confirm", x), ("assess", y)):
            for row in e["times"]:
                rows.append(
                    {
                        "series": name,
                        "index": idx,
                        "panel": panel,
                        "issued_bp": level,
                        "supported_through_bp": min(level, held),
                        **row,
                    }
                )
        print(
            f"{name:<13s} {idx:>6} {level:>12} {min(level, held):>11} {count if count is not None else '-':>17}"
        )
    require(
        stats
        == Counter(
            confirmed=24, held_endpoint=20, at_500=15, held_500=14, joint_500=167, fast_500=167
        ),
        "Different crossing totals",
    )
    require(len(rows) == 1832, "Changed ticket count")
    if csv_file:
        export(rows, csv_file)
    print("Verified", len(rows), "matched tickets.", dict(stats))
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path)
    args = parser.parse_args()
    run(read(), csv_file=args.csv)
