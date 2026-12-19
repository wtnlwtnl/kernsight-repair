"""Re-run exact reviewed function bodies from eight pinned pairs of revisions.

No repository-level code or decorators are executed. This is a trusted-source
experiment: the allowlist, manifest and bytes are pinned, not a Python sandbox.
See docs/function-replay.md before running on a clean virtual environment.
"""

from __future__ import annotations
import __future__

import argparse
import ast
import gzip
import hashlib
import json
import platform
import random
import statistics
import time
import warnings
from collections.abc import Sequence
from dataclasses import asdict
from functools import partial
from pathlib import Path
from typing import cast

import numpy as np
import numpy.lib.recfunctions as rf
import pandas as pd
import requests
from pandas.core import algorithms, frame
from pandas.core.groupby import generic
from pandas.core.indexes import multi
from pandas.core.internals import construction
from pandas.core.sorting import get_group_index
from threadpoolctl import threadpool_limits

from kernsight.verification import Gate, Pair, check

ROOT = Path(__file__).resolve().parents[1]
HASH = "29be1202e44ab39a686b43c0743e7cd46a4963b9df0e4e6b9389da7311be8b9b"
# qualified routine names in dependency order, entry point last
ROUTINES = {
    "235113e": ["DataFrame.duplicated"],
    "2540554": ["_get_fields_and_offsets", "_common_stride", "structured_to_unstructured"],
    "65bca65": ["find_valid_index", "NDFrame._find_valid_index"],
    "7ff7ec7": ["_dtype_cannot_hold_nan", "array_equal"],
    "9a6c8f0": ["dict_to_mgr"],
    "9d6d587": [
        "MultiIndex._get_level_indexer",
        "MultiIndex._reorder_indexer",
        "MultiIndex.get_locs",
    ],
    "cedba62": ["in1d"],
    "d377cc9": ["SeriesGroupBy.nunique"],
}


def manifest():
    data = (ROOT / "manifests/functions.json").read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(data).hexdigest() != HASH:
        raise ValueError("Unreviewed function manifest")
    return json.loads(data)


def source(folder, key, tag, spec, fetch):
    trees = []
    for name, hashes in spec["files"].items():
        path = folder / f"{key}_{tag}_{Path(name).name}"
        if not path.exists() and fetch:
            url = f"https://raw.githubusercontent.com/{spec['project']}/{spec[tag]}/{name}"
            resp = requests.get(url, timeout=45)
            resp.raise_for_status()
            data = resp.content
        else:
            data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != hashes[tag]:
            raise ValueError(f"Unexpected bytes for {path}. No code executed.")
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as f:
                f.write(data)
        trees.append(ast.parse(data, filename=str(path)))
    return trees


def extract(trees, qualified):
    cls, _, name = qualified.rpartition(".")
    containers = (
        [n for t in trees for n in t.body if isinstance(n, ast.ClassDef) and n.name == cls]
        if cls
        else trees
    )
    defs = [
        n for c in containers for n in c.body if isinstance(n, ast.FunctionDef) and n.name == name
    ]
    if len(defs) != 1:
        raise ValueError(f"Expected one definition of {qualified}, got {len(defs)}")
    return defs[0]


