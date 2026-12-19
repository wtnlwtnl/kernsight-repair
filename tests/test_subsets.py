import dataclasses
import math

import pytest

from kernsight.jobs import Alarm
from kernsight.subsets import POLICIES, Block, certify, edits, request_second

ALARM = Alarm(19, {"projection": (1, 0, 2)}, (80, 70, 60), 1.3)


def blocks(*arms):
    order = tuple(range(len(arms)))
    return [Block(i, order if i % 2 else order[::-1], arms, (True,) * len(arms)) for i in range(10)]


def test_partial_overall_win_rejected_then_both_contributions_verified():
    trials = blocks((90, 145, 10), (90, 35, 10))
    first = certify(trials, ALARM, 1)
    assert first.passes("total") and not first.passes("phase")
    assert [request_second(p, ALARM, first, trials) for p in POLICIES] == [None, 3, 3, 3]
    joint = blocks((90, 145, 10), (90, 35, 10), (35, 145, 10), (35, 35, 10))
    full = certify(joint, ALARM, 3)
    assert all(full.passes(p) for p in POLICIES)
    assert [x.median_control_ns for x in full.members] == [145, 90]
    assert edits((1, 0, 2), 2) == (0,)


def test_extra_scope_and_noninformative_first_probe():
    trials = blocks((45, 145, 10), (45, 79, 10))
    first = certify(trials, ALARM, 1)
    assert request_second("necessary", ALARM, first, trials) == 3
    assert request_second("adaptive", ALARM, first, trials) == 1
    joint = blocks((45, 145, 10), (45, 35, 10), (45, 145, 10), (45, 35, 10))
    extra = certify(joint, ALARM, 3)
    assert extra.passes("phase") and not extra.passes("necessary")
    assert certify(joint, ALARM, 1).passes("adaptive")
    assert not certify(joint, ALARM, 2).passes("total")
    bad = blocks((130, 90, 5), (130, 85, 5))
    assert request_second("adaptive", ALARM, certify(bad, ALARM, 1), bad) == 2


def test_excludes_unchosen_arms_but_checks_deleted_variants():
    joint = blocks((90, 145, 10), (45, 35, 10), (35, 145, 10), (35, 20, 10))
    joint[3] = dataclasses.replace(joint[3], outputs=(True, True, False, True))
    assert certify(joint, ALARM, 1).passes("necessary")
    full = certify(joint, ALARM, 3)
    assert full.passes("phase") and not full.passes("necessary")
    assert not full.members[0].valid


def test_malformed_blocks_and_missing_observations_rejected():
    trial = blocks((90, 145, 10), (90, 35, 10))[0]
    for kwargs in [
        {"outputs": (True, 1)},
        {"order": (0, 0)},
        {"elapsed": ((1, 2), (3,))},
        {"elapsed": ((1, 2), (math.nan, 3))},
        {"elapsed": ((-1, 2), (3, 4))},
    ]:
        with pytest.raises(ValueError):
            dataclasses.replace(trial, **kwargs)
    with pytest.raises(ValueError):
        certify([trial] * 10, ALARM, 1)
    with pytest.raises(ValueError):
        certify(blocks((1, 2, 3), (4, 5, 6)), ALARM, 2)
    with pytest.raises(ValueError):
        edits((1, 0, 2), 0)
