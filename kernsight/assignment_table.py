"""Exhaustive reference for two editable sites and many optional deadlines.

This path counts truthful votes at every mask with integer comparisons.
It uses neither the compact pilot intersections nor the duration slacks.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


def _pass(time, limit, signed):
    num, den = limit.as_integer_ratio()
    return time * 15000 * den <= num * (15000 - signed)


def above(counts):
    """At mask J compute the sum over exact masks containing J (superset zeta)."""
    if counts.ndim != 1 or len(counts).bit_count() != 1:
        raise ValueError("Expected a power-of-two histogram")
    values = counts.copy()
    for i in range(1, len(counts).bit_length()):
        block = values.reshape(-1, 2, 1 << (i - 1))
        block[:, 0, :] += block[:, 1, :]
    return values


@dataclass
class Counts:
    hits: np.ndarray
    misses: np.ndarray
    good: tuple[bool, ...]

    def eligible(self, k):
        if type(k) is not int or k < 1:
            raise ValueError("Expected a positive cutoff")
        ok = (self.hits >= k) & np.array(self.good)[:, None]
        ok[3] &= (self.misses[1] >= k) & (self.misses[2] >= k)
        return ok

    def accepted(self, mapping, k):
        """A zero in the table is an unassigned choice, never a vote."""
        if (
            mapping.shape != (self.hits.shape[1],)
            or mapping.dtype.kind not in "iu"
            or np.any((mapping < 0) | (mapping > 3))
        ):
            raise ValueError("Invalid binding assignment")
        return self.eligible(k)[mapping, np.arange(len(mapping))]


def full(rows, limits, arms, guard, radius=0):
    d = len(limits)
    edits = tuple(a for a in arms if a)
    if (
        not 2 <= d <= 18
        or not rows
        or len({x.token for x in rows}) != len(rows)
        or len(rows) > 32000
        or set(edits) not in ({1}, {2}, {1, 2, 3})
        or len(set(edits)) != len(edits)
        or type(radius) is not int
        or not 0 <= radius <= 2000
    ):
        raise ValueError("Expected an executable one- or two-site family with up to 18 deadlines")
    valid = [0] * 4
    good = [False] * 4
    histories = []
    for signed in (radius, -radius) if radius else (0,):
        histogram = np.zeros((4, 1 << d), dtype=np.int16)
        for a in edits:
            valid[a] = sum(b.valid[a] for b in rows)
            good[a] = valid[a] == len(rows) and guard[a]
            for block in rows:
                times = block.elapsed[a]
                if len(times) != d:
                    raise ValueError("Deadline dimensions changed")
                if (
                    not block.valid[a]
                    or 10000 * sum(times) >= (8000 - signed) * sum(block.elapsed[0])
                    or not _pass(sum(times), sum(limits), signed)
                ):
                    continue
                exact = sum(
                    1 << j
                    for j, (t, c) in enumerate(zip(times, limits, strict=True))
                    if _pass(t, c, signed)
                )
                histogram[a, exact] += 1
        for a in edits:
            histogram[a] = above(histogram[a])
        histories.append(histogram)
    return Counts(
        histories[0], np.array(valid, dtype=np.int16)[:, None] - histories[-1], tuple(good)
    )


def expand(default, labels, d):
    """First applicable label. Labels need not form an antichain."""
    indices = np.arange(1 << d)
    out = np.full(1 << d, default, dtype=np.int8)
    for ceiling, arm in reversed(labels):
        if not (0 <= ceiling < len(out) and arm in (1, 2)):
            raise ValueError("Bad label or deadline mask")
        out[(indices | ceiling) == ceiling] = arm
    out[-1] = default
    return out


def first(choices, eligible):
    if not choices or set(choices) - {1, 2, 3}:
        raise ValueError("Invalid action order")
    out = np.zeros(eligible.shape[1], dtype=np.int8)
    for a in reversed(choices):
        out[eligible[a]] = a
    return out


def assignments(votes, rank, sites, default, labels):
    """Competing pilot assignments with the common all-deadline nominee."""
    d = votes.hits.shape[1].bit_length() - 1
    if (
        set(rank) != {0, 1}
        or len(rank) != 2
        or len(sites) != 2
        or sites[0] & sites[1]
        or (sites[0] | sites[1]) != (1 << d) - 1
    ):
        raise ValueError("Expected two disjoint sites")
    actions = [1 << bit for bit in rank]
    legal = votes.eligible(2)
    table = first([*actions, 3], legal)
    if not default or default != table[-1]:
        raise ValueError("Inconsistent all-deadline nomination")
    fixed = expand(default, (), d)
    answer = {
        "fixed": fixed,
        "switch": fixed,
        "independent": fixed,
        "sites": fixed,
        "enumerate": table,
        "boundary": expand(default, labels, d),
    }
    if default in (1, 2):
        if labels:
            raise ValueError("Unexpected secondary rule")
        # Full enumeration can prefer a higher-ranked alternative on some masks.
        # Restricted policies freeze a singleton by definition.
        answer["enumerate"] = fixed
        return answer
    singles = [a for a in actions if legal[a, 0]]
    if singles:
        mask = (1 << d) - 1
        a = singles[0]
        j = max(range(d), key=lambda b: votes.hits[a, mask ^ (1 << b)])
        answer["switch"] = expand(3, [(mask ^ (1 << j), a)], d)
        individual = [(sum(1 << j for j in range(d) if legal[b, 1 << j]), b) for b in singles]
        answer["independent"] = expand(3, individual, d)
        answer["sites"] = expand(3, [(sites[b - 1], b) for b in singles], d)
    return answer
