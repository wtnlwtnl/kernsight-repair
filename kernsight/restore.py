"""Verified, private dispatch changes after the first alarm in a serial job."""

from __future__ import annotations

import random
from collections.abc import Callable, Sequence
from dataclasses import asdict

from .controller import Table, timed_call
from .jobs import WARM, Job, Observation, detect
from .minimal import N, Row, Screen, Target
from .subsets import edits


def plan(rng: random.Random, n=N):
    """Use a predetermined full order. Filtering leaves a uniform order on needed arms."""
    rows = []
    for _ in range(n):
        order = [0, 1, 2, 3]
        rng.shuffle(order)
        rows.append((rng.getrandbits(60), tuple(order)))
    return rows


def measure(schedule, arms, counts, make_input, compare, execute=timed_call):
    """Build fresh inputs outside timed calls. Never pass arm identity to the factory."""
    seed, order = schedule
    if sorted(order) != [0, 1, 2, 3] or not set(arms) <= set(order) or 0 not in arms:
        raise ValueError("Invalid execution order or missing reference")
    order = tuple(k for k in order if k in arms)
    inputs = {m: make_input(seed) for m in sorted(arms)}
    elapsed = {}
    values = {}
    for m in order:
        elapsed[m], values[m] = execute(arms[m], counts, inputs[m])
    valid = {k: compare(values[0], values[k]) if k else True for k in sorted(arms)}
    return Row(seed, order, elapsed, valid)


def restore(
    job: Job,
    previous: Table,
    observed: Table,
    records: Sequence[Observation],
    make_input: Callable,
    compare: Callable,
    *,
    seed: int,
    execute: Callable = timed_call,
    preserve: Callable | None = None,
    local: bool = True,
    percent: int = 20,
    prune: bool = True,
    monitor_components: bool = True,
):
    """Return an auditable decision for one isolated, side-effect-free job.

    Inputs must be observations up through the first alarm. The caller supplies
    the previous version table, an independent copy factory (seed, audit), a
    logical output comparator, and optionally a check of the proposed binding.
    A preservation callback must return True to retain a timing-confirmed action.
    Any exception during confirmation restores the exact previous live binding
    and propagates to the caller. This API performs no source or remote writes.
    """
    if job.live is not observed:
        raise RuntimeError("Stale observation")
    if (
        len(previous) != len(observed)
        or len(observed) < 2
        or not all(callable(f) for f in (*previous, *observed))
        or not records
        or any(len(r.calls) != len(observed) for r in records)
    ):
        raise ValueError("Provide matching previous and observed versions and timing trace")
    alarm = detect(records, monitor_components=monitor_components)
    doc = {
        "alarm": asdict(alarm) if alarm else None,
        "seed": seed,
        "selected": 0,
        "retained": [],
        "executions": 0,
        "status": "insufficient_history" if len(records) < WARM + 2 else "no_alarm",
        "screen": None,
        "audit": None,
        "preserved": None,
    }
    if alarm is None:
        return doc
    if alarm.index != len(records) - 1:
        raise ValueError("End the prefix at the first alarm")
    order = alarm.order["projection"]
    if all(a is b for a, b in zip(previous, observed, strict=True)):
        doc["status"] = "no_change"
        return doc
    target = Target(alarm.limits, tuple(order[:2]), percent, local)
    doc["target"] = asdict(target)
    # A manifest can expose an identity operation. Never test an identical
    # binding as if it were a separate possible intervention.
    changed = tuple(1 << i for i, j in enumerate(order[:2]) if previous[j] is not observed[j])
    if not changed:
        doc["status"] = "no_candidate"
        return doc
    only = changed[0] if len(changed) == 1 else None
    versions = {0: observed}
    for m in changed if only else (1, 2, 3):
        versions[m] = job.restore(previous, edits(order, m))
    rng = random.Random(seed)
    phases = [plan(rng) for _ in range(2)]
    if len({s for phase in phases for s, _ in phase}) != 2 * N:
        raise ValueError("Duplicate request seed")

    def sample(chosen=0):
        audit = bool(chosen)
        screen = Screen(target, audit=chosen or only, prune=prune)
        for draw in phases[int(audit)]:
            arms = screen.required()
            if not arms:
                break
            active = {m: job.live if chosen == m else versions[m] for m in arms}
            r = measure(
                draw,
                active,
                records[-1].calls,
                lambda token: make_input(token, audit),
                compare,
                execute,
            )
            screen.add(r)
        result = screen.decision()
        doc["audit" if audit else "screen"] = {
            "mask": result,
            "executions": screen.cost,
            "requests": [asdict(r) for r in screen.rows],
        }
        doc["executions"] += screen.cost
        return result

    mask = sample()
    doc["selected"] = mask
    if not mask:
        doc["status"] = "abstain"
        return doc

    def confirm():
        if sample(mask) != mask:
            return False
        if preserve is not None:
            doc["preserved"] = preserve(job.live) is True
            return doc["preserved"]
        return True

    if job.commit(observed, versions[mask], confirm):
        doc["status"] = "kept"
        doc["retained"] = list(edits(order, mask))
    else:
        doc["status"] = "rolled_back"
    return doc
