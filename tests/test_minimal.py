import math
import operator
import random

import pytest

from kernsight.jobs import Job, Observation
from kernsight.minimal import (
    POLICIES,
    WINS,
    N,
    Row,
    Screen,
    Target,
    compare,
    counts,
    replay,
    support,
)
from kernsight.restore import restore

TARGET = Target((100, 100), (0, 1))


def sample(i, a=(60, 90), b=(90, 60), both=(60, 60), invalid=(), zero=(100, 100)):
    return Row(
        i,
        (0, 1, 2, 3),
        dict(enumerate((zero, a, b, both))),
        {m: m not in invalid for m in range(4)},
    )


def test_helpful_is_different_from_required():
    # Both members have large marginal gains, yet either alone already succeeds.
    blocks = [sample(i) for i in range(20)]
    c = counts(blocks[:N], TARGET, 3)
    assert c.valid and c.passes == 10 and c.joint == 0
    assert c.accepts("deletion") and c.accepts("smallest") and not c.accepts("joint")
    tested = compare(blocks[:N], blocks[N:], TARGET)
    assert set(tested) == set(POLICIES)
    assert tested["joint"] == (1, 1, 60)
    assert replay(blocks[:N], TARGET) == (1, 32)
    assert replay(blocks[N:], TARGET, audit=1) == (1, 20)


def test_separate_can_pass_on_disjoint_exceptions():
    blocks = [
        sample(i, a=(50, 50) if i == 0 else (80, 80), b=(50, 50) if i == 1 else (80, 80))
        for i in range(10)
    ]
    pair = counts(blocks, TARGET, 3)
    assert pair.misses == (9, 9) and pair.joint == 8
    assert pair.accepts("separate") and not pair.accepts("joint")
    assert not counts(blocks, TARGET, 1).accepts("smallest")
    assert WINS == 9
    assert 3 * sum(math.comb(N, i) for i in range(WINS, N + 1)) / 2**N <= 0.05


def test_missing_evidence_and_strict_boundaries():
    x = [sample(i, a=(80, 80), b=(95, 95), invalid=(1,)) for i in range(10)]
    assert counts(x, TARGET, 1).passes == 0
    assert counts(x, TARGET, 3).joint == 0
    assert not support(sample(1, a=(80, 80)), TARGET, 1)
    assert support(sample(1, a=(79, 80)), TARGET, 1)
    assert not support(sample(1, a=(101, 1)), TARGET, 1)
    assert support(sample(1, a=(101, 1)), Target(TARGET.limits, TARGET.slots, local=False), 1)
    with pytest.raises(ValueError):
        compare(x, x, TARGET)
    with pytest.raises(ValueError):
        counts(x[:-1] + x[:1], TARGET, 1)
    with pytest.raises(ValueError):
        sample(0, invalid=(0,))
    q = Screen(TARGET)
    with pytest.raises(ValueError):
        q.decision()
    q.add(x[0])
    with pytest.raises(ValueError):
        q.add(x[0])


def test_impossible_singletons_still_needed_for_a_live_pair():
    rows = [sample(i, a=(98, 90), b=(90, 98)) for i in range(10)]
    s = Screen(TARGET)
    for r in rows[:2]:
        s.add(r)
    assert s.live == (3,) and s.required() == (0, 1, 2, 3)
    assert replay(rows, TARGET) == (3, 40)
    assert replay(rows, TARGET, audit=3) == (3, 40)
    with pytest.raises(ValueError):
        s.add(rows[2].restrict((0, 3)))


def test_futility_equivalent_to_full_blocks():
    rng = random.Random(4311)
    for i in range(400):
        limits = Target((100, 100), (1, 0), rng.choice((10, 20, 30)), i % 2 == 0)
        p = [rng.uniform(0, 1) for _ in range(3)]
        rows = [
            sample(
                j,
                *[(50, 50) if rng.random() < k else (98, 99) for k in p],
                invalid=tuple(m for m in (1, 2, 3) if rng.random() < 0.02),
            )
            for j in range(20)
        ]
        proposed, kept, cost = compare(rows[:N], rows[N:], limits)["joint"]
        first, used = replay(rows[:N], limits)
        assert first == proposed
        if first:
            active, extra = replay(rows[N:], limits, audit=first)
            assert active == kept
            used += extra
        assert 8 <= used <= cost <= 80


def test_live_binding_veto_crash_and_unchanged_slot():
    previous = (str, bytes)
    observed = (int, float)
    trace = [Observation((20, 20), (1, 1))] * 16 + [Observation((100, 80), (1, 1))] * 2
    job = Job(observed)

    def execute(arms, n, req):
        assert job.live == (previous if req[1] else observed)
        duration = (20 if arms[0] is str else 100, 20 if arms[1] is bytes else 80)
        return duration, req[0]

    def run(callback):
        return restore(
            job,
            previous,
            observed,
            trace,
            lambda i, audit: (i, audit),
            operator.eq,
            seed=41,
            execute=execute,
            preserve=callback,
        )

    failed = run(lambda binding: False)
    assert failed["executions"] == 80 and failed["status"] == "rolled_back"
    assert failed["preserved"] is False and job.live is observed

    def crash(arms):
        raise RuntimeError("broken checks")

    with pytest.raises(RuntimeError, match="broken checks"):
        run(crash)
    assert job.live is observed
    ok = run(lambda binding: binding == previous)
    assert ok["retained"] == [0, 1] and ok["preserved"] is True and job.live == previous
    with pytest.raises(RuntimeError):
        run(None)
    job.live = observed
    same = (int, bytes)
    for r in trace[-2:]:
        assert r.calls == (1, 1)

    def one(arms, n, req):
        return (20, 20 if arms[1] is bytes else 100), req

    r = restore(job, same, observed, trace, lambda i, audit: i, operator.eq, seed=42, execute=one)
    assert r["retained"] == [1] and r["executions"] == 40 and job.live == same


def test_never_choose_a_different_arm_during_confirmation():
    now = (int, float)
    before = (str, bytes)
    job = Job(now)
    trace = [Observation((65, 65), (1, 1))] * 16 + [Observation((140, 110), (1, 1))] * 2

    def execute(v, n, audit):
        # Either one suffices on the screen. First-ranked arm then fails.
        return (30 if v[0] is str else 90, 30 if v[1] is bytes else 90), (audit and v[0] is str)

    r = restore(
        job, before, now, trace, lambda i, audit: audit, operator.eq, seed=8, execute=execute
    )
    assert r["selected"] == 1 and r["audit"]["executions"] == 2
    assert job.live is now and r["status"] == "rolled_back"
