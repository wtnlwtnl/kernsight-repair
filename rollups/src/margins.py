"""Can every PR be challenged by a larger reading on a key it missed?

Keep the service flags, target keys, and denominators fixed throughout.
See context/MARGINS.md for the time-stamped extension and its limitations.
"""

from __future__ import annotations

import argparse
from itertools import combinations
from pathlib import Path
from statistics import mean
from typing import NamedTuple

import cycles
from bounds import union_masks
from records import ARCHIVE, ARM, DIMS, ROOT, Reader, check, rows
from score import write

# None means the originally recorded classifications alone. Zero requires a strict increase.
CUTS = (None, 0, 10, 20, 50, 100)
VIEWS = ("original", "architecture", "cycles", "later")


class Key(NamedTuple):
    cell: int
    benchmark: str
    other: int | None
    definite: frozenset[int]  # indices matching on all required platforms
    possible: frozenset[int]  # indices matching on any required platform
    counts: tuple[tuple[int, ...], ...]  # indexed first by roster position, then by measure


def clears(a, b, bp):
    """Ordered as challenger and candidate, with the candidate as denominator."""
    return all(x > y and 10000 * (x - y) >= bp * y for x, y in zip(a, b, strict=True))


def rivals(key, bp):
    """For each candidate missing this key, the first qualifying challenger or None."""
    eligible = sorted(key.definite)
    return tuple(
        None
        if j in key.possible
        else next((i for i in eligible if bp is None or clears(key.counts[i], base, bp)), None)
        for j, base in enumerate(key.counts)
    )


def cover(masks, names, n):
    """A shortest list of keys excluding all candidates. Prefer a cross-benchmark pair."""
    all_members = (1 << n) - 1
    available = sorted(k for k, v in masks.items() if v)
    if union_masks(masks.values()) != all_members:
        return ()
    for k in available:
        if masks[k] == all_members:
            return (k,)
    single_name = None
    for a, b in combinations(available, 2):
        if masks[a] | masks[b] == all_members:
            if names[a] != names[b]:
                return (a, b)
            single_name = single_name or (a, b)
    if single_name:
        return single_name
    # Fallback for examples requiring three or more keys. A DP state stores
    # only the best prefix for an already eliminated set of members.
    sets = {0: ()}
    for k in available:
        for prior, seq in list(sets.items()):
            merged = prior | masks[k]
            option = seq + (k,)
            if merged not in sets or (len(option), option) < (len(sets[merged]), sets[merged]):
                sets[merged] = option
    return sets[all_members]


def input_tables(e, keys, counters):
    """Build the three views on exactly aligned observations."""
    dims = [d for d in DIMS if d != "target"]

    def identity(k):
        return tuple(e.cells[k][d] for d in dims)

    other = e.common(e.flags(ARM))
    arm = {identity(h): h for h in other}
    check(len(arm) == len(other), "ambiguous arm key")
    columns = [counters[e.pr, v.number] for v in e.meta]
    out = {v: [] for v in VIEWS[:-1]}
    for k in keys:
        x = [e.observed(j, k) for j in range(len(e.meta))]
        hit = frozenset(i for i, r in enumerate(x) if r.hit())
        name = e.cells[k]["benchmark"]
        out["original"].append(Key(k, name, None, hit, hit, tuple((a.b,) for a in x)))
        h = arm.get(identity(k))
        if h is not None:
            y = [e.observed(j, h) for j in range(len(e.meta))]
            on_arm = frozenset(i for i, r in enumerate(y) if r.hit())
            values = tuple((a.b, b.b) for a, b in zip(x, y, strict=True))
            out["architecture"].append(Key(k, name, h, hit & on_arm, hit | on_arm, values))
        c = counters[e.pr, e.pr][k]
        check(
            all(k in r and r[k].a == c.a for r in columns),
            "missing or incompatible cycle measurement",
        )
        values = tuple((a.b, row[k].b) for a, row in zip(x, columns, strict=True))
        out["cycles"].append(Key(k, name, k, hit, hit, values))
    return out


def later(e, keys):
    for k in keys:
        vals = [e.observed(j, k) for j in range(len(e.meta))]
        hits = frozenset(j for j, v in enumerate(vals) if v.hit())
        yield Key(k, e.cells[k]["benchmark"], None, hits, hits, tuple((a.b,) for a in vals))


