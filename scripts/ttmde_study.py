"""Exact risks for random starts into frozen HWO throughput comparisons."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter, defaultdict
from fractions import Fraction
from math import comb
from pathlib import Path

import ttmde_data as data

from kernsight import starts as s

LENGTHS = (1, 2, 3, 4, 5, 6, 13, 26)
SETTINGS = ("last20", "last5", "all20", "all5", "rotated20", "rotated5")
SAMPLES = 26
ALPHA = Fraction(1, 20)


def attain(sizes, policy, need):
    """Run the maximizing conditional policy forward over its distribution of deficits."""
    law = {need: Fraction(1)}
    for size, choices in zip(sizes, policy, strict=True):
        new = Counter()
        for rest, mass in law.items():
            i, j, p = choices[rest]
            if not (0 <= i <= j <= size and 0 <= p <= 1 and 2 * (p * i + (1 - p) * j) == size):
                raise ValueError("Conditional count distribution violates the marginal constraint")
            new[max(rest - i, 0)] += mass * p
            new[max(rest - j, 0)] += mass * (1 - p)
        law = new
    if sum(law.values()) != 1:
        raise ValueError("Lost probability")
    return law.get(0, Fraction(0))


def design(n, b):
    sizes = s.chunks(n, b)
    tails, policy = s.certificate(sizes)
    k = s.critical(sizes)
    if (k is None) != (len(sizes) < 5):
        raise ValueError("Unanimity test inconsistent with the number of starts")
    checks = [k, k - 1] if k is not None else [n]
    for j in checks:
        if attain(sizes, policy, j) != tails[j]:
            raise ValueError("Wrong conditional-count optimum")
    if b == 1 and any(
        v != Fraction(sum(comb(n, r) for r in range(i, n + 1)), 2**n) for i, v in enumerate(tails)
    ):
        raise ValueError("Singles do not reduce to the binomial tail")
    return {"k": k, "sizes": list(sizes), "tail": [str(t) for t in tails]}


def unpack(row, setting):
    if setting not in SETTINGS:
        raise ValueError("Unknown setting")
    label = setting.replace("last", "all")
    width = 50 if setting.startswith("rotated") else 100
    offset = 50 if setting.startswith("last") else 0
    codes = row["votes"][label]
    if len(codes) != 5 or not all(
        len(v) == (width + 3) // 4 and 0 <= int(v, 16) < 1 << width for v in codes
    ):
        raise ValueError("Truncated or oversized vote table")
    return tuple(
        tuple((x >> i) & 1 for i in range(offset, width)) for x in (int(v, 16) for v in codes)
    )


def schedule(roster, designs):
    length = len(roster) * len(roster[0])
    yes = sum(map(sum, roster))
    hist = {}
    values = {}
    for b in LENGTHS:
        model = designs[str(b)]
        parts = model["sizes"]
        for size in set(parts) - hist.keys():
            h = s.histogram(roster, size)
            if sum(h) != length or sum(i * x for i, x in enumerate(h)) != size * yes:
                raise ValueError("Changed marginal probability")
            hist[size] = h
        probabilities = s.distribution(hist[m] for m in parts)
        denominator = length ** len(parts)
        if len(probabilities) != SAMPLES + 1 or sum(probabilities) != denominator:
            raise ValueError("Missing start configurations")
        entries = {}
        for label, k in (("ordinary", 18), ("parity", 21), ("chunk", model["k"])):
            returned = sum(probabilities[k:]) if k is not None else 0
            if (
                2 * yes <= length
                and (label == "chunk" or (b <= 2 and label == "parity"))
                and 20 * returned > denominator
            ):
                raise ValueError("Bound exceeded on fixed roster")
            entries[label] = returned
        values[str(b)] = entries
    return {"yes": yes, "n": length, "returns": values}


def mean(value, denominator):
    return float(Fraction(value, denominator)) if denominator else None


def aggregate(cases):
    votes = Counter()
    overlap = Counter()
    starts = defaultdict(list)
    for r, obs in cases:
        status = "positive" if 2 * obs["yes"] > obs["n"] else "null"
        overlap[f"{status}_{'alert' if r['published'] else 'no_alert'}"] += 1
        votes[(r["mutant"], status)] += 1
        for b, entries in obs["returns"].items():
            for label, v in entries.items():
                starts[b, label, status].append((r["mutant"], v))
    if len({obs["n"] for _, obs in cases}) != 1:
        raise ValueError("Cannot aggregate tables of different sizes")
    n = cases[0][1]["n"]
    summary = {
        "cases": len(cases),
        "positions": n,
        "mutants": len({m for m, _ in votes}),
        "overlap": dict(overlap),
        "segments": {},
    }
    for (b, method, status), group in starts.items():
        D = n ** len(s.chunks(SAMPLES, int(b)))
        totals = Counter()
        high = Counter()
        for mutant, value in group:
            totals[mutant] += value
            if 20 * value > D:
                high[mutant] += 1
        avg = sum(Fraction(total, votes[m, status] * D) for m, total in totals.items()) / len(
            totals
        )
        stats = {
            "cases": len(group),
            "mutants": len(totals),
            "mean": mean(sum(totals.values()), len(group) * D),
            "mean_mutant": float(avg),
            "maximum": mean(max(v for _, v in group), D),
        }
        if status == "null":
            stats.update(exceeds=sum(high.values()), mutants_exceed=len(high))
        summary["segments"].setdefault(b, {}).setdefault(method, {})[status] = stats
    return summary


def analyze(folder):
    meta = json.loads((folder / "input.json").read_text())
    raw = json.loads(gzip.decompress((folder / "votes.json.gz").read_bytes()))
    records = raw["records"]
    if (
        meta["archive"] != data.SHA
        or len(records) != meta["n"]
        or len({(r["pair"], r["index"]) for r in records}) != len(records)
    ):
        raise ValueError("Wrong source records")
    models = {str(n): {str(b): design(n, b) for b in LENGTHS if b <= n} for n in (13, 16, 26)}
    summary = {}
    cases = {}
    for setting in SETTINGS:
        calculated = [schedule(unpack(r, setting), models["26"]) for r in records]
        cells = list(zip(records, calculated, strict=True))
        cases[setting] = calculated
        summary[setting] = {"all": aggregate(cells)}
        for project in data.PROJECTS:
            summary[setting][project] = aggregate(
                [(r, a) for r, a in cells if r["project"] == project]
            )
        group = summary[setting]["all"]
        print(
            setting,
            group["overlap"],
            [group["segments"][str(b)]["ordinary"]["null"]["exceeds"] for b in LENGTHS],
            flush=True,
        )
    return {"models": models, "results": summary}, cases


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/ttmde"))
    cli.add_argument("--verify", action="store_true")
    opts = cli.parse_args()
    summary, cases = analyze(opts.out)
    path = opts.out / "study.json"
    risks = opts.out / "paths.json.gz"
    if opts.verify:
        if summary != json.loads(path.read_text()) or cases != json.loads(
            gzip.decompress(risks.read_bytes())
        ):
            raise ValueError("Changed vote analysis or exact probabilities")
    else:
        path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
        risks.write_bytes(
            gzip.compress(
                json.dumps(cases, sort_keys=True, separators=(",", ":")).encode(),
                compresslevel=5,
                mtime=0,
            )
        )


if __name__ == "__main__":
    main()
