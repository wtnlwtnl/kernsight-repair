"""Deterministic event-weighted estimates and descriptive uncertainty.

Means weight each event once. All contrasts are paired before resampling.
The week resample draws UTC ISO weeks and preserves their original event sizes.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from statistics import NormalDist

import numpy as np
import pandas as pd

from records import ROOT, check
from score import write

SEED = 165760
BOOT = 20000
Z = NormalDist().inv_cdf(0.975)


def wilson(k, n):
    if not 0 <= k <= n or n < 1:
        raise ValueError("bad proportion")
    p = k / n
    den = 1 + Z**2 / n
    center = (p + Z**2 / (2 * n)) / den
    radius = Z * np.sqrt(p * (1 - p) / n + Z**2 / (4 * n**2)) / den
    return max(0.0, center - radius) if k else 0.0, min(1.0, center + radius) if k < n else 1.0


class Resampler:
    def __init__(self, yearweek):
        self.week = yearweek
        self.weights = {}

    def matrix(self, n):
        if n not in self.weights:
            rng = np.random.default_rng(SEED + n)
            # The same resamples are reusable for all statistics on a given panel.
            self.weights[n] = rng.multinomial(n, np.full(n, 1 / n), size=BOOT).astype(np.float64)
        return self.weights[n]

    def interval(self, values, cluster=False):
        x = values.sort_index()
        check(x.index.is_unique and len(x) > 0 and np.isfinite(x).all(), "resampling frame")
        if cluster:
            blocks = x.groupby(self.week.loc[x.index]).agg(["sum", "size"])
            sums = np.array(blocks["sum"], float)
            costs = np.array(blocks["size"], float)
        else:
            sums = np.array(x, float)
            costs = np.ones(len(x), float)
        weights = self.matrix(len(sums))
        draws = (weights @ sums) / (weights @ costs)
        return np.quantile(draws, [0.025, 0.975], method="linear")

    def paired(self, series, label):
        diff = series.astype(float)
        low, high = self.interval(diff)
        wlow, whigh = self.interval(diff, True)
        return dict(
            contrast=label,
            n=len(diff),
            mean=diff.mean(),
            lower=low,
            upper=high,
            week_lower=wlow,
            week_upper=whigh,
            wins=int((diff > 1e-10).sum()),
            ties=int((diff.abs() <= 1e-10).sum()),
            losses=int((diff < -1e-10).sum()),
        )


def subset(df, name, resample):
    k = int((df.gain > 0).sum())
    n = len(df)
    pos_low, pos_high = wilson(k, n)
    ratio = df.gain / df.d
    gain_low, gain_high = resample.interval(ratio)
    week_low, week_high = resample.interval(ratio, True)
    return dict(
        panel=name,
        n=n,
        d=int(df.d.sum()),
        n_any=int((df.union > 0).sum()),
        multi=int((df.any_members > 1).sum()),
        positive=k,
        proportion=k / n,
        lower=pos_low,
        upper=pos_high,
        mean_best=(df.best / df.d).mean(),
        mean_union=(df.union / df.d).mean(),
        mean_gain=ratio.mean(),
        mean_unmatched=(df.unmatched / df.d).mean(),
        gain_lower=gain_low,
        gain_upper=gain_high,
        week_lower=week_low,
        week_upper=week_high,
        median_gain=ratio.median(),
        pooled_gain=df.gain.sum() / df.d.sum(),
    )


def run(result, output):
    def table(name):
        return pd.read_csv(result / (name + ".csv"))

    def save(name, items):
        write(output / (name + ".csv"), items)

    cohort = table("cohort").set_index("event")
    positive = cohort[cohort.d > 0]
    calendar = pd.to_datetime(cohort["merged"], utc=True).dt.strftime("%G-%V")
    resample = Resampler(calendar)
    signals = table("signals")
    exact = signals.loc[signals.domain == "exact"].set_index("event")
    meta = cohort.loc[exact.index]
    check(meta.complete.eq(1).all() and meta.d.equals(exact.d), "sample")
    panels = [
        subset(group.set_index("event"), key, resample)
        for key, group in signals.groupby("domain", sort=False)
    ]
    for target in ["arm", "support"]:
        sample = table(target).set_index("event")
        panels.append(subset(sample, sample.domain.iloc[0], resample))
    for key, mask in [
        ("exclude_pilot", ~meta.pilot.astype(bool)),
        ("early", meta.late == 0),
        ("late", meta.late == 1),
        ("small", meta.n <= 10),
        ("large", meta.n > 10),
        ("diff_match", meta.diffstats_same == 1),
        ("bot_mixed_or_regression", meta.status.isin(["mixed", "regression"])),
        ("no_named_examples", ~meta.index.isin([165760, 162487, 166230])),
        ("bot_regression", meta.status == "regression"),
        ("bot_mixed", meta.status == "mixed"),
    ]:
        panels.append(subset(exact[mask], key, resample))
    save("panels", panels)
    influence = []
    for event in exact.index:
        samples = exact.drop(event)
        influence.append(
            dict(
                omitted=event,
                proportion=(samples.gain > 0).mean(),
                mean_gain=(samples.gain / samples.d).mean(),
            )
        )
    save("influence", influence)
    bounds = []
    for key, frame in [
        ("all_flags", positive),
        ("incomplete", positive[positive.complete == 0]),
        ("some", positive[positive.known > 0]),
        ("full_roster", positive[positive.compared == positive.n]),
        ("no_probes", positive[positive.compared == 0]),
        ("complete", meta),
    ]:
        for metric in ["gain", "covered"]:
            lower, upper = frame[metric + "_low"], frame[metric + "_high"]
            bounds.append(
                dict(
                    subset=key,
                    metric=metric,
                    n=len(frame),
                    d=int(frame.d.sum()),
                    fixed=int(lower.eq(upper).sum()),
                    n_low=int(lower.gt(0).sum()),
                    n_high=int(upper.gt(0).sum()),
                    mean_low=(lower / frame.d).mean(),
                    mean_high=(upper / frame.d).mean(),
                )
            )
    save("ranges", bounds)
    partial = table("partial")
    boundstop = []
    for tag, df in [
        ("positive", partial),
        ("observed", partial[partial.observed == 1]),
        ("complete", partial[partial.complete == 1]),
    ]:
        for c, y in df.groupby("contrast"):
            boundstop.append(
                dict(
                    subset=tag,
                    rule=c,
                    n=len(y),
                    n_low=int((y.low > 0).sum()),
                    n_high=int((y.high > 0).sum()),
                    mean_low=(y.low / y.d).mean(),
                    mean_high=(y.high / y.d).mean(),
                )
            )
    save("partial_replay", boundstop)
    costs = []
    stop = table("stop")
    ratios = {}
    efforts = {}
    compare = []
    cap = exact.union / exact.d
    compare.append(resample.paired(exact.gain / exact.d, "union_minus_best"))
    compare.append(resample.paired((exact.gain > 0).astype(float), "positive_fraction"))
    for policy, group in stop.groupby("policy", sort=False):
        df = group.set_index("event").loc[exact.index]
        coverage = df.matched / df.d
        queries = df.queries
        ratios[policy] = coverage
        efforts[policy] = queries
        qlo, qhi = resample.interval(queries)
        lo, hi = resample.interval(coverage)
        costs.append(
            dict(
                rule=policy,
                n=len(df),
                queries=queries.mean(),
                query_lower=qlo,
                query_upper=qhi,
                median_queries=queries.median(),
                share=(queries / df.n).mean(),
                mean_coverage=coverage.mean(),
                lower=lo,
                upper=hi,
                missed=df.missed_any.sum(),
                mean_loss=(cap - coverage).mean(),
                sum_queries=queries.sum(),
            )
        )
        if policy != "all":
            compare.append(resample.paired(cap - coverage, "full_minus_" + policy))
    for a, b in [
        ("path_first", "random_first"),
        ("path_first", "roster_first"),
        ("path_first", "churn_first"),
        ("path_one_more", "path_first"),
        ("path_tier", "path_first"),
        ("path_tier", "path_one_more"),
        ("all", "path_tier"),
    ]:
        for metric, data in [("queries", efforts), ("coverage", ratios)]:
            compare.append(resample.paired(data[a] - data[b], metric + "_" + a + "_minus_" + b))
    save("stop", costs)
    prefix = table("prefix")
    budgets = []
    for k in range(1, int(meta.n.max()) + 1):
        x = prefix[prefix.budget == k].set_index("event")
        # Once the roster is exhausted, all prefixes cover the union.
        baseline = cap.copy()
        exposure = meta.n.clip(upper=k)
        values = {}
        for rule in ["path", "roster", "churn", "random"]:
            v = baseline.copy()
            v.loc[x.index] = x[rule] / x.d
            values[rule] = v
            lo, hi = resample.interval(v)
            budgets.append(
                dict(
                    budget=k,
                    rule=rule,
                    n=len(v),
                    queries=exposure.mean(),
                    coverage=v.mean(),
                    lower=lo,
                    upper=hi,
                    lost=(cap - v).mean(),
                )
            )
        if k in (1, 2, 3, 5):
            for other in ("random", "roster", "churn"):
                compare.append(
                    resample.paired(values["path"] - values[other], f"prefix_{k}_path_minus_{other}")
                )
    save("budgets", budgets)
    add = table("additive")
    estimators = []
    for m, s in add.groupby("estimator"):
        v = s.set_index("event")
        lo, hi = resample.interval(v.mean_abs_bp)
        estimators.append(
            dict(
                estimator=m,
                n=len(s),
                mean_mae=v.mean_abs_bp.mean(),
                lower=lo,
                upper=hi,
                median_mae=v.mean_abs_bp.median(),
                mean_wrong=v.wrong_direction.mean(),
                mean_residual=v.over_barrier.mean(),
            )
        )
    wide = add.pivot(index="event", columns="estimator", values="mean_abs_bp")
    for a, b in [("additive", "zero"), ("sparse", "zero"), ("sparse", "additive")]:
        compare.append(resample.paired(wide[a] - wide[b], f"mae_{a}_minus_{b}"))
    save("additive", estimators)
    save("paired", compare)
    remainder = table("remainders")
    remainder["error"] = remainder.false_clear + remainder.false_alarm
    rem = []
    for scope in ["all", "primary", "full", "incremental", "0.5%", "small"]:
        frame = remainder[remainder.scope == ("all" if scope == "small" else scope)]
        if scope == "small":
            frame = frame[frame.n <= 5]
        mean_error = frame.groupby(["event", "method"]).error.mean().unstack()
        for a, b in [("subtract", "parent"), ("subtract", "whole"), ("sparse", "subtract")]:
            rem.append(
                dict(
                    scope=scope,
                    **resample.paired(mean_error[a] - mean_error[b], f"error_{a}_minus_{b}"),
                )
            )
    save("remainder_pairs", rem)
    trace = table("trace_panels")
    robust = []
    for (w, label), z in trace.groupby(["w", "domain"]):
        sub = z.set_index("event")
        eligible = sub[sub.d > 0]
        robust.append(
            dict(
                window=w,
                definition=label,
                n_all=len(sub),
                n=len(eligible),
                cells=sub.d.sum(),
                positives=int(sub.gain.gt(0).sum()),
                retained=(sub.d / sub.full).mean(),
                original_scale=(sub.gain / sub.full).mean(),
                conditional=(eligible.gain / eligible.d).mean(),
                matched=(eligible.union / eligible.d).mean(),
            )
        )
    save("persistence", robust)
    other = []
    for panel in ["strength", "reference"]:
        extra = table(panel)
        for name, s in extra.groupby("domain"):
            x = s[s.mass > 0]
            other.append(
                dict(
                    domain=name,
                    available=len(s),
                    n=len(x),
                    positive=int(x.positive.sum()),
                    mean_gain=(x.gain / x.mass).mean(),
                    mean_union=(x.union / x.mass).mean(),
                )
            )
    save("sensitivity", other)
    prior = []
    for (left, right, budget), group in table("prior_bounds").groupby(["left", "right", "budget"]):
        group = group.set_index("event")
        check(set(group.index) == set(positive.index), "partial ordering denominator")
        for scope, values in [("all", group), ("complete", group[group.complete == 1])]:
            if scope == "complete":
                check((values.low == values.high).all(), "inexact recorded gain")
            for end in ("low", "high") if scope == "all" else ("observed",):
                denom = values.d
                series = values["high" if end == "high" else "low"] / denom
                item = resample.paired(series, left + " to " + right)
                drop_one = (series.sum() - series) / (len(series) - 1)
                prior.append(
                    dict(
                        scope=scope,
                        left=left,
                        right=right,
                        budget=budget,
                        endpoint=end,
                        **item,
                        leave_one_min=drop_one.min(),
                        leave_one_max=drop_one.max(),
                    )
                )
    save("prior_uncertainty", prior)
    print("Primary", panels[0])
    print("Bounds", bounds[0])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--results", type=Path, default=ROOT / "results")
    p.add_argument("--output", type=Path, default=ROOT / "estimates")
    args = p.parse_args()
    run(args.results, args.output)
