"""AMTrace onset experiment with strict, host-disjoint evaluation.

Only `build_features` and the estimators are on the telemetry-to-decision path.
Time and node IDs locate rows. Labels are consumed by the trainer and scorer only.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier

from .contrast import contrast, log_signed
from .metrics import first_hits, harmonic, paired_bootstrap

# Exact whitelist inherited from KS-HGB. Tested against the original.
RAW = [
    "core_sample_rows",
    "instructions_sum",
    "cycles_sum",
    "ref_cycles_sum",
    "llc_misses_sum",
    "ipc",
    "cpi",
    "mpki",
    "freq_ratio",
    "uncore_sample_rows",
    "mem_read_bw_sum_mibs",
    "mem_write_bw_sum_mibs",
    "mem_bw_total_mibs",
    "mem_latency_avg_ns",
    "mem_latency_max_ns",
    "socket_latency_skew",
    "socket_bw_skew",
    "num_container_total",
    "num_container_cpuset",
    "num_container_cpushare",
    "num_container_batch",
    "num_container_batch_set",
    "num_container_batch_share",
    "num_container_biz",
    "num_container_sys",
    "num_container_other",
    "pod_cpu_spec_sum",
    "pod_mem_spec_sum",
    "cpushare_ratio",
    "batch_ratio",
]
ROOTS = [
    "freq_ratio",
    "cpi",
    "mpki",
    "mem_bw_total_mibs",
    "mem_latency_avg_ns",
    "socket_latency_skew",
    "socket_bw_skew",
]
SENSORS = ROOTS + ["ipc", "mem_latency_max_ns"]
ID = ["node_id", "t_window"]
START, END = "start_t_window", "end_t_window"
SEED = 139


@dataclass
class Timeline:
    rows: pd.DataFrame
    events: pd.DataFrame
    key: np.ndarray
    begin: np.ndarray
    end: np.ndarray
    index: np.ndarray


def align(rows, events) -> Timeline:
    """Map host-local seconds to disjoint offsets without crossing host boundaries."""
    rows = rows.sort_values(ID).reset_index(drop=True)
    events = events.sort_values(["node_id", START]).reset_index(drop=True)
    if rows.duplicated(ID).any() or (rows.groupby("node_id").split.nunique() != 1).any():
        raise ValueError("Duplicate timestamps or cross-split node")
    if (rows["t_window"] < 0).any() or not set(events.root_metric) <= set(ROOTS):
        raise ValueError("Unexpected time or root metric")
    codes, nodes = pd.factorize(rows.node_id, sort=True)
    step = int(max(rows.t_window.max(), events[END].max())) + 86400
    key = codes * step + rows.t_window.to_numpy(np.int64)
    shift = nodes.get_indexer(events.node_id) * step
    begin = shift + events[START].to_numpy(np.int64)
    end = shift + events[END].to_numpy(np.int64)
    index = np.searchsorted(key, begin)
    if (
        np.any(shift < 0)
        or np.any(index >= len(key))
        or not np.array_equal(key[index], begin)
        or not np.array_equal(rows.split.to_numpy()[index], events.split.to_numpy())
        or np.any(end < begin)
        or np.any(end[:-1] >= begin[1:])
    ):
        raise ValueError("Event alignment failed")
    return Timeline(rows, events, key, begin, end, index)


def load(path: Path) -> Timeline:
    columns = ID + ["split"] + RAW
    metrics = path / "amtrace_kernel_metrics_1min_audited.csv.gz"
    types = {c: np.float32 for c in RAW}
    types["node_id"] = str
    rows = pd.read_csv(metrics, usecols=columns, dtype=types)
    events = pd.read_csv(
        path / "amtrace_kernel_events_audited.csv",
        usecols=[
            "node_id",
            START,
            END,
            "split",
            "root_metric",
            "label_benchmark_recommendation",
            "event_id",
        ],
        dtype={"node_id": str},
    )
    if not set(rows.split.unique()) == {"train", "val", "test"}:
        raise ValueError("Requires the three native AMTrace splits")
    return align(rows, events)


def host_features(raw: np.ndarray) -> np.ndarray:
    """Causal history with short contrasts and an outlier-resistant longer reference."""
    x = raw[:, [RAW.index(c) for c in SENSORS]].astype(float)
    d = contrast(x, history=120, horizons=(1, 3, 6))
    past = pd.DataFrame(x).shift(1).rolling(240, min_periods=8)
    median = past.median().to_numpy()
    iqr = (past.quantile(0.75) - past.quantile(0.25)).to_numpy()
    robust = (x - median) / np.maximum(iqr, 1e-8)
    return np.column_stack(
        [
            raw,
            log_signed(d.z.reshape(len(x), -1)),
            log_signed(d.persistence),
            log_signed(d.change),
            log_signed(np.clip(robust, -1.0e4, 1.0e4)),
        ]
    ).astype(np.float32)


def build_features(clock: Timeline) -> np.ndarray:
    raw = clock.rows[RAW].to_numpy(np.float32)
    x = np.empty((len(raw), len(RAW) + 6 * len(SENSORS)), dtype=np.float32)
    # An outage must not splice two physically separated windows together.
    for part in np.split(np.arange(len(raw)), np.flatnonzero(np.diff(clock.key) != 60) + 1):
        x[part] = host_features(raw[part])
    return x


def triggers(key, score, threshold, gap):
    """Emit once on entering a high-score run, bridging at most gap low samples."""
    i = np.flatnonzero(score >= threshold)
    if len(i) == 0:
        return i
    return i[np.r_[True, np.diff(key[i]) > (gap + 1) * 60]]


def select(clock, val_scores, mask):
    e = clock.events.split.to_numpy() == "val"
    key = clock.key[mask]
    if len(key) != len(val_scores) or not np.array_equal(
        mask, clock.rows.split.to_numpy() == "val"
    ):
        raise ValueError("Only validation scores may set the threshold")
    best = (-1.0, 0.0, 0)
    for threshold in np.unique(np.quantile(val_scores, np.linspace(0.65, 0.999, 65))):
        for gap in (0, 1, 2, 4):
            a = triggers(key, val_scores, threshold, gap)
            hits, _ = first_hits(clock.begin[e], clock.end[e], key[a])
            f1 = 2 * len(hits) / (e.sum() + len(a))
            candidate = (float(f1), float(threshold), -gap)
            best = max(candidate, best)
    return {"val_f1": best[0], "threshold": best[1], "gap": -best[2]}


def model(root=False):
    return HistGradientBoostingClassifier(
        max_iter=100 if not root else 90,
        learning_rate=0.09,
        max_leaf_nodes=31,
        l2_regularization=0.5,
        min_samples_leaf=32,
        early_stopping=False,
        random_state=SEED,
        class_weight=None if root else "balanced",
    )


def fit_detector(clock, features, target, train, val, test):
    estimator = model().fit(features[train], target[train])
    choice = select(clock, estimator.predict_proba(features[val])[:, 1], val)
    p = estimator.predict_proba(features[test])[:, 1]
    alarm = triggers(clock.key[test], p, choice["threshold"], choice["gap"])
    return np.flatnonzero(test)[alarm], choice, estimator


def score(clock, alarms, ranks=None):
    """Input ranks have one row per issued alarm, in time order."""
    test = clock.events.split.to_numpy() == "test"
    idx, pred = first_hits(clock.begin[test], clock.end[test], clock.key[alarms])
    cases = clock.events.loc[test].copy().reset_index(drop=True)
    cases["detected"] = False
    cases.loc[idx, "detected"] = True
    cases["delay"] = np.nan
    cases.loc[idx, "delay"] = (clock.key[alarms[pred]] - clock.begin[test][idx]) / 60.0
    counts = {"events": len(cases), "alarms": len(alarms), "matched": len(idx)}
    precision = len(idx) / max(1, len(alarms))
    recall = len(idx) / len(cases)
    counts.update(
        precision=precision,
        recall=recall,
        f1=harmonic(precision, recall),
        exact_rate=float((cases.delay == 0).mean()),
        single_min_recall=float(cases.loc[cases[START] == cases[END], "detected"].mean()),
        within_one_rate=float((cases.delay <= 1).mean()),
    )
    if ranks is not None:
        truth = cases.root_metric.to_numpy()[idx]
        for k in (1, 3):
            correct = np.any(ranks[pred, :k] == truth[:, None], axis=1)
            cases[f"right{k}"] = False
            cases.loc[idx, f"right{k}"] = correct
            counts[f"yield{k}"] = float(cases[f"right{k}"].mean())
            counts[f"hit{k}"] = float(correct.mean()) if len(idx) else None
        primary = cases.label_benchmark_recommendation.isin(["primary", "primary_weighted"])
        counts["primary_n"] = int(primary.sum())
        counts["primary_yield1"] = float(cases.loc[primary, "right1"].mean())
        counts["macro_yield1"] = float(cases.groupby("root_metric").right1.mean().mean())
    return counts, cases


def read_legacy(clock, root):
    """Read the shipped detector under its own and the strict decision protocol."""
    p = root / "FirstModule" / "hgb_detector" / "outputs" / "final_round2_eventop"
    rows = clock.rows
    seg = pd.read_csv(p / "predicted_segments.csv", dtype={"node_id": str})
    seg = seg.loc[seg.split == "test"].sort_values(["node_id", START])
    index = pd.MultiIndex.from_frame(rows[ID])
    alarms = index.get_indexer(pd.MultiIndex.from_frame(seg[["node_id", START]]))
    if np.any(alarms < 0):
        raise ValueError("Old alarms cannot be aligned")
    # Recalibrate the shipped static score on the same strict loss as the new model.
    values = pd.read_csv(
        p / "point_scores.csv", usecols=ID + ["point_score"], dtype={"node_id": str}
    )
    if len(rows) != len(values) or not values[ID].equals(rows[ID]):
        raise ValueError("Old point scores cannot be aligned")
    val = rows.split.to_numpy() == "val"
    test = rows.split.to_numpy() == "test"
    policy = select(clock, values.point_score.to_numpy()[val], val)
    a = triggers(
        clock.key[test], values.point_score.to_numpy()[test], policy["threshold"], policy["gap"]
    )
    return alarms, np.flatnonzero(test)[a], policy


def run(path: Path, out: Path, legacy: Path | None = None, save_models=False):
    import joblib

    out.mkdir(exist_ok=True, parents=True)
    started = time.perf_counter()
    clock = load(path)
    e = clock.events
    print(f"Loaded {len(clock.rows):,} AMTrace rows and {len(e):,} labels", flush=True)
    x = build_features(clock)
    print(f"Features {x.shape} ready in {time.perf_counter() - started:.2f}s", flush=True)
    train, val, test = [clock.rows.split.to_numpy() == s for s in ("train", "val", "test")]
    target = np.zeros(len(x), dtype=np.uint8)
    target[clock.index[e.split.to_numpy() == "train"]] = 1
    train_roots = clock.index[e.split.to_numpy() == "train"]
    root_y = e.root_metric.to_numpy()[e.split.to_numpy() == "train"]
    variants = {
        "static": x[:, : len(RAW)],
        "single": x[
            :, list(range(len(RAW))) + list(range(len(RAW), len(RAW) + 3 * len(SENSORS), 3))
        ],
        "full": x,
    }
    results = {}
    per_case = {}
    discoveries = {}
    if legacy:
        shipped, strict, policy = read_legacy(clock, legacy)
        discoveries.update({"upstream": shipped, "upstream-retuned": strict})
        results["upstream"] = score(clock, shipped)[0]
        results["upstream-retuned"] = {**score(clock, strict)[0], "selection": policy}
    rankers = {}
    for name, features in variants.items():
        before = time.perf_counter()
        alarms, choice, detector = fit_detector(clock, features, target, train, val, test)
        ranker = model(root=True).fit(features[train_roots], root_y)
        rankers[name] = (ranker, features)
        discoveries[name] = alarms
        ranked = ranker.classes_[np.argsort(-ranker.predict_proba(features[alarms]), axis=1)]
        stats, cases = score(clock, alarms, ranked)
        per_case[name] = cases
        results[name] = {**stats, "selection": choice}
        print(name, results[name], f"{time.perf_counter() - before:.2f}s", flush=True)
        if name == "full" and save_models:
            joblib.dump((detector, ranker, choice, RAW), out / "amtrace.joblib")
        if name == "full":
            audit = clock.rows.loc[alarms, ID].copy()
            audit["roots"] = ["|".join(row) for row in ranked]
            audit.to_csv(out / "amtrace-alarms.csv", index=False)
    # Identical ranker at each detector's own causal alarm.
    for name in ["upstream", "upstream-retuned", "static", "single", "full"]:
        if name not in discoveries:
            continue
        a = discoveries[name]
        r, f = rankers["full" if name != "full" else "static"]
        rank = r.classes_[np.argsort(-r.predict_proba(f[a]), axis=1)]
        combo = name + "+full-rank" if name != "full" else "full+static-rank"
        results[combo], per_case[combo] = score(clock, a, rank)
    base = per_case["full"]
    comparisons = {}
    for k, v in per_case.items():
        if k == "full":
            continue
        comparisons[k] = {
            field: paired_bootstrap(base[field], v[field], base.node_id)
            for field in ("detected", "right1")
        }
    report = {"methods": results, "paired_full_minus": comparisons}
    (out / "amtrace.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    pd.concat(per_case, names=["method"]).reset_index(level=0).to_csv(
        out / "amtrace-events.csv", index=False
    )
    print(f"AMTrace experiment took {time.perf_counter() - started:.2f}s", flush=True)
    return report
