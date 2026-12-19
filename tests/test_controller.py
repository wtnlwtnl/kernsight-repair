import operator

import pytest

from kernsight import controller
from kernsight.jobs import Job, Observation
from kernsight.subsets import Block


def sample():
    before = (str, bytes, list)
    current = (int, float, list)
    trace = [Observation((20, 20, 20), (1, 1, 1))] * 16 + [
        Observation((110, 55, 20), (1, 1, 1))
    ] * 2
    return before, current, trace


def test_controller_complete_and_semantic_undo(monkeypatch):
    before, current, trace = sample()
    job = Job(current)
    calls = []

    def blocks(counts, arms, make_input, compare, rng):
        audit = make_input(len(calls))
        calls.append((len(arms), audit))
        if audit:
            assert job.live == before
        else:
            assert job.live is current
        outputs = [True] * len(arms)
        if audit and reject:
            outputs[-1] = False
        if audit and fail:
            raise RuntimeError("interrupted")
        samples = ((110, 55, 20), (20, 55, 20), (110, 20, 20), (20, 20, 20))
        return [
            Block(
                rng.getrandbits(60), tuple(range(len(arms))), samples[: len(arms)], tuple(outputs)
            )
            for _ in range(10)
        ]

    monkeypatch.setattr(controller, "measure_blocks", blocks)

    def run():
        return controller.respond(
            job, before, current, trace, lambda seed, audit: audit, operator.eq, seed=3
        )

    reject, fail = False, False
    choice = run()
    assert choice["retained"] == [0, 1] and job.live == before
    assert calls == [(2, False), (4, False), (4, True)]
    assert not choice["probes"][0]["passes"] and choice["probes"][0]["total"]["improvement"]
    assert choice["audit"]["passes"]
    job.live = current
    reject = True
    assert run()["status"] == "rolled_back" and job.live is current
    fail = True
    with pytest.raises(RuntimeError, match="interrupted"):
        run()
    assert job.live is current


def test_stale_and_nonactionable_prefixes():
    previous, now, trace = sample()
    j = Job(now)

    def call(v, s):
        return controller.respond(j, previous, v, s, None, None, seed=1)

    assert call(now, trace[:-2])["status"] == "insufficient_history"
    assert call(now, trace[:1] * 20)["status"] == "no_alarm"
    with pytest.raises(RuntimeError):
        call(previous, trace)
    with pytest.raises(ValueError):
        call(now, trace + trace[-1:])
    j.live = previous
    assert call(previous, trace)["status"] == "no_change"


def test_shared_factorial_blocks_rebuild_matched_inputs():
    import random

    observed = []

    def setup(seed):
        observed.append(seed)
        return ([seed], [seed])

    arms = [(tuple, list), (tuple, set)]
    blocks = controller.measure_blocks((1, 2), arms, setup, operator.eq, random.Random(3))
    assert len(set(observed)) == 10 and observed[::2] == observed[1::2]
    assert all(b.outputs == (True, False) for b in blocks)
    assert len({b.order for b in blocks}) == 2
