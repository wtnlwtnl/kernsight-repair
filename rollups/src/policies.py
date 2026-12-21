"""Online access to a fixed table of single-version probes, plus exact reference values."""

from __future__ import annotations

from math import comb
from typing import NamedTuple

from bounds import union_masks

BUDGETS = (1, 2, 3, 5)


class Outcome(NamedTuple):
    cost: float
    matched: float


def run(order, tiers, lookup, width, rule, budget=None):
    """Use PR path tiers and the returned prefix only. Never ask for a hidden label."""
    n = len(order)
    if not n or len(tiers) != n or set(order) != set(range(n)) or width <= 0:
        raise ValueError("bad replay design")
    if rule not in {"first", "one_more", "tier", "budget", "all"}:
        raise ValueError("unknown strategy")
    if rule == "budget" and (budget is None or budget < 1):
        raise ValueError("positive budget required")
    found = 0
    first = None
    for pos, i in enumerate(order, 1):
        observed = lookup(i)
        if not isinstance(observed, int) or observed < 0 or observed.bit_length() > width:
            raise ValueError("invalid result")
        found |= observed
        if found and first is None:
            first = pos
        if rule == "all":
            continue
        # Cost at fixed budgets counts a prefix even when everything is matched.
        if rule == "budget":
            if pos >= budget:
                break
            continue
        if found.bit_count() == width:
            break
        if first is not None:
            if rule == "first" or (rule == "one_more" and pos >= first + 1):
                break
            if rule == "tier" and (pos == n or tiers[i] != tiers[order[pos]]):
                break
    return Outcome(pos, found.bit_count())


def random_first(hits):
    n = len(hits)
    nonempty = [h.bit_count() for h in hits if h]
    if not nonempty:
        return Outcome(n, 0)
    return Outcome((n + 1) / (1 + len(nonempty)), sum(nonempty) / len(nonempty))


def random_budget(hits, k):
    """Expected coverage in k draws without replacement, by linearity."""
    n = len(hits)
    k = min(n, k)
    if n == 0 or k < 1:
        raise ValueError("empty order or budget")
    all_bits = union_masks(hits)
    count = 0
    denom = comb(n, k)
    while all_bits:
        one = all_bits & -all_bits
        misses = sum(not (h & one) for h in hits)
        count += denom - comb(misses, k)
        all_bits ^= one
    return Outcome(k, count / denom)


def random_all_evidence(hits):
    """Probability a uniform first match covers the full attainable union."""
    union = union_masks(hits)
    return sum(u == union for u in hits) / sum(bool(u) for u in hits) if union else 1.0


def ceiling(hits):
    return max(h.bit_count() for h in hits), union_masks(hits).bit_count()


def prefix_coverage(hits, order):
    found = 0
    for i in order:
        found |= hits[i]
        yield found.bit_count()


def replays(event, keys):
    d = len(keys)
    hits, unknown = event.bits(keys)
    if not hits or any(unknown) or not d:
        raise ValueError("a complete nonempty panel is required")
    n = len(hits)
    tiers = [m.tier for m in event.meta]
    base = dict(event=event.pr, n=n, d=d, union=union_masks(hits).bit_count())
    for name, order in event.orders().items():
        for rule in ("first", "one_more", "tier"):
            if rule == "tier" and name != "path":
                continue
            out = run(order, tiers, hits.__getitem__, d, rule)
            yield dict(
                **base,
                policy=f"{name}_{rule}",
                queries=out.cost,
                matched=out.matched,
                missed_any=int(out.matched < base["union"]),
            )
    out = random_first(hits)
    yield dict(
        **base,
        policy="random_first",
        queries=out.cost,
        matched=out.matched,
        missed_any=1 - random_all_evidence(hits),
    )
    yield dict(**base, policy="all", queries=n, matched=base["union"], missed_any=0)


def budgets(event, keys):
    """Return exact coverage at all k and the per-order anytime curves."""
    hits, unknown = event.bits(keys)
    if any(unknown) or not keys:
        raise ValueError("a complete nonempty panel is required")
    curves = {name: list(prefix_coverage(hits, order)) for name, order in event.orders().items()}
    n = len(hits)
    for k in range(1, max(n, max(BUDGETS)) + 1):
        yield dict(
            event=event.pr,
            n=n,
            d=len(keys),
            budget=k,
            queries=min(n, k),
            random=random_budget(hits, k).matched,
            **{name: curve[min(n, k) - 1] for name, curve in curves.items()},
        )
