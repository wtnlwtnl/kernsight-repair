"""Sharp bounds on additional matches after reading only part of a summarized comparison."""

from __future__ import annotations

import argparse
from itertools import combinations
from pathlib import Path
from typing import NamedTuple

from bounds import union_masks
from certificates import minimum, valid
from display import demand_order, ranked, summaries
from records import ROOT, Reader, check
from score import write

POLICIES = ("path", "display", "capacity")


class State(NamedTuple):
    seen: tuple[int, int]
    largest: int
    low: int
    high: int
    union_high: int

    @property
    def count(self):
        return sum(self.seen)

    @property
    def sign(self):
        return self.low > 0 or self.high == 0

    @property
    def exact(self):
        return self.low == self.high

    @property
    def union_exact(self):
        return self.count == self.union_high


def level(amount, capacities):
    """Least peak row load sufficient for this cut, with integral supplies."""
    if amount == 0:
        return 0
    remaining = amount
    entries = sorted(capacities)
    for i, b in enumerate(entries):
        n = len(entries) - i
        if n * b >= remaining:
            return (remaining + n - 1) // n
        remaining -= b
    raise ValueError("insufficient cut capacity")


def split(mask, primary):
    a = (mask & primary).bit_count()
    return a, mask.bit_count() - a


def capacity(bounds, counts):
    return min(bounds[0], counts[0]) + min(bounds[1], counts[1])


def envelope(total, seen, largest, pending):
    """pending holds per-row category bounds. No hidden identities needed."""
    check(
        0 <= largest <= sum(seen) and all(0 <= x <= y for x, y in zip(seen, total, strict=True)),
        "inconsistent state",
    )
    lower = sum(seen) - max([largest] + [capacity(b, seen) for b in pending])
    primary = [b[0] for b in pending]
    secondary = [b[1] for b in pending]
    a = min(total[0] - seen[0], sum(primary))
    b = min(total[1] - seen[1], sum(secondary))
    peak = max(
        largest, level(a, primary), level(b, secondary), level(a + b, [x + y for x, y in pending])
    )
    upper = sum(seen) + a + b
    check(0 <= lower <= upper - peak, "invalid bounds")
    return State(seen, largest, lower, upper - peak, upper)


class Panel:
    """Expose totals, category masks and summary bounds only. Use a callback to open a detail."""

    def __init__(self, headers, primary, width, path):
        self.full = (1 << width) - 1
        check(
            0 <= primary <= self.full and width > 0 and sorted(path) == list(range(len(headers))),
            "setup",
        )
        self.primary = primary
        self.total = split(self.full, primary)
        self.headers = list(headers)
        self.path = list(path)
        self.display = ranked(self.path, headers)
        self.bounds = []
        for row in headers:
            a, b = self.total if row is None else row
            check(all(type(t) is int and t >= 0 for t in (a, b)), "invalid bound")
            self.bounds.append((min(a, self.total[0]), min(b, self.total[1])))
        self.active = [i for i, (x, y) in enumerate(self.bounds) if x or y]

    def evaluate(self, details):
        observed = union_masks(details.values())
        check(
            0 <= observed <= self.full
            and all(
                0 <= i < len(self.headers) and valid(self.headers[i], v, self.primary)
                for i, v in details.items()
            ),
            "unexpected result",
        )
        seen = split(observed, self.primary)
        largest = max((v.bit_count() for v in details.values()), default=0)
        rest = [self.bounds[i] for i in self.active if i not in details]
        return envelope(self.total, seen, largest, rest)

    def choose(self, policy, state, opened):
        check(policy in POLICIES, "order")
        order = self.display if policy == "display" else self.path
        room = tuple(t - v for t, v in zip(self.total, state.seen, strict=True))
        opportunities = {i: capacity(self.bounds[i], room) for i in order if i not in opened}
        viable = [i for i, v in opportunities.items() if v or sum(self.bounds[i]) > state.largest]
        check(viable, "uncertainty with no relevant row")
        if policy != "capacity":
            return viable[0]
        if any(opportunities.values()):
            return max(viable, key=opportunities.get)
        return max(viable, key=lambda i: sum(self.bounds[i]))

    def walk(self, policy, lookup):
        """Yield the state before any query and after each query until G is known."""
        details = {}
        while True:
            state = self.evaluate(details)
            yield tuple(details), state
            if state.exact:
                break
            i = self.choose(policy, state, details)
            details[i] = lookup(i)


def optima(panel, hits):
    """Hindsight references. Inactive rows can only be empty."""
    first = None
    for n in range(len(panel.active) + 1):
        for ix in combinations(panel.active, n):
            s = panel.evaluate({i: hits[i] for i in ix})
            if s.sign and first is None:
                first = ix
            if s.exact:
                check(first is not None, "stronger answer before weaker answer")
                return first, ix
    raise ValueError("no full certificate")


