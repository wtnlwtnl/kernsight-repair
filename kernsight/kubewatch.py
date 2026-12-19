"""KubeWatch monitoring with calibration confined to earlier unlabelled streams."""

from __future__ import annotations

import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd

from .continuous import alerts
from .contrast import contrast, prefix_threshold
from .metrics import first_hits

LABELS = ("controlplane", "node", "pod")
METHODS = (
    "level",
    "cusum",
    "latest",
    "multi",
    "persistence",
    "sustained",
    "variance",
    "last",
    "combined",
)
WARM = 36
STEP = 10
BLOCK = 180
ALPHAS = (0.05, 0.1, 0.2)


def read(archive: ZipFile, tag: str):
    keys = [k for k in archive.namelist() if k.endswith("_" + tag + ".npy")]
    if len(keys) != 1:
        raise ValueError("Expected one array for " + tag)
    with archive.open(keys[0]) as f:
        x = np.load(f, allow_pickle=False)
    if x.ndim != 2 or x.shape[1] < 2 or not len(x):
        raise ValueError("Expected an observation matrix")
    return x


def sections(t):
    t = np.asarray(t, dtype=float)
    if len(t) < 2 or not np.isfinite(t).all() or (np.diff(t) == 0).any():
        raise ValueError("Missing or duplicated time index")
    return np.split(np.arange(len(t)), np.flatnonzero(np.diff(t) < 0) + 1)


def contiguous(t):
    t = np.asarray(t, dtype=float)
    if len(t) == 0 or not np.isfinite(t).all() or (np.diff(t) <= 0).any():
        raise ValueError("Nonmonotone series")
    return np.split(np.arange(len(t)), np.flatnonzero(np.diff(t) != STEP) + 1)


def features(raw):
    """All non-warm scores are available at the timestamp of their last KPI."""
    raw = np.asarray(raw, dtype=float)
    if raw.ndim != 2 or not raw.shape[1]:
        raise ValueError("Expected time x KPI observations")
    seen = np.isfinite(raw)
    scores = {m: np.full(raw.shape, -np.inf, dtype="f") for m in METHODS[:-1]}
    if len(raw) <= WARM:
        return scores
    x = pd.DataFrame(np.where(seen, raw, np.nan)).ffill().fillna(0).to_numpy(float)
    active = seen.copy()
    active[:WARM] = False
    scaled = (x - x[:WARM].mean(0)) / (x[:WARM].std(0) + 0.1)
    page = np.zeros_like(scaled)
    for sign in (-1, 1):
        cs = np.cumsum(sign * scaled[WARM:] - 0.5, axis=0)
        page[WARM:] = np.maximum(page[WARM:], cs - np.minimum(0, np.minimum.accumulate(cs, axis=0)))
    short = contrast(x, history=WARM, horizons=(1, 3, 6), floor=0, absolute_floor=0.1)
    long = contrast(x, history=360, horizons=(6,), floor=0, absolute_floor=0.1).z[:, :, 0]
    # Require a sustained deviation in the same direction on the same channel.
    sustained = np.zeros_like(long)
    recent = np.lib.stride_tricks.sliding_window_view(long, 3, axis=0)
    sustained[2:] = np.maximum(0, recent.min(2)) - np.minimum(0, recent.max(2))
    # Last-w and a right-aligned Var-w. No centred window at prediction time.
    rolling = pd.DataFrame(x).rolling(WARM, min_periods=1)
    variance = rolling.var(ddof=0).to_numpy()
    prior = rolling.mean().shift(1, fill_value=0).to_numpy()
    views = (
        abs(scaled),
        page,
        abs(short.z[:, :, 0]),
        short.magnitude,
        abs(short.persistence),
        sustained,
        variance,
        (x - prior) ** 2,
    )
    for tag, v in zip(METHODS[:-1], views, strict=True):
        scores[tag][active] = v[active]
    return scores


def hybrid(scores, scale):
    return np.maximum(scores["latest"] / scale["latest"], scores["sustained"] / scale["sustained"])


def maxima(x):
    use = x[WARM:]
    n = len(use) // BLOCK
    values = use[: n * BLOCK].reshape(n, BLOCK * x.shape[1]).max(1)
    return values[np.isfinite(values)].astype(float)


