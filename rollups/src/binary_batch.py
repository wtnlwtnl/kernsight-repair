"""Test the implication that an isolated failure survives in every batch containing it."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from decisions import LETTERS, thresholds
from records import ARCHIVE, ROOT, X86, Reader, check, rows
from score import write

FLOORS = (0, 20, 50)
COLS = "keys common missing raised isolated both missed neutral decrease lower upper".split()


def discrepancy(whole, known, missing):
    """Return attainable OR disagreement bounds given whether an observed member rose."""
    if known:
        return int(not whole), int(not whole)
    if missing:
        return 0, 1
    return int(whole), int(whole)


def service(reader):
    for e in reader.cohort():
        targets = e.flags()
        if not targets or len(e.common(targets)) != len(targets):
            continue
        result = {bp: Counter() for bp in FLOORS}
        for k, w in e.whole.items():
            if e.cells[k]["target"] != X86:
                continue
            probes = [e.observed(i, k) for i in range(len(e.meta))]
            missing = any(x is None for x in probes)
            for bp, z in result.items():
                w_up = w.hit(bp)
                m_up = any(x is not None and x.hit(bp) for x in probes)
                lo, hi = discrepancy(w_up, m_up, missing)
                z.update(keys=1, lower=lo, upper=hi)
                if missing:
                    check(not w_up, "missing positive in complete panel")
                    z["missing"] += 1
                    continue
                down = w.hit(bp, -1)
                z.update(
                    common=1,
                    raised=int(w_up),
                    isolated=int(m_up),
                    both=int(m_up and w_up),
                    missed=int(w_up and not m_up),
                    neutral=int(m_up and not (w_up or down)),
                    decrease=int(m_up and down),
                )
        for bp, z in result.items():
            wrong = z["neutral"] + z["decrease"] + z["missed"]
            check(wrong <= z["lower"] <= z["upper"] <= wrong + z["missing"], "wrong bounds")
            yield dict(floor_bp=bp, event=e.pr, **{name: z[name] for name in COLS}, disagree=wrong)


def totals(panel, opposition):
    for bp in FLOORS:
        records = [r for r in panel if r["floor_bp"] == bp]
        v = {k: sum(r[k] for r in records) for k in [*COLS, "disagree"]}
        sources = {int(r["aggregate"]): r for r in opposition if int(r["floor_bp"]) == bp}
        check(
            len(records) == 73
            and v["common"] == sum(int(r["d"]) for r in sources.values())
            and v["both"] == int(sources[1]["cells_up"])
            and v["raised"] == int(sources[1]["d"])
            and v["decrease"] == int(sources[-1]["cells_up"])
            and v["neutral"] == int(sources[0]["cells_up"]),
            "disagrees with signed archive analysis",
        )
        yield dict(
            floor_bp=bp,
            panels=len(records),
            **v,
            **{
                "events_" + k: sum(r[k] > 0 for r in records)
                for k in ("missed", "neutral", "decrease", "disagree", "lower", "upper")
            },
        )


def predict(known):
    """Predict from four isolated failure sets only. The alphabet is in roster order."""
    check(set(known) == set(LETTERS), "four individual effects required")
    estimates = {}
    for mask in range(16):
        kept = [x for i, x in enumerate(LETTERS) if mask & (1 << i)]
        removed = "".join(c for c in LETTERS if c not in kept)
        estimates[removed] = set().union(*(known[c] for c in kept))
    mandatory = "".join(c for c in LETTERS if known[c])
    check(
        all((not failures) == set(mandatory).issubset(drop) for drop, failures in estimates.items()),
        "union minimum",
    )
    return estimates, mandatory


def subsets(menu, keys, transferred):
    """Score configurations, conjunctions and the proposed withdrawal on complete families."""
    check(menu.complete, "requires actual parent in the table")
    cells, versions, choices = [], [], []
    ranges = menu.excesses(keys, method="range")
    for method in ("observed", "range"):
        costs = menu.excesses(keys, method=method)
        for pct, caps in thresholds(keys, transferred=transferred):
            fields = dict(method=method, tolerance=pct)
            singles = {
                c: {k for k in keys if costs[v][k] > caps[k]} for c, v in menu.additions.items()
            }
            predicted, mandatory = predict(singles)
            actual = {s: {k for k in keys if costs[v][k] > caps[k]} for s, v in menu.states.items()}
            optimal = min(len(s) for s, hits in actual.items() if not hits)
            for s, version in menu.states.items():
                size = 4 - len(s)
                if size <= 1:
                    check(actual[s] == predicted[s], "non-calibration at singleton")
                    continue
                observed = actual[s]
                proposed = predicted[s]
                base = dict(**fields, state=version, members=size)
                for k in keys:
                    cells.append(
                        dict(
                            **base,
                            cell=k,
                            predicted=int(k in proposed),
                            measured=int(k in observed),
                            missed=int(k in observed - proposed),
                            extra=int(k in proposed - observed),
                        )
                    )
                versions.append(
                    dict(
                        **base,
                        predicted=len(proposed),
                        measured=len(observed),
                        missed=len(observed - proposed),
                        extra=len(proposed - observed),
                        agree_all=int(bool(proposed) == bool(observed)),
                        agree_keys=int(proposed == observed),
                    )
                )
            # If W is observed to pass, use it. Keep the raw OR prescription in its own columns.
            drop = mandatory if actual[""] else ""
            chosen = menu.states[drop]
            choices.append(
                dict(
                    **fields,
                    whole_fails=int(bool(actual[""])),
                    raw_drop=mandatory or "-",
                    raw_state=menu.states[mandatory],
                    raw_pass=int(not actual[mandatory]),
                    drop=drop or "-",
                    state=chosen,
                    edits=len(drop),
                    minimum=optimal,
                    accepted=int(not actual[drop]),
                    optimal=int(not actual[drop] and len(drop) == optimal),
                    range_pass=int(all(ranges[chosen][k] <= caps[k] for k in keys)),
                )
            )
    return dict(binary_keys=cells, binary_states=versions, binary_removal=choices)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive", type=Path, default=ARCHIVE)
    p.add_argument("--output", type=Path, default=ROOT / "results")
    a = p.parse_args()
    values = list(service(Reader(a.archive)))
    measures = list(totals(values, list(rows(a.output / "opposition_summary.csv"))))
    write(a.output / "binary_batch.csv", values)
    write(a.output / "binary_summary.csv", measures)
    print("Archive binary disagreement on common support", measures[0])
