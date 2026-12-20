"""Use both matched signals and protect the original order error allowance.

During unchanged monitoring, conditional on all past observations, require
Pr(+) <= Pr(-). A plus probability at most one half is not sufficient.
See docs/neutral.md and docs/neutral-proof.md before applying to a release.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import serial, shadow

DEFER = {14: 16, 15: 16, 22: 24, 23: 24}


def sign(ref: shadow.Reference, live, old):
    if not isinstance(ref, shadow.Reference):
        raise TypeError("Use a reference from warm timings")
    x, y = ref.pressure(live), ref.pressure(old)
    return int(x > max(1, y)) - int(y > max(1, x))


@dataclass(frozen=True)
class Signal:
    position: int
    binary: bool
    crossing: int
    # One-based positions of the live readings used to rank sites.
    evidence: tuple[int, int]


class Watch:
    """Run once on at most 24 successive matched observations after warmup."""

    def __init__(self):
        self.raw = serial.Watch()
        self.informative = serial.Watch()
        self.t = 0
        self.first = None
        self._yes = []
        self.alarm = None

    def add(self, direction: int) -> Signal | None:
        if (
            type(direction) is not int
            or direction not in (-1, 0, 1)
            or self.alarm is not None
            or self.t >= serial.HORIZON
        ):
            raise ValueError("Expected a sign before the first signal and within the horizon")
        self.t += 1
        plus = direction == 1
        if self.first is None and direction:
            if plus:
                self._yes.append(self.t)
            if self.informative.add(plus) is not None:
                self.first = self.t
        if self.raw.add(plus) is not None:
            if self.first is None:
                raise RuntimeError("Deleting zeros cannot delay this crossing")
            self.alarm = Signal(self.t, True, self.first, (self.t - 1, self.t))
        elif self.first is not None and self.t >= DEFER.get(self.first, self.first):
            self.alarm = Signal(self.t, False, self.first, (self._yes[-2], self._yes[-1]))
        return self.alarm
