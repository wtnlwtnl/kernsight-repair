"""Exact post-result stopping costs with category counts and arbitrary hidden identities."""

from __future__ import annotations

import argparse
from collections import defaultdict
from fractions import Fraction
from functools import lru_cache
from pathlib import Path

from bounds import union_masks
from display import demand_order, ranked, summaries
from evidence import min_cover
from records import ROOT, Reader, check
from score import write
from thinning import intersection_coefficients


def allowed(headers, primary, width):
    """Return the categories with any possible gain, expressed as sets of keys."""
    full = (1 << width) - 1
    check(0 <= primary <= full, "invalid category mask")
    secondary = full ^ primary
    result = []
    for header in headers:
        if header is None:
            result.append(full)
        else:
            a, b = header
            check(type(a) is int and type(b) is int and min(a, b) >= 0, "invalid header")
            result.append((primary if a else 0) | (secondary if b else 0))
    return result


def valid(header, mask, primary):
    return header is None or (
        (mask & primary).bit_count() <= header[0] and (mask & ~primary).bit_count() <= header[1]
    )


def minimum(hits, possible):
    """Minimum transcript witnessing all hits and ruling out all further ones."""
    union = union_masks(hits)
    forced = {i for i, mask in enumerate(possible) if mask & ~union}
    uncovered = union & ~union_masks(hits[i] for i in forced)
    return len(forced), len(forced) + min_cover([mask & uncovered for mask in hits])


def fixed(order, possible, lookup):
    """Open only if a still uncovered key might be matched. Missing counts allow every key."""
    covered = 0
    taken = []
    for i in order:
        if possible[i] & ~covered:
            covered |= lookup(i)
            taken.append(i)
    return taken


def arbitrary(hits, possible):
    """Expected inspections with a uniform random ordering and the same stopping test."""
    check(
        len(hits) == len(possible)
        and all((h & ~u) == 0 for h, u in zip(hits, possible, strict=True)),
        "unsound counts",
    )
    n = len(hits)
    all_rows = (1 << n) - 1

    @lru_cache(None)
    def others(key):
        return sum(1 << i for i, h in enumerate(hits) if not h & key)

    total = Fraction(0)
    for i, mask in enumerate(possible):
        # Row i opens if, on some allowed key, no earlier member is a hit.
        # An intersection of such events requires i to precede every
        # member matching any of those keys. Exclude i from that union.
        not_hit = []
        while mask:
            key = mask & -mask
            not_hit.append(others(key) | (1 << i))
            mask ^= key
        coefficient = intersection_coefficients(not_hit)
        probability = sum(
            Fraction(weight, 1 + (all_rows ^ mask).bit_count())
            for mask, weight in coefficient.items()
        )
        check(0 <= probability <= 1, "invalid random-order probability")
        total += probability
    return total


def replay(hits, headers, primary, width, path):
    check(
        len(hits) == len(headers) > 0
        and all(valid(t, h, primary) for t, h in zip(headers, hits, strict=True)),
        "header is not an upper bound",
    )
    possible = allowed(headers, primary, width)
    full = (1 << width) - 1
    union = union_masks(hits)
    forced, optimum = minimum(hits, possible)
    shown = min_cover(hits)
    check(shown <= optimum, "certificate below cover")
    under_one = shown if union == full else len(hits)
    check(minimum(hits, [full] * len(hits))[1] == under_one, "underreport bound")
    by_count = ranked(path, headers)
    available = [i for i in by_count if headers[i] is None or sum(headers[i])]
    orders = {
        "positive": available,
        "positive_full": fixed(
            by_count, [full if i in available else 0 for i in range(len(hits))], hits.__getitem__
        ),
        "path": fixed(path, possible, hits.__getitem__),
        "display": fixed(by_count, possible, hits.__getitem__),
        "capacity": demand_order(path, headers, primary, width, hits.__getitem__),
    }
    for name, order in orders.items():
        got = union_masks(hits[i] for i in order)
        check(
            got == union
            and len(order) >= optimum
            and all(i in order or not (m & ~got) for i, m in enumerate(possible)),
            f"incomplete {name}",
        )
    rand = arbitrary(hits, possible)
    check(optimum <= rand <= len(available), "random bounds")
    return dict(
        rows=len(hits),
        shown=shown,
        mandatory=forced,
        minimum=optimum,
        one_untrusted=under_one,
        **{name: len(v) for name, v in orders.items()},
        random=float(rand),
        random_exact=str(rand),
    )