def fit(train):
    sections_train = sections(train[:, 0])
    scale = {}
    thresholds = {}
    for part in (0, 1):
        blocks = {}
        for entity in sections_train:
            which = np.array_split(entity, 2)[part]
            for region in contiguous(train[which, 0]):
                matrix = features(train[which[region], 1:])
                if part == 1:
                    matrix["combined"] = hybrid(matrix, scale)
                for tag, values in matrix.items():
                    blocks.setdefault(tag, []).extend(maxima(values))
        if any(len(z) < 1 for z in blocks.values()):
            raise ValueError("Insufficient numerical calibration blocks")
        if part == 0:
            scale = {tag: max(float(np.median(values)), 1e-8) for tag, values in blocks.items()}
        else:
            for tag, values in blocks.items():
                thresholds[tag] = {str(a): prefix_threshold(values, a) for a in ALPHAS}
                if not np.isfinite(list(thresholds[tag].values())).all():
                    raise ValueError("Insufficient independent time blocks for this target")
    return {
        "entities": len(sections_train),
        "scales": scale,
        "thresholds": thresholds,
        "blocks": {m: len(b) for m, b in blocks.items()},
    }


def predict(t, values, policy):
    """Generate alarms and tied leading channels without access to labels."""
    if len(t) != len(values):
        raise ValueError("Timestamp alignment failed")
    for ix in contiguous(t):
        x = features(values[ix])
        x["combined"] = hybrid(x, policy["scales"])
        forecasts = {}
        for m in METHODS:
            v = x[m]
            for a in ALPHAS:
                h = alerts(v, policy["thresholds"][m][str(a)], interval=30)
                winners = v[h] == v[h].max(1, keepdims=True)
                forecasts[m, a] = (h, winners)
        yield ix, forecasts


def events(labels):
    if labels.ndim != 2 or not np.isin(labels, (0, 1)).all():
        raise ValueError("Expected binary KPI flags")
    state = labels.astype(bool).any(axis=1)
    edge = np.diff(np.r_[False, state, False].astype(int))
    return np.flatnonzero(edge == 1), np.flatnonzero(edge == -1) - 1


def evaluate(labels, forecast):
    start, end = events(labels)
    h, winners = forecast
    if (
        h.ndim != 1
        or not np.issubdtype(h.dtype, np.integer)
        or (h < 0).any()
        or (h >= len(labels)).any()
        or (np.diff(h) <= 0).any()
        or winners.shape != (len(h), labels.shape[1])
        or winners.dtype != bool
        or not winners.any(axis=1).all()
    ):
        raise ValueError("Invalid ranked alert")
    hits, j = first_hits(start, end, h)
    matched = h[j]
    found = np.zeros(len(start), bool)
    found[hits] = True
    delay = np.full(len(start), np.nan)
    delay[hits] = STEP * (matched - start[hits])
    right = np.zeros(len(start))
    right[hits] = (winners[j] * labels[matched]).sum(1) / winners[j].sum(1)
    random = np.zeros(len(start))
    random[hits] = labels[matched].mean(1)
    return pd.DataFrame(
        {
            "event": np.arange(len(start)),
            "length": end - start + 1,
            "detected": found,
            "delay": delay,
            "flag": right,
            "uniform": random,
        }
    )


def study(data, level):
    with ZipFile(data / (level + ".zip")) as z:
        train = read(z, "train")
        config = fit(train)
        test = read(z, "test")
        if test.shape[1] != train.shape[1] or train[:, 0].max() >= test[:, 0].min():
            raise ValueError("Train/test chronology conflict")
        labels = read(z, "test_labels")
    if test[:, 1:].shape != labels.shape:
        raise ValueError("Labels and KPI indices differ")
    tables = []
    alarms = []
    for s, idx in enumerate(sections(test[:, 0])):
        rows = test[idx]
        for seg, (ix, predictions) in enumerate(predict(rows[:, 0], rows[:, 1:], config)):
            for (method, alpha), pred in predictions.items():
                key = {
                    "level": level,
                    "entity": s,
                    "segment": seg,
                    "method": method,
                    "alpha": alpha,
                }
                y = evaluate(labels[idx[ix]], pred)
                tables.append(y.assign(**key))
                alarms.append({**key, "rows": len(ix), "alerts": len(pred[0]), "events": len(y)})
    return config, pd.concat(tables, ignore_index=True), pd.DataFrame(alarms)


