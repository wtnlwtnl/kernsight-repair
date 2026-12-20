"""Invert fair pair assignments for the order-averaged difference of two binary scores.

Each randomized job contributes an observed integer difference and one
unknown difference if the period labels had been swapped. Assignment of a
different job must not change this pair. See docs/assignment.md.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction


@dataclass(frozen=True)
class Completion:
    """Counts changing by two or one among wins, losses and ties."""

    win_to_loss: int
    loss_to_win: int
    win_to_tie: int
    loss_to_tie: int
    tie_to_loss: int
    tie_to_win: int

    def residual(self):
        return (
            2 * (self.win_to_loss - self.loss_to_win)
            + self.win_to_tie
            - self.loss_to_tie
            + self.tie_to_loss
            - self.tie_to_win
        )


@dataclass(frozen=True)
class Bounds:
    """Both limits in units of 1/(2N), retaining an attaining completion for each."""

    lower: int
    upper: int
    denominator: int
    minimum: Completion
    maximum: Completion


def bands(wins, losses, ties, a, b):
    """Yield step-two ranges of R, first fixing how many wins flip to losses."""
    r = min(ties, b)
    c = b - r
    for u in range(max(0, a - losses), min(wins, a) + 1):
        vmin, vmax = max(0, c - losses + a - u), min(c, wins - u)
        base = 4 * u - 2 * a - b
        if vmin <= vmax:
            yield base + 2 * vmin, base + 2 * (vmax + r), u


def example(wins, ties, a, b, u, residual):
    r = min(ties, b)
    c = b - r
    together = (residual - 4 * u + 2 * a + b) // 2
    v = min(together, c, wins - u)
    t = together - v
    return Completion(u, a - u, v, c - v, t, r - t)


def _advance(coefficients, jump):
    """Multiply the count polynomial by (1+x^jump)."""
    pad = [0] * jump
    return [x + y for x, y in zip(coefficients + pad, pad + coefficients, strict=True)]


def _cutoffs(counts, a, b, risks):
    """Largest residual magnitude with inclusive two-sided tail strictly above alpha."""
    half = 2 * a + b
    total = 1 << (a + b)
    tail = 0
    remaining = iter(risks)
    alpha = next(remaining)
    for j, count in enumerate(counts):
        distance = half - 2 * j
        if distance < 0:
            break
        tail += 2 * count if distance else count
        while tail * alpha.denominator > total * alpha.numerator:
            yield alpha, distance
            alpha = next(remaining, None)
            if alpha is None:
                return
    raise AssertionError("Invalid assignment weights or risk")


def intervals(wins, losses, ties, *, inactive=0, risks=(Fraction(1, 20),)):
    """Exact test inversion without enumerating all swapped tables.

    wins/losses/ties count jobs receiving both periods. Inactive jobs
    contribute a structural zero for both orders, only to the denominator.
    Values of risks must be Fractions in (0,1). Bounds are marginal.
    """
    sizes = (wins, losses, ties, inactive)
    if any(type(v) is not int or v < 0 for v in sizes) or not sum(sizes):
        raise ValueError("Counts must be nonnegative integers with positive total")
    risks = tuple(risks)
    if not risks or any(not isinstance(r, Fraction) or not 0 < r < 1 for r in risks):
        raise ValueError("Use exact rational risks strictly between zero and one")
    alphas = tuple(sorted(set(risks)))
    empty = Completion(0, 0, 0, 0, 0, 0)
    highest = {r: (0, empty) for r in alphas}
    lowest = dict(highest)
    ranked = wins + losses
    n = ranked + ties
    base = [1]
    for a in range(ranked + 1):
        coeff = base
        for b in range(n - a + 1):
            for alpha, radius in _cutoffs(coeff, a, b, alphas):
                if radius <= min(highest[alpha][0], -lowest[alpha][0]):
                    continue
                # Every band and both cutoffs have parity b.
                for start, end, u in bands(wins, losses, ties, a, b):
                    lo, hi = max(start, -radius), min(end, radius)
                    if lo > hi:
                        continue
                    if hi > highest[alpha][0]:
                        highest[alpha] = (hi, example(wins, ties, a, b, u, hi))
                    if lo < lowest[alpha][0]:
                        lowest[alpha] = (lo, example(wins, ties, a, b, u, lo))
            coeff = _advance(coeff, 1)
        base = _advance(base, 2)
    double_observed = 2 * (wins - losses)
    return {
        k: Bounds(
            double_observed - highest[k][0],
            double_observed - lowest[k][0],
            2 * (n + inactive),
            highest[k][1],
            lowest[k][1],
        )
        for k in alphas
    }
