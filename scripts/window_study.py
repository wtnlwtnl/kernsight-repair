"""Count random finite-window error exactly, including paired changes in workload."""

from __future__ import annotations

import argparse
import gzip
import json
from array import array
from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations
from pathlib import Path

import catalog_trial as ct
import repeat_mixed as rm

from kernsight import minimal, pilot, ranges
from kernsight import window_audit as audit
from kernsight.monitor import Stream


def members(keys, mask):
    if type(mask) is not int or not 0 <= mask < (1 << len(keys)):
        raise ValueError("Out of range release bits")
    return tuple(sorted(k for j, k in enumerate(keys) if mask & (1 << j)))


def assign(keys, previous, current):
    if len(keys) != len(set(keys)):
        raise ValueError("Duplicate edit")
    return tuple(sorted(keys)), members(keys, previous), members(keys, current)


@dataclass
class Batch:
    index: int
    initial: str
    activated: bool
    chosen: tuple
    n: int
    grades: dict
    checked: dict

    def votes(self, chosen):
        cols = (chosen, *combinations(chosen, 1)) if len(chosen) > 1 else (chosen,)
        lists = [self.grades[key] for key in cols]
        rows = list(zip(*lists, strict=True))
        scores = tuple((int(row[0][0]), *(int(y[1]) for y in row[1:])) for row in rows)
        veto = tuple(bool(row[0][2]) for row in rows)
        return audit.Window(scores, veto)


def assemble(index, name, keys, target, rank, active, screen, population, checks):
    choice = ()
    n = 0
    if active:
        pick = pilot.nominate(screen[:3], target, rank, rule="separate")
        if pick.mask:
            choice = members(keys, pick.mask)
            n = ranges.Trial(pick, 26).design.n
    if {x.token for x in screen}.intersection(x.token for x in population):
        raise ValueError("Selection windows must be separate from assessment")
    if len({x.token for x in population}) != len(population):
        raise ValueError("Repeated matched sample")
    geometry = ranges.Geometry.from_target(target)
    grades, passed = {}, {}
    for m in pilot.family(tuple(range(len(keys)))):
        key = members(keys, m)
        col = array("h")
        for x in population:
            if x.valid[m]:
                high, miss, _ = geometry.score(x.elapsed[0], x.elapsed[m])
                col.extend((high, miss, 0))
            else:
                col.extend((-1, -1, 1))
        grades[key] = col
        passed[key] = checks[m]
    return Batch(index, name, active, choice, n, grades, passed)


def unpack(batch):
    """Expand the compact columns only when matching the two workloads."""
    for key, v in batch.grades.items():
        it = iter(v)
        batch.grades[key] = tuple(zip(it, it, it, strict=True))


def mixed(root):
    for spec, (trace, rows, held) in rm.stream(root / "replication"):
        if spec["kind"] not in ("single", "double"):
            continue
        stream = Stream.from_records(trace)
        t = stream.first("combined", "contract", 1)
        active = t is not None and t >= spec["change"]
        rank = stream.rank(t) if active else (0, 1, 2)
        if len(rows) != 30 or len(held) != 20 or (stream.expected != stream.expected[0]).any():
            raise ValueError("Different workloads or trial lengths")
        target = minimal.Target(tuple(1.5 * stream.expected[0]), rank[:2], local=True)
        keys = tuple(spec["keys"])
        key = assign(keys, spec["old"], spec["installed"])
        yield (
            key,
            assemble(
                spec["index"],
                spec["profile"],
                keys,
                target,
                rank,
                active,
                rows[:3],
                rows[3:] + held,
                dict.fromkeys(range(1, 7), True),
            ),
        )


def catalog(root):
    for spec, _, checks, (alarm, _, shadow, held) in ct.stream(root / "catalog"):
        if spec["sham"]:
            continue
        keys = tuple(range(8))
        index = assign(keys, spec["old"], spec["current"])
        if len(held) != 100:
            raise ValueError("Wrong length of SQLite measurement series")
        active = alarm.alarm is not None and alarm.alarm >= spec["change"]
        yield (
            index,
            assemble(
                spec["index"],
                spec["mode"],
                keys,
                alarm.target,
                alarm.orders["plan"][:3],
                active,
                shadow,
                held,
                checks,
            ),
        )


