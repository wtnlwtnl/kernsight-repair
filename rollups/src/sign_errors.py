"""When can one certify whether more matches exist under a possible undercount?"""

from __future__ import annotations

import argparse
from itertools import combinations
from pathlib import Path
from typing import NamedTuple

from bounds import union_masks
from certificates import changes, valid
from display import summaries
from gain_bounds import Panel, capacity, split
from records import ROOT, Reader, check
from score import write

MODES = ("trusted", "one_count", "one_row")


class Outcome(NamedTuple):
    answer: bool
    opened: tuple[int, ...]
    noticed: bool
    fallback: bool


def sign(hits):
    return union_masks(hits).bit_count() > max((x.bit_count() for x in hits), default=0)


def excess(mask, primary, bounds):
    counts = split(mask, primary)
    return sum(max(c - b, 0) for c, b in zip(counts, bounds, strict=True))


def trusted_sign(total, seen, largest, pending):
    """Decide only the sign in one scan, without optimizing the amount or sorting."""
    v = sum(seen)
    if v == 0:
        # A positive completion needs two rows and two distinct feasible keys.
        active = 0
        possible = [False] * len(total)
        for bound in pending:
            useful = False
            for t, (cap, count) in enumerate(zip(bound, total, strict=True)):
                if cap and count:
                    useful = possible[t] = True
            active += useful
        keys = sum(n for n, present in zip(total, possible, strict=True) if present)
        return None if active >= 2 and keys >= 2 else False
    if largest == v:
        # One more singleton outside V would suffice to extend the union.
        left = tuple(n - x for n, x in zip(total, seen, strict=True))
        extends = any(cap and need for b in pending for cap, need in zip(b, left, strict=True))
        return None if extends else False
    # Empty unread rows preserve the current gain. A row that can contain
    # the whole observed union yields a zero-gain completion.
    can_cover = any(all(cap >= count for cap, count in zip(b, seen, strict=True)) for b in pending)
    return None if can_cover else True


def decide(total, seen, largest, pending, allowance):
    """Decide G > 0 under any unspent allowance. None means both signs remain possible."""
    check(allowance in MODES, "unknown error model")
    v = sum(seen)
    d = sum(total)
    if d == 1 or largest == d:
        return False
    if not pending:
        return v > largest
    if allowance == "trusted":
        return trusted_sign(total, seen, largest, pending)
    if not v:
        # With the one fault, two different singletons are necessary and sufficient.
        return None if len(pending) >= 2 and any(map(any, pending)) else False
    # Unless the full target fits on an observed row, a positive completion is
    # possible. Keep an existing gain, or add a new singleton on the faulty row.
    if allowance == "one_row":
        return None
    best = max(capacity(b, seen) for b in pending)
    return True if v > max(largest, best + 1) else None


def replay(panel, mode, lookup):
    """Inspect only through lookup, updating the error allowance with exact details."""
    check(mode in MODES, "unknown error model")
    opened = {}
    covered = biggest = 0
    allowance = mode
    while True:
        pending = [panel.bounds[i] for i in panel.display if i not in opened]
        seen = split(covered, panel.primary)
        decision = decide(panel.total, seen, biggest, pending, allowance)
        if decision is not None:
            return Outcome(decision, tuple(opened), mode != allowance, False)
        if allowance == "trusted":
            # Identical order and skip rule to the unperturbed replay, even if
            # an already inspected bound proved wrong and consumed the allowance.
            room = tuple(n - x for n, x in zip(panel.total, seen, strict=True))
            i = next(
                i
                for i in panel.display
                if i not in opened
                and (capacity(panel.bounds[i], room) or sum(panel.bounds[i]) > biggest)
            )
        else:
            i = next(i for i in panel.display if i not in opened)
        mask = lookup(i)
        check(0 <= mask <= panel.full, "hit outside target")
        opened[i] = mask
        covered |= mask
        biggest = max(biggest, mask.bit_count())
        cost = excess(mask, panel.primary, panel.bounds[i])
        if cost:
            if allowance == "trusted" or (allowance == "one_count" and cost > 1):
                for j in panel.display:
                    if j not in opened:
                        opened[j] = lookup(j)
                return Outcome(sign(list(opened.values())), tuple(opened), True, True)
            allowance = "trusted"


def minimum(panel, hits, mode):
    """Smallest certificate on a consistent record, compressing zero rows by symmetry."""
    check(
        len(hits) == len(panel.bounds)
        and all(valid(h, m, panel.primary) for h, m in zip(panel.headers, hits, strict=True)),
        "requires a consistent full record",
    )
    inactive = [i for i in panel.path if i not in panel.active]
    desired = sign(hits)
    n = len(hits)
    # If positive, an arbitrary unread row could exactly reproduce the
    # observed union. This proves a lower bound of n and all n suffice.
    if mode == "one_row" and desired:
        return tuple(range(n))
    # All inactive rows are empty, so inspecting some of them can only
    # change a decision at the transitions to one or zero remaining rows.
    best = tuple(range(n))
    for k in range(len(panel.active) + 1):
        if k >= len(best):
            break
        for ix in combinations(panel.active, k):
            shown = [hits[i] for i in ix]
            v = split(union_masks(shown), panel.primary)
            m = max((x.bit_count() for x in shown), default=0)
            rest = [panel.bounds[i] for i in panel.active if i not in ix]
            for z in sorted({0, n - k - 1, n - k}):
                if not 0 <= z <= len(inactive) or k + z >= len(best):
                    continue
                pending = rest + [(0, 0)] * (len(inactive) - z)
                verdict = decide(panel.total, v, m, pending, mode)
                if verdict is not None:
                    check(verdict == desired, "certificate does not agree with true value")
                    best = ix + tuple(inactive[:z])
                    break
    return tuple(sorted(best))