def changes(headers):
    for i, header in enumerate(headers):
        if header is None or not sum(header):
            continue
        yield i, "blank", "both", (0, 0)
        for j, name in enumerate(["primary", "secondary"]):
            if header[j]:
                modified = list(header)
                modified[j] -= 1
                yield i, "minus_one", name, tuple(modified)


def damage(hits, headers, primary, width, path):
    union = union_masks(hits)
    for i, kind, part, new in changes(headers):
        altered = list(headers)
        altered[i] = new
        opened = demand_order(path, altered, primary, width, hits.__getitem__)
        lost = (union & ~union_masks(hits[j] for j in opened)).bit_count()
        corrupt = not valid(new, hits[i], primary)
        noticed = i in opened and corrupt
        check(not lost or (corrupt and not noticed), "a read row cannot hide its own matches")
        yield (
            i,
            dict(
                kind=kind,
                part=part,
                invalid=int(corrupt),
                inspected=int(i in opened),
                detect=int(noticed),
                lost=lost,
                after_fallback=0 if noticed else lost,
                opens=len(hits) if noticed else len(opened),
            ),
        )


def calculate(base, window, folder):
    reader = Reader(base)
    display = summaries(reader, window, folder)
    decisions = []
    altered = []
    for e in reader.cohort():
        keys = e.flags()
        if not keys or len(e.common(keys)) != len(keys):
            continue
        hits, _ = e.bits(keys)
        headers = [display[e.pr][m.number][0] for m in e.meta]
        primary = sum(1 << i for i, k in enumerate(keys) if e.cells[k]["category"] == "primary")
        path = e.orders()["path"]
        data = hits, headers, primary, len(keys), path
        decisions.append(
            dict(
                window=window,
                event=e.pr,
                flags=len(keys),
                attainable=union_masks(hits).bit_count(),
                **replay(*data),
            )
        )
        for idx, row in damage(*data):
            altered.append(dict(window=window, event=e.pr, member=e.meta[idx].number, **row))
    return decisions, altered


def costs(data):
    for window in ("main", "later"):
        group = [r for r in data if r["window"] == window]
        rows = sum(r["rows"] for r in group)
        for key in (
            "shown",
            "mandatory",
            "minimum",
            "positive",
            "positive_full",
            "path",
            "display",
            "random",
            "capacity",
            "one_untrusted",
            "rows",
        ):

            def value(r, field=key):
                return Fraction(r["random_exact"]) if field == "random" else r[field]

            total = sum(value(r) for r in group)
            yield dict(
                window=window,
                method=key,
                panels=len(group),
                rows=rows,
                details=float(total),
                mean=float(total / len(group)),
                above_minimum=float(total - sum(r["minimum"] for r in group)),
                at_minimum=sum(value(r) == r["minimum"] for r in group),
                fewer_than_capacity=sum(value(r) < r["capacity"] for r in group),
                more_than_capacity=sum(value(r) > r["capacity"] for r in group),
            )


def altered_stats(data):
    by = defaultdict(list)
    for row in data:
        by[row["window"], row["kind"]].append(row)
    for (window, kind), group in by.items():
        yield dict(
            window=window,
            kind=kind,
            trials=len(group),
            events=len({r["event"] for r in group}),
            invalid=sum(r["invalid"] for r in group),
            detected=sum(r["detect"] for r in group),
            missed=sum(r["lost"] > 0 for r in group),
            after_fallback=sum(r["after_fallback"] > 0 for r in group),
            affected_events=len({r["event"] for r in group if r["lost"]}),
            max_lost=max(r["lost"] for r in group),
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", type=Path, default=ROOT / "context")
    p.add_argument("--output", type=Path, default=ROOT / "results")
    a = p.parse_args()
    decisions, altered = calculate(ROOT / "archive", "main", a.input)
    later, corrupt = calculate(ROOT / "later/archive", "later", a.input)
    decisions.extend(later)
    altered.extend(corrupt)
    for name, table in dict(
        costs=decisions,
        summary=list(costs(decisions)),
        stress=altered,
        corruptions=list(altered_stats(altered)),
    ).items():
        write(a.output / f"certificate_{name}.csv", table)
        print(name, len(table))
