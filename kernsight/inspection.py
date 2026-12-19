"""Replay one alarm and an append-only, sparse trial. Read only numeric observations."""

from __future__ import annotations

import hashlib
import json
from itertools import groupby

from . import jobs, minimal, monitor, pilot, ranges, scope

LABELS = "ABC"
ARMS = ("current", "A", "B", "AB", "C", "AC", "BC")
VERSION = "anchored-marginal-v1"


def headers(d):
    if d not in (2, 3):
        raise ValueError("Two or three stages required")
    times = tuple(x + "_ns" for x in LABELS[:d])
    calls = tuple(x + "_calls" for x in LABELS[:d])
    return ("request", *calls, *times), ("request", "arm", *times, "same_result")


def positive(s):
    x = scope.number(s)
    if not 0 < x <= 2**53 - 1:
        raise ValueError("Expected a positive integer duration or count below 2^53")
    return x


def alarm(history, d):
    trace, ids = [], []
    head, _ = headers(d)
    for key, *data in scope.records(history, head):
        t = scope.number(key)
        if ids and ids[-1] >= t:
            raise ValueError("History identifiers must increase")
        x = tuple(map(positive, data))
        trace.append(jobs.Observation(x[d:], x[:d]))
        ids.append(t)
        if len(ids) > jobs.WARM + 64:
            raise ValueError("Use a short release window of at most 64 requests after warmup")
    stream = monitor.Stream.from_records(trace)
    t = stream.first("combined", "contract", 1)
    if t is None:
        return None
    rank = stream.rank(t)
    return {
        "request": ids[t],
        "position": t + 1,
        "ranking": [LABELS[i] for i in rank],
        "calls": list(trace[t].calls),
        "expected_ns": stream.expected[t].tolist(),
        "limits_ns": (1.5 * stream.expected[t]).tolist(),
        "trigger_ns": list(trace[t].durations),
        "prefix": [[i, list(x.calls), list(x.durations)] for i, x in zip(ids[: t + 1], trace)],
    }


def observations(blocks, d):
    _, head = headers(d)
    seen = set()
    for key, rows in groupby(scope.records(blocks, head), key=lambda x: x[0]):
        token = scope.number(key)
        if token in seen:
            raise ValueError("Duplicate or noncontiguous request")
        seen.add(token)
        order, elapsed, valid = [], {}, {}
        for _, arm, *times, same in rows:
            if arm not in ARMS[: 4 if d == 2 else 7]:
                raise ValueError("Unrecognized arm")
            m = ARMS.index(arm)
            if m in elapsed:
                raise ValueError("No repeats within a block")
            order.append(m)
            elapsed[m] = tuple(map(positive, times))
            valid[m] = scope.flag(same)
        yield pilot.Block(token, tuple(order), elapsed, valid)


def panel(checks, arm):
    tried, losses = set(), []
    for key, label, fresh, result in scope.records(checks, scope.CHECKS):
        if key in tried or label != arm or not scope.flag(fresh):
            raise ValueError("Each reference check must be distinct, passing and for the nominee")
        tried.add(key)
        if not scope.flag(result):
            losses.append(key)
    if not tried:
        raise ValueError("Empty functional panel")
    return {"tested": len(tried), "lost": losses}


def box(level):
    if level < 0:
        return None
    bp = max(0, level - 1)
    return {
        "any_subset_of_local_limits": level >= 1,
        "radius_basis_points": bp if level >= 1 else None,
        "strict_savings_percent": [(ranges.GAIN + s * bp) / 100 for s in (-1, 1)],
        "time_ceiling_multiple": [(ranges.CAP + s * bp) / ranges.SCALE for s in (-1, 1)],
    }


def review(history, *, d=3, local=True, blocks=None, checks=None, pin=None):
    first = alarm(history, d)
    if first is None:
        if blocks or checks or pin:
            raise ValueError("No alarm for this history")
        return {"status": "no_alarm", "warmup": jobs.WARM}
    payload = json.dumps([VERSION, first, d, local], sort_keys=True).encode()
    key = hashlib.sha256(payload).hexdigest()
    first.pop("prefix")
    if pin is not None and pin != key:
        raise ValueError("First alarm or initial contract changed")
    rank = tuple(LABELS.index(x) for x in first["ranking"])
    goal = minimal.Target(tuple(first["limits_ns"]), rank[:2], local=local)
    result = {
        "protocol": VERSION,
        "plan_sha256": key,
        "alarm": first,
        "local": local,
        "nominee": None,
        "observed_executions": 0,
        "next_arms": [],
        "timing_range": None,
        "checks": None,
        "modified_software": False,
    }
    screen, trial = [], None
    required = (0, *pilot.family(rank))
    for observation in observations(blocks, d) if blocks else ():
        if not required or set(observation.order) != set(required):
            raise ValueError("Expected exactly the next requested arms, once each")
        result["observed_executions"] += len(required)
        if trial is None:
            screen.append(observation)
            if len(screen) == pilot.PILOT:
                pick = pilot.nominate(screen, goal, rank, rule="separate")
                if not pick.mask:
                    required = ()
                    continue
                result["nominee"] = ARMS[pick.mask]
                trial = ranges.Trial(pick, {2: 17, 3: 26}[d])
                result["confirmation"] = {
                    "blocks": trial.design.n,
                    "votes_per_condition": trial.design.k,
                }
                required = trial.needed
        else:
            trial.add(observation)
            required = trial.needed
    if required:
        result["status"] = "pilot" if trial is None else "confirm"
        result["next_arms"] = [ARMS[m] for m in required]
    elif trial is None:
        result["status"] = "no_nominee"
    else:
        decision = trial.result()
        result["timing_range"] = box(decision.level)
        result["full_executions"] = decision.full_cost
        result["votes_at_anchor"] = {
            ARMS[m]: {
                "support": sum(h >= 0 for h in counts),
                "observed": len(counts),
                "condition": "hit" if m == decision.mask else "valid_miss",
            }
            for m, counts in trial.counts.items()
        }
        result["status"] = (
            "invalid_output"
            if decision.veto
            else "needs_checks"
            if decision.confirmed
            else "insufficient"
        )
    if checks:
        if result["status"] != "needs_checks":
            raise ValueError("Only check the nominee after positive timing evidence")
        tested = panel(checks, result["nominee"])
        result["checks"] = tested
        result["status"] = "behavior_loss" if tested["lost"] else "review_candidate"
    return result
