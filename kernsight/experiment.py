"""One-shot, local rollback experiments with named stages and disjoint editable sites.

A trusted harness supplies timed executions on disposable copies, never a
command string. Each ticket identifies a fresh input, shared across variants.
The resulting receipt is sufficient for read-only replay without the harness.
"""

from __future__ import annotations

import json
import random
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from itertools import islice
from math import fsum
from statistics import median

from . import contracts, deadline_trial, deadlines, minimal, ordering, pilot

WARM = 16

VERSION = "named-rollbacks-1"
ORDERED_VERSION = "named-rollbacks-ordered-1"
SERIAL_VERSION = "named-rollbacks-serial-1"
RANGE_MODES = ("serial-range", "serial-priority")
REVERSALS = ("serial", *RANGE_MODES)
PAIRED = ("paired", *REVERSALS)
Edits = frozenset[str]


@dataclass(frozen=True)
class Measurement:
    durations_ns: tuple[int, ...]
    correct: bool


@dataclass(frozen=True)
class Pair:
    """Two executions of the same input in physical order, with the live slot labeled."""

    ticket: int
    live: int
    first: Measurement
    second: Measurement


def _names(values):
    return (
        isinstance(values, (list, tuple))
        and bool(values)
        and all(isinstance(v, str) and v.strip() == v and v for v in values)
        and len(set(values)) == len(values)
    )


@dataclass(frozen=True)
class Layout:
    stages: tuple[str, ...]
    sites: tuple[tuple[str, tuple[str, ...]], ...]

    def __post_init__(self):
        if (
            not _names(self.stages)
            or not isinstance(self.stages, tuple)
            or not isinstance(self.sites, tuple)
            or len(self.sites) < 2
            or any(not isinstance(s, tuple) or len(s) != 2 for s in self.sites)
            or not _names([s[0] for s in self.sites])
            or not all(isinstance(g, tuple) and _names(g) for _, g in self.sites)
        ):
            raise ValueError("Use distinct stage names and at least two named sites")
        members = [name for _, group in self.sites for name in group]
        if len(set(members)) != len(members) or not set(members) <= set(self.stages):
            raise ValueError("Each editable stage must belong to exactly one listed site")

    def names(self, mask):
        return [name for i, (name, _) in enumerate(self.sites) if (mask >> i) & 1]

    def deadlines(self, mask):
        return [name for i, name in enumerate(self.stages) if (mask >> i) & 1]


def _durations(items, layout):
    if (
        not isinstance(items, (list, tuple))
        or len(items) != len(layout.stages)
        or any(type(x) is not int or x < 1 for x in items)
        or sum(items) > 2**52
    ):
        raise ValueError("Need one positive integer time per stage, in nanoseconds")
    return list(items)


def _channels(ns, base, reference):
    yield sum(ns) / reference
    for value, b in zip(ns, base, strict=True):
        yield value / b


def _calibrate(prefix):
    # Timings are integers. Each median is an integer or a half-integer.
    base = tuple(median(column) for column in zip(*prefix, strict=True))
    reference = fsum(base)
    gates = []
    channels = (_channels(row, base, reference) for row in prefix)
    for i, values in enumerate(zip(*channels, strict=True)):
        center = median(values)
        noise = median(abs(v - center) for v in values)
        gates.append(max(1.25 if i == 0 else 1.5, 1 + 4 * 1.4826 * noise))
    return base, reference, gates


def _onset(layout, history, *, detector="two"):
    if detector not in ("two", "three", "rank"):
        raise ValueError("Choose detector two, three or rank")
    # Never consume observations beyond the first alarm. Use fixed call counts.
    prefix = []
    recent = None
    for raw in history:
        ns = _durations(raw, layout)
        prefix.append(ns)
        if len(prefix) <= WARM:
            if len(prefix) == WARM:
                base, reference, gates = _calibrate(prefix)
                if detector == "rank":
                    from .rank_alarm import Monitor

                    monitor = Monitor([sum(row), *row] for row in prefix)
                elif detector == "three":
                    prior = None
            continue
        current = [
            ratio / gate > 1
            for ratio, gate in zip(_channels(ns, base, reference), gates, strict=True)
        ]
        if detector == "rank":
            if "rank" in monitor.add([sum(ns), *ns], current):
                break
        elif detector == "three":
            if prior is not None and any(
                a and b and c for a, b, c in zip(current, recent, prior, strict=True)
            ):
                break
            prior = recent
        elif recent is not None and any(a and b for a, b in zip(current, recent, strict=True)):
            break
        recent = current
    else:
        return prefix, None
    return _rank(layout, prefix, base, reference)


