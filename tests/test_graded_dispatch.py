import pytest

from kernsight import graded_dispatch as dispatch
from kernsight.grades import Level
from kernsight.minimal import Target

RANK = (0, 1, 2)
GOAL = Target((120, 120, 120), (0, 1), local=False)
TOKENS = tuple(range(29))
CHECKS = (100, 101, 102, 103)


class Adapter:
    def __init__(self, mode):
        self.active = 40
        self.seen = []
        self.mode = mode

    def activate(self, k):
        self.active = k

    def measure(self, token, edge):
        m = self.active - 40
        self.seen.append((m, token, edge))
        fast = m == 3
        result = "ok"
        if self.mode == "single":
            fast = m == 2
        if self.mode == "none":
            fast = False
        if self.mode == "audit" and token > 2:
            fast = False
        if self.mode == "exception" and token == 4:
            raise RuntimeError("cancel")
        if self.mode == "missing" and m == 3 and token == 15:
            result = "different"
        if self.mode == "excess" and m == 1 and token > 2:
            fast = True
        if self.mode == "minimal" and 3 <= token < 9:
            fast |= m == (1 if token < 6 else 2)
        if self.mode == "edge" and edge and token == 100 and m:
            result = "different"
        return (60 if fast else 128,) * 3, result


def version(m):
    return 40 + m


@pytest.mark.parametrize(
    ("mode", "mask", "claim", "status", "cost"),
    [
        ("ok", 3, Level.MATCHED, "retained", 67),
        ("single", 2, Level.MATCHED, "retained", 73),
        ("minimal", 3, Level.MINIMAL, "retained", 73),
        ("excess", 0, Level.RESTORE, "review_only", 55),
        ("none", 0, Level.NONE, "no_nominee", 21),
        ("audit", 0, Level.NONE, "futile", 37),
        ("missing", 0, Level.NONE, "output", 67),
        ("edge", 0, Level.MATCHED, "behavior", 67),
    ],
)
def test_sparse_schedule_and_offline_parity(mode, mask, claim, status, cost):
    data = []
    server = Adapter(mode)
    ans = dispatch.transact(
        server, 40, version, GOAL, RANK, TOKENS, CHECKS, record=lambda e, r: data.append((e, r))
    )
    assert ans.held == mask and server.active == version(mask)
    assert ans.decision.claim == claim and ans.reason == status
    assert ans.decision.executions == cost
    assert ans.total == len(server.seen) == sum(len(v.order) for _, v in data)
    assert ans == dispatch.replay(RANK, GOAL, TOKENS, CHECKS, data)
    with pytest.raises(ValueError):
        dispatch.replay(RANK, GOAL, TOKENS, CHECKS, data[:-1])
    with pytest.raises(ValueError):
        dispatch.replay(RANK, GOAL, TOKENS, CHECKS, data + data[:1])
    with pytest.raises(ValueError):
        dispatch.replay(RANK, GOAL, TOKENS, CHECKS, data[::-1])


def test_protection_on_error_and_missing_edge_panel():
    server = Adapter("exception")
    with pytest.raises(RuntimeError):
        dispatch.transact(server, 40, version, GOAL, RANK, TOKENS, CHECKS)
    assert server.active == 40
    server = Adapter("ok")
    with pytest.raises(ValueError):
        dispatch.transact(server, 40, lambda k: 40, GOAL, RANK, TOKENS, CHECKS)
    with pytest.raises(ValueError):
        dispatch.transact(server, 40, version, GOAL, RANK, TOKENS, (0,))
    assert server.seen == []
    result = dispatch.transact(server, 40, version, GOAL, RANK, TOKENS, ())
    assert not result.held and result.reason == "missing_panel" and server.active == 40


def test_two_switches_reject_an_observation_logger_failure():
    server = Adapter("ok")

    def callback(edge, record):
        if edge:
            raise OSError("no space")

    with pytest.raises(OSError):
        dispatch.transact(server, 40, version, GOAL, (1, 0), TOKENS[:20], CHECKS, record=callback)
    assert server.active == 40
    r = dispatch.transact(server, 40, version, GOAL, (1, 0), TOKENS[:20], CHECKS)
    assert r.held == 3 and r.decision.horizon == 16
