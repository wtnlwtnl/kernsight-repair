import numpy as np
import pandas as pd
import pytest

from kernsight import amtrace, operate
from kernsight.budget import Allowance, ledger_stats


def test_cannot_spend_future_or_other_host_opportunities():
    host = np.repeat([0, 1, 2], 12)
    primary = np.r_[1:11, 13:22]
    extra = [0, 11, 12, 22, 23, 24, 25]
    assert Allowance(host, primary).admit(extra, 10).tolist() == [11]
    assert Allowance(host, primary).admit(extra, 20).tolist() == [11, 22]
    with pytest.raises(ValueError, match="priority"):
        Allowance(host, primary).admit([1], 10)
    with pytest.raises(ValueError):
        Allowance([0, 1, 0], [0])
    with pytest.raises(ValueError):
        Allowance(host, primary).admit([12, 11], 10)


def test_batch_prefix_equivalence_random_gaps_and_boundaries():
    rng = np.random.default_rng(32)
    codes = np.repeat(np.arange(12), rng.integers(1, 150, 12))
    kind = rng.integers(0, 4, len(codes))
    primary = np.flatnonzero(kind == 1)
    extra = np.flatnonzero(kind == 2)
    for pct in [0, 5, 10, 20, 100]:
        kept = Allowance(codes, primary).admit(extra, pct)
        counts = np.zeros((len(np.unique(codes)), 2), int)
        expected = []
        for i, (h, k) in enumerate(zip(codes, kind, strict=True)):
            if k == 1:
                counts[h, 0] += 1
            if k == 2 and (counts[h, 1] + 1) * 100 <= pct * counts[h, 0]:
                counts[h, 1] += 1
                expected.append(i)
        assert kept.tolist() == expected
        for stop in (37, 192, 334):
            profile = Allowance(codes[:stop], primary[primary < stop])
            assert profile.admit(extra[extra < stop], pct).tolist() == kept[kept < stop].tolist()


def test_log_detects_a_transient_overdraft():
    account = Allowance(np.zeros(21, int), np.arange(20))
    logs = []
    for name, p in [("base", 0), ("clip", 10), ("5", 5), ("10", 10), ("20", 20)]:
        logs.append(account.evidence(account.admit([20], p), p).assign(method=name))
    events = pd.concat(logs, ignore_index=True)
    assert ledger_stats(events)["10"]["added"] == 1
    idx = events.index[events.method == "5"]
    events.loc[idx[[0, -1]], "secondary"] = [True, False]
    with pytest.raises(ValueError, match="prefix"):
        ledger_stats(events)


def test_cli_host_notification_history_commits_onset_first(monkeypatch):
    class Fake:
        classes_ = np.array(["cpi", "mpki"])

        def __init__(self, feature):
            self.feature = feature

        def predict_proba(self, x):
            return np.column_stack((1 - x[:, self.feature], x[:, self.feature]))

    frames = pd.DataFrame(0.0, columns=amtrace.RAW, index=np.arange(65))
    frames["t_window"] = np.arange(65) * 60
    frames["node_id"] = "u"
    frames.loc[1:30:3, amtrace.RAW[0]] = 1
    frames.loc[0:1, amtrace.RAW[1]] = 1
    frames.loc[33:35, amtrace.RAW[1]] = 1
    model = {
        "fast": Fake(0),
        "rank": Fake(0),
        "features": amtrace.RAW,
        "policy": {"threshold": 0.5, "gap": 1},
        "state": Fake(1),
        "active_rank": Fake(1),
        "rule": {"threshold": 0.5, "consecutive": 2, "gap": 0},
        "percent": 10,
        "extra_rank": "active",
    }
    monkeypatch.setattr(operate, "local_model", lambda _: model)
    report = operate.host_profile(frames, None, all_alarms=True)
    assert report["primary_count"] == 10 and report["extra_count"] == 1
    assert report["notifications"][-1]["alarm"] == 34 * 60
    assert report["notifications"][-1]["candidates"][0]["metric"] == "mpki"
    assert operate.host_profile(frames, None) == report["notifications"][0]
    early = operate.host_profile(frames[:26], None, all_alarms=True)
    assert report["notifications"][: len(early["notifications"])] == early["notifications"]
