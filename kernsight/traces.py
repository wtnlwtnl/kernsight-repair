"""Known-time follow-up on Nezha traces, isolated from every alarm method."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from .continuous import hit_credit
from .nezha import DAYS

ID = ["TraceID", "SpanID"]
METHODS = ["span", "incoming", "outgoing", "endpoint"]


def complete(frame, change):
    """Do not assign calls straddling the specified boundary to either side."""
    t = int(change * 1_000_000_000)
    lo = frame.StartTimeUnixNano
    hi = frame.EndTimeUnixNano
    ok = ((lo >= t - 60_000_000_000) & (hi < t)) | ((lo >= t) & (hi <= t + 120_000_000_000))
    data = frame.loc[ok & (hi >= lo)].drop_duplicates().copy()
    if data.duplicated(ID).any():
        raise ValueError("Ambiguous span identity within a trace")
    data["after"] = data.StartTimeUnixNano >= t
    data["ms"] = (data.EndTimeUnixNano - data.StartTimeUnixNano) / 1e6
    return data


def residuals(data):
    """Retain direct single-child remote calls with both spans in the same period."""
    parents = ["TraceID", "ParentID"]
    single = data.loc[~data.duplicated(parents, keep=False)]
    parent = data[[*ID, "PodName", "ms", "after"]].rename(
        columns={"SpanID": "ParentID", "PodName": "caller", "ms": "caller_ms"}
    )
    pairs = single.merge(parent, on=[*parents, "after"], how="inner", validate="1:1")
    pairs = pairs.loc[pairs.PodName != pairs.caller].copy()
    pairs["delta"] = (pairs.caller_ms - pairs.ms).clip(lower=0.0)
    return pairs


def contrasts(data, keys, value):
    grouped = data.groupby([*keys, "after"])[value].agg(["median", "size"]).unstack("after")
    if len(grouped) == 0 or len(grouped["size"].columns) != 2:
        return [], []
    support = grouped["size"].fillna(0).min(axis=1)
    ix = support[support >= 3].index
    differences = grouped["median"].loc[ix, True] - grouped["median"].loc[ix, False]
    return list(differences.items()), np.minimum(support.loc[ix].to_numpy() / 20, 1.0)


def attribute(names, edges, weights):
    """Fit an additive delay at each possible endpoint, including negative evidence."""
    lookup = {name: i for i, name in enumerate(names)}
    n = len(names)
    total = np.zeros((3, n))
    support = np.zeros_like(total)
    for ((caller, remote), diff), w in zip(edges, weights, strict=True):
        for j, pods in enumerate(((remote,), (caller,), (caller, remote))):
            for p in pods:
                if p in lookup:
                    total[j, lookup[p]] += w * diff
                    support[j, lookup[p]] += w
    score = np.maximum(total, 0) / np.sqrt(np.maximum(support, 1e-30))
    return dict(zip(METHODS[1:], score, strict=True))


def rank(frame, names, onset):
    """The start time is provided. The service label and injection type are withheld."""
    active = complete(frame, onset)
    gaps = residuals(active)
    edges, w = contrasts(gaps, ["caller", "PodName"], "delta")
    traditional, _ = contrasts(active, ["PodName", "OperationName"], "ms")
    result = attribute(names, edges, w)
    result["span"] = np.zeros(len(names))
    for (pod, _), diff in traditional:
        if pod in names:
            i = names.index(pod)
            result["span"][i] = max(result["span"][i], diff)
    return result, len(active), len(gaps), len(edges)


def read_frames(path, stamp):
    start = datetime.fromtimestamp(stamp, tz=timezone.utc)
    files = [path / (start + timedelta(minutes=i)).strftime("%H_%M_trace.csv") for i in range(3)]
    frames = [pd.read_csv(f, dtype={x: str for x in [*ID, "ParentID"]}) for f in files]
    return pd.concat(frames, ignore_index=True)


def run(data: Path, path: Path, out: Path):
    records = []
    for app, (dev, test) in DAYS.items():
        for day in (dev, test):
            directory = data / "rca_data" / day
            labels = json.loads((directory / (day + "-fault_list.json")).read_text())
            pods = sorted(
                [
                    f.name.removesuffix("_metric.csv")
                    for f in (directory / "metric").glob("*_metric.csv")
                ]
            )
            for row in [r for block in labels.values() for r in block]:
                onset = (
                    datetime.fromisoformat(row["inject_time"])
                    .replace(tzinfo=timezone.utc)
                    .timestamp()
                )
                frame = read_frames(path / "rca_data" / day / "trace", onset)
                result, n, ne, k = rank(frame, pods, onset)
                for m in METHODS:
                    pred = result[m]
                    valid = bool(pred.max() > 0)
                    records.append(
                        {
                            "app": app,
                            "split": "later" if day == test else "earlier",
                            "day": day,
                            "start": int(onset),
                            "type": row["inject_type"],
                            "network": row["inject_type"] == "network_delay",
                            "method": m,
                            "spans": n,
                            "calls": ne,
                            "edges": k,
                            "evidence": valid,
                            **{
                                f"top{i}": hit_credit(pods, pred, [row["inject_pod"]], i)
                                if valid
                                else 0.0
                                for i in (1, 3)
                            },
                        }
                    )
            print(day, "complete", flush=True)
    df = pd.DataFrame(records)
    out.mkdir(exist_ok=True, parents=True)
    df.to_csv(out / "traces-events.csv", index=False)
    results = {}
    for tag, groups in (
        ("all", ["method"]),
        ("by_day", ["app", "day", "method"]),
        ("by_type", ["app", "type", "method"]),
        ("by_split", ["split", "network", "method"]),
    ):
        grouped = df.groupby(groups)
        sums = grouped[["top1", "top3", "evidence"]].sum()
        sums["n"] = grouped.size()
        if tag == "by_split":
            print(sums.to_string())
        results[tag] = sums.reset_index().to_dict(orient="records")
    (out / "traces.json").write_text(json.dumps(results, indent=2, allow_nan=False) + "\n")
    return results
