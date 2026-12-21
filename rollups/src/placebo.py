"""How often can a shared low run produce two apparent increases?"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from itertools import permutations, product
from pathlib import Path
from statistics import mean, median

from comparator import selected
from records import check, rows
from score import write
from transport import HERE, MARGINS, order, verified


def rise(p, q, margin):
    return q > p and (q - p) * 10000 >= p * margin


def null_case(counts, bp):
    """Use all ordered assignments of distinct processes, never independent samples."""
    check(len(counts) == 3 and min(counts) > 0, "three runs")
    pairs = both = 0
    for p, w, b in permutations(counts):
        left = rise(p, w, bp)
        right = rise(p, b, bp)
        pairs += left
        both += left and right
    check(both in (0, 2), "only the smallest value can induce two rises")
    if bp == 0:
        check(both == 2 * (counts.count(min(counts)) == 1), "ties in sign test")
    return dict(
        single_out_of_6=pairs,
        both_out_of_6=both,
        any_both=int(both > 0),
        first_both=int(all(rise(counts[0], q, bp) for q in counts[1:])),
    )


def cross_case(parent, whole, member, bp):
    """All one-run choices and the two three-process estimates."""

    def match(p, w, m):
        return rise(p, w, bp) and rise(p, m, bp)

    check(
        all(len(xs) == 3 and min(xs) > 0 for xs in (parent, whole, member)),
        "three processes per role",
    )
    shared = sum(match(*s) for s in product(parent, whole, member))
    separate = sum(
        rise(p, w, bp) and rise(q, b, bp) for p, w, q, b in product(parent, whole, parent, member)
    )
    # An independent calculation, conditional on the selected reference.
    f = [sum(rise(p, t, bp) for t in whole) for p in parent]
    g = [sum(rise(p, t, bp) for t in member) for p in parent]
    excess = sum((f[i] - f[j]) * (g[i] - g[j]) for i in range(3) for j in range(i))
    check(excess == shared * 3 - separate >= 0, "covariance identity")
    return dict(
        both_out_of_27=shared,
        independent_out_of_81=separate,
        sharing_excess_out_of_81=excess,
        first_both=int(match(parent[0], whole[0], member[0])),
        median_both=int(match(median(parent), median(whole), median(member))),
        range_both=int(match(max(parent), min(whole), min(member))),
    )


def summarize(table, placebo):
    groups = defaultdict(list)
    for r in table:
        role = r["role"]
        if placebo and role != "c":
            role = "pwab"
        groups[r["setting"], role, r["bp"]].append(r)
    for (setting, role, bp), group in groups.items():
        record = dict(
            setting=setting,
            role=role,
            bp=bp,
            events=len({r["event"] for r in group}),
            triples=len(group),
            first_both=sum(r["first_both"] for r in group),
        )
        if placebo:
            check(len(group) == record["events"] * len(role), "incomplete group")
            yield dict(
                **record,
                single=mean(r["single_out_of_6"] for r in group) / 6,
                any_both=sum(r["any_both"] for r in group),
                joint=mean(r["both_out_of_6"] for r in group) / 6,
            )
        else:
            yield dict(
                **record,
                median_both=sum(r["median_both"] for r in group),
                range_both=sum(r["range_both"] for r in group),
                shared=mean(r["both_out_of_27"] for r in group) / 27,
                independent=mean(r["independent_out_of_81"] for r in group) / 81,
                affected=sum(r["sharing_excess_out_of_81"] > 0 for r in group),
                mean_excess=mean(r["sharing_excess_out_of_81"] for r in group) / 81,
                max_excess=max(r["sharing_excess_out_of_81"] for r in group) / 81,
            )


def analyze(observed, controlled, partial=False):
    sources = json.loads((HERE / "inputs.json").read_bytes())
    extras = {r["event"]: r for r in selected()}
    negative = []
    actual = []
    for row in rows(HERE / "cases.csv"):
        n = int(row["event"])
        has_c = str(n) in extras
        r = extras.get(str(n), row)
        roles = order(n) + (["c"] if has_c else [])
        for name, folder in (("original", observed), ("controlled", controlled)):
            values = {}
            command_hash = set()
            for pos, role in enumerate(roles, 1):
                source = folder / f"{n}-{role}.json"
                if not source.exists():
                    check(partial, "missing " + source.name)
                    continue
                rec = json.loads(source.read_bytes())
                _, h = verified(rec, r, role, pos, sources, name == "controlled")
                command_hash.add(h)
                check([k["repeat"] for k in rec["runs"]] == [1, 2, 3], "wrong run order")
                values[role] = [k["instructions"] for k in rec["runs"]]
            check(len(command_hash) <= 1, "incompatible commands")
            if len(set("pwab") & values.keys()) != 4:
                continue
            for bp in MARGINS:
                common = dict(event=n, setting=name, bp=bp)
                for role, v in values.items():
                    negative.append(dict(**common, role=role, **null_case(v, bp)))
                for role in "bc":
                    if role in values:
                        actual.append(
                            dict(
                                **common,
                                role=role,
                                **cross_case(values["p"], values["w"], values[role], bp),
                            )
                        )
    return dict(
        placebo=negative,
        sampling=actual,
        placebo_summary=list(summarize(negative, True)),
        sampling_summary=list(summarize(actual, False)),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--observed", type=Path, default=HERE / "observations")
    p.add_argument("--controlled", type=Path, default=HERE / "controlled")
    p.add_argument("--output", type=Path, default=HERE / "results")
    p.add_argument("--partial", action="store_true")
    a = p.parse_args()
    if a.partial and a.output.resolve() == (HERE / "results").resolve():
        p.error("use a different location for partial results")
    for name, values in analyze(a.observed, a.controlled, a.partial).items():
        if values:
            write(a.output / (name + ".csv"), values)
        print(name, len(values))
