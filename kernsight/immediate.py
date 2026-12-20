"""An immediate informative alarm with a separate confirmation requirement.

Use only under the pre-change sign and randomization assumptions in
docs/immediate.md. Actual alarm position and schedule index are distinct.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import neutral, serial

CUTS = {14: 1, 15: 0, 22: 1, 23: 0}


def requirement(t: int, distance: int) -> int:
    """Index the serial, order-range or priority schedule with this result."""
    serial.price(t)
    if type(distance) is not int or not 0 <= distance <= 7:
        raise ValueError("Need a nonnegative distance of at most seven")
    if t in CUTS and distance > CUTS[t]:
        return neutral.DEFER[t]
    return t


@dataclass(frozen=True)
class Signal:
    position: int
    schedule: int
    distance: int
    evidence: tuple[int, int]

    @property
    def binary(self):
        return self.distance == 0

    @property
    def crossing(self):
        return self.position


class Watch:
    def __init__(self):
        self.alarm = None
        self._signed = neutral.Watch()
        self._positions = []
        self._votes = []

    def add(self, direction: int) -> Signal | None:
        if self.alarm is not None:
            raise ValueError("The first crossing already consumed this opportunity")
        self._signed.add(direction)
        self._votes.append(direction == 1)
        if direction == 1:
            self._positions.append(len(self._votes))
        t = self._signed.first
        if t is None:
            return None
        # Append only hypothetical votes, never look ahead in timing data.
        bits = self._votes.copy()
        for d in range(8):
            if any(len(bits) >= n and sum(bits[-n:]) >= k for k, n in serial.WINDOWS):
                evidence = (t - 1, t) if d == 0 else tuple(self._positions[-2:])
                self.alarm = Signal(t, requirement(t, d), d, evidence)
                return self.alarm
            bits.append(True)
        raise ArithmeticError("An informative crossing must end with a positive vote")
