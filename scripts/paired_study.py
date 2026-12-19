"""Pair methods before resampling. Use only the de-identified evidence archive."""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import numpy as np
import pandas as pd
from factorial import analyze

from kernsight.metrics import paired_bootstrap

R = 5000
SEED = 782


def stratified(df):
    if not df.groupby("family").system.nunique().eq(1).all():
        raise ValueError("A cluster belongs to more than one application")
    t = df.pivot(index=["system", "family", "recording"], columns="method", values="yield1")
    if t.isna().any().any():
        raise ValueError("Missing outcome")
    contrasts = [
        ("peer", "multi"),
        ("peer", "bayes-map"),
        ("source/relative", "peer"),
        ("source/relative", "source/relative-one"),
        ("source/relative", "source/envelope"),
        ("local/envelope", "source/envelope"),
        ("local/envelope", "local/relative"),
    ]
    d = pd.DataFrame({a + " minus " + b: t[a] - t[b] for a, b in contrasts})
    nom = np.zeros((R, len(contrasts)))
    den = np.zeros((R, 1))
    rng = np.random.default_rng(SEED)
    strata = {}
    for s, x in d.groupby("system"):
        g = x.groupby("family")
        f = g.sum().to_numpy()
        w = g.size().to_numpy()
        indices = rng.integers(len(w), size=(R, len(w)))
        nom += f[indices].sum(1)
        den += w[indices].sum(1)[:, None]
        strata[s] = {"clusters": len(w), "recordings": int(w.sum())}
    estimates = np.quantile(nom / den, [0.025, 0.975], axis=0)
    return {
        "by_system": strata,
        "comparisons": {
            k: {"estimate": float(d[k].mean()), "ci95": estimates[:, i].tolist()}
            for i, k in enumerate(d)
        },
    }


def duration(df):
    t = df.query('method=="full"').copy()
    d = pd.cut(t.length, [0, 1, 5, 15, np.inf], labels=["one", "2-5", "6-15", "16+"])
    return {
        k: paired_bootstrap(f.right1, f.first_correct, f.host)
        for k, f in t.groupby(d, observed=True)
    }


def factorial(path):
    with gzip.open(path, "rt") as f:
        rows = [r for line in f for r in analyze(json.loads(line))]
    df = pd.DataFrame(rows)
    by = df.groupby(["template", "kind", "policy"])["seed"].nunique()
    if not by.eq(12).all() or len(by) != 8 * 5 * 4:
        raise ValueError("Incomplete templates")
    parts = {
        "regressions": df[df.kind.isin(("single", "mixed", "double"))],
        "doubles": df[df.kind == "double"],
        "controls": df[df.kind.isin(("load", "steady"))],
    }
    result = {}
    for name, x in parts.items():
        comparisons = {}
        for endpoint in ["exact", "exact_common", "wrong_proposal", "partial", "extra"]:
            v = x.pivot(index=["template", "seed"], columns="policy", values=endpoint)
            for other in ["total", "phase", "necessary"]:
                key = f"{endpoint}: adaptive minus {other}"
                comparison = paired_bootstrap(
                    v.adaptive, v[other], v.index.get_level_values("template")
                )
                delta = v.adaptive - v[other]
                clusters = delta.groupby("template").sum()
                comparison["units_increase"] = int((delta > 0).sum())
                comparison["units_decrease"] = int((delta < 0).sum())
                comparison["template_net"] = clusters.astype(int).to_dict()
                comparisons[key] = comparison
        result[name] = {"n": int(x.seed.nunique()), "contrasts": comparisons}
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path("results"))
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    root = args.root
    d = {
        "seed": SEED,
        "replicates": R,
        "rcaeval": stratified(pd.read_csv(root / "units/rcaeval.csv.gz")),
        "duration": duration(pd.read_csv(root / "units/amtrace.csv.gz")),
        "factorial": factorial(root / "factorial/factorial.jsonl.gz"),
    }
    out = root / "paired.json"
    if args.write:
        out.write_text(json.dumps(d, allow_nan=False, indent=2) + "\n")
    elif d != json.loads(out.read_text()):
        raise ValueError("Resampling results differ")
    print("Checked host, stratified family and template contrasts")


if __name__ == "__main__":
    main()
