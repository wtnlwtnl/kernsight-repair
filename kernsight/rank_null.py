"""Exact one-channel null probability for an alarm based on recent large ranks."""

from __future__ import annotations

from collections import defaultdict
from fractions import Fraction

from .rank_alarm import HORIZON, WARM


def counts(windows, *, warm=WARM, horizon=HORIZON):
    """Count rank insertions not yet signaling. All earlier observations are age zero."""
    if (
        not windows
        or warm < 1
        or horizon < 1
        or any(s >= warm or w < 1 or s < 0 for w, s in windows)
    ):
        raise ValueError("Use legal windows, a nonempty reference and horizon")
    width = max(w + s for w, s in windows)
    longest = max(w for w, s in windows)
    rules = [(set(range(1, w + 1)), w + s) for w, s in windows]
    states = {(0,) * min(warm, width): 1}
    possible = 1
    result = []
    for old in range(warm, warm + horizon):
        keep = defaultdict(int)
        possible *= old + 1
        for top, n in states.items():
            aged = tuple(a + 1 if 0 < a < longest else 0 for a in top)
            for pos in range(min(width, old + 1)):
                nxt = (*aged[:pos], 1, *aged[pos:])[:width]
                if not any(required.issubset(nxt[:limit]) for required, limit in rules):
                    keep[nxt] += n
            # Outside the retained ranks, the latest item cannot complete any rule.
            if old + 1 > width:
                keep[aged] += n * (old + 1 - width)
        states = keep
        result.append((sum(keep.values()), possible, len(states)))
    return result


def probability(windows, *, warm=WARM, horizon=HORIZON):
    surviving, total, _ = counts(windows, warm=warm, horizon=horizon)[-1]
    return Fraction(total - surviving, total)
