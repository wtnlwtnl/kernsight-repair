"""One bounded, reversible trial in an exclusively owned test instance.

The backend owns local bindings and must rule out externally visible effects.
The result is evidence on a sampled workload. It is never an authorization to
modify a deployment. See docs/grades.md for the precise sampling assumptions.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass

from . import grades, pilot
from .transaction import Replica, replay_block


@dataclass(frozen=True)
class Outcome:
    nomination: pilot.Nominee
    decision: grades.Decision
    hits: int
    misses: tuple[int, ...]
    joint: int
    edges: int
    failed: tuple[int, ...]
    reason: str

    @property
    def held(self):
        return self.decision.eligible if self.reason == "retained" else 0

    @property
    def total(self):
        return self.decision.executions + 2 * self.edges


def _settle(choice, trial, failures, count):
    if trial is None:
        result = grades.decide(choice, (), 26)
        return Outcome(choice, result, 0, (), 0, 0, (), "no_nominee")
    decision = trial.result()
    if decision.invalid:
        status = "output"
    elif decision.claim == grades.Level.NONE:
        status = "futile"
    elif not decision.eligible:
        status = "review_only"
    elif failures:
        status = "behavior"
    elif count == 0:
        status = "missing_panel"
    else:
        status = "retained"
    return Outcome(
        choice,
        decision,
        trial.hits,
        tuple(trial.misses),
        trial.joint,
        count,
        tuple(failures),
        status,
    )


def plan(rank, tokens, panel):
    rank, tokens, panel = tuple(rank), tuple(tokens), tuple(panel)
    cap = {2: 17, 3: 26}.get(len(rank))
    if (
        not cap
        or len(tokens) != pilot.PILOT + cap
        or len(set(tokens + panel)) != len(tokens) + len(panel)
        or any(type(t) is not int for t in tokens + panel)
    ):
        raise ValueError("Expected two or three slots and disjoint pilot, audit and edge requests")
    return (0, *pilot.family(rank)), cap


def collect(
    rank: Sequence[int],
    target: pilot.TimingTarget,
    tokens: Sequence[int],
    panel: Sequence[int],
    read: Callable[[int, tuple[int, ...], bool], pilot.Block],
) -> Outcome:
    """Ask for every arm before viewing that block. Never reselect after confirmation."""
    rank, tokens, panel = tuple(rank), tuple(tokens), tuple(panel)
    arms, cap = plan(rank, tokens, panel)
    if max(rank) >= len(target.limits):
        raise ValueError("Target does not cover the ranking")

    def request(token, group, edge=False):
        row = read(token, group, edge)
        if row.token != token or set(row.order) != set(group):
            raise ValueError("Wrong request or execution set")
        return row

    sample = [request(seed, arms) for seed in tokens[: pilot.PILOT]]
    choice = pilot.nominate(sample, target, rank, rule="separate")
    if not choice.mask:
        return _settle(choice, None, [], 0)
    trial = grades.Trial(choice, cap)
    for seed in tokens[pilot.PILOT :]:
        if not trial.needed:
            break
        trial.add(request(seed, trial.needed))
    if not trial.result().eligible:
        return _settle(choice, trial, [], 0)
    failures = []
    for seed in panel:
        block = request(seed, (0, choice.mask), True)
        if not block.valid[choice.mask]:
            failures.append(seed)
    return _settle(choice, trial, failures, len(panel))


def replay(rank, target, tokens, panel, observations: Iterable[tuple[bool, pilot.Block]]):
    """Reconstruct from a sparse transcript. Extra blocks are errors."""
    it = iter(observations)

    def read(token, group, edge):
        value = next(it, None)
        if not value or value[0] is not edge:
            raise ValueError("Missing or misplaced trial block")
        return value[1]

    result = collect(rank, target, tokens, panel, read)
    if next(it, None) is not None:
        raise ValueError("Trials cannot continue after the stopping point")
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
) -> Outcome:
    """Execute in a replica and restore the original on rejection, missing checks or error.

    Supply 20 main request tokens for two slots, or 29 for three. A nonempty
    disjoint behavior panel is mandatory to retain a binding. Never call a
    resolver with side effects. The backend must validate its control result.
    """
    rank, tokens, panel = tuple(rank), tuple(tokens), tuple(panel)
    arms, _ = plan(rank, tokens, panel)
    mapping = {m: versions(m) for m in arms}
    if (
        backend.active != installed
        or mapping[0] != installed
        or any(type(m) is not int for m in mapping.values())
        or len(set(mapping.values())) != len(arms)
    ):
        raise ValueError("Require distinct local bindings and an unchanged control")

    def switch(binding):
        backend.activate(binding)
        if backend.active != binding:
            raise RuntimeError("Incorrect activation in the test instance")

    def read(token, group, edge):
        block = replay_block(backend, token, group, mapping.__getitem__, edge=edge)
        if record is not None:
            record(edge, block)
        return block

    keep = False
    try:
        result = collect(rank, target, tokens, panel, read)
        if result.held:
            switch(mapping[result.held])
            keep = True
        return result
    finally:
        if not keep:
            switch(installed)