def _rank(layout, prefix, base, reference, *, evidence=None):
    rows = prefix[-2:] if evidence is None else [prefix[WARM + j - 1] for j in evidence]
    needed = [max(0.20 * total, total - 1.50 * reference) for total in map(sum, rows)]
    w = [
        min((values[i] - b) / needed[i] for i in range(2))
        for b, values in zip(base, zip(*rows, strict=True), strict=True)
    ]
    weight = dict(zip(layout.stages, w, strict=True))
    score = [sum(weight[s] for s in owned) for _, owned in layout.sites]
    order = sorted(range(len(score)), key=lambda i: -score[i])[:3]
    return prefix, {
        "position": len(prefix),
        "trigger_ns": prefix[-1],
        "limits_ns": [1.5 * b for b in base],
        "projection": weight,
        "ranked": [layout.sites[i][0] for i in order],
        "order": order,
    }


def _pairs(layout, history, used, *, allow_gap=False, skip_idle=False, immediate_release=False):
    from . import shadow

    items = iter(history)
    prefix = [_durations(row, layout) for row in islice(items, WARM)]
    ref = shadow.Reference.from_times(prefix)
    witness = []
    consecutive = 0
    if skip_idle:
        from . import neutral

        if immediate_release:
            from . import immediate

            signed = immediate.Watch()
        else:
            signed = neutral.Watch()
    elif allow_gap:
        from .serial import Watch

        trigger = Watch()
    for entry in items:
        if len(witness) >= shadow.HORIZON:
            raise ValueError("Paired monitoring stops after 24 requests")
        if (
            not isinstance(entry, Pair)
            or type(entry.ticket) is not int
            or entry.ticket < 0
            or type(entry.live) is not int
            or entry.live not in (0, 1)
            or entry.ticket in used
        ):
            raise ValueError("Expected a fresh ticket and two ordered slots")
        used.add(entry.ticket)
        slots = []
        for shot in (entry.first, entry.second):
            if not isinstance(shot, Measurement) or type(shot.correct) is not bool:
                raise ValueError("Need both durations and output checks")
            slots.append([_durations(shot.durations_ns, layout), shot.correct])
        current, other = slots[entry.live][0], slots[1 - entry.live][0]
        prefix.append(current)
        vote = ref.vote(current, other)
        witness.append([entry.ticket, entry.live, *slots, vote])
        if not all(ok for _, ok in slots):
            return prefix, None, witness, False
        consecutive = consecutive + 1 if vote else 0
        signal = None
        if skip_idle:
            signal = signed.add(neutral.sign(ref, current, other))
            fired = signal is not None
        else:
            fired = trigger.add(vote) is not None if allow_gap else consecutive == shadow.RUN
        if fired:
            base = tuple(b / 2 for b in ref.twice)
            _, onset = _rank(
                layout, prefix, base, fsum(base), evidence=signal.evidence if signal else None
            )
            if signal:
                onset["signed"] = {
                    "informative_crossing": signal.crossing,
                    "binary_precedence": signal.binary,
                    "released_at": signal.position,
                    "ranking_inputs": list(signal.evidence),
                }
                if immediate_release:
                    onset["signed"].update(
                        binary_distance=signal.distance,
                        confirmation_schedule=signal.schedule,
                    )
            return prefix, onset, witness, True
    return prefix, None, witness, True


def _replay_history(data):
    if data.get("detector") not in PAIRED:
        yield from data["history_ns"]
        return
    yield from data["history_ns"][:WARM]
    for ticket, live, a, b, _ in data["pairs"]:
        yield Pair(ticket, live, Measurement(*a), Measurement(*b))


