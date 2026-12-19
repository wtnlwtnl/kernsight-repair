"""Finite-state prefix-only comparison inspired by BARO and Bayesian online CPD.

The full-covariance normal-inverse-Wishart update uses rank-one updates for
precision and log determinant. See docs/bayes.md for departures from BARO.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.special import gammaln

from . import rcaeval as re
from . import shift
from .contrast import contrast, prefix_threshold


@dataclass
class ChangePath:
    mode: np.ndarray
    log_odds: np.ndarray
    discarded: np.ndarray


def bayesian(x, states=32, hazard=1 / 50, recent=6):
    """Posterior run length. Slot 0 always retains the reset branch."""
    x = np.asarray(x, dtype=float)
    if (
        x.ndim != 2
        or not np.isfinite(x).all()
        or not x.size
        or states < 2
        or recent < 1
        or not 0 < hazard < 1
    ):
        raise ValueError("Invalid Bayesian input")
    n, d = x.shape
    prior = np.eye(d)
    prec = prior[None]
    mean = np.zeros((1, d))
    logdet = np.zeros(1)
    log_p = np.zeros(1)
    age = np.zeros(1, dtype=int)
    modes = np.empty(n, dtype=int)
    evidence = np.full(n, -np.inf)
    discard = np.zeros(n)
    # Integrating out the mean and covariance gives a t with age+2 degrees of freedom.
    nu = np.arange(n, dtype=float) + 2
    k = (nu - 1) / nu
    base = gammaln((nu + d) / 2) - gammaln(nu / 2) + 0.5 * d * np.log(k / np.pi)
    rise = np.log1p(-hazard)
    reset = np.log(hazard)
    for t, sample in enumerate(x):
        residual = sample - mean
        projected = (prec @ residual[..., None])[..., 0]
        scale = k[age]
        denom = 1 + scale * np.maximum(np.einsum("ij,ij->i", residual, projected), 0.0)
        score = log_p + base[age] - 0.5 * (logdet + (nu[age] + d) * np.log(denom))
        young = age < recent
        if young.any() and not young.all():
            evidence[t] = np.logaddexp.reduce(score[young]) - np.logaddexp.reduce(score[~young])
        elif young.all():
            evidence[t] = np.inf
        elif not young.any():
            evidence[t] = -np.inf
        score -= np.logaddexp.reduce(score)
        score += rise
        best = int(score.argmax())
        modes[t] = age[best] + 1 if score[best] > reset else 0
        if len(age) >= states:
            chosen = np.argpartition(score, -(states - 1))[-(states - 1) :]
            discard[t] = max(0.0, 1 - hazard - np.exp(score[chosen]).sum())
        else:
            chosen = slice(None)
        keep = age[chosen]
        q = projected[chosen]
        a = (scale[chosen] / denom[chosen])[:, None, None]
        updated = prec[chosen] - (q[:, :, None] * q[:, None, :]) * a
        prec = np.concatenate((prior[None], updated))
        mean = np.vstack((np.zeros((1, d)), mean[chosen] + residual[chosen] / (keep[:, None] + 2)))
        logdet = np.r_[0.0, logdet[chosen] + np.log(denom[chosen])]
        log_p = np.r_[reset, score[chosen]]
        # Renormalization of the retained states is implicit in the next update.
        age = np.r_[0, keep + 1]
    return ChangePath(modes, evidence, discard)


def signals(st, fields):
    selected = []
    for name in sorted(fields):
        if "_" not in name or name.startswith(("rabbitmq_", "queue-master_")):
            continue
        pod, sensor = name.split("_", 1)
        m = re.ALIASES.get(sensor, sensor)
        if m not in ("latency-50", "latency-90", "error"):
            continue
        x = st.values[:, st.services.index(pod), re.TYPES.index(m)]
        lo = x[: re.WARM].min()
        scale = max(np.ptp(x[: re.WARM]), 0.001 if m != "error" else 1.0)
        selected.append((x - lo) / scale)
    if not selected:
        raise ValueError("Expected response signals")
    return np.column_stack(selected)


def rolling_scan(st):
    t, s, m = st.values.shape
    h = (1, 2, 3, 4, 6, 8)
    x = np.log1p(np.maximum(st.values, 0) / shift.FLOOR)
    z = contrast(x.reshape(t, -1) + 1, history=re.WARM, horizons=h, floor=0.02).z
    factor = np.sqrt(re.WARM * np.array(h) / (re.WARM + np.array(h)))
    return re.alarm_scores((np.abs(z.reshape(t, s, m, -1)) * factor).max(axis=(2, 3)))


def process(st, fields, states=32):
    path = bayesian(signals(st, fields), states)
    change = np.r_[0, np.abs(np.diff(path.mode)) > 1].astype(float)
    change[: re.WARM] = 0
    # Finite sentinels are valid log-odds limits when the truncated support has
    # only young or only old runs. Full support is present after initial warmup.
    odds = np.clip(path.log_odds, -1.0e6, 1.0e6)
    prob = re.alarm_scores(odds[:, None]).ravel()
    other = rolling_scan(st)
    return {"bayes-map": change, "bayes-odds": prob, "mean-scan": other.max(1)}, other, path


def rank(st, a):
    cut = a - 5
    return re.robust_scores(st.values[max(0, cut - re.WARM) : cut], st.values[cut : a + 1])


def run(folder: Path, out: Path, states=32):
    idx = re.get_index(folder)
    out.mkdir(exist_ok=True, parents=True)
    cases = {}
    dropped = []
    ablations = []
    # Compute all signals without injection timestamps or service labels.
    for ix, row in enumerate(idx.itertuples()):
        data = re.read(folder / (row.case + ".parquet"))
        st = re.transform(data)
        alarms, scan, path = process(st, data.columns, states)
        cases[row.case] = (st.times, st.services, alarms, scan)
        dropped.append(path.discarded[re.WARM :])
        if ix % 100 == 0:
            print(ix, len(idx), flush=True)
        if ix % 25 == 0:
            # Exact (unpruned) reference for an 80-step prefix only.
            length = min(80, len(st.times))
            dense = bayesian(signals(st, data.columns)[:length], states=length + 1)
            ablations.append(np.abs(dense.mode[re.WARM :] - path.mode[re.WARM : length]) == 0)
    rows = []
    folds = {}
    for held in sorted(idx.system.unique()):
        _, cal = re.split_other(idx, held)
        thresholds = {"bayes-map": 0.5}
        for key in ("bayes-odds", "mean-scan"):
            refs = []
            for row in cal.itertuples():
                ts, _, scores, _ = cases[row.case]
                refs.append(scores[key][ts < row.inject_time].max())
            thresholds[key] = prefix_threshold(refs, 0.1)
        folds[held] = {name: float(q) for name, q in thresholds.items()}
        for row in idx[idx.system == held].itertuples():
            times, services, scores, scan = cases[row.case]
            st = re.transform(re.read(folder / (row.case + ".parquet")))
            for name, th in thresholds.items():
                a = re.first_alarm(scores[name][:, None], th)
                delay = None if a is None else int(times[a] - row.inject_time)
                ok = delay is not None and 0 <= delay <= re.BUDGET
                early = delay is not None and delay < 0
                top1, top3 = 0.0, 0.0
                if ok:
                    ranker = scan[a] if name == "mean-scan" else rank(st, a)
                    top1, top3 = re.rank_at(ranker, services, row.root_cause_service)
                rows.append(
                    {
                        "case": row.case,
                        "family": row.family,
                        "system": held,
                        "suite": row.suite,
                        "dataset": row.dataset,
                        "fault": row.fault,
                        "method": name,
                        "early": int(early),
                        "detected": int(ok),
                        "delay": delay if ok else None,
                        "yield1": top1,
                        "yield3": top3,
                        "alarm": a,
                    }
                )
    t = pd.DataFrame(rows)
    results = re.summarize(t, reference="bayes-odds")
    t.to_csv(out / "bayes-events.csv", index=False)
    discarded = np.concatenate(dropped)
    retained = np.concatenate(ablations)
    results.update(
        folds=folds,
        states=states,
        omitted_probability_mean=float(discarded.mean()),
        omitted_probability_p99=float(np.quantile(discarded, 0.99)),
        exact_prefix_mode_agreement=float(retained.mean()),
        exact_prefix_steps=int(retained.size),
    )
    (out / "bayes.json").write_text(json.dumps(results, indent=2, allow_nan=False) + "\n")
    print(pd.DataFrame(results["overall"]).T.round(4).to_string())
    return results
