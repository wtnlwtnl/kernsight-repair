"""Time-boundary audit of linked and unlinked telemetry. See docs/clock.md."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from propagation_audit import index
from threadpoolctl import threadpool_limits

from kernsight import propagation_study as st
from kernsight.metrics import paired_bootstrap

VIEWS = ("F", "D1", "D")
CLOCK = st.CLOCK[:-4]
SEED = 90817


def shifts(n, variant):
    if variant == "strict":
        return np.zeros(n, dtype=int)
    if variant == "shift":
        return np.random.default_rng(SEED).integers(0, 5, n)
    raise ValueError("Unknown clock experiment")


def load(path, meta, shift):
    data = json.loads((path / "index.json").read_text())
    if tuple(data["columns"]) != st.COLUMNS or data["sample"]:
        raise ValueError("Expected full measurement cache")
    n = st.BINS - 4
    records = []
    for j, (spec, row, d) in enumerate(zip(data["records"], meta.itertuples(), shift, strict=True)):
        f = path / f"{j:05}.npz"
        if (
            spec["index"] != j
            or spec["file"] != f.name
            or hashlib.sha256(f.read_bytes()).hexdigest() != spec["sha256"]
            or row.offset != spec["onset"] - spec["start"]
            or spec["type_id"] != row.type
        ):
            raise ValueError("Unexpected cache order or checksum")
        with np.load(f, allow_pickle=False) as a:
            x = st.transform(a["values"][d : d + n])[0]
            targets = np.isin(a["services"], spec["targets"])
        if row.mapped != int(targets.sum()) or x.shape[:2] != (len(CLOCK), row.services):
            raise ValueError("Roster or duration differs")
        records.append(st.Case(x, None, targets, row.targets, row.offset - d * st.STEP))
    return records


def design(cases, train):
    rng = np.random.default_rng(st.SEED)
    x, y = [], []
    for i in train:
        c = cases[i]
        delta = CLOCK - c.onset
        if not (delta[1] < 0 and delta[-1] >= st.BUDGET):
            raise ValueError("Incomplete history or endpoint in training")
        positive = (delta > 0)[:, None] & c.target[None, :]
        use = (delta <= st.BUDGET)[:, None] & (positive | (rng.random(positive.shape) < 0.25))
        x.append(c.x[use])
        y.append(positive[use])
    return np.concatenate(x), np.concatenate(y)


def fit(cases, train, cal, test):
    x, y = design(cases, train)
    order = np.r_[cal, test]
    all_scores = [np.empty((len(VIEWS), *cases[i].x.shape[:2]), dtype="f") for i in order]
    for j, view in enumerate(VIEWS):
        model = st.fit(x, y, view)
        for k in range(0, len(order), 32):
            ids = order[k : k + 32]
            features = np.concatenate([st.view(cases[i].x, view) for i in ids])
            values = model.predict_proba(features)[:, 1]
            start = 0
            for block in all_scores[k : k + len(ids)]:
                stop = start + block[j].size
                block[j] = values[start:stop].reshape(block[j].shape)
                start = stop
            if start != len(values):
                raise RuntimeError("Misaligned services")
    levels = []
    for i, pred in zip(cal, all_scores[: len(cal)], strict=True):
        levels.append(st.paths(pred)[:, CLOCK[1:] <= cases[i].onset].max(axis=1))
    paths = []
    hits = []
    for i, pred in zip(test, all_scores[len(cal) :], strict=True):
        c = cases[i]
        paths.append(st.paths(pred))
        hits.append(st.credit(pred, c.target, c.target_count)[..., 0])
    return {"reference": np.stack(levels), "paths": np.stack(paths), "credit": np.stack(hits)}


def check(part, m, n):
    shape = {
        "reference": (m, len(VIEWS)),
        "paths": (n, len(VIEWS), len(CLOCK) - 1),
        "credit": (n, len(VIEWS), len(CLOCK)),
    }
    if set(part) != set(shape) or any(
        part[k].shape != dims
        or not np.isfinite(part[k]).all()
        or np.any((part[k] < 0) | (part[k] > 1))
        for k, dims in shape.items()
    ):
        raise ValueError("Clock array has invalid shape or value")


def measure(test, shift, part, *, original=False):
    names, clock = (st.METHODS, st.CLOCK) if original else (VIEWS, CLOCK)
    levels = st.thresholds(part["reference"], 0.1)
    t = st.first(part["paths"], levels)
    t[~st.observable(test)] = -1
    delay = clock[t] + st.STEP * shift[:, None] - test.offset.to_numpy()[:, None]
    delay = np.where(t >= 0, delay, np.inf)
    frames = []
    for j, key in enumerate(names):
        delta = delay[:, j]
        valid = np.isfinite(delta)
        scores = part["credit"][np.arange(len(test)), j, t[:, j]]
        if original:
            scores = scores[:, 0]
        inclusive = (delta >= 0) & (delta <= st.BUDGET)
        timely = inclusive & (delta > 0)
        frames.append(
            pd.DataFrame(
                {
                    "index": test.index,
                    "type": test["type"].to_numpy(),
                    "method": key,
                    "issued": valid,
                    "early": delta <= 0,
                    "timely": timely,
                    "at_zero": delta == 0,
                    "credit_zero": scores * (delta == 0),
                    "inclusive": scores * inclusive,
                    "strict": scores * timely,
                    "complete": scores * (inclusive & (delta >= st.STEP)),
                }
            )
        )
    return pd.concat(frames, ignore_index=True)


def summarize(t, grouped):
    if t.duplicated(["index", "method"]).any():
        raise ValueError("Repeated alarm")
    summary = {}
    for k, f in t.groupby("method"):
        entry = {q: int(f[q].sum()) for q in ("issued", "early", "timely", "at_zero")}
        summary[k] = dict(
            entry,
            n=len(f),
            credit_zero=float(f.credit_zero.sum()),
            **{q: float(f[q].mean()) for q in ("inclusive", "strict", "complete")},
        )
    pair = {}
    for column in ("strict", "complete"):
        m = t.pivot(index=["index", "type"], columns="method", values=column)
        for base in ("F", "D1"):
            a, b = m.D.to_numpy(), m[base].to_numpy()
            item = {
                "delta": float((a - b).mean()),
                "gains": int((a > b).sum()),
                "losses": int((a < b).sum()),
            }
            if grouped:
                item.update(paired_bootstrap(a, b, m.index.get_level_values("type").to_numpy()))
            pair[column + "-D-" + base] = item
    return {"methods": summary, "paired": pair}


def study(root, query=None):
    full = root / "propagation"
    meta, _ = index(full)
    result = {}
    for name in ("archived", "strict", "shift"):
        old = name == "archived"
        shift = shifts(len(meta), "strict" if old else name)
        folder = full / "evidence" if old else root / "clocks" / name
        if query and not old:
            folder.mkdir(parents=True, exist_ok=True)
            cases = load(query, meta, shift)
        parts = {"group": [], "time": []}
        for key, (train, cal, test) in st.split(meta).items():
            target = folder / (key + ".npz")
            if query and not old:
                print(name, key, flush=True)
                with target.open("xb") as f:
                    np.savez_compressed(f, **fit(cases, train, cal, test))
            with np.load(target, allow_pickle=False) as f:
                raw = {k: f[k] for k in f.files}
            if old:
                st._validate(cal, test, raw)
            else:
                check(raw, len(cal), len(test))
            obs = measure(meta.iloc[test], shift[test], raw, original=old)
            parts[key.split("-")[0]].append(obs)
        if query and not old:
            del cases
        result[name] = {
            k: summarize(pd.concat(frames), k == "group") for k, frames in parts.items()
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("runs"))
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    path = args.root / "clocks/clock.json"
    with threadpool_limits(limits=2):
        out = study(args.root, None if args.verify else args.root / "propagation-input")
    if args.verify:
        if json.loads(path.read_text()) != out:
            raise ValueError("Timing audit differs")
    else:
        with path.open("x") as f:
            print(json.dumps(out, indent=2, allow_nan=False), file=f)
    for name, values in out.items():
        for k, table in values.items():
            print(name, k, {q: round(v["strict"], 4) for q, v in table["methods"].items()})


if __name__ == "__main__":
    main()