def _design(plan, detector, onset):
    if detector != "paired" or plan is None:
        return plan
    from .shadow import designs

    t = onset["position"] - WARM
    test = designs("coupled", t)[plan.rule.default.bit_count() - 1]
    return replace(plan, design=test)


def run(
    layout: Layout,
    history: Iterable[tuple[int, ...] | Pair],
    execute: Callable[[int, Edits], Measurement],
    validate: Callable[[Edits], Mapping[str, bool]],
    *,
    seed: int,
    prune: bool = False,
    detector: str = "two",
    priority_bp: int | None = None,
    skip_idle: bool = False,
    immediate_release: bool = False,
    ordered: bool = False,
    available: Callable[[], bool] | None = None,
) -> dict:
    """Run the specified bindings in random order. No installation is performed.

    Validation must return the same nonempty named panel of boolean
    outcomes for the current binding and each proposed action. An exception
    aborts the trial. Never interpret missing observations as confirmations.
    The rank option accepts at most 24 post-warm observations. Use a fixed
    horizon. The paired option requires 16 warm vectors followed by at most
    24 Pair objects. The caller supplies independent fair order, fresh matching
    inputs and the invariance and confirmation conditions in docs/shadow.md.
    The serial detector needs the same initial conditions and uses
    independently randomized template reversals instead of iid confirmation.
    Its timing target only concerns the histories actually reached.
    Use serial-range to add a box of numerical requirements using
    joint votes at positive radii. The opposite target stays at zero.
    For serial-priority, commit one preferred radius in 1..2000 via
    priority_bp on entry. This preserves the ordinary serial-range
    decision and can widen it. No stream can be restarted to
    extend an error bound.

    For the three serial methods, skip_idle=True also tracks a
    signed window with the release calendar in docs/neutral.md.
    This requires the conditional pre-change probability of a live
    vote to be at most that of the reverse vote. Both calls still count.
    Alternatively immediate_release=True uses the same signed votes,
    stopping at the crossing and adjusting the confirmation schedule.
    See docs/immediate.md. Select at most one of these options.
    """
    return _conduct(
        layout,
        history,
        execute,
        validate,
        seed=seed,
        prune=prune,
        detector=detector,
        priority_bp=priority_bp,
        skip_idle=skip_idle,
        immediate_release=immediate_release,
        ordered=ordered,
        available=available,
        replay_bits=None,
    )


