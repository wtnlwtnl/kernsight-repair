"""Root-node monitoring on raw chronological DejaVu metrics with static sensor groups."""

from __future__ import annotations

import json
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import yaml
from pyarrow import csv
from sklearn.ensemble import HistGradientBoostingClassifier

from . import continuous
from .contrast import contrast

FILES = ("A1", "A2", "B", "C")
WIDTHS = (1, 2, 3, 4, 6, 8)
HISTORY = 30


def groups(document):
    """Expand only the literal placeholder lists in the two A graphs."""
    members = {}
    for node in document:
        if node["class"] != "node":
            continue
        params = node.get("params", {})
        if len(params) > 1:
            raise ValueError("Unknown graph syntax")
        var, values = next(iter(params.items()), ("", [None]))
        for v in values:

            def render(x, var=var, v=v):
                return x.replace("{" + var + "}", str(v)) if var else x

            name = render(node["id"])
            if name in members:
                raise ValueError(f"Duplicate graph node {name}")
            members[name] = [render(m) for m in node["metrics"]]
    return members


def batches(archive, file, fields):
    types = {"timestamp": pa.int64(), "name": pa.string(), "value": pa.float64()}
    with archive.open(file) as reader:
        yield from csv.open_csv(
            reader,
            read_options=csv.ReadOptions(block_size=2**23, use_threads=False),
            convert_options=csv.ConvertOptions(include_columns=fields, column_types=types),
        )


def load(path: Path, dataset: str):
    if dataset not in FILES:
        raise ValueError("Unknown dataset")
    with zipfile.ZipFile(path / (dataset + ".zip")) as archive:
        members = groups(yaml.safe_load(archive.read(dataset + "/graph.yml")))
        fault = pd.read_csv(archive.open(dataset + "/faults.csv")).sort_values("timestamp")
        file = dataset + "/metrics.csv"
        unique = set()
        for batch in batches(archive, file, ["timestamp"]):
            unique.update(pc.unique(batch.column("timestamp")).to_pylist())
        times = np.array(sorted(unique), np.int64)
        sensors = sorted({k for g in members.values() for k in g})
        sensor_set = pa.array(sensors)
        if len(times) * len(sensors) > 200_000_000:
            raise ValueError("Unexpectedly large input")
        values = np.full((len(times), len(sensors)), np.nan, dtype=np.float32)
        for b in batches(archive, file, ["name", "timestamp", "value"]):
            x = pc.fill_null(pc.index_in(b.column("name"), value_set=sensor_set), -1).to_numpy()
            ok = x >= 0
            y = np.searchsorted(times, b.column("timestamp").to_numpy()[ok])
            values[y, x[ok]] = b.column("value").to_numpy(zero_copy_only=False)[ok]
    index = {s: i for i, s in enumerate(sensors)}
    graph = {k: [index[m] for m in group] for k, group in members.items()}
    return times, values, graph, fault


def pool(z):
    """Order-invariant sensor pooling within each fault candidate, one row per minute."""
    mag = np.abs(z)
    k = min(3, z.shape[1])
    return np.stack(
        (
            np.log1p(np.maximum(z.max(axis=1), 0)),
            np.log1p(np.maximum(-z.min(axis=1), 0)),
            np.log1p(np.partition(mag, -k, axis=1)[:, -k:].mean(1)),
            (mag > 2).mean(axis=1),
        ),
        axis=1,
    ).astype(np.float32)


def features(x):
    """Extract features for one candidate within a contiguous section."""
    d = contrast(x, history=HISTORY, horizons=WIDTHS, floor=0.02)
    z = d.z
    views = [z[:, :, WIDTHS.index(h)] for h in (1, 3, 6)]
    v = np.stack(views, axis=2)
    stable = np.maximum(0, v.min(2)) + np.minimum(0, v.max(2))
    # A finite-window standardized scan for comparison. There is no penalty search.
    h = np.asarray(WIDTHS, float)
    n = np.clip(np.arange(1, len(x) + 1)[:, None] - h, 0, HISTORY)
    weight = np.sqrt(n * h / (n + h))
    scan = (np.abs(z) * weight[:, None, :]).max(axis=(1, 2))
    return np.column_stack(
        (
            np.log1p(np.full(len(z), x.shape[1])),
            *[pool(a) for a in views],
            pool(stable),
            np.abs(views[0]).max(1),
            np.abs(stable).max(1),
            scan,
        )
    ).astype(np.float32)


@dataclass
class Bundle:
    times: np.ndarray
    roots: tuple[str, ...]
    feature: np.ndarray
    segment: np.ndarray
    labels: continuous.Labels
    split: np.ndarray
    label_split: np.ndarray