def record(window, e, headers, *, pooled=False):
    keys = e.flags()
    hits, unknown = e.bits(keys)
    check(not any(unknown), "requires complete rows")
    primary = sum(1 << j for j, k in enumerate(keys) if e.cells[k]["category"] == "primary")
    path = e.orders()["path"]
    if pooled:
        primary = (1 << len(keys)) - 1
        headers = [None if b is None else (sum(b), 0) for b in headers]
    p = Panel(headers, primary, len(keys), path)
    complete = p.evaluate(dict(enumerate(hits)))
    check(complete.exact, "uncertain final answer")
    starter = p.evaluate({})
    sign_opt, exact_opt = optima(p, hits)
    union_order = demand_order(path, headers, primary, len(keys), hits.__getitem__)
    after = p.evaluate({i: hits[i] for i in union_order})
    check(after.union_exact, "union still unknown")
    possible = [(p.primary if a else 0) | ((p.full ^ p.primary) if b else 0) for a, b in p.bounds]
    union_min = minimum(hits, possible)[1]

    def members(ix):
        return " ".join(str(e.meta[i].number) for i in ix)

    head = dict(
        window=window,
        event=e.pr,
        d=len(keys),
        n=len(hits),
        positive=int(complete.low > 0),
        gain=complete.low,
        initial_upper=starter.high,
        initial_union=starter.union_high,
        union_min=union_min,
        union_cost=len(union_order),
        union_low=after.low,
        union_high=after.high,
        union_sign=int(after.sign),
        union_exact=int(after.exact),
        sign_min=len(sign_opt),
        exact_min=len(exact_opt),
        sign_witness=members(sign_opt),
        exact_witness=members(exact_opt),
    )
    trace = []
    for policy in POLICIES:
        walk = list(p.walk(policy, hits.__getitem__))
        sign = next(len(ix) for ix, s in walk if s.sign)
        exact = len(walk[-1][0])
        check(len(sign_opt) <= sign <= exact and len(exact_opt) <= exact, "minimum")
        head[policy + "_sign"] = sign
        head[policy + "_exact"] = exact
        head[policy + "_full_at_sign"] = int(walk[sign][1].union_exact)
        head[policy + "_full_at_exact"] = int(walk[-1][1].union_exact)
        lo, hi = 0, len(keys)
        for ix, state in walk:
            check(lo <= state.low <= complete.low <= state.high <= hi, "interval or containment")
            lo, hi = state.low, state.high
            trace.append(
                dict(
                    window=window,
                    event=e.pr,
                    policy=policy,
                    opened=len(ix),
                    member=e.meta[ix[-1]].number if ix else None,
                    known_union=state.count,
                    possible_union=state.union_high,
                    observed_best=state.largest,
                    low=lo,
                    high=hi,
                    sign=int(state.sign),
                    exact=int(state.exact),
                )
            )
    return head, trace


def groups(data):
    for window in ("main", "later"):
        for tag in ("all", "gain", "zero"):
            rows = [
                r
                for r in data
                if r["window"] == window and (tag == "all" or r["positive"] == int(tag == "gain"))
            ]
            for goal in ("sign", "exact"):
                for order in POLICIES:
                    score = order + "_" + goal
                    costs = [r[score] for r in rows]
                    oracle = [r[goal + "_min"] for r in rows]
                    yield dict(
                        window=window,
                        subset=tag,
                        decision=goal,
                        policy=order,
                        n=len(rows),
                        empty=sum(v == 0 for v in costs),
                        details=sum(costs),
                        minimum=sum(oracle),
                        attained=sum(a == b for a, b in zip(costs, oracle, strict=True)),
                        above=sum(costs) - sum(oracle),
                        capacity_fewer=sum(r["capacity_" + goal] < r[score] for r in rows),
                        capacity_more=sum(r["capacity_" + goal] > r[score] for r in rows),
                        cheapest_union=sum(r["union_min"] for r in rows),
                        union_opens=sum(r["union_cost"] for r in rows),
                        uncertain_at_union=sum(not r["union_" + goal] for r in rows),
                        before_union=sum(not r[order + "_full_at_" + goal] for r in rows),
                    )


def analyze(folder):
    cases = []
    details = []
    pooled = []
    for window, base in (("main", ROOT), ("later", ROOT / "later")):
        reader = Reader(base / "archive")
        display = summaries(reader, window, folder)
        for event in reader.cohort():
            keys = event.flags()
            if not keys or len(event.common(keys)) != len(keys):
                continue
            headers = [display[event.pr][m.number][0] for m in event.meta]
            case, trace = record(window, event, headers)
            cases.append(case)
            details.extend(trace)
            basic, _ = record(window, event, headers, pooled=True)
            check(
                all(
                    case[k] <= basic[k]
                    for k in ("sign_min", "exact_min", "union_min", "initial_upper")
                ),
                "ignoring categories improved the bound",
            )
            pooled.append(basic)
    return dict(
        panels=cases,
        steps=details,
        summary=list(groups(cases)),
        pooled=pooled,
        pooled_summary=list(groups(pooled)),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", type=Path, default=ROOT / "context")
    p.add_argument("--output", type=Path, default=ROOT / "results")
    opt = p.parse_args()
    for name, items in analyze(opt.input).items():
        write(opt.output / ("gain_" + name + ".csv"), items)
        print(name, len(items))