def _conduct(
    layout,
    history,
    execute,
    validate,
    *,
    seed,
    prune,
    detector,
    priority_bp,
    skip_idle,
    immediate_release,
    ordered,
    available,
    replay_bits,
):
    if type(seed) is not int or seed < 0 or type(prune) is not bool:
        raise ValueError("Use a nonnegative seed and an explicit pruning flag")
    if type(ordered) is not bool or ordered and (prune or len(layout.stages) > 8):
        raise ValueError("Ordered answers require at most eight stages and no pruning")
    preference = None
    if detector == "serial-priority":
        from .priority import Priority

        preference = Priority(priority_bp)
    elif priority_bp is not None:
        raise ValueError("A priority requires detector serial-priority")
    flip = detector in REVERSALS
    if type(skip_idle) is not bool or skip_idle and not flip:
        raise ValueError("Only serial detectors support skip_idle")
    if type(immediate_release) is not bool or immediate_release and (not flip or skip_idle):
        raise ValueError("Choose one signed policy with a serial detector")
    if flip:
        from . import order_rule, serial

        if prune or ordered:
            raise ValueError("Serial reversal claims require complete rows and a fixed rule")
    schema = SERIAL_VERSION if flip else ORDERED_VERSION if ordered else VERSION
    used = set()
    if detector in PAIRED:
        if ordered:
            raise ValueError("Paired monitoring uses the coupled confirmation rule")
        prefix, onset, pairs, valid_prefix = _pairs(
            layout,
            history,
            used,
            allow_gap=flip,
            skip_idle=skip_idle or immediate_release,
            immediate_release=immediate_release,
        )
    else:
        prefix, onset = _onset(layout, history, detector=detector)
    request_rng = random.Random(f"{schema}/input/{seed}")
    order_rng = random.Random(f"{schema}/order/{seed}")
    result = {
        "schema": schema,
        "stages": list(layout.stages),
        "sites": [[name, list(group)] for name, group in layout.sites],
        "seed": seed,
        "prune": prune,
        "history_ns": prefix,
        "alarm": onset,
        "requests": [],
        "checks": [],
        "observed": 0,
        "level": -1,
        "scope": None,
    }
    if detector != "two":
        result["detector"] = detector
    if skip_idle:
        result["skip_idle"] = True
    if immediate_release:
        result["immediate_release"] = True
    if preference:
        result["priority_bp"] = preference.radius_bp
    if flip:
        result["order_bits"] = []
    if detector in PAIRED:
        result["pairs"] = pairs
        result["monitoring"] = {"reference": WARM, "live": len(pairs), "old": len(pairs)}
        if not valid_prefix:
            return {**result, "status": "monitor_rejected"}
    if onset is None:
        return {**result, "status": "no_alarm"}

    result["available"] = True if available is None else available()
    if type(result["available"]) is not bool:
        raise ValueError("Binding availability must be explicit")
    if not result["available"]:
        return {**result, "status": "no_editable_snapshot"}

    assignments = []

    def block(arms, *, reverse=False):
        token = request_rng.getrandbits(52)
        while token in used:
            token = request_rng.getrandbits(52)
        used.add(token)
        order = sorted(arms)
        if reverse:
            others = order[1:]
            order_rng.shuffle(others)
            template = (0, *others)
            assignment = (
                order_rule.Orientation.draw(template)
                if replay_bits is None
                else order_rule.Orientation(template, next(replay_bits))
            )
            assignments.append(assignment)
            result["order_bits"].append(assignment.bit)
            order = assignment.order
        else:
            order_rng.shuffle(order)
        elapsed, valid = {}, {}
        records = []
        for a in order:
            edits = layout.names(a)
            x = execute(token, frozenset(edits))
            if not isinstance(x, Measurement) or type(x.correct) is not bool:
                raise ValueError("Expected a Measurement with an explicit validity flag")
            ns = _durations(x.durations_ns, layout)
            elapsed[a] = tuple(ns)
            valid[a] = x.correct
            records.append([edits, ns, x.correct])
        item = pilot.Block(token, tuple(order), elapsed, valid)
        result["requests"].append([token, records])
        result["observed"] += len(order)
        return item

    rank = tuple(onset["order"])
    target = minimal.Target(tuple(onset["limits_ns"]), rank[:2])
    probe = [block((0, *pilot.family(rank))) for _ in range(pilot.PILOT)]
    if ordered:
        sequence = ordering.freeze(probe, target, rank)
        plan = sequence.base if sequence else None
    else:
        sequence = None
        plan = _design(deadlines.plan(probe, target, rank), detector, onset)
    if plan is None:
        return {**result, "status": "no_nominee"}
    if flip:
        # Use the schedule selected from the measured prefix. Neither
        # position nor call accounting is advanced to a virtual reading.
        t = (
            onset["signed"]["confirmation_schedule"]
            if immediate_release
            else onset["position"] - WARM
        )
        plan = serial.prepare(plan, t)
        if plan is None:
            return {**result, "status": "incompatible_exceptions"}
    result["pilot"] = {
        "primary": layout.names(plan.rule.default),
        "exceptions": [
            {"covers": layout.deadlines(j), "edits": layout.names(a)} for j, a in plan.rule.cases
        ],
        "votes": plan.design.k,
        "requests": plan.design.n,
        "maximum_executions": plan.cost,
    }
    if flip:
        if preference:
            # Preserve the commitment in the design, even when no report passes.
            result["pilot"]["priority_bp"] = preference.radius_bp
        rows = [block(plan.arms, reverse=True) for _ in range(plan.design.n)]
        proof = serial.confirm(plan, t, rows, dict.fromkeys(plan.arms, True), assignments)
        result["reversal"] = {
            "conditions": proof.design.columns,
            "average_votes": proof.design.average,
            "opposite_votes": proof.design.opposite,
            "minimum_with_validity": proof.minimum,
            "outputs_valid": proof.valid,
        }
        if preference:
            result["reversal"]["priority_votes"] = preference.cutoff(t, proof.design.columns)
        level = 1 if proof.level else -1
    elif sequence:
        result["sequence"] = {
            "job_only_fallback": sequence.fallback,
            "pilot_groups": [[layout.deadlines(j) for j in group] for group in sequence.groups()],
            "covered": [],
        }
        rows = [block(plan.arms) for _ in range(plan.design.n)]
        preliminary = sequence.confirm(rows, dict.fromkeys(plan.arms, True))
        if not preliminary.covered:
            return {**result, "status": "insufficient_evidence"}
        needed = {plan.rule.lookup(j) for j in preliminary.covered}
    elif prune:
        test = deadline_trial.Trial(plan)
        while test.needed:
            test.add(block(test.needed))
        level = test.result().level
    else:
        rows = [block(plan.arms) for _ in range(plan.design.n)]
        level = plan.confirm(rows, dict.fromkeys(plan.arms, True)).level
    if not sequence:
        if level < 0:
            return {**result, "status": "insufficient_evidence"}
        needed = plan.rule.outputs if level > 0 else {plan.rule.default}
    expected = None
    guard = {}
    for a in [0, *sorted(needed)]:
        edits = layout.names(a)
        checks = dict(validate(frozenset(edits)))
        if (
            not _names(list(checks))
            or any(type(x) is not bool for x in checks.values())
            or (expected is not None and expected != set(checks))
        ):
            raise ValueError("Each binding needs the same nonempty boolean check panel")
        expected = set(checks)
        guard[a] = all(checks.values())
        if a == 0 and not guard[a]:
            raise ValueError("A control behavior check failed")
        result["checks"].append([edits, checks])
    if flip:
        checked = dict.fromkeys(plan.arms, False) | guard
        radius = 0
        if detector in RANGE_MODES:
            from . import order_range

            confirm_range = preference.confirm if preference else order_range.confirm
            expanded = confirm_range(plan, t, rows, checked, assignments)
            proof = expanded.nominal
            radius = expanded.radius_bp
            if preference:
                result["reversal"]["priority_hits"] = sum(
                    score >= preference.radius_bp for score in expanded.scores
                )
                result["reversal"]["grid_radius_bp"] = (
                    order_range.endpoint(expanded.scores, order_range.grid(t, proof.design.columns))
                    if proof.level
                    else 0
                )
            result["reversal"]["joint_scores_bp"] = list(expanded.scores)
            result["reversal"]["steps_and_votes"] = [
                list(x) for x in order_range.grid(t, proof.design.columns)
            ]
        else:
            proof = serial.confirm(plan, t, rows, checked, assignments)
        if not proof.level:
            return {**result, "status": "behavior_rejected"}
        result["level"] = 1 + radius
        result["scope"] = {
            "target": "realized_histories",
            "order_average": True,
            "unobserved_orders": proof.level == 2,
            "radius_bp": radius,
        }
        if detector in RANGE_MODES:
            result["scope"]["positive_radius"] = "joint_order_average"
            result["scope"]["unobserved_only_at_nominal"] = True
        return {**result, "status": "complete"}
    if sequence:
        # A veto can only shorten the accepted prefix. No extra action
        # can first become eligible upon failing an independent check.
        decision = sequence.confirm(rows, dict.fromkeys(plan.arms, False) | guard)
        if not decision.covered:
            return {**result, "status": "behavior_rejected"}
        masks = [layout.deadlines(j) for j in sorted(decision.covered)]
        result["sequence"]["covered"] = masks
        # "level" describes the all-stage and complete chain, which may
        # be unavailable when only a job-first fallback survived.
        result["level"] = (
            1 + decision.radius_bp
            if decision.complete
            else 0
            if plan.rule.all in decision.covered
            else -1
        )
        result["scope"] = contracts.box(max(0, result["level"]))
        result["scope"]["covered_choices"] = len(masks)
        result["scope"]["includes_all_stages"] = plan.rule.all in decision.covered
        result["scope"]["total_choices"] = plan.rule.all + 1
        return {**result, "status": "complete" if decision.complete else "partial"}
    result["timing_level"] = level
    if not guard[plan.rule.default]:
        return {**result, "status": "behavior_rejected"}
    result["level"] = level if all(guard.values()) else 0
    result["scope"] = contracts.box(result["level"])
    return {**result, "status": "complete" if result["level"] > 0 else "anchor_only"}


