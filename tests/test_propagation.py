import numpy as np
import pandas as pd
import pytest

from kernsight import propagation as prop


def test_union_for_nested_and_overlapping_calls():
    starts = [0, 11, 3, 0, 2, 3]
    ends = [5, 12, 8, 12, 4, 8]
    parents = [0, 0, 0, 2, 0, 0]
    assert prop.covered(starts, ends, parents, 3).tolist() == [9, 0, 12]
    with pytest.raises(ValueError):
        prop.covered([3], [1], [0], 1)


def telemetry():
    metrics = pd.DataFrame(
        {
            "time": pd.to_datetime([0, 0, 18, 125], unit="s", utc=True),
            "service_name": ["a", "b", "a", "late"],
            "metric": ["k8s.pod.cpu.usage"] * 4,
            "value": [0.05, 0.20, 0.01, 1.0],
        }
    )
    logs = pd.DataFrame(
        {
            "time": pd.to_datetime([15, 125], unit="s", utc=True),
            "service_name": ["b", "a"],
            "message": ["Timed out", "FAILED"],
        }
    )
    # At t=10 the first HTTP call is finished. Its remote server is only
    # observed at t=11. A local server ending at t=12 waits for 7s in total.
    frame = pd.DataFrame(
        {
            "time": pd.to_datetime([0, 1, 2, 5, 6, 20, 20, 21], unit="s", utc=True),
            "duration": np.asarray([12, 10, 5, 4, 5, 4, 3, 1], dtype=np.uint64) * prop.NS,
            "service_name": ["a", "a", "a", "a", "b", "a", "b", "b"],
            "trace_id": ["x"] * 5 + ["z"] * 3,
            "span_id": [
                "server",
                "helper",
                "first",
                "second",
                "remote",
                "sender",
                "receiver",
                "own",
            ],
            "parent_span_id": ["", "server", "helper", "helper", "first", "", "sender", "receiver"],
            "attr.span_kind": [
                "Server",
                "Internal",
                "Client",
                "Client",
                "Server",
                "Client",
                "Server",
                "Client",
            ],
            "attr.http.request.method": [None, None, "GET", "POST", None, "GET", None, None],
            "attr.status_code": [
                "Error",
                "Unset",
                "Error",
                "Unset",
                "Unset",
                "Ok",
                "Error",
                "Unset",
            ],
            "attr.http.response.status_code": [400, 0, 400, 200, 200, 200, 503, 0],
        }
    )
    return metrics, logs, frame


def test_clock_skew_uses_elapsed_differences_only_at_later_end():
    recording = prop.collect(*telemetry())
    assert recording.start == 0
    assert recording.services == ("a", "b")
    f = {c: recording.values[:, :, i] for i, c in enumerate(prop.COLUMNS)}
    assert f["local_mean"][1, 0] == 5000.0
    assert f["local_errors"][1, 0] == 0
    assert f["local_errors"][2, 1] == 1
    assert f["server_mean"][1, 0] == 12000
    assert f["server_n"][0, 0] == 0
    assert f["incoming_n"][0, 1] == 0
    assert f["incoming_n"][1, 1] == 1
    assert f["incoming_added"][1, 1] == 1
    assert f["incoming_propagated"][2, 1] == 1
    assert f["outgoing_max"][2, 0] == 1000
    assert f["local_mean"][2, 1] == 3000
    assert f["log_errors"][12, 0] == 1
    assert f["cpu"][3, 0] == 10
    assert f["samples"][3, 0] == 0


def test_unsigned_durations_do_not_wrap_and_duplicate_ids_are_trace_scoped():
    m, l, tr = telemetry()
    tr.loc[6, "duration"] = np.uint64(5 * prop.NS)
    tr.loc[5, "span_id"] = "first"
    tr.loc[6, "parent_span_id"] = "first"
    tr = pd.concat([tr, tr.iloc[[6]]], ignore_index=True)
    a = prop.collect(m, l, tr)
    assert a.diagnostics["duplicates"] == 1
    assert a.diagnostics["longer_receivers"] == 1
    assert a.diagnostics["edge_matches"] == 2
    assert a.values[2, 0, prop.COLUMNS.index("outgoing_max")] == 0


def test_future_edges_do_not_revise_earlier_bins():
    m, l, tr = telemetry()
    tr["time"] += pd.Timedelta(seconds=120)
    a = prop.collect(m, l, tr)
    cutoff = pd.Timestamp(130, unit="s", tz="UTC")
    b = prop.collect(m, l, tr[tr.time + pd.to_timedelta(tr.duration, unit="ns") < cutoff])
    np.testing.assert_array_equal(a.values[:13], b.values[:13])
    assert a.values[13].sum() != b.values[13].sum()


def test_unfinished_wrapper_cannot_reveal_spans():
    m, l, tr = telemetry()
    tr.loc[1, "duration"] = np.uint64(28 * prop.NS)
    a = prop.collect(m, l, tr)
    assert a.values[1, 0, prop.COLUMNS.index("local_mean")] == 12000


def test_missing_spans_keep_zero_counts():
    m, l, tr = telemetry()
    r = prop.collect(m, l.iloc[:0], tr.iloc[:0])
    assert not r.values[:, :, 4 + 1 :].any()
    assert r.diagnostics["edge_matches"] == 0
