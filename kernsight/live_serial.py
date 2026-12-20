"""First paired alarm, pilot and only the nominated bindings on a two-site job.

The caller owns the installations and time source. A failed request ends
the attempt. Decisions are made before entering any evaluation period.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field, replace

from . import (
    deadlines,
    jobs,
    minimal,
    monitor,
    order_range,
    order_rule,
    pilot,
    policy_controls,
    serial,
    shadow,
)


class Interrupted(Exception):
    """Reject a broken invocation without turning it into a performance vote."""


@dataclass
class Attempt:
    warm: list = field(default_factory=list)
    monitor: list = field(default_factory=list)
    votes: list = field(default_factory=list)
    alarm: int | None = None
    active: bool = False
    first: dict = field(default_factory=dict)
    pilot: list = field(default_factory=list)
    candidate: deadlines.Plan | None = None
    plans: dict = field(default_factory=dict)
    rows: list = field(default_factory=list)
    assignments: list = field(default_factory=list)
    results: dict = field(default_factory=dict)
    held: list = field(default_factory=lambda: [[], []])
    failure: str | None = None

    @property
    def reference(self):
        return shadow.Reference.from_times(self.warm)

    @property
    def limits(self):
        return tuple(v * 0.75 for v in self.reference.twice)

    def choose(self):
        if not self.active or self.alarm != len(self.monitor):
            raise ValueError("Need a current alarm")
        history = [*self.warm, *(x for x, _ in self.monitor)]
        data = monitor.Stream.from_records([jobs.Observation(row, (1, 1)) for row in history])
        for method in ("time", "projection"):
            self.first[method] = data.rank(len(history) - 1, method=method)

    def nominate(self):
        rank = self.first["projection"]
        target = minimal.Target(self.limits, rank)
        candidate = deadlines.plan(self.pilot, target, rank)
        self.candidate = candidate
        if not candidate:
            return
        plans = alternatives(candidate, self.pilot, target, rank)
        for name, plan in plans.items():
            ready = serial.prepare(plan, self.alarm)
            if ready:
                if ready.cost != 64 or ready.arms != candidate.arms:
                    raise ValueError("Different required bindings")
                self.plans[name] = ready

    def confirm(self, guards):
        for name, p in self.plans.items():
            self.results[name] = order_range.confirm(
                p, self.alarm, self.rows, guards, self.assignments
            )


def alternatives(candidate, screen, target, rank):
    """Keep the nominated action at both deadlines for all three methods."""
    policies = policy_controls.proposals(screen, target, rank, allow_open=False)
    plans = {"rule": candidate}
    for name in ("fixed", "switch"):
        mapping = policies[name]
        default = candidate.rule.default
        masks = [i for i, v in enumerate(mapping) if v != default]
        cases = ()
        if masks:
            d = max(masks, key=int.bit_count)
            cases = ((d, mapping[d]),)
        rule = deadlines.Rule(2, default, cases)
        if tuple(rule.lookup(i) for i in range(4)) != mapping:
            raise ValueError("Comparator not a switch or constant")
        plans[name] = replace(candidate, rule=rule)
    return plans


def run(seed, request, active, guards, *, assess=True):
    """Use fresh current/past invocations and randomize at the request boundary.

    request(phase,index,template,flip) returns (bit or None, actual list
    of (action, time vector) pairs in execution order), or raises Interrupted.
    During monitoring 0 means live, 3 retained, regardless of physical source.
    active(t) is an external deployment gate called only at a first alarm.
    It may suppress action on an obsolete or inapplicable version.
    """
    a = Attempt()

    def rng(label):
        return random.Random(f"{seed}/{label}")

    def obtain(phase, i, template, flip=False):
        bit, observed = request(phase, i, template, flip)
        if (flip and (type(bit) is not int or bit not in (0, 1))) or (not flip and bit is not None):
            raise ValueError("Changed assignment")
        expected = template[::-1] if bit else template
        if tuple(k for k, _ in observed) != tuple(expected):
            raise ValueError("Changed order")
        if any(
            len(row) != 2 or any(type(v) is not int or v <= 0 for v in row) for _, row in observed
        ):
            raise ValueError("Bad stage clock")
        return bit, dict(observed)

    def block(phase, i, template, flip=False):
        bit, times = obtain(phase, i, template, flip)
        if flip:
            a.assignments.append(order_rule.Orientation(tuple(template), bit))
        return pilot.Block(i, tuple(times), times, dict.fromkeys(times, True))

    try:
        for i in range(16):
            a.warm.append(obtain("warm", i, (3,))[1][3])
        ref = a.reference
        watch = serial.Watch()
        for i in range(24):
            _, data = obtain("monitor", i, (0, 3), True)
            a.monitor.append((data[0], data[3]))
            vote = ref.vote(data[0], data[3])
            a.votes.append(vote)
            a.alarm = watch.add(vote)
            if a.alarm is not None:
                a.active = active(a.alarm)
                break
        if a.active:
            a.choose()
            gen = rng("pilot")
            for i in range(3):
                a.pilot.append(block("pilot", i, gen.sample(range(4), 4)))
            a.nominate()
            if a.plans:
                rest = a.candidate.arms[1:]
                gen = rng("confirm")
                for i in range(52 // len(a.candidate.arms)):
                    template = (0, *gen.sample(rest, len(rest)))
                    a.rows.append(block("confirm", 3 + i, template, True))
                a.confirm(guards)
        if assess:
            gen = rng("assess")
            for i in range(20):
                template = (0, *gen.sample((1, 2, 3), 3))
                for bit in gen.sample((0, 1), 2):
                    order = template[::-1] if bit else template
                    a.held[bit].append(block("assess", 100 + i, order))
    except Interrupted as exc:
        a.failure = str(exc)
    return a