def assess(event, view, roster, keys, expected):
    panels, proofs = [], []
    by_id = {x.cell: x for x in keys}
    names = {k: r.benchmark for k, r in by_id.items()}
    n = len(roster)
    check(len(by_id) == len(keys) > 0 and n == len(set(roster)) > 0, "panel")
    prev = None
    for cut in CUTS:
        choices = {k: rivals(v, cut) for k, v in by_id.items()}
        masks = {
            k: sum(1 << j for j, i in enumerate(seq) if i is not None) for k, seq in choices.items()
        }
        misses = [sum((v >> j) & 1 for v in masks.values()) for j in range(n)]
        if prev is None:
            check((len(keys), min(misses)) == expected, "no-margin check")
        else:
            check(all(v & ~prev[k] == 0 for k, v in masks.items()), "nested masks")
        prev = masks
        core = cover(masks, names, n)
        check(bool(core) == (min(misses) > 0) and len(core) != 1, "impossible witness")
        best = misses.index(min(misses))
        common = dict(
            event=event,
            view=view,
            rule="flags" if cut is None else ("strict" if not cut else str(cut)),
        )
        panels.append(
            dict(
                **common,
                keys=len(keys),
                members=n,
                minimum=min(misses),
                fraction=min(misses) / len(keys),
                candidate=roster[best],
                ties=misses.count(min(misses)),
                exhibit=len(core),
                cells=" ".join(map(str, core)),
                names=len({names[k] for k in core}),
            )
        )
        if not core:
            continue
        for j, m in enumerate(roster):
            k = next(k for k in core if choices[k][j] is not None)
            row = by_id[k]
            i = choices[k][j]
            a, b = row.counts[i], row.counts[j]
            proofs.append(
                dict(
                    **common,
                    candidate=m,
                    misses=misses[j],
                    cell=k,
                    benchmark=row.benchmark,
                    other_cell=row.other,
                    challenger=roster[i],
                    value=b[0],
                    challenger_value=a[0],
                    aux_value=b[1] if len(b) == 2 else "",
                    aux_challenger=a[1] if len(a) == 2 else "",
                    gap_bp=min(10000 * (x - y) / y for x, y in zip(a, b, strict=True)),
                )
            )
    return panels, proofs


def calculate(results):
    reader = Reader(ARCHIVE)
    meta, counters = cycles.load(ROOT / "cycles")
    refs = {
        (r["mode"], int(r["event"])): (int(r["d"]), int(r["min_gain"]))
        for r in rows(results / "agreement.csv")
        if r["mode"] == "architecture"
    }
    for r in rows(results / "cohort.csv"):
        if int(r["complete"]) and int(r["d"]):
            for key in ("original", "cycles"):
                refs[key, int(r["event"])] = (int(r["d"]), int(r["gain_low"]))
    for r in rows(ROOT / "later/results/panels.csv"):
        if int(r["complete"]) and int(r["d"]):
            refs["later", int(r["event"])] = (int(r["d"]), int(r["gain_min"]))
    panels, proofs = [], []
    for main, source in ((True, reader), (False, Reader(ROOT / "later/archive"))):
        for e in source.cohort():
            keys = e.flags()
            if not keys or len(e.common(keys)) != len(keys):
                continue
            if main:
                for i in [e.pr] + [m.number for m in e.meta]:
                    idx = e.pr, i
                    check(
                        all(meta[idx][h] == reader.variants[idx][h] for h in ("base", "version")),
                        "cycle revision",
                    )
                views = input_tables(e, keys, counters)
            else:
                views = {"later": list(later(e, keys))}
            for view, targets in views.items():
                if not targets:
                    continue
                result, witness = assess(
                    e.pr, view, [v.number for v in e.meta], targets, refs.pop((view, e.pr))
                )
                panels.extend(result)
                proofs.extend(witness)
    check(not refs, "missing panel")
    stats = []
    for v in VIEWS:
        for cut in CUTS:
            rule = "flags" if cut is None else ("strict" if not cut else str(cut))
            group = [p for p in panels if p["view"] == v and p["rule"] == rule]
            positive = [p for p in group if p["minimum"] > 0]
            stats.append(
                dict(
                    view=v,
                    rule=rule,
                    n=len(group),
                    keys=sum(p["keys"] for p in group),
                    positive=len(positive),
                    mean=mean(p["fraction"] for p in group),
                    count=sum(p["minimum"] for p in group),
                    two=sum(p["exhibit"] == 2 for p in positive),
                    distinct=sum(p["exhibit"] == p["names"] == 2 for p in positive),
                    largest=max((p["exhibit"] for p in positive), default=0),
                )
            )
    # Secondary check prompted by equal totals under two different rules.
    overlap = []
    sensitivity = list(rows(results / "signals.csv"))
    for cut in (10, 20, 50):
        filtered = [r for r in sensitivity if r["domain"] == "bp" + str(cut)]
        direct = [r for r in panels if r["view"] == "original" and r["rule"] == str(cut)]
        first = {int(r["event"]) for r in filtered if int(r["gain"])}
        second = {r["event"] for r in direct if r["minimum"]}
        overlap.append(
            dict(
                bp=cut,
                floor_denominator=len(filtered),
                fixed_denominator=len(direct),
                floor=len(first),
                pairwise=len(second),
                shared=len(first & second),
                floor_only=" ".join(map(str, sorted(first - second))),
                pairwise_only=" ".join(map(str, sorted(second - first))),
            )
        )
    return dict(margins=panels, margin_examples=proofs, margin_summary=stats, margin_overlap=overlap)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=ROOT / "results")
    out = p.parse_args().out
    for name, data in calculate(ROOT / "results").items():
        write(out / (name + ".csv"), data)
        print(name, len(data))