def replay(receipt):
    """Reconstruct the decision from observed calls. Does not attest to data provenance."""
    if not isinstance(receipt, dict) or receipt.get("schema") not in (
        VERSION,
        ORDERED_VERSION,
        SERIAL_VERSION,
    ):
        raise ValueError("Expected a named experiment receipt")
    try:
        layout = Layout(tuple(receipt["stages"]), tuple((k, tuple(v)) for k, v in receipt["sites"]))
        calls = iter((token, *r) for token, block in receipt["requests"] for r in block)
        checks = iter(receipt["checks"])

        def call(ticket, edits):
            token, labels, ns, valid = next(calls)
            if token != ticket or set(labels) != edits:
                raise ValueError("Changed input or binding sequence")
            return Measurement(tuple(ns), valid)

        def validate(edits):
            labels, answers = next(checks)
            if set(labels) != edits:
                raise ValueError("Wrong validation binding")
            return answers

        output = _conduct(
            layout,
            _replay_history(receipt),
            call,
            validate,
            seed=receipt["seed"],
            prune=receipt["prune"],
            detector=receipt.get("detector", "two"),
            priority_bp=receipt.get("priority_bp"),
            skip_idle=receipt.get("skip_idle", False),
            immediate_release=receipt.get("immediate_release", False),
            ordered=receipt["schema"] == ORDERED_VERSION,
            available=lambda: receipt["available"],
            replay_bits=iter(receipt.get("order_bits", [])),
        )

        def canonical(data):
            return json.dumps(data, sort_keys=True, allow_nan=False)

        if canonical(output) != canonical(receipt):
            raise ValueError("Unexpected extra observations or changed decision")
    except (KeyError, IndexError, TypeError, StopIteration) as e:
        raise ValueError("Malformed or incomplete experiment") from e
    return output