def matrix(values, graph, segments):
    breaks = np.flatnonzero(np.diff(segments) != 0) + 1
    result = np.empty((len(segments), len(graph), 20), np.float32)
    for i, sensors in enumerate(graph.values()):
        if not sensors:
            raise ValueError("Empty candidate requires an explicit missingness policy")
        # Chunk the wide database nodes to bound scratch memory, using exactly
        # HISTORY+max(WIDTHS) context rows from the same contiguous stretch.
        for part in np.split(np.arange(len(segments)), breaks):
            block = values[int(part[0]) : int(part[-1]) + 1][:, sensors]
            if not np.isfinite(block).all():
                block = pd.DataFrame(block).replace([np.inf, -np.inf], np.nan).ffill().to_numpy()
            for start in range(int(part[0]), int(part[-1]) + 1, 1024):
                stop = min(start + 1024, int(part[-1]) + 1)
                pad = max(int(part[0]), start - HISTORY - max(WIDTHS))
                raw = block[pad - int(part[0]) : stop - int(part[0])]
                result[start:stop, i, :] = features(raw)[start - pad :]
    return result


def make(times, values, graph, fault):
    if np.any(np.diff(times) <= 0):
        raise ValueError("Repeated timestamp")
    segments = np.cumsum(np.r_[True, np.diff(times) != 60])
    result = matrix(values, graph, segments)
    starts = fault.timestamp.to_numpy(np.int64)
    labels = continuous.Labels(
        starts, starts + 120, tuple(tuple(s.split(";")) for s in fault.root_cause_node)
    )
    roots = tuple(graph)
    if any(set(row) - set(roots) for row in labels.roots):
        raise ValueError("Unknown ground truth")
    cuts = times[[len(times) // 2, 3 * len(times) // 4]]
    return Bundle(
        times,
        roots,
        result,
        segments,
        labels,
        np.searchsorted(cuts, times, side="right"),
        np.searchsorted(cuts, starts, side="right"),
    )


def subset(st, k):
    i = np.flatnonzero(st.label_split == k)
    return continuous.Labels(
        st.labels.start[i], st.labels.end[i], tuple(st.labels.roots[j] for j in i)
    )


def train_scores(st):
    y = np.zeros((len(st.times), len(st.roots)), np.uint8)
    train = subset(st, 0)
    for t, end, roots in zip(train.start, train.end, train.roots):
        ix = (st.times >= t) & (st.times <= end) & (st.split == 0)
        for k in roots:
            y[ix, st.roots.index(k)] = 1
    data = st.feature
    scores = {name: data[:, :, -3 + i] for i, name in enumerate(("peak", "persistent", "scan"))}
    for name, m in (("one", 5), ("multi", 17)):
        x = np.reshape(data[st.split == 0, :, :m], (-1, m))
        target = y[st.split == 0].ravel()
        if len(np.unique(target)) != 2:
            raise ValueError("No labeled changes in training period")
        model = HistGradientBoostingClassifier(
            max_iter=80,
            learning_rate=0.08,
            max_leaf_nodes=15,
            early_stopping=False,
            min_samples_leaf=32,
            l2_regularization=1.0,
            random_state=939,
        ).fit(x, target)
        scores[name] = model.predict_proba(data[:, :, :m].reshape(-1, m))[:, 1].reshape(y.shape)
    return scores


def score(st):
    results = {}
    rows = []
    val, test = subset(st, 1), subset(st, 2)
    for name, values in train_scores(st).items():
        th = continuous.choose_threshold(st.times, values, val, st.split == 1, segments=st.segment)
        stats, events = continuous.evaluate(
            st.times, st.roots, values, test, th, st.split == 2, segments=st.segment
        )
        results[name] = stats
        rows.extend(dict(method=name, **event) for event in events)
    return results, rows


def run(path: Path, out: Path, datasets=FILES):
    out.mkdir(exist_ok=True, parents=True)
    results = {}
    bycase = []
    for ds in datasets:
        start = time.perf_counter()
        t, x, m, y = load(path, ds)
        print(ds, x.shape, len(m), len(y), "inputs loaded", flush=True)
        st = make(t, x, m, y)
        stats, rows = score(st)
        summary = {
            "timestamps": len(t),
            "segments": int(st.segment.max()),
            "nodes": len(m),
            "metrics": x.shape[1],
            "finite_fraction": float(np.isfinite(x).mean()),
            "split_counts": np.bincount(st.label_split, minlength=3).tolist(),
            "test_start": int(st.times[st.split == 2][0]),
            "methods": stats,
        }
        results[ds] = summary
        (out / (ds + ".json")).write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
        bycase.extend(dict(dataset=ds, **row) for row in rows)
        print(
            ds,
            round(time.perf_counter() - start, 2),
            pd.DataFrame(stats)
            .T[["events", "alarms", "hits", "f1", "yield1"]]
            .round(4)
            .to_string(),
            flush=True,
        )
        del st, x
    pd.DataFrame(bycase).to_csv(out / "dejavu-events.csv", index=False)
    (out / "dejavu.json").write_text(json.dumps(results, indent=2, allow_nan=False) + "\n")
    return results
