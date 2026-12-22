"""Compare identities, not just numbers, on three four-member rollups.

One unit is (rollup, configuration) for the first panel and
(rollup, configuration, PR) for the other two. The third panel
requires both the local rollup and the single addition to pass.
"""

import argparse
from collections import defaultdict
from itertools import product
from pathlib import Path

from records import ROOT, check, rows
from score import write

BASE = ROOT / "replication/bridge/results"
EVENTS = {162859: 14, 164224: 4, 166613: 4}
ORIGINS = ("service", "ci", "build")


def read(folder):
    items = {}
    for n, size in EVENTS.items():
        group = defaultdict(dict)
        for q in rows(folder / f"{n}-effects.csv"):
            k, role = int(q["cell"]), q["role"]
            check(int(q["event"]) == n and role not in group[k], "duplicate contrast")
            group[k][role] = q
        check(len(group) == size, "alert count")
        for k, versions in group.items():
            check(set(versions) == set("wabcd"), "incomplete comparison")
            check(len({v["aligned"] for v in versions.values()}) == 1, "command classification")
            check(versions["w"]["service_cutoff"] == "1", "unexpected service classification")
            items[n, k] = versions
    return items


def overlaps(sets):
    ref, ci, built = (sets[x] for x in ORIGINS)
    return dict(
        service=len(ref),
        ci=len(ci),
        build=len(built),
        overlap=len(ci & built),
        both_retain=len(ref & ci & built),
        neither_retains=len(ref - ci - built),
        ci_retains=len(ci & ref),
        build_retains=len(built & ref),
        ci_new=len(ci - ref),
        build_new=len(built - ref),
        shared_new=len((ci & built) - ref),
    )


def summarize(items):
    for rule, unit in product(("cutoff", "positive", "20bp"), ("rollup", "addition", "joint")):
        roles = "w" if unit == "rollup" else "abcd"
        sets = {x: set() for x in ORIGINS}
        # Retention always refers to the actual service flag even when
        # the two local methods use an explicitly different threshold.
        for (event, cell), versions in items.items():
            for source in ORIGINS:
                name = source + "_" + ("cutoff" if source == "service" else rule)
                if unit == "joint" and versions["w"][name] != "1":
                    continue
                for role in roles:
                    hit = versions[role][name]
                    check(hit in {"0", "1"}, "missing flag")
                    if hit == "1":
                        sets[source].add((event, cell, role))
        counts = overlaps(sets)
        for s in ("ci", "build"):
            check(counts[s] == counts[s + "_retains"] + counts[s + "_new"], "partition")
        check(counts["both_retain"] + counts["shared_new"] == counts["overlap"], "shared support")
        check(
            counts["service"]
            == counts["ci_retains"]
            + counts["build_retains"]
            - counts["both_retain"]
            + counts["neither_retains"],
            "retained identities",
        )
        yield dict(
            rule=rule,
            unit=unit,
            total=len(items) * len(roles),
            aligned=sum(v["w"]["aligned"] == "1" for v in items.values()) * len(roles),
            **counts,
        )


def validate(summary, folder):
    panels = [
        r
        for n in EVENTS
        for r in rows(folder / f"{n}-panels.csv")
        if r["group"] == "all" and r["statistic"] == "median"
    ]
    for row in summary:
        for name in ("ci", "build"):
            q = [
                r
                for r in panels
                if r["source"] == name
                and r["rule"] == row["rule"]
                and int(r["require_w"]) == int(row["unit"] != "addition")
            ]
            check(
                len(q) == len(EVENTS) and {int(r["event"]) for r in q} == set(EVENTS), "missing panel"
            )
            if row["unit"] == "rollup":
                check(row[name] == sum(int(r["used"]) for r in q), "rollup classifications")
            else:
                for col in ("original", "retained", "new"):
                    expected = {
                        "original": "service",
                        "retained": name + "_retains",
                        "new": name + "_new",
                    }[col]
                    check(row[expected] == sum(int(r[col]) for r in q), "per-rollup counts")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tables", type=Path, default=BASE)
    args = parser.parse_args()
    summary = list(summarize(read(args.tables)))
    validate(summary, args.tables)
    write(args.tables / "identities.csv", summary)
    print(len(summary), "cross-build identity checks")