def compare(source):
    waiting, done = {}, set()
    for key, batch in source:
        if key in done:
            raise ValueError("Release repeated")
        if key not in waiting:
            waiting[key] = batch
            continue
        other = waiting.pop(key)
        if other.initial == batch.initial:
            raise ValueError("Workload repeated")
        done.add(key)
        unpack(other)
        unpack(batch)
        for x, y in ((batch, other), (other, batch)):
            info = {
                "index": x.index,
                "second": y.index,
                "profile": x.initial,
                "activated": x.activated,
                "chosen": list(x.chosen),
            }
            if x.chosen:
                start = x.votes(x.chosen)
                combined = start + y.votes(x.chosen)
                first = x.checked[x.chosen]
                second = y.checked[x.chosen]
                info["same"] = audit.evaluate(start, x.n, allow=first)
                info["switch"] = audit.evaluate(combined, x.n, allow=first and second)
            yield info
    if waiting:
        raise ValueError("Unpaired releases")


def summarize(rows, case):
    denom = len(rows)
    active = sum(r["activated"] for r in rows)
    trials = [r[case] for r in rows if r["chosen"]]
    block_counts = sorted({(r["size"], r["n"]) for r in trials})
    doc = {
        "releases": denom,
        "activated": active,
        "nominees": len(trials),
        "veto": sum(r["panel_veto"] for r in trials),
        "veto_rows": sum(r["veto_rows"] for r in trials),
        "true_anchor": sum(r["truth"] >= 0 for r in trials),
        "true_box": sum(r["truth"] >= 501 for r in trials),
        "horizons": {
            str(n): {
                "size": size,
                "trials": sum(r["n"] == n for r in trials),
                "last_on_average": n * (size + 1) / (n + 1),
                "k_sample": ranges.threshold(n),
                "k_finite": audit.threshold(size, n),
            }
            for size, n in block_counts
        },
    }
    for method in ("prefix", "sample", "finite"):
        error = []
        values = defaultdict(Fraction)
        for r in trials:

            def prob(q, r=r, method=method):
                return Fraction(r[method][q], r["samples"])

            if method == "prefix":
                error.append(int(r["error"]))
            else:
                error.append(prob("error"))
            for key, level in (("anchor", 0), ("box", 501)):
                weight = int(r["prefix"] >= level) if method == "prefix" else prob(key)
                values[key + "_correct"] += weight * (r["truth"] >= level)
                values[key + "_wrong"] += weight * (r["truth"] < level)
        doc[method] = {
            "any_wrong": float(sum(error)),
            "max_wrong": float(max(error, default=0)),
            **{k: float(v) for k, v in values.items()},
        }
    return doc


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path("runs"))
    p.add_argument("--source", choices=("mixed", "catalog"), required=True)
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    extract, count = (mixed, 336) if args.source == "mixed" else (catalog, 256)
    rows = sorted(compare(extract(args.root)), key=lambda r: r["index"])
    groups = defaultdict(list)
    for row in rows:
        groups[row["profile"]].append(row)
    if (
        len(rows) != 2 * count
        or len({r["index"] for r in rows}) != len(rows)
        or len(groups) != 2
        or any(len(v) != count for v in groups.values())
    ):
        raise ValueError("Incomplete audit")
    doc = {
        key: {q: summarize(v, q) for q in ("same", "switch")} for key, v in sorted(groups.items())
    }
    out = args.root / "horizons"
    summary = out / f"{args.source}.json"
    detail = out / f"{args.source}.json.gz"
    if args.verify:
        with gzip.open(detail, "rt") as f:
            if json.loads(summary.read_text()) != doc or json.load(f) != rows:
                raise ValueError("Finite-window summaries changed")
    else:
        out.mkdir(parents=True, exist_ok=True)
        with summary.open("x") as f:
            json.dump(doc, f, allow_nan=False, indent=2)
            f.write("\n")
        with gzip.open(detail, "xt") as f:
            json.dump(rows, f, allow_nan=False, separators=(",", ":"))
    for name, v in doc.items():
        for mode, entry in v.items():
            print(
                name,
                mode,
                entry["nominees"],
                entry["prefix"]["any_wrong"],
                entry["finite"]["any_wrong"],
            )


if __name__ == "__main__":
    main()
