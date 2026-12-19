"""Profile ranking and single-stream change alarms for local release replay.

No benchmark IDs, ground truth file lists or onset timestamps enter these
functions. The candidate set is the observed production source diff.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from statistics import median

from .jobs import WARM
from .verification import Gate, Pair, check

METHODS = ("cumulative", "hot", "self", "churn")


@dataclass(frozen=True)
class Threshold:
    alarm: int | None
    ratio: float
    limit_ns: float


def threshold(durations: Sequence[float]) -> Threshold:
    if len(durations) < WARM or any(not math.isfinite(t) or t <= 0 for t in durations):
        raise ValueError("Missing warm reference or invalid elapsed time")
    reference = median(durations[:WARM])
    mad = median(abs(t / reference - 1) for t in durations[:WARM])
    ratio = max(1.25, 1 + 4 * 1.4826 * mad)
    alarm = next(
        (
            k
            for k in range(WARM + 1, len(durations))
            if min(durations[k - 1 : k + 1]) / reference > ratio
        ),
        None,
    )
    return Threshold(alarm, ratio, 1.5 * reference)


def collapse(entries, changed):
    # Group functions by file and name so shifted source line numbers match.
    contents = {k: {} for k in changed}
    own = dict.fromkeys(changed, 0.0)
    for path, name, seconds, inclusive, calls in entries:
        if path not in contents:
            continue
        if not all(math.isfinite(x) and x >= 0 for x in (seconds, inclusive, calls)):
            raise ValueError("Invalid profile counter")
        contents[path][name] = contents[path].get(name, 0.0) + inclusive
        own[path] += seconds
    return contents, own


def rankings(changed, previous, current):
    if not changed or any(n < 0 for n in changed.values()):
        raise ValueError("Expected a nonempty set of changed modules")
    old, a = collapse(previous, changed)
    new, b = collapse(current, changed)
    scores = {k: {} for k in METHODS}
    for path, n in changed.items():
        scores["churn"][path] = n
        scores["self"][path] = b[path] - a[path]
        scores["hot"][path] = max(new[path].values(), default=0)
        scores["cumulative"][path] = max(
            [0.0] + [v - old[path].get(k, 0.0) for k, v in new[path].items()]
        )
    order = {k: sorted(changed, key=lambda path: (-v[path], path)) for k, v in scores.items()}
    ties = {k: sum(x == max(v.values()) for x in v.values()) for k, v in scores.items()}
    return order, ties


def accepted(series, limit):
    if "failure" in series:
        return False
    return check([Pair(**v["pair"]) for v in series["trials"]], limit, Gate()).accepted


def select(screens, limit, has_choice):
    for role in ("narrow", "head") if has_choice else ("head",):
        if role not in screens:
            raise ValueError("Missing evidence for an attempted candidate")
        if accepted(screens[role], limit):
            return role
    return None
