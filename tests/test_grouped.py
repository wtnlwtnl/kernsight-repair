from __future__ import annotations

import random

import pytest

from kernsight import grouped, optimality, pilot, ranges
from kernsight.minimal import Target


def sample(mask):
    return pilot.Nominee(
        mask,
        frozenset([-1, -2, -3]),
        Target((100.0, 100.0, 100.0), (0, 1)),
        "separate",
        21,
        (0, 1, 2),
        2,
        {},
        (),
    )


def block(token, versions, rng, bad=False, wrong=False):
    times = {i: tuple(rng.choices([1, 67, 78, 90, 130], k=2 if wrong else 3)) for i in versions}
    times[0] = tuple([113] * (2 if wrong else 3))
    return pilot.Block(
        token, tuple(versions), times, {m: bool(m == 0 or not bad) for m in versions}
    )


def test_unexpected_response_cannot_partially_advance():
    choice = sample(3)
    with pytest.raises(ValueError):
        grouped.Grouped(choice, range(-3, 23))
    g = grouped.Grouped(choice, range(26), 4)
    rng = random.Random(9033)
    b = g.next
    assert b.tickets == (0, 1, 2, 3) and b.calls == 16
    rows = [block(t, b.versions, rng) for t in b.tickets]
    for broken in (
        rows[:-1],
        rows[::-1],
        rows[:-1] + [block(3, b.versions, rng, wrong=True)],
        rows[:-1] + [block(3, (0, 1, 2), rng)],
    ):
        with pytest.raises(ValueError):
            g.add(broken)
        assert g.next == b
    g.add(rows)
    assert g.calls == 37


def test_extra_veto_after_rejection_is_still_logged():
    g = grouped.Grouped(sample(3), range(26), 8)

    def make(i):
        versions = (0, 1, 2, 3)
        return pilot.Block(
            i,
            versions,
            dict.fromkeys(versions, (150, 150, 150)),
            {m: m != 3 or i != 7 for m in versions},
        )

    g.add([make(i) for i in range(8)])
    r = g.result()
    assert r.any_veto and r.decision.observations == 4
    assert r.decision.level == -1 and not r.decision.veto and r.extra == 16
    assert g.next is None


@pytest.mark.parametrize("mask", [1, 3])
def test_match_dense_and_forced_groups(mask):
    rng = random.Random(10938 + mask)
    pick = sample(mask)
    versions = (0, *pilot.subsets(mask))
    geo = ranges.Geometry.from_target(pick.target)
    for i in range(48):
        rows = [block(t, versions, rng, bad=i == t) for t in range(26)]
        for span in (1, 2, 4, 8, 13, 26):
            g = grouped.Grouped(pick, range(26), span)
            n = len(g.tickets)
            k = ranges.threshold(n)
            votes = [geo.votes(r, mask)[0] for r in rows[:n]]
            veto = [not r.valid[mask] for r in rows[:n]]
            forced = optimality.compulsory(votes, k, veto)
            used = []
            while g.next:
                b = g.next
                used.append(b.calls)
                assert b.versions == (0, *(versions[j + 1] for j in forced[b.tickets[0]]))
                g.add([rows[t].restrict(b.versions) for t in b.tickets])
            answer = g.result()
            assert answer.decision.level == ranges.dense(geo, mask, rows[:n], k)
            assert answer.calls == pick.executions + sum(used) <= 73
            assert answer.extra <= len(versions) * (span - 1)
