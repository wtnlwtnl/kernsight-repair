"""Cross-check instruction hits on the cycles comparison snapshot (offline)."""

from __future__ import annotations

import argparse
import hashlib
from collections import defaultdict
from pathlib import Path
from statistics import mean

from bounds import union_masks
from records import ARCHIVE, ROOT, Obs, Reader, check, rows, service_flag
from score import write


def load(base):
    for line in (base / "SHA256SUMS").read_text().splitlines():
        h, name = line.split("  ")
        check(
            Path(name).name == name and hashlib.sha256((base / name).read_bytes()).hexdigest() == h,
            "counter checksum mismatch",
        )
    meta = {}
    table = defaultdict(dict)
    for r in rows(base / "sources.csv"):
        key = int(r["event"]), int(r["variant"])
        check(key not in meta, "duplicate cycle measurement")
        meta[key] = r
    for r in rows(base / "cycles.csv"):
        key = int(r["event"]), int(r["variant"])
        obs = Obs(int(r["base"]), int(r["value"]), bool(int(r["relevant"])), float(r["threshold"]))
        cell = int(r["cell"])
        check(
            min(obs.a, obs.b) > 0
            and obs.barrier >= 0
            and service_flag(obs.a, obs.b, obs.barrier, 2) == obs.relevant,
            "cycle threshold",
        )
        check(key in meta and cell not in table[key] and meta[key]["status"] == "ok", "cycle key")
        table[key][cell] = obs
    check(all(len(table[key]) == int(row["kept"]) for key, row in meta.items()), "cycle count")
    return meta, table


def evaluate(reader, base):
    meta, table = load(base)
    used = set()
    for e in reader.cohort():
        cells = e.flags()
        if not cells or len(e.common(cells)) != len(cells):
            continue
        keys = [(e.pr, m) for m in [e.pr, *[r.number for r in e.meta]]]
        for key in keys:
            row = meta[key]
            orig = reader.variants[key]
            check(
                row["base"] == orig["base"] and row["version"] == orig["version"],
                "cross-counter versions",
            )
            check(set(table[key]) <= set(cells), "cycle denominator changed")
            used.add(key)
        bundle = table[keys[0]]
        data = [table[k] for k in keys[1:]]
        observable = [
            k
            for k in cells
            if k in bundle and all(k in row and row[k].a == bundle[k].a for row in data)
        ]
        for label, test in (
            ("common", lambda v: True),
            ("positive", lambda v: v.b > v.a),
            ("flag", lambda v: v.hit()),
        ):
            subset = [k for k in observable if test(bundle[k])]
            instr, _ = e.bits(subset)
            cycles = [sum(1 << j for j, k in enumerate(subset) if row[k].hit()) for row in data]
            joint = [a & b for a, b in zip(instr, cycles)]
            same_sign = [
                sum(1 << j for j, k in enumerate(subset) if (h >> j) & 1 and row[k].b > row[k].a)
                for h, row in zip(instr, data)
            ]

            def size(h):
                return sum(x.bit_count() for x in h)

            for kind, masks in (
                ("instruction", instr),
                ("cycle", cycles),
                ("both", joint),
                ("direction", same_sign),
            ):
                u = union_masks(masks).bit_count()
                best = max(x.bit_count() for x in masks)
                yield dict(
                    event=e.pr,
                    domain=label,
                    definition=kind,
                    full=len(cells),
                    d=len(subset),
                    probes=len(data),
                    old_hits=size(instr),
                    hits=size(masks),
                    best=best,
                    union=u,
                    gain=u - best,
                )
    check(used == set(meta), "unmatched counter record")


def summarize(data):
    groups = defaultdict(list)
    for r in data:
        groups[r["domain"], r["definition"]].append(r)
    for (domain, kind), v in groups.items():
        avail = [r for r in v if r["d"] > 0]
        yield dict(
            domain=domain,
            definition=kind,
            n=len(avail),
            events=len(v),
            cells=sum(r["d"] for r in avail),
            reference=sum(r["old_hits"] for r in avail),
            hits=sum(r["hits"] for r in avail),
            positive=sum(r["gain"] > 0 for r in avail),
            conditional=mean(r["gain"] / r["d"] for r in avail) if avail else None,
            original_scale=mean(r["gain"] / r["full"] for r in v),
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", type=Path, default=ARCHIVE)
    p.add_argument("--cycles", type=Path, default=ROOT / "cycles")
    p.add_argument("--output", type=Path, default=ROOT / "results")
    args = p.parse_args()
    table = list(evaluate(Reader(args.input), args.cycles))
    write(args.output / "counter.csv", table)
    write(args.output / "counter_summary.csv", list(summarize(table)))
