"""When does protecting additional alerts change the set of minimum removals?"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from itertools import combinations
from math import comb
from pathlib import Path

from decision_audit import LEVELS, SETS, choices, menus, triples, verdicts
from records import ROOT, check, rows
from score import write
from transfer_inputs import selected

EVENTS = (162859, 164224, 166613, 165760)
LETTERS = "ABCD"


def optimal(edits, eligible):
    n = min((edits[v] for v in eligible), default=None)
    return tuple(sorted(v for v in eligible if edits[v] == n))


def required(passing, eligible, keys):
    keep = eligible
    for k in keys:
        keep = keep & passing[k]
    return keep


def add(step, at, number, example):
    n, witness = step.get(at, (0, example))
    step[at] = (n + number, min(example, witness))


def distribution(eligible, passing):
    """Count all checklists, retaining a representative for each size and feasible set."""
    states = {(0, frozenset(eligible)): (1, ())}
    for key, ok in passing.items():
        step = {}

        for (size, live), (count, sample) in states.items():
            add(step, (size, live), count, sample)
            add(step, (size + 1, live & ok), count, sample + (key,))
        states = step
    totals = Counter()
    for (size, live), (n, sample) in states.items():
        check(required(passing, eligible, sample) == live, "checklist witness disagrees")
        totals[size] += n
    check(
        totals == {i: comb(len(passing), i) for i in range(len(passing) + 1)},
        "checklist multiplicity",
    )
    return states


def minimum_exclusion(edits, eligible, passing, full):
    """Independently enumerate distinct failing groups for cheaper candidates and extra ties."""
    rivals = {x for x in eligible if x not in full and (not full or edits[x] <= edits[full[0]])}
    if not rivals:
        return 0
    exclusions = {frozenset(rivals - live) for live in passing.values()}
    # Dominated groups are not needed to obtain a minimum cardinality cover.
    useful = sorted(
        (g for g in exclusions if not any(g < h for h in exclusions)),
        key=lambda g: (-len(g), sorted(g)),
    )
    for size in range(1, min(len(rivals), len(useful)) + 1):
        if any(set().union(*s) == rivals for s in combinations(useful, size)):
            return size
    raise ValueError("full decision cannot be certified")


def checklist(edits, eligible, passing):
    """Summarize all possible objectives, including no protection and infeasible cases."""
    full = optimal(edits, required(passing, eligible, passing))
    patterns = defaultdict(Counter)
    witness = None
    for (size, live), (count, example) in distribution(eligible, passing).items():
        tied = optimal(edits, live)
        patterns[size][tied] += count
        if tied == full and (witness is None or (size, example) < (len(witness), witness)):
            witness = example
    check(
        witness is not None and len(witness) == minimum_exclusion(edits, eligible, passing, full),
        "optimum checklist length",
    )
    essential = [
        k
        for k in passing
        if optimal(edits, required(passing, eligible, [q for q in passing if q != k])) != full
    ]
    check(set(essential) <= set(witness), "missing indispensable group")
    total = Counter()
    for c in patterns.values():
        total.update(c)
    summary = dict(
        n=len(passing),
        subsets=sum(total.values()),
        distinct=len(total),
        infeasible=total[()],
        same=total[full],
        minimum=len(witness),
        minimum_count=patterns[len(witness)][full],
        witness=" ".join(witness),
        indispensable=" ".join(essential),
        full=" ".join(full),
        full_cost=edits[full[0]] if full else "none",
    )
    detail = [
        dict(
            size=size,
            cost=edits[ties[0]] if ties else "none",
            optima=" ".join(ties),
            same=int(ties == full),
            count=n,
        )
        for size, c in sorted(patterns.items())
        for ties, n in sorted(c.items())
    ]
    return summary, detail


def change(edits, before, after):
    if before is None:
        return "start"
    if not before:
        check(not after, "infeasible objective became feasible")
        return "still_impossible"
    if not after:
        return "now_impossible"
    if before == after:
        return "same"
    if set(after) < set(before):
        return "fewer_ties"
    check(edits[before[0]] < edits[after[0]] and not set(before) & set(after), "non-nested result")
    return "more_edits"


def expansions(edits, eligible, passing, matches):
    """Never break a positive tie in favor of the more informative sequence."""
    check(passing.keys() == matches.keys(), "match coverage")
    scores = Counter(m for s in matches.values() for m in s)
    leaders = sorted(k for k, n in scores.items() if n == max(scores.values())) or ["none"]
    union = [k for k, s in matches.items() if s]
    for lead in leaders:
        prev = None
        first = [k for k, s in matches.items() if lead in s]
        for step, keys in (("first", first), ("union", union), ("all", list(passing))):
            live = required(passing, eligible, keys)
            best = optimal(edits, live)
            yield dict(
                leader=lead,
                stage=step,
                n=len(keys),
                keys=" ".join(keys),
                feasible=len(live),
                actions=" ".join(sorted(live)),
                minimum=edits[best[0]] if best else "none",
                optima=" ".join(best),
                transition=change(edits, prev, best),
            )
            prev = best


def workload_sets(passing, names):
    groups = {}
    for key, success in passing.items():
        name = names[key]
        check(name and not any(c.isspace() for c in name), "unsupported benchmark name")
        groups[name] = groups.get(name, success) & success
    return groups


def transfer():
    """The parent is a reference only. Candidate actions are W or a single actual deletion."""
    tasks = selected()
    prs = dict(zip(SETS[165760][1], LETTERS, strict=True))
    versions = ["whole"] + ["drop-" + k.lower() for k in LETTERS]
    keys = {}
    matches = {}
    counts = defaultdict(dict)
    for cell, row in sorted(tasks.items()):
        k = str(cell)
        keys[k] = dict(family=row["benchmark"], group="core")
        matches[k] = {prs[int(x)] for x in row["matches"].split()}
        for version in ["parent", *versions]:
            folder = "transfer" if version in ("whole", "parent") else "removals"
            filename = ROOT / f"repair/{folder}/observations/{version}-{cell}.json"
            r = json.loads(filename.read_bytes())
            check(r["label"] == version and r["cell"] == cell, "incorrect measurement")
            counts[version][k] = triples(r["runs"])
    options = {v: dict(edits=int(v != "whole"), forward=False, witnesses=[]) for v in versions}
    menu = dict(
        event=165760,
        keys=keys,
        counts=counts,
        parent="parent",
        whole="whole",
        options=options,
        tests={"cost": []},
    )
    return menu, matches


def source(event):
    if event == 165760:
        return transfer()
    (menu,) = menus(ROOT, event)
    matches = {}
    for row in rows(ROOT / SETS[event][0] / "menu.csv"):
        if row["group"] != "protect":
            matches[row["cell"]] = {k for k, s in zip(LETTERS, row["signs"], strict=True) if s == "+"}
    check(len(matches) == (14 if event == 162859 else 4), "unexpected number of alerts")
    return menu, matches


def analyze(menu, matches):
    stages, checklists, counts = [], [], []
    names = {k: menu["keys"][k]["family"] for k in matches}
    keys = sorted(matches, key=int)
    guards = {k for k, x in menu["keys"].items() if x["group"] == "protect"}
    check(set(keys) | guards == menu["keys"].keys() and not guards & set(keys), "target sets")
    for condition in menu["tests"]:
        for bp in LEVELS.values():
            batch = verdicts(menu, condition, bp)
            edits = {v["state"]: v["edits"] for v in batch}
            for index, mode in ((1, "median"), (2, "range")):
                base = dict(event=menu["event"], condition=condition, cap_bp=bp, mode=mode)
                eligible = frozenset(
                    v["state"]
                    for v in batch
                    if not v["missing"] and not guards.intersection(v["failed"][index])
                )
                passing = {
                    k: {v["state"] for v in batch if k not in v["failed"][index]} for k in keys
                }
                for row in expansions(edits, eligible, passing, matches):
                    stages.append(dict(**base, **row))
                    if row["stage"] == "all":
                        full = choices(batch)["median" if index == 1 else "high"]
                        check(
                            row["optima"].split() == full["ties"]
                            and row["actions"].split() == full["feasible"],
                            "full verdict",
                        )
                for unit, grouped in (("key", passing), ("benchmark", workload_sets(passing, names))):
                    head = dict(**base, unit=unit)
                    summary, detail = checklist(edits, eligible, grouped)
                    checklists.append(dict(**head, **summary))
                    counts.extend(dict(**head, **row) for row in detail)
    return dict(protection=stages, checklists=checklists, objectives=counts)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--event", type=int, choices=EVENTS)
    p.add_argument("--output", type=Path)
    a = p.parse_args()
    if a.output and not a.event:
        p.error("a separate output directory requires a single --event")
    for event in (a.event,) if a.event else EVENTS:
        folder = "repair/removals" if event == 165760 else SETS[event][0]
        for table, records in analyze(*source(event)).items():
            write((a.output or ROOT / folder / "results") / (table + ".csv"), records)
            print(event, table, len(records))
