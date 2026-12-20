from copy import deepcopy

import pytest

from kernsight import live_serial

TIMES = {
    0: (600, 160),
    1: (100, 160),
    2: (600, 100),
    3: (100, 100),
}


def experiment(*, switch=6, times=TIMES, veto=(), active=True, assess=True, fail=None, bug=None):
    log = []

    def clock(phase, i, template, flip):
        bit = i % 2 if flip else None
        order = list(template[::-1] if bit else template)
        log.append((phase, i, order))
        if phase == fail:
            raise live_serial.Interrupted("incomplete")
        if phase == "monitor" and bug == "order":
            order = order[::-1]
        if phase == "pilot" and bug == "bit":
            bit = 0
        values = [(x, times[3] if phase == "monitor" and i < switch else times[x]) for x in order]
        if phase == "assess" and bug == "clock":
            values[0] = (values[0][0], (0, 0))
        return bit, values

    def gate(t):
        assert t <= 24 and len(log) == 16 + t
        return active and t > switch

    a = live_serial.run(43, clock, gate, {i: i not in veto for i in range(4)}, assess=assess)
    return a, log


def test_first_alarm_then_actual_selective_periods():
    a, log = experiment()
    assert a.first["projection"] == (0, 1)
    assert a.active and a.alarm == 14 and len(a.monitor) == 14
    assert [x[0] for x in log] == ["warm"] * 16 + ["monitor"] * 14 + ["pilot"] * 3 + [
        "confirm"
    ] * 13 + ["assess"] * 40
    assert sum(len(r.order) for r in a.rows) == 52
    assert a.results["rule"].nominal.level == 2
    assert a.results["fixed"].nominal.level == 0
    assert a.results["switch"] == a.results["rule"]
    assert a.results["rule"].recommend(1) == 1
    assert a.results["rule"].recommend(2) == 3
    assert a.results["rule"].radius_bp > 0
    assert len(a.held[0]) == len(a.held[1]) == 20
    assert all(
        x.token == y.token and x.order == y.order[::-1] for x, y in zip(*a.held, strict=True)
    )
    assert a.results == experiment(assess=False)[0].results


def test_only_singleton_launched_and_vetoed():
    t = deepcopy(TIMES)
    t[1] = (100, 120)
    a, _ = experiment(times=t)
    assert a.candidate.rule.default == 1
    assert len(a.rows) == 26
    assert all(set(x.order) == {0, 1} for x in a.rows)
    assert a.results["rule"].nominal.level == 2
    bad, _ = experiment(times=t, veto=[1])
    assert bad.results["rule"].nominal.level == 0
    assert not bad.results["rule"].recommend(0)


def test_silence_early_ineligible_and_no_nomination():
    cold, _ = experiment(switch=24, assess=False)
    assert cold.alarm is None and len(cold.monitor) == 24
    obsolete, _ = experiment(active=False)
    assert not obsolete.active and not obsolete.pilot and not obsolete.results
    times = {**TIMES, 0: (156, 100), 1: (156, 100), 2: (156, 100)}
    a, _ = experiment(times=times)
    assert a.active and len(a.pilot) == 3
    # Control totals 256, old 200 qualifies. Choose an unhelpful pilot instead.
    a, _ = experiment(times={**times, 0: (155, 90), 1: (155, 90), 2: (155, 90)})
    assert a.active and not a.candidate and not a.rows


@pytest.mark.parametrize("fail", ["warm", "monitor", "pilot", "confirm", "assess"])
def test_abort_without_selection(fail):
    a, log = experiment(fail=fail)
    assert a.failure and log[-1][0] == fail
    assert bool(a.results) == (fail == "assess")


@pytest.mark.parametrize("bug", ["clock", "order", "bit"])
def test_reject_corrupt_input(bug):
    with pytest.raises(ValueError):
        experiment(bug=bug)