def load(folder, key, tag, spec, fetch=False):
    trees = source(folder, key, tag, spec, fetch)
    ref = {
        "235113e": frame,
        "2540554": rf,
        "9a6c8f0": construction,
        "9d6d587": multi,
        "d377cc9": generic,
    }.get(key)
    scope = vars(ref).copy() if ref else {}
    scope.update(
        np=np,
        asarray=np.asarray,
        isnan=np.isnan,
        isna=pd.isna,
        _no_nan_types={
            type(np.dtype(t)) for t in (np.bool_, np.int8, np.int16, np.int32, np.int64)
        },
        Int64Index=pd.Index,
        algos=algorithms,
        algorithms=algorithms,
        get_group_index=get_group_index,
        cast=cast,
        Sequence=Sequence,
    )
    if key == "235113e":
        scope.update(duplicated=algorithms.duplicated)
    if key == "9a6c8f0":
        scope.update(
            is_scalar=pd.api.types.is_scalar,
            arrays_to_mgr=partial(construction.arrays_to_mgr, typ="block"),
        )
    names = ROUTINES[key]
    for qualified in names:
        if tag == "base" and qualified in {"_common_stride", "_dtype_cannot_hold_nan"}:
            continue
        n = extract(trees, qualified)
        n.decorator_list = []
        if qualified == names[-1]:
            n.name = "candidate"
        code = compile(
            ast.Module([n], []),
            f"<{key}/{tag}/{qualified}>",
            "exec",
            flags=__future__.annotations.compiler_flag,
            dont_inherit=True,
        )
        exec(code, scope)  # noqa: S102 - reviewed bodies, bytes and manifest pinned
    if key == "9d6d587":
        # Keep the original method dispatch for the two historical helpers.
        class View:
            _get_level_indexer = scope["_get_level_indexer"]
            _reorder_indexer = scope["_reorder_indexer"]

            def __init__(self, index):
                self.index = index

            def __getattr__(self, k):
                return getattr(self.index, k)

            def __len__(self):
                return len(self.index)

        return lambda mi, sl: scope["candidate"](View(mi), sl)
    return scope["candidate"]


