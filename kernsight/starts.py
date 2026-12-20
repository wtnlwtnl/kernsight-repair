"""Finite vote tests for parts of a request stream sampled at fresh random starts."""

from __future__ import annotations

from dataclasses import replace
from fractions import Fraction
from functools import lru_cache
from itertools import pairwise

from . import deadlines, grades


def chunks(n: int, length: int) -> tuple[int, ...]:
    if type(n) is not int or type(length) is not int or not 1 <= length <= n:
        raise ValueError("Need a positive horizon and a chunk length from one to the horizon")
    return (length,) * (n // length) + ((n % length,) if n % length else ())


def _check(sizes: tuple[int, ...]) -> int:
    if not isinstance(sizes, tuple) or not sizes or any(type(m) is not int or m < 1 for m in sizes):
        raise ValueError("Need a fixed nonempty tuple of positive chunk sizes")
    return sum(sizes)


def support(width: int):
    """Endpoints of the extreme count distributions at mean width / 2."""
    if type(width) is not int or width < 1:
        raise ValueError("Need a positive integer chunk size")
    for i in range((width + 1) // 2):
        for j in range(width // 2 + 1, width + 1):
            yield i, j, Fraction(2 * j - width, 2 * (j - i))
    if width % 2 == 0:
        yield width // 2, width // 2, Fraction(1)


def certificate(sizes: tuple[int, ...]):
    """For every possible target, return exact tails and attaining conditional choices.

    At entry h of a chunk's policy, h additional votes are required for a return.
    The conditional distribution of the number of votes in that chunk can depend
    on all past observations. Its conditional mean cannot exceed half the size.
    """
    n = _check(sizes)
    future = (Fraction(1),) + (Fraction(0),) * n
    policy = []
    for size in reversed(sizes):
        options = tuple(support(size))
        choices = []
        for h in range(n + 1):

            def score(pair, h=h, future=future):
                a, b, q = pair
                return q * future[max(0, h - a)] + (1 - q) * future[max(0, h - b)]

            value, best = max((score(pair), pair) for pair in options)
            choices.append((value, best))
        policy.append(tuple(option for _, option in choices))
        future = tuple(value for value, _ in choices)
    if future[0] != 1 or any(x < y for x, y in pairwise(future)):
        raise ValueError("Non-monotone upper tail")
    return future, tuple(reversed(policy))


@lru_cache(maxsize=128, typed=True)
def critical(sizes: tuple[int, ...], alpha: Fraction = Fraction(1, 20)) -> int | None:
    if not isinstance(alpha, Fraction) or not 0 < alpha < 1:
        raise ValueError("Specify an exact error limit between zero and one")
    values, _ = certificate(sizes)
    return next((i for i, v in enumerate(values) if v <= alpha), None)


def adapted(plan: deadlines.Plan, length: int) -> deadlines.Plan | None:
    """Choose once before a dense confirmation. None means no report is possible."""
    k = critical(chunks(plan.design.n, length))
    if k is None:
        return None
    return replace(plan, design=grades.Design(plan.design.n, max(k, plan.design.k)))


def histogram(roster: tuple[tuple[int, ...], ...], size: int) -> tuple[int, ...]:
    """Exact count histogram for a uniform circular start within a uniformly chosen fork."""
    if not roster or not roster[0] or type(size) is not int or not 1 <= size <= len(roster[0]):
        raise ValueError("Need a nonempty roster and a chunk fitting in one fork")
    width = len(roster[0])
    out = [0] * (size + 1)
    for row in roster:
        if len(row) != width or any(type(q) is not int or q not in (0, 1) for q in row):
            raise ValueError("Irregular or nonbinary roster")
        total = sum(row[:size])
        for prev, nxt in zip(row, row[size:] + row[:size], strict=True):
            out[total] += 1
            total += nxt - prev
    return tuple(out)


def distribution(parts):
    """Return integer path counts by sum, assuming independently chosen starts."""
    out = [1]
    for hist in parts:
        if not hist or not any(hist) or any(type(q) is not int or q < 0 for q in hist):
            raise ValueError("Missing or invalid start counts")
        val = [0] * (len(out) + len(hist) - 1)
        for j, q in enumerate(hist):
            if q:
                for i, x in enumerate(out):
                    val[i + j] += x * q
        out = val
    return tuple(out)
