"""Service diagnosis under propagation. See docs/propagation.md.

Only the experiment driver reads the archived annotations. The input design,
alarm path and per-service probabilities require no case or endpoint identity.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier

from .contrast import contrast, prefix_threshold
from .metrics import paired_bootstrap
from .propagation import BINS, COLUMNS, HEALTH, SPANS, STEP, WARM

SEED = 9712
BUDGET = 120
FOLDS = 5
LEARNED = ("M", "F", "D1", "D")
CONTROLS = ("p90", "peak", "page", "iqr")
METHODS = (*CONTROLS, *LEARNED)
ALPHAS = (0.05, 0.1, 0.2)
CLOCK = np.arange(WARM + 1, BINS + 1) * STEP
INFO = ("type", "offset", "start", "end", "services", "targets", "mapped", "clock_mismatch")


@dataclass
class Case:
    x: np.ndarray
    controls: np.ndarray
    target: np.ndarray
    target_count: int
    onset: int


def transform(values):
    """After warmup every score is assigned to the last contributing bin."""
    if (
        values.ndim != 3
        or values.shape[-1] != len(COLUMNS)
        or values.shape[0] <= WARM
        or not np.isfinite(values).all()
        or np.any(values < 0)
    ):
        raise ValueError("Expected finite nonnegative telemetry bins after warmup")
    x = np.log1p(np.asarray(values, dtype=np.float64))
    flat = x.reshape(len(x), -1)
    d = contrast(flat, history=WARM, horizons=(1, 3, 6), floor=0.0, absolute_floor=0.1)
    diff = x - x[:WARM].mean(axis=0)
    design = np.concatenate(
        (diff[..., None], d.z.reshape(*x.shape, 3), d.persistence.reshape(*x.shape, 1)), axis=-1
    )
    scaled = diff[WARM:] / (x[:WARM].std(axis=0) + 0.1)
    page = np.zeros_like(scaled)
    for sign in (-1, 1):
        integral = np.cumsum(sign * scaled - 0.5, axis=0)
        page = np.maximum(page, integral - np.minimum(0, np.minimum.accumulate(integral, axis=0)))
    q1, q2, q3 = np.quantile(values[:WARM], [0.25, 0.5, 0.75], axis=0)
    robust = (values - q2) / np.where(q3 > q1, q3 - q1, 1)
    recent = np.lib.stride_tricks.sliding_window_view(robust, 3, axis=0)
    baselines = np.stack(
        (
            values[WARM:, :, COLUMNS.index("server_p90")],
            d.magnitude.reshape(x.shape)[WARM:].max(axis=-1),
            page.max(axis=-1),
            recent[WARM - 2 :].max(axis=(-1, -2)),
        ),
        axis=0,
    )
    return design[WARM:].astype("f"), baselines.astype("f")


def view(x, name):
    n = {"M": len(HEALTH), "F": len(HEALTH) + len(SPANS), "D1": len(COLUMNS), "D": len(COLUMNS)}[
        name
    ]
    width = 2 if name == "D1" else x.shape[-1]
    return np.ascontiguousarray(x[..., :n, :width]).reshape(-1, n * width)


def observable(meta):
    """Require a pre-incident two-bin decision and the full assessment window.

    Only the evaluator or a training split can use this flag. Every test
    recording stays in the denominator. An incomplete trial earns no credit.
    """
    if "offset" not in meta:
        return np.ones(len(meta), dtype=bool)
    ok = (meta.offset > CLOCK[1]) & (meta.offset + BUDGET <= CLOCK[-1])
    if "end" in meta and "start" in meta:
        ok &= meta.end - meta.start >= meta.offset + BUDGET
    return ok.to_numpy()


def split(meta):
    """One complete out-of-fold assignment per type and one purged time holdout."""
    ids = meta["type"].to_numpy()
    types = np.unique(ids)
    if len(types) < FOLDS:
        raise ValueError("Insufficient fault types")
    groups = np.array_split(np.random.default_rng(SEED).permutation(types), FOLDS)
    result = {}
    for k in range(FOLDS):
        test = np.isin(ids, groups[k])
        cal = np.isin(ids, groups[(k + 1) % FOLDS])
        result[f"group-{k}"] = tuple(np.flatnonzero(ix) for ix in (~(test | cal), cal, test))
    time = meta.start.to_numpy()
    end = meta.end.to_numpy()
    if np.any(end <= time):
        raise ValueError("Non-positive recording length")
    v, h = np.sort(time)[[len(time) // 2, len(time) * 7 // 10]]
    result["time"] = tuple(
        np.flatnonzero(ix)
        for ix in ((time < v) & (end < v), (time >= v) & (time < h) & (end < h), time >= h)
    )
    complete = observable(meta)
    for name, (train, cal, test) in result.items():
        train, cal = train[complete[train]], cal[complete[cal]]
        result[name] = (train, cal, test)
        if not min(len(train), len(cal), len(test)):
            raise ValueError("Empty partition in " + name)
        if len(np.unique(np.r_[train, cal, test])) != len(train) + len(cal) + len(test):
            raise ValueError("Cases are not disjoint")
    return result


def training(cases, train):
    rng = np.random.default_rng(SEED)
    samples = []
    targets = []
    for i in train:
        case = cases[i]
        dt = CLOCK - case.onset
        y = (dt >= 0)[:, None] & case.target[None, :]
        accepted = (dt <= BUDGET)[:, None] & (y | (rng.random(y.shape) < 0.25))
        samples.append(case.x[accepted])
        targets.append(y[accepted])
    labels = np.concatenate(targets)
    if len(np.unique(labels)) < 2:
        raise ValueError("Insufficient labels")
    return np.concatenate(samples), labels


def fit(matrix, labels, name):
    model = HistGradientBoostingClassifier(
        learning_rate=0.1,
        max_iter=64,
        max_leaf_nodes=15,
        min_samples_leaf=50,
        l2_regularization=1.0,
        early_stopping=False,
        random_state=SEED,
        class_weight="balanced",
    )
    model.fit(view(matrix, name), labels)
    return model


def train_predict(cases, train, cal, test, save_to=None):
    matrix, labels = training(cases, train)
    which = np.r_[cal, test]
    scores = [np.empty((len(METHODS), *cases[i].x.shape[:2]), dtype="f") for i in which]
    for bucket, i in zip(scores, which, strict=True):
        bucket[: len(CONTROLS)] = cases[i].controls
    for m, name in enumerate(LEARNED, start=len(CONTROLS)):
        model = fit(matrix, labels, name)
        if save_to is not None:
            save_to.mkdir(parents=True, exist_ok=True)
            joblib.dump(model, save_to / (name + ".joblib"))
        for begin in range(0, len(which), 32):
            rows = which[begin : begin + 32]
            features = np.concatenate([view(cases[i].x, name) for i in rows])
            prob = model.predict_proba(features)[:, 1]
            offset = 0
            for bucket in scores[begin : begin + len(rows)]:
                n = bucket[m].size
                bucket[m] = prob[offset : offset + n].reshape(bucket[m].shape)
                offset += n
            if offset != len(prob):
                raise AssertionError("Batch boundary mismatch")
    return scores


def paths(scores):
    """Two successive exceedances must refer to one and the same service."""
    if scores.ndim != 3 or scores.shape[1] < 2 or not np.isfinite(scores).all():
        raise ValueError("Expected method by time by service")
    return np.minimum(scores[:, 1:, :], scores[:, :-1, :]).max(axis=-1)


def credit(scores, target, count):
    """Expected hits at positions 1, 3 and both members of a pair in top 2."""
    target = np.asarray(target, dtype=bool)
    if (
        scores.ndim < 1
        or scores.shape[-1] != len(target)
        or not len(target)
        or count < 1
        or target.sum() > count
        or not np.isfinite(scores).all()
    ):
        raise ValueError("Invalid label set")
    out = np.zeros((*scores.shape[:-1], 3))
    if not target.any():
        return out
    top = scores[..., target].max(axis=-1, keepdims=True)
    preceding = (scores > top).sum(axis=-1)
    tie = scores == top
    slots = tie.sum(axis=-1)
    good = (tie & target).sum(axis=-1)
    for i, k in enumerate((1, 3)):
        loss = np.ones_like(preceding, dtype=float)
        for drawn in range(k):
            active = (preceding + drawn < k) & (drawn < slots)
            loss *= np.where(
                active, np.maximum(0, slots - good - drawn) / np.maximum(1, slots - drawn), 1.0
            )
        out[..., i] = 1 - loss
    if count == 2 and target.sum() == 2:
        # The weakest target's tie group must fill the remaining positions.
        lower = scores[..., target].min(axis=-1, keepdims=True)
        better = scores > lower
        okay = ~(better & ~target).any(axis=-1)
        n = (scores == lower).sum(axis=-1)
        ways = np.where(better.sum(axis=-1) == 1, n, n * (n - 1) // 2)
        out[..., 2] = np.where(okay, 1 / np.maximum(1, ways), 0)
    return out


def sufficient(cases, cal, test, scores):
    if len(scores) != len(cal) + len(test):
        raise ValueError("Missing forecasts")
    normals = []
    for i, values in zip(cal, scores[: len(cal)], strict=True):
        pre = CLOCK[1:] < cases[i].onset
        if not pre.any():
            raise ValueError("Insufficient calibration prefix")
        normals.append(paths(values)[:, pre].max(axis=1))
    strength = []
    ranks = []
    for i, values in zip(test, scores[len(cal) :], strict=True):
        item = cases[i]
        strength.append(paths(values))
        same = np.concatenate((values, np.zeros_like(values[:1])))
        ranks.append(credit(same, item.target, item.target_count))
    return {
        "reference": np.asarray(normals),
        "paths": np.asarray(strength),
        "credit": np.asarray(ranks),
    }


def load_cases(folder):
    index = json.loads((folder / "index.json").read_text())
    if index["sample"] or tuple(index["columns"]) != COLUMNS:
        raise ValueError("Use full data with matching measurement columns")
    cases = []
    meta = []
    stats = []
    seen = set()
    for i, row in enumerate(index["records"]):
        if row["index"] != i or row["id"] in seen or row["file"] != f"{i:05}.npz":
            raise ValueError("Repeated or missing recording")
        seen.add(row["id"])
        fname = folder / row["file"]
        if hashlib.sha256(fname.read_bytes()).hexdigest() != row["sha256"]:
            raise ValueError("Broken measurement cache")
        with np.load(fname, allow_pickle=False) as f:
            x, controls = transform(f["values"])
            names = f["services"]
        target = np.isin(names, row["targets"])
        n = len(set(row["targets"]))
        diff = row["onset"] - row["start"]
        if x.shape[:2] != (len(CLOCK), len(names)) or len(set(names)) != len(names) or n == 0:
            raise ValueError("Unaligned candidates")
        cases.append(Case(x, controls, target, n, diff))
        meta.append(
            [
                row["type_id"],
                diff,
                row["start"],
                row["end"],
                len(names),
                n,
                int(target.sum()),
                int(row["split"] != row["onset"]),
            ]
        )
        stats.append(row["report"])
    meta = pd.DataFrame(meta, columns=INFO, dtype=np.int64)
    # Retain only relative time for phase boundaries and purging.
    meta[["start", "end"]] -= meta.start.min()
    if len(meta) != len(seen):
        raise ValueError("Missing case")
    return cases, meta, pd.DataFrame(stats, dtype=np.int64)


def _validate(cal, test, section):
    m = len(METHODS)
    if (
        set(section) != {"reference", "paths", "credit"}
        or section["reference"].shape != (len(cal), m)
        or section["paths"].shape != (len(test), m, len(CLOCK) - 1)
        or section["credit"].shape != (len(test), m + 1, len(CLOCK), 3)
        or not all(np.isfinite(z).all() for z in section.values())
        or not ((section["credit"] >= 0) & (section["credit"] <= 1)).all()
        or np.any(section["credit"][..., 0] > section["credit"][..., 1] + 1e-12)
        or np.any(section["credit"][..., 2] > section["credit"][..., 0] + 1e-12)
    ):
        raise ValueError("Incomplete or impossible archived outcomes")


def thresholds(reference, alpha):
    levels = np.asarray([prefix_threshold(v, alpha) for v in reference.T])
    if not np.isfinite(levels).all():
        raise ValueError("Insufficient complete calibration recordings")
    return levels


def first(paths, levels):
    """Return zero-based time indices, with -1 for no hit. First score starts at 1."""
    high = paths > levels[None, :, None]
    return np.where(high.any(axis=2), 1 + high.argmax(axis=2), -1)


def observations(test, section, alpha):
    cutoff = thresholds(section["reference"], alpha)
    own = first(section["paths"], cutoff)
    origins = test.offset.to_numpy()
    aware = np.searchsorted(CLOCK, origins + BUDGET, side="right") - 1
    # This validity check occurs after scoring, never in the model or its features.
    complete = observable(test)
    own[~complete, :] = -1
    aware[~complete] = -1
    tags = ("own", "common", "known")
    keys = (*METHODS, "uniform")
    rows = []
    for kind in tags:
        if alpha != 0.1 and kind != "own":
            continue
        for j, name in enumerate(keys):
            if kind == "own" and name == "uniform":
                continue
            when = {
                "own": own[:, min(j, len(METHODS) - 1)],
                "common": own[:, METHODS.index("D")],
                "known": aware,
            }[kind]
            dt = np.where(when < 0, np.nan, CLOCK[when] - origins)
            matched = (dt >= 0) & (dt <= BUDGET)
            value = section["credit"][np.arange(len(test)), j, when, :] * matched[:, None]
            rows.append(
                pd.DataFrame(
                    {
                        "index": test.index,
                        "type": test["type"].to_numpy(),
                        "double": test.targets.to_numpy() == 2,
                        "when": kind,
                        "method": name,
                        "early": dt < 0,
                        "timely": matched,
                        "issued": when >= 0,
                        "seconds": np.where(matched, dt, np.nan),
                        "yield1": value[:, 0],
                        "yield3": value[:, 1],
                        "exact_pair": value[:, 2],
                    }
                )
            )
    return dict(zip(METHODS, cutoff.tolist(), strict=True)), pd.concat(rows, ignore_index=True)


def describe(t):
    n = len(t)
    hits = int(t.timely.sum())
    early = int(t.early.sum())
    issued = int(t.issued.sum())
    pairs = t[t.double]
    return {
        "n": n,
        "issued": issued,
        "early": early,
        "timely": hits,
        "late_or_missed": n - early - hits,
        "median_s": float(t.seconds.median()) if hits else None,
        "conditional": float(t.yield1.sum() / hits) if hits else None,
        "yield1": float(t.yield1.mean()),
        "yield3": float(t.yield3.mean()),
        "macro_y1": float(t.groupby("type").yield1.mean().mean()),
        "pairs": len(pairs),
        "pair_coverage": float(pairs.exact_pair.mean()) if len(pairs) else None,
    }


def compile_tables(parts, alpha, cohort):
    table = pd.concat(parts, ignore_index=True)
    if table.duplicated(["index", "method", "when"]).any():
        raise ValueError("Repeated unit of evaluation")
    summary = {
        key: {name: describe(g) for name, g in t.groupby("method")}
        for key, t in table.groupby("when")
    }
    result = {"summary": summary}
    if alpha == 0.1:
        result["by_type"] = {}
        chosen = table[table.when == "own"]
        for typ, df in chosen.groupby("type"):
            result["by_type"][str(typ)] = {
                "n": int(df["index"].nunique()),
                "timely": {m: int(g.timely.sum()) for m, g in df.groupby("method")},
                "yield1": {m: float(g.yield1.mean()) for m, g in df.groupby("method")},
            }
        result["paired"] = {}
        for mode in ("own", "common"):
            matrix = table[table.when == mode].pivot(
                index=["index", "type"], columns="method", values="yield1"
            )
            if matrix.isna().any().any():
                raise ValueError("Missing method")
            for key in ["F", "D1"]:
                name = mode + "-D-minus-" + key
                a, b = matrix.D.to_numpy(), matrix[key].to_numpy()
                row = {
                    "delta": float((a - b).mean()),
                    "gains": int((a > b).sum()),
                    "losses": int((b > a).sum()),
                }
                if cohort == "group":
                    row.update(
                        paired_bootstrap(a, b, matrix.index.get_level_values("type").to_numpy())
                    )
                result["paired"][name] = row
    return result


def rebuild(out):
    """Reconstruct thresholds, prefix decisions and metrics without raw telemetry."""
    with np.load(out / "index.npz", allow_pickle=False) as a:
        meta = pd.DataFrame(a["meta"], columns=INFO)
        reports = pd.DataFrame(a["reports"], columns=a["fields"])
        if tuple(a["methods"]) != METHODS:
            raise ValueError("Score order changed")
    if (
        len(meta) != len(reports)
        or not meta.services.eq(reports.services).all()
        or not meta.mapped.between(0, meta.targets).all()
        or (meta.targets < 1).any()
        or (meta.services < meta.mapped).any()
        or (meta.offset < 0).any()
        or (reports < 0).any().any()
        or (reports.edge_matches > reports.servers).any()
        or (reports.non_nested_edges > reports.edge_matches).any()
        or (reports.local_matches > reports.clients).any()
    ):
        raise ValueError("Invalid recording metadata")
    sections = split(meta)
    sets = {}
    for key, (_, cal, test) in sections.items():
        with np.load(out / (key + ".npz"), allow_pickle=False) as f:
            c = {k: f[k] for k in f.files}
        _validate(cal, test, c)
        want = meta.loc[test, "mapped"].to_numpy() / meta.loc[test, "services"].to_numpy()
        if not np.allclose(c["credit"][:, -1, :, 0], want[:, None], atol=1e-12, rtol=0):
            raise ValueError("Uniform ranking does not match candidate coverage")
        sets[key] = c
    study = {
        "recordings": len(meta),
        "types": int(meta["type"].nunique()),
        "all_targets": int(meta.targets.sum()),
        "missing_targets": int((meta.targets - meta.mapped).sum()),
        "some_missing": int((meta.targets > meta.mapped).sum()),
        "no_match": int((meta.mapped == 0).sum()),
        "clock_mismatch": int(meta.clock_mismatch.sum()),
        "incomplete": int((~observable(meta)).sum()),
        "min_offset": int(meta.offset.min()),
        "max_offset": int(meta.offset.max()),
        "duration_ends": int((meta.end - meta.start < meta.offset + BUDGET).sum()),
        "reports": {k: int(v) for k, v in reports.sum().items()},
        "folds": {},
        "results": {},
    }
    for group in ("group", "time"):
        for alpha in ALPHAS:
            chunks = []
            for key, (train, cal, test) in sections.items():
                if not key.startswith(group):
                    continue
                levels, df = observations(meta.loc[test], sets[key], alpha)
                summary = study["folds"].setdefault(
                    key,
                    {
                        "train": len(train),
                        "cal": len(cal),
                        "test": len(test),
                        "purged": len(meta) - len(train) - len(test) - len(cal),
                        "train_types": sorted(map(int, meta.loc[train, "type"].unique())),
                        "cal_types": sorted(map(int, meta.loc[cal, "type"].unique())),
                        "test_types": sorted(map(int, meta.loc[test, "type"].unique())),
                        "thresholds": {},
                    },
                )
                summary["thresholds"][str(alpha)] = levels
                chunks.append(df)
            if group == "group" and pd.concat(chunks)["index"].nunique() != len(meta):
                raise ValueError("Missing held-out cases")
            study["results"].setdefault(group, {})[str(alpha)] = compile_tables(
                chunks, alpha, group
            )
    return study


def run(path: Path, out: Path, save_models=False, resume=False):
    folder = out / "evidence"
    folder.mkdir(parents=True, exist_ok=True)
    if (out / "propagation.json").exists():
        raise FileExistsError("Choose an empty output directory")
    digest = hashlib.sha256((path / "index.json").read_bytes())
    for fname in (__file__, Path(__file__).with_name("contrast.py")):
        digest.update(Path(fname).read_bytes())
    stamp = folder / "inputs.sha256"
    if stamp.exists():
        if not resume or stamp.read_text().strip() != digest.hexdigest():
            raise FileExistsError("Resume only with an unchanged experiment and inputs")
    else:
        stamp.write_text(digest.hexdigest() + "\n")
    cases, meta, reports = load_cases(path)
    np.savez_compressed(
        folder / "index.npz",
        meta=meta.to_numpy(dtype=np.int64),
        reports=reports.to_numpy(dtype=np.int64),
        fields=np.asarray(list(reports)),
        methods=np.asarray(METHODS),
    )
    for key, (train, cal, test) in split(meta).items():
        target = folder / (key + ".npz")
        if resume and target.is_file():
            continue
        print(key, len(train), len(cal), len(test), flush=True)
        save = out / "models" / key if save_models else None
        scores = train_predict(cases, train, cal, test, save)
        measures = sufficient(cases, cal, test, scores)
        _validate(cal, test, measures)
        tmp = target.with_suffix(".partial")
        with tmp.open("wb") as f:
            np.savez_compressed(f, **measures)
        tmp.replace(target)
    result = rebuild(folder)
    (out / "propagation.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    for name, rows in result["results"].items():
        print(name, pd.DataFrame(rows["0.1"]["summary"]["own"]).T.round(4).to_string())