def recommend(receipt, protected: Iterable[str], *, radius_bp=0, opposite=False):
    """Return a tuple of named edits, or None for a request outside the evidence."""
    if type(radius_bp) is not int or not 0 <= radius_bp <= 2000 or isinstance(protected, str):
        raise ValueError("Use a list of stage names and an integer radius in 0..2000")
    data = replay(receipt)
    goals = list(protected)
    if (goals and not _names(goals)) or not set(goals) <= set(data["stages"]):
        raise ValueError("Unknown or repeated deadline")
    level = data["level"]
    if type(opposite) is not bool or opposite and data["schema"] != SERIAL_VERSION:
        raise ValueError("Opposite-order evidence requires a serial reversal trial")
    if opposite and radius_bp:
        raise ValueError("Opposite-order claims apply only at the nominal limits")
    if opposite and not (data["scope"] or {}).get("unobserved_orders"):
        return None
    if data["schema"] == ORDERED_VERSION:
        covered = data.get("sequence", {}).get("covered", [])
        if not any(set(labels) == set(goals) for labels in covered):
            return None
        if radius_bp and level <= radius_bp:
            return None
    elif (
        level < 0
        or level == 0
        and (radius_bp or len(goals) != len(data["stages"]))
        or level > 0
        and radius_bp >= level
    ):
        return None
    plan = data["pilot"]
    for case in plan["exceptions"]:
        if set(goals) <= set(case["covers"]):
            return tuple(case["edits"])
    return tuple(plan["primary"])
