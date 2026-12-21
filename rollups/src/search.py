"""Replay subset minimization on a fixed Boolean oracle, counting distinct queries."""

from __future__ import annotations

from collections import Counter
from itertools import permutations
from statistics import median

from decisions import DROPS, LETTERS, best, monotonicity
from records import check


class Oracle:
    def __init__(self, states, passing):
        self.states = states
        self.passing = passing
        self.tried = {}

    def __call__(self, drop):
        name = self.states["".join(sorted(drop))]
        if name not in self.tried:
            self.tried[name] = name in self.passing
        return self.tried[name]


def greedy(s, ok):
    while True:
        before = s
        for c in before:
            if ok(s.replace(c, "")):
                s = s.replace(c, "")
        if s == before:
            return s


def partition(s, k):
    check(1 <= k <= len(s), "empty part")
    q, r = divmod(len(s), k)
    start = 0
    for i in range(k):
        end = start + q + (i < r)
        yield s[start:end]
        start = end


def ddmin(s, ok):
    k = 2
    while len(s) > 1:
        parts = tuple(partition(s, k))
        sub = next((x for x in parts if ok(x)), None)
        if sub is not None:
            s, k = sub, 2
            continue
        others = (s.replace(x, "") for x in parts)
        left = next((x for x in others if ok(x)), None)
        if left is not None:
            s, k = left, max(2, k - 1)
        elif k == len(s):
            break
        else:
            k = min(2 * k, len(s))
    return s


def replay(rule, order, oracle):
    if oracle(""):
        return ""
    if not oracle(order):
        return None
    return rule(order, oracle)


def exact_cost(states, passed):
    first = None
    layer = len(DROPS)
    for n, s in enumerate(DROPS, 1):
        if first is None and states[s] in passed:
            first = n
            layer = sum(len(x) <= len(s) for x in DROPS)
    return (first if first is not None else len(DROPS)), layer


def heuristic_summary(states, passed, optimum, rule):
    trials = []
    for p in permutations(LETTERS):
        oracle = Oracle(states, passed)
        key = replay(rule, "".join(p), oracle)
        if key is not None:
            check(
                oracle(key)
                and all(states["".join(sorted(key.replace(i, "")))] not in passed for i in key),
                "not 1-minimal",
            )
        trials.append((states["".join(sorted(key))] if key is not None else None, len(oracle.tried)))
    counts = Counter(str(name) for name, _ in trials)
    queries = [cost for _, cost in trials]
    return dict(
        rule=rule.__name__,
        roster_state=trials[0][0],
        roster_queries=queries[0],
        n_orders=len(trials),
        n_solved=sum(x is not None for x, _ in trials),
        n_minimal_size=sum(x in optimum.ties for x, _ in trials),
        q_low=min(queries),
        q_median=median(queries),
        q_high=max(queries),
        outcomes=" ".join(f"{k}={counts[k]}" for k in sorted(counts)),
    )


def summaries(states, passed, leader):
    check(
        set(states) == set(DROPS) and set(passed) <= set(states.values()), "incomplete search domain"
    )
    check(leader in tuple(LETTERS), "unavailable leader")
    opt = best(passed, {v: len(s) for s, v in states.items()})
    first, layer = exact_cost(states, passed)
    violations = monotonicity(states, passed)
    base = dict(
        **opt.report(),
        zero=int(states[""] in passed),
        all_out=int(states[LETTERS] in passed),
        leader=leader,
        leader_sufficient=int(states[leader] in passed),
        adj_violations=len(violations),
        first_queries=first,
        all_ties_queries=layer,
    )
    for rule in (greedy, ddmin):
        yield dict(**base, **heuristic_summary(states, passed, opt, rule))
