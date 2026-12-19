from pathlib import Path

import pandas as pd
import pytest

from kernsight.operate import raw_profile, review

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def test_generic_alarm_prefix_and_data_gaps():
    f = pd.read_csv(EXAMPLES / "metrics.csv")
    columns = ["cpu_ms", "query_ms"]
    out = raw_profile(f, columns)
    assert out["alarm"] == 50 and out["candidates"][0]["metric"] == "query_ms"
    assert raw_profile(f[:51], columns) == out
    f.loc[49:, "time"] += 100
    assert raw_profile(f, columns)["status"] == "no_alarm"
    assert raw_profile(f[:4], columns)["status"] == "insufficient_history"
    with pytest.raises(ValueError):
        raw_profile(f.assign(is_anomaly=1), ["is_anomaly"])
    with pytest.raises(ValueError):
        raw_profile(pd.concat([f, f]), columns)


def test_two_phases_and_bad_inputs(tmp_path):
    assert review(EXAMPLES / "verified.csv", 68147.5422)["decision"] == "confirmed"
    assert review(EXAMPLES / "rollback.csv", 294717.8088)["decision"] == "rollback"
    df = pd.read_csv(EXAMPLES / "verified.csv")
    f = tmp_path / "pairs.csv"
    df.query('phase=="probe"').to_csv(f, index=False)
    assert review(f, 68147.5422)["decision"] == "independent_audit_required"
    assert review(f, 1)["decision"] == "abstain"
    df.loc[df.phase == "audit", "request_id"] = "probe-1"
    df.to_csv(f, index=False)
    with pytest.raises(ValueError):
        review(f, 68147.5422)
    df.loc[0, "same_result"] = 3
    df.to_csv(f, index=False)
    with pytest.raises(ValueError):
        review(f, 68147.5422)