def workload(key, seed):
    rng = np.random.default_rng(seed)
    n = 100000
    if key == "235113e":
        obj = pd.DataFrame(rng.integers(0, n // 5, size=(n, 3)), columns=list("abc"))
        return (obj, ["a"]), {}
    if key == "2540554":
        dt = np.dtype(
            {"names": list("abc"), "formats": ["i4"] * 3, "offsets": [0, 8, 16], "itemsize": 24}
        )
        a = np.zeros(80000, dtype=dt)
        for col in dt.names:
            a[col] = rng.integers(0, n, len(a))
        return (a,), {}
    if key == "65bca65":
        df = pd.DataFrame(rng.normal(size=(16000, 4)), dtype="Float64")
        df.iloc[-int(rng.integers(1, 100)) :] = pd.NA
        return (df,), {"how": "last"}
    if key == "7ff7ec7":
        x = rng.integers(0, n, n, dtype=np.int64)
        return (x, x.copy()), {"equal_nan": True}
    if key == "9a6c8f0":
        d = {f"x{i}": rng.integers(0, n, 32) for i in range(40)}
        return (d, None, list(d)), {}
    if key == "9d6d587":
        index = pd.MultiIndex.from_product([range(1000), range(100)])
        start = int(rng.integers(0, 950))
        return (index, [slice(start, start + 39), slice(None)]), {}
    if key == "cedba62":
        return (rng.integers(0, 5000, 50000), rng.integers(0, 5000, 3000)), {}
    if key == "d377cc9":
        obj = pd.Series(rng.integers(0, 5000, n)).groupby(rng.integers(0, 1000, n))
        return (obj,), {}
    raise KeyError(key)


def equal(key, a, b):
    if key == "9a6c8f0":
        a, b = [pd.DataFrame._from_mgr(m, axes=m.axes) for m in (a, b)]
    if isinstance(a, pd.Series):
        pd.testing.assert_series_equal(a, b, check_exact=True)
    elif isinstance(a, pd.DataFrame):
        pd.testing.assert_frame_equal(a, b, check_exact=True)
    elif isinstance(a, np.ndarray):
        np.testing.assert_array_equal(a, b, strict=True)
    else:
        if type(a) is not type(b) or a != b:
            raise AssertionError("Scalar outputs differ")


def trial(key, both, seed, edited_first):
    # Independent, equal inputs. Neither data generation nor checks are timed.
    data = [workload(key, seed) for _ in range(2)]
    outputs = [None, None]
    ns = [0, 0]
    for i in [1, 0] if edited_first else [0, 1]:
        args, kw = data[i]
        fn = both[i]
        t = time.perf_counter_ns()
        outputs[i] = fn(*args, **kw)
        ns[i] = time.perf_counter_ns() - t
    try:
        equal(key, *outputs)
        ok = True
    except AssertionError:
        ok = False
    return Pair(*ns, ok, edited_first)


def experiment(key, both, seed, repeat):
    rand = random.Random(f"{seed}-{key}-{repeat}")

    def draw(functions):
        sample = rand.getrandbits(63)
        p = trial(key, functions, sample, bool(rand.getrandbits(1)))
        return {"seed": sample, **asdict(p)}

    for _ in range(2):
        draw(both)
    base = (both[0], both[0])
    calibration = [draw(base)["control_ns"] for _ in range(5)]
    limit = 1.5 * statistics.median(calibration)
    out = {"case": key, "repeat": repeat, "ref_ns": calibration, "limit_ns": limit}
    for phase in ("decision", "audit", "sham"):
        pairs = [draw(base if phase == "sham" else both) for _ in range(Gate().samples)]
        ev = check([Pair(**{k: v for k, v in p.items() if k != "seed"}) for p in pairs], limit)
        out[phase] = {"pairs": pairs, "evidence": asdict(ev), "accepted": ev.accepted}
    return out


def summarize(rows):
    stats = {}
    for k in ROUTINES:
        rr = [r for r in rows if r["case"] == k]
        if not rr:
            continue
        stats[k] = {
            "n": len(rr),
            "accepted": sum(r["decision"]["accepted"] for r in rr),
            "confirmed": sum(r["decision"]["accepted"] and r["audit"]["accepted"] for r in rr),
            "audit": sum(r["audit"]["accepted"] for r in rr),
            "sham": sum(r["sham"]["accepted"] for r in rr),
            "mismatches": sum(
                not p["same_result"]
                for r in rr
                for phase in ("decision", "audit")
                for p in r[phase]["pairs"]
            ),
            "median_gain": statistics.median(r["decision"]["evidence"]["median_gain"] for r in rr),
        }
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/gso"))
    parser.add_argument("--out", type=Path, default=Path("runs/functions"))
    parser.add_argument("--fetch", action="store_true", help="Download missing pinned source files")
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="Check outputs and imports without collecting timing data",
    )
    parser.add_argument("--seed", type=int, default=37911)
    parser.add_argument("--repeats", type=int, default=5)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("positive repeats required")
    funcs = {}
    failures = {}
    for k, spec in manifest().items():
        try:
            pair = tuple(load(args.data, k, tag, spec, args.fetch) for tag in ("base", "optimized"))
            results = [f(*a, **kw) for f in pair for a, kw in [workload(k, 84)]]
            equal(k, *results)
            funcs[k] = pair
            print(k, "compatible")
        except Exception as err:  # noqa: BLE001 - record all compatibility failures by revision
            failures[k] = f"{type(err).__name__}: {err}"
            print(k, failures[k])
    if args.check_only:
        if failures:
            raise SystemExit(1)
        return
    tasks = [(k, r) for k in funcs for r in range(args.repeats)]
    random.Random(args.seed).shuffle(tasks)
    args.out.mkdir(exist_ok=True, parents=True)
    rows = []
    with gzip.open(args.out / "functions.jsonl.gz", "wt", encoding="utf8") as f:
        for k, r in tasks:
            result = experiment(k, funcs[k], args.seed, r)
            rows.append(result)
            f.write(json.dumps(result) + "\n")
    report = {
        "seed": args.seed,
        "repeats": args.repeats,
        "gate": asdict(Gate()),
        "python": platform.python_version(),
        "numpy": np.__version__,
        "pandas": pd.__version__,
        "failures": failures,
        "patches": summarize(rows),
    }
    doc = json.dumps(report, indent=2, sort_keys=True, allow_nan=False)
    print(doc)
    (args.out / "functions.json").write_text(doc + "\n")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    with warnings.catch_warnings(), threadpool_limits(limits=1):
        warnings.simplefilter("ignore", FutureWarning)
        main()
