"""One isolated range decision with a behavior veto and a reversible final binding."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass

from . import graded_dispatch, pilot, ranges
from .transaction import Replica, replay_block


@dataclass(frozen=True)
class Result:
    nominee: int
    level: int
    reason: str
    cost: int
    full_cost: int
    panel: int = 0
    errors: tuple[int, ...] = ()

    @property
    def retained(self):
        return self.nominee if self.reason == "retained" else 0


def collect(
    rank: Sequence[int],
    target: pilot.TimingTarget,
    tokens: Sequence[int],
    panel: Sequence[int],
    read: Callable[[int, tuple[int, ...], bool], pilot.Block],
) -> Result:
    rank, tokens, panel = tuple(rank), tuple(tokens), tuple(panel)
    arms, available = graded_dispatch.plan(rank, tokens, panel)
    if max(rank) >= len(target.limits):
        raise ValueError("Target must cover every shortlisted slot")
    ranges.Geometry.from_target(target)

    def block(ticket, versions, edge=False):
        row = read(ticket, versions, edge)
        if row.token != ticket or set(row.order) != set(versions):
            raise ValueError("Unexpected request or versions")
        return row

    screen = [block(t, arms) for t in tokens[: pilot.PILOT]]
    pick = pilot.nominate(screen, target, rank, rule="separate")
    if not pick.mask:
        return Result(0, -1, "no_nominee", pick.executions, pick.executions)
    trial = ranges.Trial(pick, available)
    for t in tokens[pilot.PILOT :]:
        if not trial.needed:
            break
        trial.add(block(t, trial.needed))
    result = trial.result()
    rejected = result.level < 0
    if rejected or not panel:
        reason = (
            ("invalid_output" if result.veto else "insufficient") if rejected else "missing_checks"
        )
        return Result(pick.mask, result.level, reason, result.cost, result.full_cost)
    failed = []
    for t in panel:
        if not block(t, (0, pick.mask), True).valid[pick.mask]:
            failed.append(t)
    status = "behavior" if failed else "retained"
    return Result(
        pick.mask, result.level, status, result.cost, result.full_cost, len(panel), tuple(failed)
    )


def replay(rank, target, tokens, panel, observations: Iterable[tuple[bool, pilot.Block]]):
    it = iter(observations)

    def read(token, group, edge):
        item = next(it, None)
        if item is None or item[0] is not edge:
            raise ValueError("Missing or misplaced observations")
        return item[1]

    result = collect(rank, target, tokens, panel, read)
    if next(it, None) is not None:
        raise ValueError("Unused observations after decision")
    return result


def transact(
    backend: Replica,
    installed: int,
    versions: Callable[[int], int],
    target: pilot.TimingTarget,
    rank: Sequence[int],
    tokens: Sequence[int],
    panel: Sequence[int],
    *,
    record: Callable[[bool, pilot.Block], None] | None = None,
) -> Result:
    """Exclusively owned, effect-free replicas only. Never run this against a user deployment."""
    rank, tokens, panel = tuple(rank), tuple(tokens), tuple(panel)
    ids, _ = graded_dispatch.plan(rank, tokens, panel)
    bindings = {m: versions(m) for m in ids}
    if (
        backend.active != installed
        or bindings[0] != installed
        or any(type(v) is not int for v in bindings.values())
        or len(set(bindings.values())) != len(ids)
    ):
        raise ValueError("Use distinct valid bindings and identify the current one")

    def switch(code):
        backend.activate(code)
        if backend.active != code:
            raise RuntimeError("Unexpected replica state")

    def read(token, group, edge):
        row = replay_block(backend, token, group, bindings.__getitem__, edge=edge)
        if record:
            record(edge, row)
        return row

    kept = False
    try:
        result = collect(rank, target, tokens, panel, read)
        if result.retained:
            switch(bindings[result.retained])
            kept = True
        return result
    finally:
        if not kept:
            switch(installed)