def reduce_events(events, series):
    groups = ["level", "method", "alpha"]
    timeline = ["level", "entity", "segment"]
    if (
        series.duplicated([*timeline, "method", "alpha"]).any()
        or events.duplicated([*timeline, "event", "method", "alpha"]).any()
    ):
        raise ValueError("Repeated outcomes")
    if (
        set(series.method) != set(METHODS)
        or set(series.alpha) != set(ALPHAS)
        or not series.groupby(timeline).size().eq(len(METHODS) * len(ALPHAS)).all()
        or not series.groupby(timeline)[["rows", "events"]].nunique().eq(1).all().all()
        or (series.rows <= 0).any()
        or (series.alerts < 0).any()
        or (series.alerts > series.rows).any()
        or (events.length <= 0).any()
        or not events[["flag", "uniform"]].apply(lambda v: v.between(0, 1)).all().all()
        or (events.loc[~events.detected, ["flag", "uniform"]] != 0).any().any()
        or not events.detected.eq(events.delay.notna()).all()
        or (events.delay < 0).any()
        or (events.delay >= events.length * STEP).any()
        or (events.delay.dropna() % STEP != 0).any()
    ):
        raise ValueError("Invalid or incomplete series")
    unit = [*timeline, "method", "alpha"]
    observations = series.set_index(unit)
    by_unit = events.groupby(unit)
    if (
        not by_unit.size().reindex(observations.index, fill_value=0).eq(observations.events).all()
        or not by_unit.detected.sum()
        .reindex(observations.index, fill_value=0)
        .le(observations.alerts)
        .all()
        or len(events) != observations.events.sum()
    ):
        raise ValueError("Mismatched event and series counts")
    check = events.groupby([*timeline, "event"])
    if (
        not check.size().eq(len(METHODS) * len(ALPHAS)).all()
        or not check.length.nunique().eq(1).all()
    ):
        raise ValueError("Missing episode or changed denominator")
    counts = series.groupby(groups)[["alerts", "rows", "events"]].sum()
    summary = {}
    per_group = {k: v for k, v in events.groupby(groups)}
    for (level, m, a), count in counts.iterrows():
        t = per_group.get((level, m, a), events.iloc[0:0])
        nu, observed, n = map(int, count)
        hits = int(t.detected.sum())
        if len(t) != n or hits > min(n, nu) or not (t.detected == t.delay.notna()).all():
            raise ValueError("Impossible number of hits")
        summary.setdefault(level, {}).setdefault(str(a), {})[m] = {
            "n": n,
            "alerts": nu,
            "hits": hits,
            "precision": hits / max(1, nu),
            "recall": hits / n if n else None,
            "f1": 2 * hits / (n + nu) if n + nu else None,
            "yield1": float(t.flag.mean()) if n else None,
            "uniform": float(t.uniform.mean()) if n else None,
            "median_s": float(t.delay.median()) if hits else None,
            "false_per_day": (nu - hits) * 86400 / (observed * STEP),
        }
    return summary


def run(path: Path, out: Path):
    out.mkdir(parents=True, exist_ok=True)
    config = {}
    units = []
    logs = []
    for level in LABELS:
        print("Calibrating and scoring", level, flush=True)
        cfg, data, series = study(path, level)
        units.append(data)
        logs.append(series)
        config[level] = cfg
    events = pd.concat(units, ignore_index=True)
    counts = pd.concat(logs, ignore_index=True)
    for name, f in [("events", events), ("series", counts)]:
        f.to_csv(
            out / ("kubewatch-" + name + ".csv.gz"),
            index=False,
            compression={"method": "gzip", "mtime": 0},
        )
    d = {"calibration": config, "results": reduce_events(events, counts)}
    (out / "kubewatch.json").write_text(json.dumps(d, indent=2, allow_nan=False) + "\n")
    for level in LABELS:
        print(level, pd.DataFrame(d["results"][level]["0.1"]).T.round(4).to_string())
