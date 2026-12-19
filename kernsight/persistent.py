"""A validation-budgeted companion to a frozen onset learner.

Targets are used only in the two training routines, calibration and scoring.
An alert is irrevocable. The additional detector cannot suppress an onset.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from . import amtrace as am
from .metrics import first_hits, paired_bootstrap

BUDGETS = (0.05, 0.1, 0.2)


@dataclass(frozen=True)
class Schedule:
    threshold: float
    consecutive: int
    gap: int


def extra_times(key, scores, fast, rule: Schedule | None):
    """Index of the first sufficiently long prefix of each uninterrupted high run."""
    if rule is None:
        return np.empty(0, dtype=int)
    if rule.consecutive < 1 or rule.gap < 0 or not np.isfinite(rule.threshold):
        raise ValueError("Bad persistence rule")
    high = np.flatnonzero(scores >= rule.threshold)
    if high.size == 0:
        return high
    starts = np.r_[0, np.flatnonzero(np.diff(key[high]) != 60) + 1]
    long_enough = np.diff(np.r_[starts, len(high)]) >= rule.consecutive
    start = high[starts[long_enough]]
    candidates = start + rule.consecutive - 1
    if len(fast) == 0:
        return candidates
    prev = np.searchsorted(fast, candidates, side="right") - 1
    last = fast[np.maximum(prev, 0)]
    good = (prev < 0) | ((last < start) & (key[candidates] - key[last] > 60 * rule.gap))
    return candidates[good]


def fit_state(clock, x):
    train = clock.rows.split.to_numpy() == "train"
    chosen = clock.events.split.to_numpy() == "train"
    targets = clock.events.root_metric.to_numpy()[chosen]
    keys = clock.key[train]
    indices = np.searchsorted(clock.begin[chosen], keys, side="right") - 1
    active = (indices >= 0) & (keys <= clock.end[chosen][np.maximum(indices, 0)])
    positive = np.flatnonzero(train)[active]
    det = am.model().fit(x[train], active.astype("uint8"))
    rank = am.model(root=True).fit(x[positive], targets[indices[active]])
    return det, rank


def predict_rank(estimator, x):
    return estimator.classes_[np.argsort(-estimator.predict_proba(x), axis=1)]


def validation(clock, fast_scores, policy, state_scores, top_fast, top_state):
    valid = clock.rows.split.to_numpy() == "val"
    key = clock.key[valid]
    if any(len(q) != len(key) for q in (fast_scores, state_scores, top_fast, top_state)):
        raise ValueError("Align validation data before choosing a rule")
    ev = clock.events.split.to_numpy() == "val"
    starts, ends = clock.begin[ev], clock.end[ev]
    truth = clock.events.root_metric.to_numpy()[ev]

    def objective(alarms, top):
        h, j = first_hits(starts, ends, key[alarms])
        return int((top[alarms[j]] == truth[h]).sum()), 2 * len(h) / (len(alarms) + len(starts))

    def frontier(s):
        return np.unique(np.quantile(s, np.linspace(0.65, 0.999, 65)))

    fast = am.triggers(key, fast_scores, policy["threshold"], policy["gap"])
    n, floor = objective(fast, top_fast)
    baseline = (n, floor, -len(fast), float("inf"), 0, 0)
    best = {budget: (baseline, None) for budget in BUDGETS}
    control = (baseline, policy)
    for th in frontier(fast_scores):
        for gap in (0, 1, 2, 4):
            a = am.triggers(key, fast_scores, th, gap)
            if len(a) * 10 > len(fast) * 11:
                continue
            q = (*objective(a, top_fast), -len(a), float(th), 0, gap)
            if q[1] >= floor and q > control[0]:
                control = (q, {"threshold": float(th), "gap": gap})
    mixed = top_state.copy()
    mixed[fast] = top_fast[fast]
    for t in frontier(state_scores):
        for w in (2, 3, 6):
            for gap in (0, 2, 6, 15):
                rule = Schedule(float(t), w, gap)
                added = extra_times(key, state_scores, fast, rule)
                if len(added) * 100 > len(fast) * 20 or len(added) == 0:
                    continue
                a = np.sort(np.r_[fast, added])
                q = (*objective(a, mixed), -len(a), float(t), w, gap)
                if q[1] < floor:
                    continue
                for budget in BUDGETS:
                    if len(added) * 100 <= round(budget * 100) * len(fast) and q > best[budget][0]:
                        best[budget] = (q, rule)

    def detail(score, rule):
        return {
            "n": len(starts),
            "alarms": -score[2],
            "right1": score[0],
            "f1": score[1],
            "rule": asdict(rule) if isinstance(rule, Schedule) else rule,
        }

    return {
        "base": detail(baseline, policy),
        "retuned": detail(*control),
        **{str(b): detail(*v) for b, v in best.items()},
    }


def emit(key, fast, active, policy, rule):
    first = am.triggers(key, fast, policy["threshold"], policy["gap"])
    other = extra_times(key, active, first, rule)
    merged = np.sort(np.r_[first, other])
    return merged, np.isin(merged, other)


def diagnostics(rows, baseline, groups, duration):
    diff = rows.right1.astype(int) - baseline.right1.astype(int)
    shift = (rows.delay < baseline.delay) & rows.detected & baseline.detected

    def metrics(use):
        return {
            "events": int(use.sum()),
            "hits": int(rows.detected[use].sum()),
            "right1": int(rows.right1[use].sum()),
            "earlier": int((use & shift).sum()),
            "new_right": int((use & (diff > 0)).sum()),
            "lost_right": int((use & (diff < 0)).sum()),
            "paired": paired_bootstrap(rows.right1[use], baseline.right1[use], groups[use]),
        }

    stats = {"all": metrics(np.ones(len(rows), bool))}
    for key in ["one", "2-5", "6-15", "16+"]:
        if (duration == key).any():
            stats[key] = metrics(duration == key)
    return stats


def run(path: Path, out: Path, model_path: Path, save_models=False):
    out.mkdir(exist_ok=True, parents=True)
    a, r, policy, raw = joblib.load(model_path)
    if raw != am.RAW:
        raise ValueError("Unexpected onset model")
    clock = am.load(path)
    x = am.build_features(clock)
    val, test = [clock.rows.split.to_numpy() == s for s in ("val", "test")]
    print("Fitting presence and conditional root models", flush=True)
    state, active_rank = fit_state(clock, x)
    p = state.predict_proba(x[val])[:, 1]
    config = validation(
        clock,
        a.predict_proba(x[val])[:, 1],
        policy,
        p,
        r.predict(x[val]),
        active_rank.predict(x[val]),
    )
    state_choice = am.select(clock, p, val)
    print("Fixed on validation", config, flush=True)
    fast, active = (est.predict_proba(x[test])[:, 1] for est in (a, state))
    top, other = (predict_rank(est, x[test]) for est in (r, active_rank))
    idx = np.flatnonzero(test)
    key = clock.key[test]
    results = {}
    tables = {}

    def observe(label, alarms, ranks):
        results[label], tables[label] = am.score(clock, idx[alarms], ranks)

    for name, params in [
        ("base", policy),
        ("retuned", config["retuned"]["rule"]),
        ("state", state_choice),
    ]:
        m = am.triggers(
            key, active if name == "state" else fast, params["threshold"], params["gap"]
        )
        observe(name, m, (other if name == "state" else top)[m])

    for b in BUDGETS:
        rule = config[str(b)]["rule"]
        m, added = emit(key, fast, active, policy, Schedule(**rule) if rule else None)
        ranks = top[m].copy()
        ranks[added] = other[m[added]]
        observe(str(b), m, ranks)
        if b == 0.1:
            observe("common-rank", m, top[m])
            if save_models:
                joblib.dump(
                    {
                        "fast": a,
                        "rank": r,
                        "state": state,
                        "active_rank": active_rank,
                        "policy": policy,
                        "rule": rule,
                        "features": am.RAW,
                    },
                    out / "persistent.joblib",
                )
    base = tables["base"]
    lengths = 1 + (base[am.END] - base[am.START]) // 60
    duration = pd.cut(lengths, [0, 1, 5, 15, np.inf], labels=["one", "2-5", "6-15", "16+"])
    groups = base.node_id
    detail = {k: diagnostics(v, base, groups, duration) for k, v in tables.items()}
    aliases = pd.factorize(groups)[0]
    archived = []
    for name, v in tables.items():
        clean = v[["detected", "delay", "right1", "right3"]].copy()
        clean["method"] = name
        clean["duration"] = duration
        clean["host"] = aliases
        clean["event"] = np.arange(len(v))
        archived.append(clean)
    pd.concat(archived, ignore_index=True).to_csv(
        out / "persistent.csv.gz", index=False, compression={"method": "gzip", "mtime": 0}
    )
    report = {
        "state_choice": state_choice,
        "validation": config,
        "methods": results,
        "detail": detail,
    }
    (out / "persistent.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(pd.DataFrame(results).T[["alarms", "matched", "f1", "yield1", "yield3"]].round(4))
