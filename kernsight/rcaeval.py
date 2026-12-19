"""Leave-one-application-out evaluation on the 735 RCAEval recordings.

Telemetry is transformed in isolation. Only the experiment driver ever opens
cases.parquet. An estimator receives no inject_time, case or service identity.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from sklearn.ensemble import HistGradientBoostingClassifier

from .contrast import contrast, log_signed, prefix_threshold, signed_cusum
from .metrics import paired_bootstrap

BLOCK = 5
WARM = 180 // BLOCK
BUDGET = 120
TYPES = ("cpu", "mem", "diskio", "socket", "latency-50", "latency-90", "workload", "error")
ALIASES = {"latency": "latency-90", "load": "workload"}
# Views use nested feature groups so they can share the exact same sampled rows.
VIEWS = {"static": 1, "one": 2, "multi": 6, "peer": 8}
BASELINES = ("iqr", "cusum", "peak")
SEED = 939


def read(file: Path) -> pd.DataFrame:
    with pq.ParquetFile(file) as pf:
        return pf.read(use_threads=False).to_pandas(use_threads=False)


@dataclass
class Stream:
    times: np.ndarray
    services: tuple[str, ...]
    values: np.ndarray  # block, service, sensor
    design: np.ndarray  # block, service, feature
    baselines: dict[str, np.ndarray]


def pack(frame: pd.DataFrame) -> tuple[np.ndarray, tuple[str, ...], np.ndarray]:
    """Block means, timestamped at completion. Discard the incomplete last block."""
    t = frame["time"].to_numpy()
    if not np.all(np.diff(t) == 1) or len(t) < BLOCK * WARM:
        raise ValueError("Expected consecutive 1 Hz data with a 180 s warmup")
    names = [name for name in frame if "_" in name]
    labels = [name.split("_", 1) for name in names]
    services = tuple(sorted({s for s, _ in labels}))
    if not services:
        raise ValueError("No service metrics")
    fields = [(services.index(s), TYPES.index(ALIASES.get(m, m))) for s, m in labels]
    if len(fields) != len(set(fields)):
        raise ValueError("Duplicate service and metric")
    n = len(t) // BLOCK
    val = (
        frame[names]
        .iloc[: n * BLOCK]
        .replace([np.inf, -np.inf], np.nan)
        .ffill()
        .fillna(0)
        .to_numpy(dtype=np.float64)
    )
    val = val.reshape(n, BLOCK, -1).mean(axis=1)
    x = np.zeros((n, len(services), len(TYPES)), dtype=np.float64)
    s, m = zip(*fields)
    x[:, s, m] = val
    x[:, :, 1] /= 2**20  # bytes to MiB, for every method
    return t[BLOCK - 1 :: BLOCK], services, x


def robust_scores(reference, recent):
    """BARO's one-sided maximum RobustScaler score (ranking component only)."""
    if not len(reference) or not len(recent):
        raise ValueError("Both sides of the boundary must contain observations")
    q1, med, q3 = np.quantile(reference, [0.25, 0.5, 0.75], axis=0)
    iqr = q3 - q1
    scale = np.where(iqr < 10 * np.finfo(float).eps, 1.0, iqr)
    return np.max((recent - med) / scale, axis=(0, 2))


def transform(frame: pd.DataFrame) -> Stream:
    times, services, x = pack(frame)
    n, s, m = x.shape
    flat = x.reshape(n, s * m)
    d = contrast(flat, history=WARM, horizons=(1, 3, 6))
    z = d.z.reshape(n, s, m, 3)
    stable = d.persistence.reshape(n, s, m)
    relative = z[..., 1] - np.median(z[..., 1], axis=1, keepdims=True)
    # Competing candidates: best-minus-runner-up for the leader, deficit otherwise.
    mag = np.abs(stable)
    if s > 1:
        best = np.partition(mag, -2, axis=1)
        rivals = np.where(mag == best[:, -1:, :], best[:, -2:-1, :], best[:, -1:, :])
        margin = mag - rivals
    else:
        margin = mag
    feat = np.concatenate(
        [x, z[..., 0], z[..., 1], z[..., 2], stable, d.change.reshape(n, s, m), relative, margin],
        axis=2,
    )
    design = log_signed(feat).astype(np.float32)
    # The fixed pre-reference is available before the first eligible alert.
    q1, mid, q3 = np.quantile(x[:WARM], [0.25, 0.5, 0.75], axis=0)
    denom = np.where(q3 - q1 < 10 * np.finfo(float).eps, 1.0, q3 - q1)
    baselines = {
        "iqr": np.max((x - mid) / denom, axis=2),
        "cusum": signed_cusum(flat, WARM).reshape(n, s, m).max(axis=-1),
        "peak": d.magnitude.reshape(n, s, m).max(axis=-1),
    }
    return Stream(times, services, x, design, baselines)


