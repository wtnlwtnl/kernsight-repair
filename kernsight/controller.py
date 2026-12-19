"""Local, bounded intervention for replayable jobs with observable work counts.

Only use this adapter with trusted, isolated, side-effect-free worker versions.
The caller supplies the input equivalence contract. No commands, repository
paths or service identifiers are inferred from an alarm.
"""

from __future__ import annotations

import random
import time
from collections.abc import Callable, Sequence
from dataclasses import asdict
from typing import Any

from .jobs import GATE, WARM, Alarm, Job, Observation, detect
from .subsets import Block, certify, edits, request_second

Table = tuple[Callable, ...]
Batch = Sequence[Any]


def timed_call(versions: Table, counts: Sequence[int], data: Batch):
    """Each worker receives one prebuilt input. Keep its full logical output."""
    durations = []
    outputs = []
    for fn, n, request in zip(versions, counts, data, strict=True):
        if type(n) is not int or n < 1:
            raise ValueError("Require positive integer workload counts")
        start = time.perf_counter_ns()
        value = [fn(request) for _ in range(n)]
        durations.append(time.perf_counter_ns() - start)
        outputs.append(value)
    return tuple(durations), outputs


def measure_blocks(counts, arms, make_input, compare, rng, execute=timed_call):
    """Plan and randomize complete blocks before comparing any of their outputs."""
    if len(arms) not in (2, 4):
        raise ValueError("Two-arm or complete two-component blocks required")
    blocks = []
    for _ in range(GATE.samples):
        seed = rng.getrandbits(60)
        data = [make_input(seed) for _ in arms]
        order = list(range(len(arms)))
        rng.shuffle(order)
        observations = [None] * len(arms)
        for code in order:
            observations[code] = execute(arms[code], counts, data[code])
        elapsed, values = zip(*observations)
        valid = (True, *(compare(values[0], v) for v in values[1:]))
        blocks.append(Block(seed, tuple(order), elapsed, valid))
    return blocks


def explain(alarm: Alarm, mask: int, blocks: Sequence[Block]):
    cert = certify(blocks, alarm, mask)
    order = alarm.order["projection"]
    changed = edits(order, mask)
    return {
        "mask": mask,
        "slots": list(changed),
        "total": asdict(cert.whole.total),
        "gain": list(cert.whole.phase_gain),
        "healthy": list(cert.whole.healthy),
        "members": [asdict(m) for m in cert.members],
        "passes": bool(cert.passes("adaptive")),
        "blocks": [asdict(b) for b in blocks],
    }


def respond(
    job: Job,
    previous: Table,
    observed: Table,
    records: Sequence[Observation],
    make_input: Callable[[int, bool], Batch],
    compare: Callable[[Batch, Batch], bool],
    *,
    seed: int,
    monitor_components: bool = False,
):
    """Run at the first alarm on a private serial job.

    The observed table must be the very object used for the latest observation.
    The replay factory takes a fresh seed and an audit flag and must rebuild
    equal, independent inputs for each arm. It cannot inspect the arm ID.
    """
    if job.live is not observed:
        raise RuntimeError("Stale observation")
    if len(previous) != len(observed) or not all(callable(x) for x in previous + observed):
        raise ValueError("Expected aligned callable bindings")
    if not records or any(len(x.calls) != len(observed) for x in records):
        raise ValueError("Require a trace for the same worker layout")
    alarm = detect(records, monitor_components=monitor_components)
    result = {
        "alarm": asdict(alarm) if alarm else None,
        "seed": seed,
        "status": "insufficient_history" if len(records) < WARM + 2 else "no_alarm",
        "probes": [],
        "audit": None,
        "retained": [],
    }
    if alarm is None:
        return result
    if alarm.index != len(records) - 1:
        raise ValueError("Provide the prefix ending at the first alarm")
    if all(a is b for a, b in zip(observed, previous)):
        result["status"] = "no_change"
        return result
    order = alarm.order["projection"]
    counts = records[-1].calls
    rng = random.Random(seed)
    arms = [observed] + [job.restore(previous, edits(order, i)) for i in (1, 2, 3)]
    used = set()

    def draw(tables, is_audit=False):
        blocks = measure_blocks(
            counts, tables, lambda token: make_input(token, is_audit), compare, rng
        )
        for b in blocks:
            if b.seed in used:
                raise ValueError("Reused request seed")
            used.add(b.seed)
        return blocks

    first = draw(arms[:2])
    result["probes"].append(explain(alarm, 1, first))
    mask = request_second("adaptive", alarm, certify(first, alarm, 1), first)
    if mask is None:
        mask = 1
    else:
        second = draw(arms)
        result["probes"].append(explain(alarm, mask, second))
    if not result["probes"][-1]["passes"]:
        result["status"] = "abstain"
        return result

    def audit():
        implementations = list(arms)
        implementations[mask] = job.live
        blocks = draw(implementations, True)
        result["audit"] = explain(alarm, mask, blocks)
        return result["audit"]["passes"]

    kept = job.commit(observed, arms[mask], audit)
    result["status"] = "kept" if kept else "rolled_back"
    if kept:
        result["retained"] = list(edits(order, mask))
    return result
