import numpy as np
import pandas as pd
import pytest

from kernsight import traces


def test_network_clock_parent_link_and_ambiguity():
    rows = []
    for i, t in enumerate([61, 62, 63, 125, 126, 127]):
        extra = 0.025 if t > 100 else 0.0
        for span, par, name, duration in [
            ("c", "root", "caller", 0.1 + extra),
            ("s", "c", "target", 0.08),
        ]:
            rows.append((str(i), span, par, name, span, t * 10**9, int((t + duration) * 10**9)))
    frame = pd.DataFrame(
        rows,
        columns=[
            "TraceID",
            "SpanID",
            "ParentID",
            "PodName",
            "OperationName",
            "StartTimeUnixNano",
            "EndTimeUnixNano",
        ],
    )
    names = ["caller", "target", "neighbor"]
    scores, n, m, k = traces.rank(pd.concat([frame, frame]), names, 100)
    assert (n, m, k) == (12, 6, 1)
    assert scores["span"].argmax() == 0
    assert scores["incoming"].argmax() == 1
    assert np.isclose(scores["endpoint"][0], scores["endpoint"][1])
    assert scores["endpoint"][2] == 0.0
    frame = pd.concat([frame, frame.iloc[:1].assign(EndTimeUnixNano=100_000_000_000)])
    assert len(traces.complete(frame, 100)) == 12
    frame.loc[frame.EndTimeUnixNano == 100_000_000_000, "EndTimeUnixNano"] = 99_000_000_000
    with pytest.raises(ValueError):
        traces.complete(frame, 100)


def test_multi_edge_and_negative_evidence():
    a = traces.attribute(["a", "b", "c"], [(("a", "b"), 20.0), (("a", "c"), 20.0)], [1.0, 1.0])
    assert a["endpoint"][0] > a["endpoint"][1]
    b = traces.attribute(["a", "b", "c"], [(("a", "b"), 20.0), (("a", "c"), -2.0)], [1.0, 1.0])
    assert b["endpoint"].argmax() == 1
