"""Trace the 158 alerts of Rust #165760 to #166264 and its actual integration batch."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from pathlib import Path

from records import DIMS, ROOT, Reader, check, rows
from score import write
from transfer_inputs import selected

HERE = ROOT / "repair/indexed"
LATER = ROOT / "controls/166613"
MEMBER = 166264
EARLY = 164217
GROUPS = {"issue-58319": 6, "unused-warnings": 3, "include-blob": 4}
BACKGROUNDS = {"parent": ("0000", "0010", "split-p"), "others": ("1101", "1111", "split-w")}
SPLITS = {"split-p": "0000", "split-w": "1101"}


def workloads():
    prior = {n: r for n, r in selected().items() if str(EARLY) in r["matches"].split()}
    current = {int(r["cell"]): r for r in rows(LATER / "menu.csv")}
    check(
        len(prior) == 9 and len(current) == 4 and not (prior.keys() & current.keys()),
        "configuration sets",
    )
    tasks = prior | current
    check(Counter(r["benchmark"] for r in tasks.values()) == GROUPS, "workload families")
    check(
        {r["scenario"] for r in tasks.values()} == {"full", "incr-full"}
        and {r["profile"] for r in tasks.values()} == {"check", "opt", "debug"},
        "compilation settings",
    )
    return tasks


def historical(data):
    a, b = data[165760], data[166613]
    check(
        a.row["version"] == "6f1c7ee0ec0ea64802f4b7a184b63b7efb645b3b"
        and b.row["version"] == "063219d04d8b3428506da3d8585c0221c07ca15b",
        "integrations",
    )
    check(b.meta[2].number == MEMBER, "upstream PR")
    i = [m.number for m in a.meta].index(EARLY)
    lead = [m.number for m in a.meta].index(165458)
    keys = a.flags()
    check(a.common(keys) == keys and len(keys) == 158, "initial panel")
    subset = workloads()
    for key in sorted(keys):
        first = a.observed(i, key)
        shared = first.hit() and a.observed(lead, key).hit()
        engine = "b_plus_a" if shared else "b_extra" if first.hit() else "other"
        whole = b.whole.get(key)
        alone = b.observed(2, key) if whole else None
        cell = a.cells[key]
        if key in subset:
            check(all(subset[key][n] == cell[n] for n in DIMS), "workload mapping")
        for role, point in (("isolated", alone), ("batch", whole)):
            for threshold in (0, 20):
                details = dict(
                    cell=key,
                    **{n: cell[n] for n in DIMS},
                    group=engine,
                    matched=int(first.hit()),
                    selected=int(key in subset and first.hit()),
                    role=role,
                    bp=threshold,
                    first_parent=first.a,
                    first_b=first.b,
                    present=int(point is not None),
                )
                if point is None:
                    yield dict(
                        **details, later_parent="", later_value="", down="", up="", delta_bp=""
                    )
                else:
                    yield dict(
                        **details,
                        later_parent=point.a,
                        later_value=point.b,
                        down=int(point.hit(threshold, -1)),
                        up=int(point.hit(threshold)),
                        delta_bp=10000 * point.shift,
                    )


def summarize(data):
    for bp in (0, 20):
        for role in ("isolated", "batch"):
            frame = [r for r in data if r["role"] == role and r["bp"] == bp]
            check(
                Counter(r["group"] for r in frame) == {"b_plus_a": 4, "b_extra": 31, "other": 123},
                "match counts",
            )
            groups = {
                "all_b": [r for r in frame if r["matched"]],
                "b_extra": [r for r in frame if r["group"] == "b_extra"],
                "b_plus_a": [r for r in frame if r["group"] == "b_plus_a"],
                "other": [r for r in frame if not r["matched"]],
                "selected": [r for r in frame if r["selected"]],
            }
            for group, part in groups.items():
                available = [r for r in part if r["present"]]
                reduced = [r for r in available if r["down"]]
                yield dict(
                    bp=bp,
                    role=role,
                    group=group,
                    n=len(part),
                    available=len(available),
                    down=len(reduced),
                    up=sum(x["up"] for x in available),
                    names=len({r["benchmark"] for r in part}),
                    observed_names=len({r["benchmark"] for r in available}),
                    reduced_names=len({r["benchmark"] for r in reduced}),
                )


def missing(history, later):
    for row in history:
        if row["role"] != "isolated":
            continue
        k = row["cell"]
        earlier = later.data[2].get(k)
        batch = later.whole.get(k)
        if earlier is None:
            why = "missing_both" if batch is None else "missing_member"
        elif batch is None:
            why = "missing_batch"
        elif earlier.a != batch.a:
            why = "different_count"
        else:
            why = "observed"
        check((why == "observed") == bool(row["present"]), "reason")
        yield dict(
            cell=k,
            matched=row["matched"],
            bp=row["bp"],
            status=why,
            member_base=earlier.a if earlier else "",
            batch_base=batch.a if batch else "",
            loose_down=int(earlier.hit(row["bp"], -1)) if earlier else "",
        )


def envelope(left, right):
    """Bounds on a difference of proportions from known outcomes and free missing bits."""

    def ends(g):
        n = len(g)
        known = [r for r in g if r["present"]]
        d = sum(x["down"] for x in known)
        return n, len(known), d, d / n, (d + n - len(known)) / n

    n, a, x, low, high = ends(left)
    m, b, y, l0, h0 = ends(right)
    return dict(
        matched=n,
        observed_match=a,
        down_match=x,
        other=m,
        observed_other=b,
        down_other=y,
        low_pp=100 * (low - h0),
        high_pp=100 * (high - l0),
    )


def bounds(data, coverage):
    for bp in (0, 20):
        for role in ("isolated", "batch", "same_revision"):
            if role == "same_revision":
                group = [
                    dict(**x, present=int(x["loose_down"] != ""), down=x["loose_down"])
                    for x in coverage
                    if x["bp"] == bp
                ]
            else:
                group = [x for x in data if x["bp"] == bp and x["role"] == role]
            check(len(group) == 158 and len({x["cell"] for x in group}) == 158, "roles")
            yield dict(
                role=role,
                bp=bp,
                **envelope(
                    [x for x in group if x["matched"]], [x for x in group if not x["matched"]]
                ),
            )


def by_name(data):
    for bp in (0, 20):
        for role in ("isolated", "batch"):
            group = [x for x in data if x["bp"] == bp and x["role"] == role and x["present"]]
            by = defaultdict(list)
            for x in group:
                by[x["benchmark"], x["matched"]].append(x)
            for (name, g), entries in sorted(by.items()):
                hits = sum(x["down"] for x in entries)
                yield dict(
                    bp=bp,
                    role=role,
                    benchmark=name,
                    matched=g,
                    shared=int((name, 1 - g) in by),
                    n=len(entries),
                    down=hits,
                    fraction=hits / len(entries),
                )


def weighting(names):
    for bp in (0, 20):
        for role in ("isolated", "batch"):
            for common in (0, 1):
                for omit in (0, 1):
                    g = [
                        r
                        for r in names
                        if r["bp"] == bp
                        and r["role"] == role
                        and (r["shared"] or not common)
                        and (r["benchmark"] != "unused-warnings" or not omit)
                    ]
                    for side in (1, 0):
                        keep = [x for x in g if x["matched"] == side]
                        n = sum(x["n"] for x in keep)
                        d = sum(x["down"] for x in keep)
                        yield dict(
                            bp=bp,
                            role=role,
                            shared_only=common,
                            drop_unused=omit,
                            matched=side,
                            names=len(keep),
                            keys=n,
                            reduced=d,
                            per_name=sum(x["fraction"] for x in keep) / len(keep) if keep else "",
                            pooled=d / n if n else "",
                        )


def alternatives(history, later):
    flags = {x["cell"]: x["matched"] for x in history if x["role"] == "batch" and x["bp"] == 0}
    common = later.common([k for k in flags if k in later.whole])
    for bp in (0, 20):
        for i, member in enumerate([m.number for m in later.meta] + [later.pr]):
            for side in (1, 0):
                subset = [k for k in common if flags[k] == side]
                points = [later.observed(i, k) if i < 4 else later.whole[k] for k in subset]
                yield dict(
                    bp=bp,
                    version=member,
                    matched=side,
                    n=len(subset),
                    down=sum(x.hit(bp, -1) for x in points),
                    up=sum(x.hit(bp) for x in points),
                )


def report():
    data = {e.pr: e for e in Reader().cohort() if e.pr in (165760, 166613)}
    history = list(historical(data))
    available = list(missing(history, data[166613]))
    names = list(by_name(history))
    return dict(
        later_cells=history,
        later_summary=list(summarize(history)),
        later_missing=available,
        later_bounds=list(bounds(history, available)),
        later_names=names,
        later_weighting=list(weighting(names)),
        later_context=list(alternatives(history, data[166613])),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=HERE / "results")
    a = p.parse_args()
    tables = report()
    for name, table in tables.items():
        write(a.output / (name + ".csv"), table)
    groups = tables["later_summary"]
    print("Matched versus remaining alerts, retaining missing keys and the threshold in basis points")
    for r in groups:
        if r["group"] in ("all_b", "other"):
            print(
                " ".join(
                    str(r[key]) for key in ("role", "bp", "group", "n", "available", "down", "up")
                )
            )
