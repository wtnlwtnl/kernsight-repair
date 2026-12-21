"""Compare two alternative removals on the same inputs and source backgrounds.

If T = H + i + j, removing i beats removing j exactly when
y(H + i) > y(H + j). The common T cancels, even at W. A positive
difference does not imply either removal helps relative to T.
"""

from __future__ import annotations

from itertools import combinations

from decisions import GRID, LETTERS
from records import check


def swap_rows(costs, label):
    """Six unordered pairs, each in four matched source backgrounds."""
    for i, j in combinations(LETTERS, 2):
        rest = "".join(c for c in LETTERS if c not in (i, j))
        for n, h in enumerate(("", *rest, rest)):
            left, right = label(h + i), label(h + j)
            x, y = costs[left], costs[right]
            yield dict(
                i=i,
                j=j,
                background=h,
                position=n,
                removed_i=right,
                removed_j=left,
                diff=x.mid - y.mid,
                least=x.low - y.high,
                most=x.high - y.low,
                winner=i if x.mid > y.mid else j if x.mid < y.mid else "=",
                separated=i if x.low > y.high else j if x.high < y.low else "?",
            )


def ranks(rows, kind, m):
    """Wins by PR and context, with ties / overlapping ranges left unresolved."""
    first, last, stable = [], [], []
    top_first, top_last, flips, hidden = [], [], [], []
    for name in LETTERS:
        selected = [r for r in rows if name in (r["i"], r["j"])]
        check(len(selected) == 12, "incomplete rank comparison")
        wins = [r["position"] for r in selected if r[kind] == name]
        if wins.count(0) == 3:
            first.append(name)
        if wins.count(3) == 3:
            last.append(name)
        if len(wins) == 12:
            stable.append(name)
        if kind == "winner":
            for pos, target in [(0, top_first), (3, top_last)]:
                if all(r[kind] in (name, "=") for r in selected if r["position"] == pos):
                    target.append(name)
    for i, j in combinations(LETTERS, 2):
        outcomes = {r["position"]: r[kind] for r in rows if (r["i"], r["j"]) == (i, j)}
        a, b = outcomes[0], outcomes[3]
        if {a, b} == {i, j}:
            flips.append(i + j)
        if a == b and a in (i, j) and any(outcomes[p] in (i, j) and outcomes[p] != a for p in (1, 2)):
            hidden.append(i + j)
    out = dict(
        strict_first="".join(first),
        strict_last="".join(last),
        strict_all="".join(stable),
        reversals=" ".join(flips),
        intermediate=" ".join(hidden),
        match_first=int(m in first) if m else "",
        match_last=int(m in last) if m else "",
        match_all=int(m in stable) if m else "",
        match_wins=sum(r[kind] == m for r in rows) if m else "",
        match_flips=sum(m in pair for pair in flips) if m else "",
        match_intermediate=sum(m in pair for pair in hidden) if m else "",
    )
    if kind == "winner":
        check(top_first and top_last, "missing maximum")
        out.update(first="".join(top_first), last="".join(top_last))
    return out


