"""Bounded pilot, reversible audit and independent edge check for dispatch adapters."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from . import pilot as p


class Replica(Protocol):
    """Assume one owner, no concurrent changes or externally visible writes."""

    active: int

    def activate(self, mask: int) -> None: ...

    def measure(self, seed: int, edge: bool) -> tuple[tuple[int, ...], str]: ...


@dataclass(frozen=True)
class Change:
    proposal: int = 0
    confirmed: int = 0
    held: int = 0
    executions: int = 0
    full_cost: int = 0
    guards: int = 0
    hits: int = 0
    reason: str = "no_alarm"


def replay_block(backend: Replica, seed: int, arms, versions: Callable[[int], int], *, edge=False):
    """Shuffle independently of the chosen arms. Compare the whole logical report."""
    masks = set(arms)
    if 0 not in masks or len(masks) < 2 or min(masks) < 0:
        raise ValueError("Missing current release or intervention")
    # Random priorities do not consume the request generator and are the
    # same for a mask under any restriction of the arm family.
    order = tuple(
        sorted(masks, key=lambda m: (random.Random(f"order:{seed}:{m}").getrandbits(128), m))
    )
    elapsed = {}
    codes = {}
    for m in order:
        version = versions(m)
        backend.activate(version)
        if backend.active != version:
            raise RuntimeError("Controller did not observe the intended activation")
        elapsed[m], codes[m] = backend.measure(seed, edge)
    return p.Block(seed, order, elapsed, {m: codes[m] == codes[0] for m in order})


def transact(
    backend: Replica,
    installed: int,
    versions: Callable[[int], int],
    target: p.TimingTarget,
    rank: tuple[int, ...],
    tokens: tuple[int, ...],
) -> Change:
    """Try one family with a fresh audit, restoring the installed state on any rejection.

    Exactly 3 pilot, 13 confirmation and 1 behavior request token are
    reserved, even if a negative decision leaves some of them unused.
    The version resolver maps physical intervention masks to bindings.
    """
    if (
        len(rank) != 3
        or len(tokens) != 17
        or len(set(tokens)) != 17
        or backend.active != installed
        or versions(0) != installed
    ):
        raise ValueError("Expect an unchanged binding, three slots and 17 fresh tokens")
    required = (0, *p.family(rank))
    if len({versions(k) for k in required}) != len(required):
        raise ValueError("Duplicate implementation assignments among the proposed actions")
    retain = False
    try:
        pilot = [replay_block(backend, seed, required, versions) for seed in tokens[:3]]
        pick = p.nominate(pilot, target, rank)
        if not pick.mask:
            return Change(
                executions=pick.executions, full_cost=pick.executions, reason="no_nominee"
            )
        version = versions(pick.mask)
        backend.activate(version)
        trial = p.Confirmation(pick)
        for seed in tokens[3:-1]:
            trial.add(replay_block(backend, seed, trial.arms, versions))
            if trial.status != "pending":
                break
        charges = {
            "proposal": pick.mask,
            "executions": trial.executions,
            "hits": trial.hits[0],
            "full_cost": pick.executions + trial.blocks * len(trial.arms),
        }
        if trial.status != "confirmed":
            return Change(**charges, reason="output" if trial.failed_output else "futile")
        guard = replay_block(backend, tokens[-1], (0, pick.mask), versions, edge=True)
        if not guard.valid[pick.mask]:
            return Change(**charges, confirmed=pick.mask, guards=2, reason="behavior")
        backend.activate(version)
        if backend.active != version:
            raise RuntimeError("Incorrect final binding")
        result = Change(**charges, confirmed=pick.mask, held=pick.mask, guards=2, reason="retained")
        retain = True
        return result
    finally:
        if not retain:
            backend.activate(installed)
            if backend.active != installed:
                raise RuntimeError("Could not restore the installed release")
