"""Which single deletions reduce instructions on the small #165760 service tasks?"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

from decisions import GRID
from records import check
from score import write
from transfer_inputs import BASE as TRANSFER
from transfer_inputs import FACTORIAL, REMOVALS, selected
from transfer_results import MATCHES, MODES, REPAIR, acquire, exceeds, increase, read

BASE = REPAIR / "removals"
SINGLES = {k: "drop-" + k.lower() for k in MATCHES}


def pair(a, w, p, cap, robust):
    """A gain is inclusive, a cap is violated only by a strict excess."""
    high, low, ref_high, ref_low, p_high, p_low = (
        (a.high, a.low, w.high, w.low, p.high, p.low)
        if robust
        else (a.mid, a.mid, w.mid, w.mid, p.mid, p.mid)
    )
    # A result can be indeterminate across runs. Do not call it a tie.
    less = int(10000 * (ref_low - high) >= cap * ref_low)
    more = int(10000 * (low - ref_high) >= cap * ref_high)
    check(less + more <= 1, "two directions")
    target = exceeds(ref_low, p_high, cap)
    passes = 1 - exceeds(high, p_low, cap)
    miss = exceeds(low, p_high, cap)
    return dict(
        drop=less,
        rise=more,
        neither=1 - less - more,
        over_w_bp=increase(a.mid, w.mid),
        over_p_bp=increase(a.mid, p.mid),
        lower_bp=increase(low, ref_high),
        upper_bp=increase(high, ref_low),
        w_miss=target,
        passes=passes,
        miss=miss,
        recovered=target * passes,
        new_miss=miss * (1 - exceeds(ref_high, p_low, cap)),
        unresolved=1 - passes - miss,
    )


def margin(cheaper, dearer, w, cap, robust):
    """Prove a saving >= cap bp of W, without reusing different W counts."""
    return int(
        (dearer.low - cheaper.high) * 10000 >= cap * w.high
        if robust
        else (dearer.mid - cheaper.mid) * 10000 >= cap * w.mid
    )


def comparison(meta, matches, costs, cap, robust):
    """Compare the only match with all other deletions on the same key."""
    check(len(matches) == 1, "requires a singleton")
    matched = next(iter(matches))
    others = [k for k in SINGLES if k != matched]
    other = min(others, key=lambda k: (costs[SINGLES[k]].mid, k))
    a, best, w = costs[SINGLES[matched]], costs[SINGLES[other]], costs["whole"]
    b = costs[SINGLES["A"]]
    return dict(
        **meta,
        matched=matched,
        best_unmatched=other,
        lead_over_best_bp=10000 * (best.mid - a.mid) / w.mid,
        lead_over_a_bp=10000 * (b.mid - a.mid) / w.mid if matched != "A" else "",
        beats_all=int(all(margin(a, costs[SINGLES[k]], w, cap, robust) for k in others)),
        beaten=int(any(margin(costs[SINGLES[k]], a, w, cap, robust) for k in others)),
        beats_a=margin(a, b, w, cap, robust) if matched != "A" else "",
        a_better=margin(b, a, w, cap, robust) if matched != "A" else "",
        drops=pair(a, w, costs["parent"], cap, robust)["drop"],
        a_drops=pair(b, w, costs["parent"], cap, robust)["drop"],
    )


def summarize(batch):
    return dict(
        n=len(batch),
        keys=len({x["cell"] for x in batch}),
        benchmarks=len({x["benchmark"] for x in batch}),
        median_change_bp=median(x["over_w_bp"] for x in batch),
        **{
            k: sum(x[k] for x in batch)
            for k in (
                "drop",
                "rise",
                "neither",
                "w_miss",
                "passes",
                "miss",
                "unresolved",
                "recovered",
                "new_miss",
            )
        },
    )


def analyze(items, data):
    check(set(SINGLES.values()) | {"chosen"} == REMOVALS.keys(), "versions")
    members = {
        k: {key for key, v in MATCHES.items() if str(v) in r["matches"].split()}
        for k, r in items.items()
    }
    check(
        Counter(m for subset in members.values() for m in subset) == dict(A=20, B=9, C=1, D=3),
        "matches",
    )
    check(
        all(len(members[k]) == len(r["matches"].split()) for k, r in items.items()),
        "other matching members",
    )
    effects, contrasts, counts, rank = [], [], [], []
    for cap in GRID.values():
        for mode in MODES:
            robust = mode == "range"
            group = dict(cap_bp=cap, mode=mode)
            singles = []
            strata = defaultdict(list)
            for k, r in items.items():
                if k not in data:
                    continue
                d = data[k]
                if not {"whole", "parent"} <= d.keys():
                    continue
                meta = dict(
                    **group,
                    cell=k,
                    benchmark=r["benchmark"],
                    profile=r["profile"],
                    scenario=r["scenario"],
                    group=r["group"],
                )
                for code, label in (*SINGLES.items(), ("R-010", "chosen")):
                    if label not in d:
                        continue
                    is_single = label != "chosen"
                    status = ("match" if code in members[k] else "other") if is_single else "combined"
                    record = dict(
                        **meta,
                        pr=MATCHES.get(code, ""),
                        edit=code,
                        version=FACTORIAL[label],
                        relation=status,
                        **pair(d[label], d["whole"], d["parent"], cap, robust),
                    )
                    effects.append(record)
                    strata[code, status].append(record)
                    if is_single:
                        strata["all", status].append(record)
                        strata[code, "both"].append(record)
                        strata["all", "both"].append(record)
                if len(members[k]) == 1 and set(SINGLES.values()) <= d.keys():
                    singles.append(comparison(meta, members[k], d, cap, robust))
            contrasts.extend(singles)
            for (name, status), rs in sorted(strata.items()):
                counts.append(dict(**group, edit=name, relation=status, **summarize(rs)))
            for g in ("leader", "additional"):
                selected_keys = [r for r in singles if r["group"] == g]
                if not selected_keys:
                    continue
                base = dict(
                    **group,
                    group=g,
                    n=len(selected_keys),
                    benchmarks=len({r["benchmark"] for r in selected_keys}),
                    median_lead_bp=median(r["lead_over_best_bp"] for r in selected_keys),
                )
                for f in ("drops", "a_drops", "beats_all", "beaten", "beats_a", "a_better"):
                    base[f] = "" if selected_keys[0][f] == "" else sum(r[f] for r in selected_keys)
                rank.append(base)
    return dict(effects=effects, singletons=contrasts, summary=counts, comparison=rank)


def tables(builds, observed, transfer_builds, transfer_observed, original, extra, partial=False):
    items = selected()
    base, _, ref = acquire(transfer_builds, transfer_observed, original, extra, items, partial)
    data, inventory, records = acquire(
        builds, observed, original, extra, items, partial, tuple(REMOVALS)
    )
    commands = {}
    tools = set()
    for folder, table in ((transfer_observed, ref), (observed, records)):
        for row in table:
            cell = row["cell"]
            check(commands.setdefault(cell, row["command"]) == row["command"], "different leaf")
            raw = read(folder / (row["label"] + "-" + str(cell) + ".json"))
            tools.add(raw["valgrind"])
    check(len(tools) <= 1, "changed instrumentation")
    for k, entry in base.items():
        data[k].update(entry)
    stats = analyze(items, data)
    if not partial:
        m = len(GRID) * len(MODES)
        check(len(stats["effects"]) == 155 * m and len(stats["singletons"]) == 23 * m, "coverage")
        check(
            all(x["n"] == {"leader": 15, "additional": 8}[x["group"]] for x in stats["comparison"]),
            "comparison roster",
        )
    return dict(compilers=inventory, counts=records, **stats)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for flag, location in (
        ("builds", BASE / "builds"),
        ("observed", BASE / "observations"),
        ("transfer-builds", TRANSFER / "builds"),
        ("transfer-observed", TRANSFER / "observations"),
        ("original", REPAIR / "observations"),
        ("extra", REPAIR / "liveness/candidates"),
        ("output", BASE / "results"),
    ):
        p.add_argument("--" + flag, type=Path, default=location)
    p.add_argument("--partial", action="store_true")
    a = p.parse_args()
    if a.partial and a.output.resolve() == (BASE / "results").resolve():
        p.error("Keep partial results separate")
    for name, rs in tables(
        a.builds, a.observed, a.transfer_builds, a.transfer_observed, a.original, a.extra, a.partial
    ).items():
        if rs:
            write(a.output / (name + ".csv"), rs)
        print(name, len(rs))