def study(menu, keys, metadata, rebuild):
    check(menu.complete, "requires all sixteen subsets including P")

    def label(keep):
        return menu.states["".join(c for c in LETTERS if c not in keep)]

    swaps, ranks_table, checks = [], [], []
    for k in keys:
        flags = metadata[k]["signs"]
        check(len(flags) == 4 and flags.count("+") <= 1, "not the planned match design")
        m = LETTERS[flags.index("+")] if "+" in flags else ""
        data = {label: row[k] for label, row in menu.values.items()}
        p, w = data[menu.parent], data[menu.whole]
        desc = dict(cell=k, benchmark=metadata[k]["benchmark"], match=m)
        pairs = list(swap_rows(data, label))
        swaps.extend(dict(**desc, **r) for r in pairs)
        ordinary = ranks(pairs, "winner", m)
        interval = ranks(pairs, "separated", m)
        removed = {c: data[menu.states[c]] for c in LETTERS}
        # Independent endpoint check using the four states adjacent to P and W.
        cheapest = min(y.mid for y in removed.values())
        highest = max(data[menu.additions[c]].mid for c in LETTERS)
        check(
            ordinary["first"] == "".join(c for c in LETTERS if data[menu.additions[c]].mid == highest)
            and ordinary["last"] == "".join(c for c in LETTERS if removed[c].mid == cheapest),
            "swapped endpoints",
        )
        ranks_table.append(
            dict(
                **desc,
                **ordinary,
                **{"range_" + key: v for key, v in interval.items()},
                w_bp=10000 * (w.mid - p.mid) / p.mid,
                **{"saving_" + c: 10000 * (w.mid - y.mid) / w.mid for c, y in removed.items()},
            )
        )
        for base, b in [("original", w), ("rebuild", rebuild[k])]:
            for method, record in (("observed", ordinary), ("range", interval)):
                strict = method == "range"
                for bp in GRID.values():
                    bottom = b.low if strict else b.mid
                    passing = "".join(
                        c
                        for c, y in removed.items()
                        if (y.high if strict else y.mid) * 10000 <= bottom * (10000 - bp)
                    )
                    checks.append(
                        dict(
                            **desc,
                            base=base,
                            method=method,
                            bp=bp,
                            w_excess=int(
                                bottom * 10000 > (p.high if strict else p.mid) * (10000 + bp)
                            ),
                            qualifies=passing,
                            any_saving=int(bool(passing)),
                            match_saves=int(m in passing) if m else "",
                            match_best_saves=int(m in passing and record["match_last"]) if m else "",
                            match_stable_saves=int(m in passing and record["match_all"]) if m else "",
                        )
                    )
    return dict(
        substitutions=swaps,
        removal_ranks=ranks_table,
        removal_checks=checks,
        rank_summary=list(summarize(ranks_table, checks)),
    )


def summarize(orders, checks):
    """Keep all equally good first choices, one row per reference leader."""
    matches = {r["cell"]: r["match"] for r in orders}
    sizes = {c: list(matches.values()).count(c) for c in LETTERS}
    leaders = [k for k, n in sizes.items() if n == max(sizes.values()) and n > 0]
    relevant = {k for k, m in matches.items() if m}
    groups = {"matched": relevant, "unmatched": set(matches) - relevant}
    for c in leaders:
        groups["beyond_" + c] = {k for k in relevant if matches[k] != c}
    for group, subset in groups.items():
        if not subset:
            continue
        rows = [r for r in orders if r["cell"] in subset]
        for base in ("original", "rebuild"):
            for method in ("observed", "range"):
                prefix = "" if method == "observed" else "range_"

                for bp in GRID.values():
                    cc = [
                        r
                        for r in checks
                        if r["cell"] in subset
                        and (r["base"], r["method"], r["bp"]) == (base, method, bp)
                    ]
                    check(len(cc) == len(subset), "missing cost check")
                    yield dict(
                        group=group,
                        base=base,
                        method=method,
                        bp=bp,
                        keys=len(cc),
                        w_excess=sum(r["w_excess"] for r in cc),
                        any_saving=sum(r["any_saving"] for r in cc),
                        stable=sum(bool(r[prefix + "strict_all"]) for r in rows),
                        flip=sum(bool(r[prefix + "reversals"]) for r in rows),
                        intermediate=sum(bool(r[prefix + "intermediate"]) for r in rows),
                        **{
                            k: sum(r[prefix + k] for r in rows) if group != "unmatched" else ""
                            for k in ("match_first", "match_last", "match_all")
                        },
                        **{
                            k: sum(r[k] for r in cc) if group != "unmatched" else ""
                            for k in ("match_saves", "match_best_saves", "match_stable_saves")
                        },
                    )
