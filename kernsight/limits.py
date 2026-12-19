"""An information limit for certifying all proper subsets of one fixed rollback.

This concerns a deliberately simple independent-conditions submodel, not a
description of field latencies. The mixture calculation is an upper bound on
power. It is not a proposal or a valid rule for the full composite null.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from fractions import Fraction
from itertools import combinations_with_replacement

from . import grades

ALPHA = Fraction(1, 20)
RATE = Fraction(4, 5)


def divergence(p: float, q: float) -> float:
    if not 0 < p < 1 or not 0 < q < 1:
        raise ValueError("Use interior Bernoulli probabilities")
    return p * math.log(p / q) + (1 - p) * math.log((1 - p) / (1 - q))


def lower(width: int, *, power=0.8, rate=0.8, alpha=0.05):
    """Lower bound on mean executions, including one control per matched request."""
    if type(width) is not int or width < 1 or not 0 < alpha < power < 1 or not 0.5 < rate < 1:
        raise ValueError("Invalid width, support, power or significance")
    return 2**width * divergence(power, alpha) / divergence(rate, 0.5)


def mixture_atoms(conditions: int, draws: int):
    """Exact sufficient-statistic probabilities, grouped by the mixture LR.

    The numerator of P is an integer over 5**(conditions*draws).
    In Q a uniformly chosen condition has probability 1/2 instead of 4/5.
    Every condition provides a count in 0..draws. Permutations of the
    counts have equal probability under both P and Q.
    """
    if any(type(x) is not int or x < 1 for x in (conditions, draws)):
        raise ValueError("Positive integer numbers of conditions and calls required")
    if math.comb(conditions + draws, conditions) > 1_000_000:
        raise ValueError("Count enumeration exceeds the reference implementation limit")
    den_p = 5 ** (conditions * draws)
    den_q = conditions * 2**draws * 5 ** ((conditions - 1) * draws)
    coeff = [math.comb(draws, j) for j in range(draws + 1)]
    ratios = [4 ** (draws - j) for j in range(draws + 1)]
    # A smaller key has a larger likelihood ratio P/Q.
    mass = defaultdict(int)
    fact = math.factorial(conditions)
    for state in combinations_with_replacement(range(draws + 1), conditions):
        count = Counter(state)
        permutations = fact // math.prod(math.factorial(v) for v in count.values())
        ways = permutations * math.prod(coeff[j] for j in state)
        key = sum(ratios[j] for j in state)
        mass[key] += ways * 4 ** sum(state)
    points = []
    for key, a in sorted(mass.items()):
        b, remainder = divmod(a * key, 4**draws)
        if remainder:
            raise ArithmeticError("Nonintegral likelihood")
        points.append((Fraction(a, den_p), Fraction(b, den_q)))
    if sum(x for x, _ in points) != 1 or sum(y for _, y in points) != 1:
        raise ArithmeticError("Invalid alternative or mixture measure")
    return points


def upper(conditions, draws, alpha=ALPHA):
    """Maximum P probability allowed by the single necessary constraint Q <= alpha."""
    if not isinstance(alpha, Fraction) or not 0 <= alpha <= 1:
        raise ValueError("Use an exact level")
    budget = alpha
    power = Fraction(0)
    for p, q in mixture_atoms(conditions, draws):
        if budget <= q:
            return power + p * budget / q
        power += p
        budget -= q
    return power


def census():
    """One preselected action, no pilot. A complete block costs 2**width."""
    study = {}
    for width in range(1, 6):
        arms = 2**width
        n = 80 // arms
        bound = upper(arms - 1, n)
        design = grades.best(n) if n >= 5 else None
        marginal = design.tail(RATE) if design else Fraction(0)
        independent = marginal ** (arms - 1)
        if independent > bound:
            raise ArithmeticError("Power exceeds its relaxation")
        study[str(width)] = {
            "conditions": arms - 1,
            "mean_executions_lower": lower(width),
            "max_complete": n,
            "balanced_power_ceiling": float(bound),
            "design": [design.k, design.n] if design else None,
            "marginal": float(marginal),
            "independent": float(independent),
        }
    return {
        "widths": study,
        "scope_sensitivity": {
            str(p): [lower(width, rate=p) for width in range(1, 6)]
            for p in (0.6, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95)
        },
    }