def experiment(e, headers, window):
    keys = e.flags()
    hits, unknown = e.bits(keys)
    check(not any(unknown), "missing comparison")
    path = e.orders()["path"]
    primary = sum(1 << j for j, k in enumerate(keys) if e.cells[k]["category"] == "primary")
    panel = Panel(headers, primary, len(keys), path)
    answer = sign(hits)
    evidence = dict(window=window, event=e.pr, positive=int(answer), rows=len(hits))
    cases, stress = [], []
    for mode in MODES:
        choice = replay(panel, mode, hits.__getitem__)
        witness = minimum(panel, hits, mode)
        check(
            choice.answer == answer and not choice.noticed and len(witness) <= len(choice.opened),
            "incorrect stopping decision",
        )
        cases.append(
            dict(
                **evidence,
                mode=mode,
                minimum=len(witness),
                details=len(choice.opened),
                witness=" ".join(str(e.meta[i].number) for i in witness),
                inspected=" ".join(str(e.meta[i].number) for i in choice.opened),
            )
        )
    for i, kind, part, bound in changes(headers):
        altered = list(headers)
        altered[i] = bound
        p = Panel(altered, primary, len(keys), path)
        for mode in ("trusted", "one_row" if kind == "blank" else "one_count"):
            choice = replay(p, mode, hits.__getitem__)
            correct = choice.answer == answer
            check(mode == "trusted" or (correct and not choice.fallback), "protected result")
            stress.append(
                dict(
                    **evidence,
                    member=e.meta[i].number,
                    kind=kind,
                    part=part,
                    mode=mode,
                    detected=int(choice.noticed),
                    fallback=int(choice.fallback),
                    wrong=int(not correct),
                    details=len(choice.opened),
                )
            )
    return cases, stress


def subsets(records):
    for window in ("main", "later"):
        group = [r for r in records if r["window"] == window]
        for label in ("all", "gain", "zero"):
            yield (
                window,
                label,
                [r for r in group if label == "all" or bool(r["positive"]) == (label == "gain")],
            )


def aggregates(cases):
    for window, subset, group in subsets(cases):
        for mode in MODES:
            rows = [r for r in group if r["mode"] == mode]
            yield dict(
                window=window,
                subset=subset,
                mode=mode,
                n=len(rows),
                rows=sum(r["rows"] for r in rows),
                minimum=sum(r["minimum"] for r in rows),
                details=sum(r["details"] for r in rows),
                attained=sum(r["minimum"] == r["details"] for r in rows),
                full=sum(r["details"] == r["rows"] for r in rows),
                immediate=sum(r["details"] == 0 for r in rows),
            )


def fault_totals(records):
    for window, subset, group in subsets(records):
        for kind in ("minus_one", "blank"):
            for mode in MODES:
                rows = [r for r in group if (r["kind"], r["mode"]) == (kind, mode)]
                if rows:
                    yield dict(
                        window=window,
                        subset=subset,
                        kind=kind,
                        mode=mode,
                        n=len(rows),
                        wrong=sum(r["wrong"] for r in rows),
                        events_wrong=len({r["event"] for r in rows if r["wrong"]}),
                        detected=sum(r["detected"] for r in rows),
                        fallback=sum(r["fallback"] for r in rows),
                        details=sum(r["details"] for r in rows),
                        rows=sum(r["rows"] for r in rows),
                    )


def analyze(folder):
    cases = []
    stress = []
    for window, base in (("main", ROOT), ("later", ROOT / "later")):
        reader = Reader(base / "archive")
        table = summaries(reader, window, folder)
        for e in reader.cohort():
            keys = e.flags()
            if not keys or len(e.common(keys)) != len(keys):
                continue
            headers = [table[e.pr][x.number][0] for x in e.meta]
            exact, faults = experiment(e, headers, window)
            cases.extend(exact)
            stress.extend(faults)
    return dict(
        panels=cases,
        summary=list(aggregates(cases)),
        faults=stress,
        stress=list(fault_totals(stress)),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", type=Path, default=ROOT / "context")
    p.add_argument("--output", type=Path, default=ROOT / "results")
    opt = p.parse_args()
    for name, items in analyze(opt.input).items():
        write(opt.output / ("sign_" + name + ".csv"), items)
        print(name, len(items))