def split_other(index: pd.DataFrame, held: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Hold out whole fault families for calibration in the training applications."""
    src = index.loc[index.system != held]
    cal = []
    for ds, g in src.groupby("dataset"):
        groups = sorted(g.family.unique(), key=lambda key: hashlib.sha256(key.encode()).digest())
        cal += groups[: max(1, round(len(groups) * 0.25))]
    use = src.family.isin(cal)
    return src[~use], src[use]


def samples(st: Stream, inject: int, service: str, seed: int):
    """One positive and at most five competing services for each post-change block."""
    rng = np.random.default_rng(seed)
    actual = st.services.index(service)
    s = len(st.services)
    alarm = np.flatnonzero((st.times >= inject) & (st.times <= inject + BUDGET))
    normal = np.flatnonzero((np.arange(len(st.times)) >= WARM) & (st.times < inject))
    if not len(normal) or not len(alarm):
        raise ValueError("No reference or positive interval")
    rows = [st.design[alarm, actual, :]]
    if s > 1:
        take = min(5, s - 1)
        competitors = rng.integers(s - 1, size=(len(alarm), take))
        competitors += competitors >= actual
        rows.append(st.design[alarm[:, None], competitors, :].reshape(len(alarm) * take, -1))
    k = len(alarm) * 6
    rows.append(st.design[rng.choice(normal, k), rng.integers(s, size=k), :])
    matrix = np.concatenate(rows, axis=0)
    target = np.zeros(len(matrix), dtype=int)
    target[: len(alarm)] = 1
    return matrix, target


def fit(records, view: str):
    stop = VIEWS[view] * len(TYPES)
    X = np.concatenate([a[:, :stop] for a, b in records])
    y = np.concatenate([b for a, b in records])
    return HistGradientBoostingClassifier(
        max_leaf_nodes=15,
        min_samples_leaf=40,
        max_iter=80,
        learning_rate=0.08,
        early_stopping=False,
        l2_regularization=1,
        random_state=SEED,
    ).fit(X, y)


def service_scores(st: Stream, estimators: dict) -> dict[str, np.ndarray]:
    n, s, c = st.design.shape
    scores = dict(st.baselines)
    for v, model in estimators.items():
        features = st.design.reshape(n * s, c)[:, : VIEWS[v] * len(TYPES)]
        scores[v] = model.predict_proba(features)[:, 1].reshape(n, s)
    return scores


def alarm_scores(scores: np.ndarray, width: int = 2):
    # The same service has to sustain a change over two completed blocks.
    values = np.asarray(scores)
    if values.ndim != 2 or not np.isfinite(values).all() or width < 1:
        raise ValueError("Expected finite candidate scores and positive width")
    eligible = values[WARM:]
    if len(eligible) < width:
        return np.full_like(values, -np.inf, dtype=float)
    out = np.full_like(values, -np.inf, dtype=float)
    out[WARM + width - 1 :] = np.lib.stride_tricks.sliding_window_view(eligible, width, axis=0).min(
        axis=-1
    )
    return out


def first_alarm(scores, threshold):
    idx = np.flatnonzero(np.max(scores, axis=1) > threshold)
    return int(idx[0]) if len(idx) else None


def rank_at(scores, services, truth):
    """Average ties for credit, independent of service and column order."""
    x = np.asarray(scores)
    true = x[services.index(truth)]
    before = int((x > true).sum())
    tied = int((x == true).sum())
    return [float(np.clip((k - before) / tied, 0, 1)) for k in (1, 3)]


def evaluate(st, values, threshold, inject, service):
    alarm = first_alarm(values, threshold)
    delay = int(st.times[alarm] - inject) if alarm is not None else None
    early = delay is not None and delay < 0
    ok = delay is not None and 0 <= delay <= BUDGET
    top1, top3 = rank_at(values[alarm], st.services, service) if ok else (0.0, 0.0)
    return {
        "early": int(early),
        "detected": int(ok),
        "delay": delay if ok else None,
        "yield1": top1,
        "yield3": top3,
        "alarm": alarm,
    }


def summarize(table, reference="peer"):
    def compact(t):
        t = t[t.method == t.method.iloc[0]]
        n = len(t)
        delays = t.delay.dropna()
        return {
            "n": n,
            "early": int(t.early.sum()),
            "detected": int(t.detected.sum()),
            "late_or_missed": int(n - t.early.sum() - t.detected.sum()),
            "yield1": float(t.yield1.mean()),
            "yield3": float(t.yield3.mean()),
            "hit1": float(t.yield1.sum() / t.detected.sum()) if t.detected.sum() else None,
            "median_delay": float(delays.median()) if len(delays) else None,
            "p90_delay": float(delays.quantile(0.90)) if len(delays) else None,
        }

    overall = {m: compact(t) for m, t in table.groupby("method")}
    bystrata = {
        name: {
            k: {m: compact(t) for m, t in sub.groupby("method")} for k, sub in table.groupby(name)
        }
        for name in ["system", "suite", "dataset", "fault"]
    }
    stats = {}
    pivot = table.pivot(index=["case", "family"], columns="method", values="yield1")
    for name in sorted(overall):
        if name != reference:
            stats[name] = paired_bootstrap(
                pivot[reference], pivot[name], pivot.index.get_level_values("family")
            )
    return dict(overall=overall, **{f"paired_{reference}_minus": stats}, **bystrata)


def get_index(path):
    data = read(path / "cases.parquet")
    if not data.case.is_unique or set(data.system) != {"ob", "ss", "tt"}:
        raise ValueError("Unexpected RCAEval index")
    data["family"] = data.dataset + "/" + data.root_cause_service + "/" + data.fault
    return data


def run(path: Path, out: Path, save_models=False):
    import joblib

    scheduler = time.perf_counter()
    out.mkdir(parents=True, exist_ok=True)
    index = get_index(path)

    def stream(row):
        return transform(read(path / (row.case + ".parquet")))

    # One representation for each file. Scores and thresholds never see the file name.
    training = {}
    for i, row in enumerate(index.itertuples()):
        st = stream(row)
        training[row.case] = samples(st, row.inject_time, row.root_cause_service, SEED + i)
    print(
        f"Prepared {len(training)} recordings after {time.perf_counter() - scheduler:.1f}s",
        flush=True,
    )
    fold_info = {}
    events = []
    common = []
    alternatives = []
    for held in sorted(index.system.unique()):
        train, cal = split_other(index, held)
        test = index.loc[index.system == held]
        records = [training[k] for k in train.case]
        models = {name: fit(records, name) for name in VIEWS}
        maxima = {k: [] for k in (*VIEWS, *BASELINES)}
        for row in cal.itertuples():
            st = stream(row)
            for method, raw in service_scores(st, models).items():
                score = alarm_scores(raw)
                maxima[method].append(score[st.times < row.inject_time].max())
        thresholds = {
            level: {name: prefix_threshold(v, level) for name, v in maxima.items()}
            for level in (0.05, 0.10, 0.20)
        }
        fold_info[held] = {
            "train": len(train),
            "cal": len(cal),
            "test": len(test),
            "n_train_family": int(train.family.nunique()),
            "n_cal_family": int(cal.family.nunique()),
            "thresholds": thresholds,
        }
        if save_models:
            joblib.dump((models, thresholds), out / (held + ".joblib"))
        for row in test.itertuples():
            st = stream(row)
            meta = {
                k: getattr(row, k)
                for k in ("case", "system", "family", "suite", "dataset", "fault")
            }
            truth = row.root_cause_service
            inject = row.inject_time
            scores = {k: alarm_scores(v) for k, v in service_scores(st, models).items()}
            for name, val in scores.items():
                for level, th in thresholds.items():
                    result = evaluate(st, val, th[name], inject, truth)
                    if level == 0.10:
                        events.append({**meta, "method": name, **result})
                    else:
                        alternatives.append({**meta, "method": name, "alpha": level, **result})
            # An independent ranking comparison on an identical decision prefix.
            a = first_alarm(scores["peer"], thresholds[0.1]["peer"])
            for kind in ("shared", "known"):
                if kind == "shared":
                    if a is None or not 0 <= st.times[a] - inject <= BUDGET:
                        continue
                    stop = a + 1
                    cut = stop - 6  # last 30 seconds, including completion of the alarm
                else:
                    cut = int(np.searchsorted(st.times, inject))
                    stop = cut + 12  # 60 s of post-injection data, oracle timing only
                ref = st.values[max(0, cut - WARM) : cut]
                post = st.values[cut:stop]
                ranks = {k: v[stop - 1] for k, v in scores.items() if k in VIEWS}
                ranks["baro-score"] = robust_scores(ref, post)
                ranks["n-sigma"] = np.max(
                    (post - ref.mean(0)) / np.where(ref.std(0) < 1.0e-10, 1.0, ref.std(0)),
                    axis=(0, 2),
                )
                for name, v in ranks.items():
                    top1, top3 = rank_at(v, st.services, truth)
                    common.append(
                        {**meta, "window": kind, "method": name, "top1": top1, "top3": top3}
                    )
        print(
            held,
            fold_info[held]["train"],
            len(cal),
            len(test),
            f"{time.perf_counter() - scheduler:.1f}s",
            flush=True,
        )
    df = pd.DataFrame(events)
    details = pd.DataFrame(common)
    sensitivity = pd.DataFrame(alternatives)
    report = summarize(df)
    report["folds"] = fold_info
    report["window"] = {
        k: {
            m: {"n": len(t), "top1": float(t.top1.mean()), "top3": float(t.top3.mean())}
            for m, t in sub.groupby("method")
        }
        for k, sub in details.groupby("window")
    }
    report["sensitivity"] = {
        level: summarize(g)["overall"] for level, g in sensitivity.groupby("alpha")
    }
    for name, t in [("events", df), ("fixed", details), ("sensitivity", sensitivity)]:
        t.to_csv(out / f"rcaeval-{name}.csv", index=False)
    (out / "rcaeval.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(json.dumps(report["overall"], indent=1), flush=True)
    return report
