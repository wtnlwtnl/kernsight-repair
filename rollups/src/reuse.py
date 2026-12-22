"""Decide the gain on every future subset of a fixed alert list.

Offline, standard library. Needs only ../triage.py, the same JSON input and
the assumption that the two reported counts are upper bounds. See context/REUSE.md.
"""

from __future__ import annotations

import argparse
import json
import runpy
import sys
from functools import lru_cache
from pathlib import Path

core = runpy.run_path(str(Path(__file__).resolve().parents[1] / "triage.py"))
require = core["require"]
POLICIES = ("staged", "total")


def maximal(hits):
    """Distinct nonempty inclusion-maximal sets. Keep the first representative."""
    out = {}
    for name in sorted(hits, key=lambda x: -len(hits[x])):
        if hits[name] and not any(hits[name] <= row for row in out.values()):
            out[name] = hits[name]
    return out


def gap(hits, subset):
    portions = [row & subset for row in hits.values()]
    return len(set().union(*portions)) - max(map(len, portions), default=0)


def challenges(groups, representatives):
    """Pareto-minimal category demands for a set escaping all representatives.

    State bits name rows still containing every selected key. Choose one row,
    try a missing key, and eliminate every row missing it. At one state a
    second key with the same category and column cannot improve the answer.
    """
    family = list(representatives.values())
    require(family, "need a nonempty observed row")
    columns = {}
    for category, keys in enumerate(groups):
        for k in sorted(keys):
            outside = sum(1 << j for j, row in enumerate(family) if k not in row)
            if outside:
                columns.setdefault((outside, category), k)

    @lru_cache(None)
    def visit(pending):
        if not pending:
            return ((0, 0, ()),)
        pivot = pending & -pending
        best = {}
        for (outside, t), key in columns.items():
            if not (outside & pivot):
                continue
            for p, s, witness in visit(pending & ~outside):
                a, b = p + (t == 0), s + (t == 1)
                if a not in best or b < best[a][0]:
                    best[a] = (b, (key, *witness))
        out = []
        for p, (s, keys) in sorted(best.items()):
            if not out or s < out[-1][1]:
                out.append((p, s, keys))
        return tuple(out)

    try:
        return sorted(visit((1 << len(family)) - 1), key=lambda r: r[0] + r[1])
    finally:
        visit.cache_clear()


def escape(frontier, limits):
    return next((keys for p, s, keys in frontier if p <= limits[0] and s <= limits[1]), None)


def example(opened, name, escaping):
    """Two compatible tables that disagree on the sign for a specific list."""
    known = set().union(*opened.values())
    if new := sorted(set(escaping) - known):
        target = {min(known), new[0]}
        change = {new[0]}
    else:
        target = change = set(escaping)
    low = gap(opened, target)
    other = gap({**opened, name: change}, target)
    require((low > 0) != (other > 0), "failed to construct a distinguishing subset")
    return dict(
        target=sorted(target),
        member=name,
        assumed_matches=sorted(change),
        if_all_unread_empty=low,
        if_only_this_row_changes=other,
    )


def advise(doc, policy="staged", query=None):
    """Do not read any unopened outcomes."""
    require(policy in POLICIES, "unknown order")
    base = core["advise"](doc)
    groups, opened, pending, broken = core["inputs"](doc)
    low, high = base["additional_bounds"]
    union_fixed = base["union_bounds"][0] == base["union_bounds"][1]
    nxt = None
    witness = None
    basis = {}
    if broken and pending:
        stage = "read all after a violated bound"
        nxt = base["next"]
    elif high == 0:
        stage = "zero on every subset"
    elif low == 0:
        stage = "sign"
        nxt = base["next"]
    elif not union_fixed and policy == "staged":
        stage = "union"
        nxt = core["advise"](doc, goal="union")["next"]
    else:
        basis = maximal(opened)
        frontier = challenges(groups, basis) if pending else []
        eligible = [(name, total, escape(frontier, limits)) for name, total, limits in pending]
        choices = [r for r in eligible if r[2] is not None]
        if choices:
            stage = "counterexample"
            nxt, _, keys = max(choices, key=lambda row: row[1])
            witness = example(opened, nxt, keys)
        else:
            stage = "all subsets determined"
            require(low == high and union_fixed, "nonzero reusable bound must fix the union and gap")
    stop = stage in ("all subsets determined", "zero on every subset")
    require(stop == (nxt is None), "no permitted next step")
    ans = dict(
        order=policy,
        opened=len(opened),
        unread=len(pending),
        violated=broken,
        gain_on_full_list=[low, high],
        stage=stage,
        stop=stop,
        next=nxt,
        example=witness,
    )
    if stop:
        ans["maximal_rows"] = list(basis) if high else None
    if query is not None:
        subset = core["names"](query)
        require(subset <= set.union(*groups), "query target outside the original list")
        ans["query_gain"] = (gap(basis, subset) if high else 0) if stop else None
    return ans


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("file", type=Path, nargs="?", help="same JSON state as triage.py, default stdin")
    p.add_argument("--policy", choices=POLICIES, default="staged")
    p.add_argument(
        "--query", type=Path, help="JSON list of target IDs to score after a reusable stop"
    )
    args = p.parse_args()
    try:
        raw = sys.stdin.buffer.read() if args.file is None else args.file.read_bytes()
        state = json.loads(raw.decode("utf-8"), object_pairs_hook=core["unique_object"])
        target = None
        if args.query:
            target = json.loads(args.query.read_text(encoding="utf-8"))
            require(isinstance(target, list), "query must be a list")
        out = advise(state, args.policy, target)
    except (ValueError, OSError) as exc:
        p.error(str(exc))
    print(json.dumps(out, indent=2, ensure_ascii=True, allow_nan=False))


if __name__ == "__main__":
    main()
