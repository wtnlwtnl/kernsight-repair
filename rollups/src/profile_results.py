"""Check public query records and join only exact commit transitions to the instruction panel."""

from __future__ import annotations

import argparse
import json
import re
from itertools import product
from pathlib import Path

from local import ABI, variants
from records import ARCHIVE, DIMS, ROOT, X86, Reader, check
from score import write

LABELS = {"raw": "fn_abi_of_instance_raw", "basic": "fn_abi_of_instance_no_deduced_attrs"}
PROFILES = ("debug", "opt", "check")
ENDPOINT = "https://perf.rust-lang.org/perf/self-profile"


def validate(row, sha, p):
    check(
        row["query"]
        == dict(
            commit=sha,
            base_commit=None,
            benchmark="helloworld",
            profile=p,
            scenario="full",
            backend="llvm",
            target=X86,
            frontend_threads="1",
        ),
        "wrong key",
    )
    check(re.fullmatch("[a-f0-9]{64}", row["sha256"]), "digest")
    m = row["counts"]
    if row["status"] == 500:
        check(m is None and row["labels"] is None, "profile missing")
        return
    check(row["status"] == 200 and row["labels"] > 0 and set(m) == set(LABELS), "bad profile")
    for v in m.values():
        if v is not None:
            check(
                set(v) == {"hits", "misses", "calls"}
                and all(type(n) is int and n >= 0 for n in v.values()),
                "bad counts",
            )


def fields(row, k):
    m = row["counts"]
    q = m[k] if m else None
    return dict(
        state="missing" if m is None else "unlisted" if q is None else "reported",
        **{name: q[name] if q else None for name in ("misses", "hits", "calls")},
    )


def compare_counts(before, after):
    out = {}
    for label in LABELS:
        f, g = fields(before, label), fields(after, label)
        for key in f:
            out[f"{label}_{key}0"] = f[key]
            out[f"{label}_{key}1"] = g[key]
            if key != "state":
                out[f"{label}_{key}_delta"] = None if None in (f[key], g[key]) else g[key] - f[key]
    return out


def linked(profiles, versions, r):
    stages = {(row["variant"], row["query"]["profile"]): row for row in profiles}
    check(
        set(stages) == set(product(versions, PROFILES)) and len(stages) == len(profiles),
        "profile panel",
    )
    for (key, p), row in stages.items():
        validate(row, versions[key], p)
    indices = {}
    for label, x, y in ABI:
        found = [
            key
            for key, t in r.variants.items()
            if (t["base"], t["version"]) == (versions[x], versions[y])
        ]
        if not found:
            # A roster can supply a commit on the correct parent without any
            # service comparison. Do not use a trial on a different parent.
            found = [
                (n, m)
                for n, members in r.members.items()
                if r.events[n]["base"] == versions[x]
                for m, t in members.items()
                if t["version"] == versions[y]
            ]
        check(len(found) == 1, "ambiguous or absent archive transition")
        indices[label] = found[0]
    wanted = {evt for evt, v in indices.values()}
    cache = {evt: c for evt, c in r.grouped() if evt in wanted}
    lookup = {tuple(row[k] for k in DIMS): i for i, row in r.cells.items()}
    check(len(lookup) == len(r.cells), "duplicate settings")
    for label, x, y in ABI:
        evt, v = indices[label]
        for p in PROFILES:
            pre, post = stages[x, p], stages[y, p]
            cell = lookup[tuple(pre["query"][k] for k in DIMS)]
            obs = cache.get(evt, {}).get(v, {}).get(cell)
            yield dict(
                transition=label,
                event=evt,
                variant=v,
                profile=p,
                cell=cell,
                start=x,
                end=y,
                ir0=None if obs is None else obs.a,
                ir1=None if obs is None else obs.b,
                delta_pct=None if obs is None else 100 * obs.shift,
                relevant=None if obs is None else int(obs.relevant),
                **compare_counts(pre, post),
            )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--records", type=Path, default=ROOT / "abi/profiles.json")
    ap.add_argument("--output", type=Path, default=ROOT / "results")
    args = ap.parse_args()
    data = json.loads(args.records.read_bytes())
    check(data["queries"] == LABELS and data["endpoint"] == ENDPOINT, "source")
    table = list(linked(data["profiles"], variants(ARCHIVE)["abi"], Reader()))
    write(args.output / "service_queries.csv", table)
    print(
        "service profiles",
        len(data["profiles"]),
        "instruction pairs",
        sum(t["ir0"] is not None for t in table),
    )
