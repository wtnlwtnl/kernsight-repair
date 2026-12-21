"""Exact detail-cost distributions under uniform priorities or uniform breaking of count ties."""

from __future__ import annotations

import argparse
from collections import Counter
from fractions import Fraction
from functools import cache
from pathlib import Path

from display import summaries
from gain_bounds import Panel, capacity
from records import ROOT, Reader, check, rows
from score import write

DECISIONS = ("sign", "exact")
ORDERS = ("uniform", "tied_total")


def next_rows(panel, observed, state, order):
    """No access to unopened outcomes. Once skipped, a row stays irrelevant."""
    check(order in ORDERS, "unknown order")
    room = tuple(d - v for d, v in zip(panel.total, state.seen, strict=True))
    choices = [
        i
        for i in panel.active
        if i not in observed
        and (capacity(panel.bounds[i], room) or sum(panel.bounds[i]) > state.largest)
    ]
    check(choices, "undecided with no possible next query")
    if order == "uniform":
        return choices
    scores = {i: -1 if panel.headers[i] is None else sum(panel.headers[i]) for i in choices}
    limit = max(scores.values())
    return [i for i in choices if scores[i] == limit]


def distribution(panel, hits, order, decision):
    """Cost to decide from a uniform next choice. Cache by the subset revealed."""
    check(decision in DECISIONS and order in ORDERS, "unknown decision or ordering")
    check(len(hits) == len(panel.headers), "row count")
    panel.evaluate(dict(enumerate(hits)))

    @cache
    def outcomes(mask):
        visible = {i: hits[i] for i in panel.active if mask & (1 << i)}
        state = panel.evaluate(visible)
        if getattr(state, decision):
            return {len(visible): Fraction(1)}
        choices = next_rows(panel, visible, state, order)
        out = Counter()
        for i in choices:
            for n, probability in outcomes(mask | (1 << i)).items():
                out[n] += probability / len(choices)
        return dict(out)

    result = outcomes(0)
    outcomes.cache_clear()
    check(sum(result.values()) == 1 and min(result.values()) > 0, "invalid probabilities")
    return result


def evaluate(window, event, headers, expected):
    keys = event.flags()
    hits, unknown = event.bits(keys)
    check(keys and not any(unknown), "incomplete event")
    primary = sum(1 << j for j, k in enumerate(keys) if event.cells[k]["category"] == "primary")
    panel = Panel(headers, primary, len(keys), event.orders()["path"])
    n = len(panel.active)
    check(int(expected["n"]) == len(headers), "roster")
    gain = panel.evaluate(dict(enumerate(hits))).low
    check(gain == int(expected["gain"]), "gain mismatch")
    for decision in DECISIONS:
        k = int(expected[decision + "_min"])
        display = int(expected["display_" + decision])
        adaptive = int(expected["capacity_" + decision])
        for order in ORDERS:
            dist = distribution(panel, hits, order, decision)
            avg = sum(i * prob for i, prob in dist.items())
            if order == "uniform":
                check(min(dist) == k and adaptive in dist, "inconsistent optimum or adaptive cost")
                check(avg <= Fraction(k * (n + 1), k + 1), "expected last location exceeded")
            check(k <= min(dist) and display in dist, "deterministic cost missing")
            yield (
                dict(
                    window=window,
                    event=event.pr,
                    decision=decision,
                    order=order,
                    positive=int(gain > 0),
                    active=n,
                    minimum=k,
                    descending=display,
                    capacity=adaptive,
                    best=min(dist),
                    worst=max(dist),
                    expected=float(avg),
                    optimal_probability=float(dist.get(k, 0)),
                    below_descending=float(sum(p for c, p in dist.items() if c < display)),
                    above_descending=float(sum(p for c, p in dist.items() if c > display)),
                ),
                dist,
            )


def aggregate(records):
    for window in ("main", "later"):
        for decision in DECISIONS:
            for order in ORDERS:
                for name, flag in [("all", None), ("positive", 1), ("zero", 0)]:
                    selected = [
                        (r, d)
                        for r, d in records
                        if (r["window"], r["decision"], r["order"]) == (window, decision, order)
                        and (flag is None or r["positive"] == flag)
                    ]
                    check(selected, "empty comparison")
                    mean_cost = sum(p * i for _, d in selected for i, p in d.items())
                    minimum = sum(r["minimum"] for r, _ in selected)
                    deterministic = sum(r["descending"] for r, _ in selected)
                    yield dict(
                        window=window,
                        decision=decision,
                        order=order,
                        subset=name,
                        panels=len(selected),
                        immediate=sum(r["minimum"] == 0 for r, _ in selected),
                        invariant=sum(len(d) == 1 for _, d in selected),
                        variable=sum(len(d) > 1 for _, d in selected),
                        can_beat_descending=sum(r["best"] < r["descending"] for r, _ in selected),
                        can_lose_to_descending=sum(r["worst"] > r["descending"] for r, _ in selected),
                        minimum=minimum,
                        descending=deterministic,
                        adaptive=sum(r["capacity"] for r, _ in selected),
                        best=sum(r["best"] for r, _ in selected),
                        worst=sum(r["worst"] for r, _ in selected),
                        expected=float(mean_cost),
                        excess=float(mean_cost - deterministic),
                        expected_optima=float(sum(d.get(r["minimum"], 0) for r, d in selected)),
                    )


def analyze(counts, inputs):
    existing = {(t["window"], int(t["event"])): t for t in rows(inputs / "gain_panels.csv")}
    result = []
    for window, base in (("main", ROOT), ("later", ROOT / "later")):
        cohort = Reader(base / "archive")
        data = summaries(cohort, window, counts)
        for event in cohort.cohort():
            keys = event.flags()
            if not keys or len(event.common(keys)) != len(keys):
                continue
            headers = [data[event.pr][m.number][0] for m in event.meta]
            result.extend(evaluate(window, event, headers, existing.pop((window, event.pr))))
    check(not existing, "panel missing")
    histogram = []
    for item, dist in result:
        for cost, p in sorted(dist.items()):
            histogram.append(
                dict(
                    **{k: item[k] for k in ("window", "event", "decision", "order")},
                    details=cost,
                    numerator=p.numerator,
                    denominator=p.denominator,
                )
            )
    return dict(
        costs=[r for r, _ in result],
        distribution=histogram,
        summary=list(aggregate(result)),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--counts", type=Path, default=ROOT / "context")
    parser.add_argument("--input", type=Path, default=ROOT / "results")
    parser.add_argument("--output", type=Path, default=ROOT / "results")
    args = parser.parse_args()
    for tag, data in analyze(args.counts, args.input).items():
        write(args.output / ("order_" + tag + ".csv"), data)
        print(tag, len(data))
