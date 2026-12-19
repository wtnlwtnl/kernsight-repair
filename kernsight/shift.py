"""Exploratory cross-system diagnosis after the initial RCAEval evaluation."""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import rcaeval as re
from .contrast import contrast, log_signed, prefix_threshold

# Scaling units for mCPU, MiB, bytes/s, open sockets, latency (s), rates.
FLOOR = np.array([1.0, 1.0, 4096.0, 1.0, 0.001, 0.001, 1.0, 0.01])
VIEWS = {"relative-one": 1, "relative": 4, "envelope": 8}
CALIBRATION = (0.05, 0.10, 0.20)


def scaled(st: re.Stream) -> re.Stream:
    """Reference per channel. No cross-case statistics or future per-series extrema."""
    n, s, m = st.values.shape
    u = np.log1p(np.maximum(st.values, 0) / FLOOR)
    x = u.reshape(n, -1)
    w = re.WARM
    # Location of the same sensor in this stream before the monitor is armed.
    base = x[:w]
    q1, median, q3 = np.quantile(base, [0.25, 0.5, 0.75], axis=0)
    sd = base.std(0) + 0.03
    iqr = q3 - q1 + 0.03
    z = (x - base.mean(0)) / sd
    # No hard ceiling on any baseline. Page CUSUM resets at the warmup boundary.
    page = np.zeros_like(x)
    for side in (-1, 1):
        cs = np.cumsum(side * z[w:] - 0.5, axis=0)
        page[w:] = np.maximum(page[w:], cs - np.minimum(0, np.minimum.accumulate(cs, axis=0)))
    # Add a unit offset before using a relative floor to keep constant sensors finite.
    c = contrast(x + 1.0, history=w, horizons=(1, 3, 6), floor=0.02)
    z3 = c.z.reshape(n, s, m, 3)
    stability = c.persistence.reshape(n, s, m)
    prefix = np.vstack([np.zeros((1, s * m)), np.cumsum(x, axis=0)])
    r = np.arange(1, n + 1)
    cut = np.maximum(r - 3, 0)
    mean = (prefix[r] - prefix[cut]) / (r - cut)[:, None]
    # Compare recent levels to *earlier* extrema, excluding the entire recent window.
    high = np.maximum.accumulate(x, axis=0)[np.maximum(cut - 1, 0)]
    low = np.minimum.accumulate(x, axis=0)[np.maximum(cut - 1, 0)]
    signed_excess = np.maximum(0, mean - high) + np.minimum(0, mean - low)
    shifted = np.maximum(cut - w, 0)
    rel = (mean - (prefix[cut] - prefix[shifted]) / np.maximum(1, cut - shifted)[:, None]).reshape(
        n, s, m
    )
    evidence = rel - np.median(rel, axis=1, keepdims=True)
    feats = [
        z3[..., 0],
        z3[..., 1],
        z3[..., 2],
        stability,
        rel,
        evidence,
        signed_excess.reshape(n, s, m),
        ((mean - median) / iqr).reshape(n, s, m),
    ]
    design = log_signed(np.concatenate(feats, axis=2)).astype(np.float32)
    return re.Stream(
        st.times,
        st.services,
        st.values,
        design,
        {
            "scaled-cusum": page.reshape(n, s, m).max(2),
            "scaled-iqr": ((x - median) / iqr).reshape(n, s, m).max(2),
            "scaled-peak": np.abs(z).reshape(n, s, m).max(2),
            "scaled-scan": np.abs(z3).max(axis=(2, 3)),
            "scaled-stable": np.abs(stability).max(axis=2),
        },
    )


def infer(st, models):
    n, s, d = st.design.shape
    values = dict(st.baselines)
    for name, estimator in models.items():
        a = st.design.reshape(n * s, d)[:, : VIEWS[name] * len(re.TYPES)]
        values[name] = estimator.predict_proba(a)[:, 1].reshape(n, s)
    return {k: re.alarm_scores(x) for k, x in values.items()}


def block(family):
    return int(hashlib.sha256(family.encode()).hexdigest(), 16) % 4


def score_group(cases, cal_scores, name, local):
    records = []
    for row, st, values in cases:
        group = block(row.family)
        ref = cal_scores[group] if local else cal_scores
        for alpha in CALIBRATION:
            th = prefix_threshold(ref, alpha)
            result = re.evaluate(st, values[name], th, row.inject_time, row.root_cause_service)
            records.append(
                {
                    "case": row.case,
                    "system": row.system,
                    "dataset": row.dataset,
                    "suite": row.suite,
                    "family": row.family,
                    "fault": row.fault,
                    "method": name,
                    "local": local,
                    "alpha": alpha,
                    "threshold": th,
                    **result,
                }
            )
    return records


def run(path: Path, out: Path, save_models=False):
    import joblib
    from sklearn.ensemble import HistGradientBoostingClassifier

    idx = re.get_index(path)
    out.mkdir(parents=True, exist_ok=True)
    start = time.perf_counter()

    def feats(row):
        return scaled(re.transform(re.read(path / (row.case + ".parquet"))))

    training = {}
    for i, row in enumerate(idx.itertuples()):
        training[row.case] = re.samples(
            feats(row), row.inject_time, row.root_cause_service, re.SEED + i
        )
    print("Prepared", len(training), flush=True)
    outcomes = []
    for held in sorted(idx.system.unique()):
        train, cal = re.split_other(idx, held)
        test = idx[idx.system == held]
        X, y = map(np.concatenate, zip(*(training[k] for k in train.case)))
        models = {}
        for name, stop in VIEWS.items():
            models[name] = HistGradientBoostingClassifier(
                max_leaf_nodes=15,
                min_samples_leaf=40,
                max_iter=80,
                learning_rate=0.08,
                early_stopping=False,
                l2_regularization=1,
                random_state=re.SEED,
            ).fit(X[:, : stop * len(re.TYPES)], y)
        src = {}
        for row in cal.itertuples():
            st = feats(row)
            for name, v in infer(st, models).items():
                src.setdefault(name, []).append(v[st.times < row.inject_time].max())
        cases = []
        if save_models:
            joblib.dump(
                (models, {k: prefix_threshold(v, 0.1) for k, v in src.items()}),
                out / (held + ".joblib"),
            )
        for row in test.itertuples():
            st = feats(row)
            scores = infer(st, models)
            stub = re.Stream(st.times, st.services, np.empty(0), np.empty(0), {})
            cases.append((row, stub, scores))
        for name, ref in src.items():
            local = {
                i: [
                    v[name][st.times < row.inject_time].max()
                    for row, st, v in cases
                    if block(row.family) != i
                ]
                for i in range(4)
            }
            outcomes.extend(score_group(cases, ref, name, False))
            outcomes.extend(score_group(cases, local, name, True))
        print(held, len(cases), time.perf_counter() - start, flush=True)
    t = pd.DataFrame(outcomes)
    t.to_csv(out / "shift-events.csv", index=False)
    report = {}
    for (local, alpha), f in t.groupby(["local", "alpha"]):
        key = ("local" if local else "source") + "-" + str(alpha)
        report[key] = re.summarize(f, reference="envelope")
        if alpha == 0.1:
            print(key, pd.DataFrame(report[key]["overall"]).T.round(3).to_string(), flush=True)
    (out / "shift.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    return report
