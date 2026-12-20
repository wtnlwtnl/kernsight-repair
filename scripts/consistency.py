"""Pair complete rules by source identity and direction across measurements."""

from __future__ import annotations

import argparse
import gzip
import itertools
import json
from collections import Counter
from pathlib import Path

import imaging_runtime as rt
from imaging_trial import deployments

POLICY = ("fixed", "switch", "boundary")
RUNS = ("discovery", "original", "one")


def canonical(order, mask):
    """Remap a subset of stages or edits from the local order to sorted source IDs."""
    if len(order) != 3 or len(set(order)) != 3 or type(mask) is not int or not 0 <= mask <= 7:
        raise ValueError("Bad source triple or mask")
    keys = sorted(order)
    return sum(1 << keys.index(value) for i, value in enumerate(order) if mask & (1 << i))


def normalize(order, choices):
    result = [0] * 8
    if len(choices) != 8:
        raise ValueError("Missing deadline choice")
    for j, a in enumerate(choices):
        result[canonical(order, j)] = canonical(order, a)
    if not all(v and v.bit_count() <= 2 and not v & ~result[-1] for v in result):
        raise ValueError("Missing or incompatible action")
    return tuple(result)


def install(rows, keys, expected, index, maps):
    if expected not in range(1, 7) or set(maps) != set(POLICY):
        raise ValueError("Only mixed settings with three policies")
    key = (tuple(sorted(keys)), canonical(keys, expected))
    if key in rows:
        raise ValueError("Duplicate orientation")
    rows[key] = {"index": index, **{n: normalize(keys, m) if m else () for n, m in maps.items()}}


def roster(rows, width):
    unique = sorted({key for (keys, _) in rows for key in keys})
    if (
        len(unique) != width
        or len({s["index"] for s in rows.values()}) != len(rows)
        or set(rows) != set(itertools.product(itertools.combinations(unique, 3), range(1, 7)))
    ):
        raise ValueError("The orientation census changed")
    return unique


def supported(c):
    items = c.get("alternatives", {})
    return {
        m: (
            items[m]["mapping"]
            if items and items[m]["budget"]["report"] and items[m]["supported"]
            else ()
        )
        for m in POLICY
    }


def packed(root, name):
    with gzip.open(root / (name + ".json.gz"), "rt") as f:
        return json.load(f)


def lines(root, name):
    with gzip.open(root / (name + ".jsonl.gz"), "rt") as f:
        for line in f:
            yield json.loads(line)


def reason(timely, proposed, confirmed, supported):
    # Secondary decomposition added after the Python overlap counts were known.
    if not timely:
        return "alarm"
    if not proposed:
        return "pilot"
    if not confirmed:
        return "confirmation"
    return "supported" if supported else "assessment"


def annotate(rows, order, expected, active, offered, decision):
    d = rows[tuple(sorted(order)), canonical(order, expected)]
    d["status"] = reason(active, offered, decision, bool(d["boundary"]))


def routine(root, name):
    rows = {}
    data = [x for x in packed(root, "policies/" + name) if x["group"] == "standard"]
    chosen = {x["index"]: x for x in data}
    if len(data) != len(chosen):
        raise ValueError("Repeated policy")
    for r in lines(root, "mixed/mixed" if name == "discovery" else "replication/replication"):
        s = r["spec"]
        if s.get("profile", "discovery") != name or s["kind"] not in ("single", "double"):
            continue
        i = s["index"]
        panel = chosen.pop(i)
        install(rows, s["keys"], s["expected"], i, supported(panel))
        b = panel.get("alternatives", {}).get("boundary")
        annotate(
            rows, s["keys"], s["expected"], panel["active"], bool(b), b and b["budget"]["report"]
        )
    if chosen:
        raise ValueError("Unmatched mixed records")
    return rows


def native(root):
    linked, rerun = {}, {}
    for d in packed(root, "imaging/decisions"):
        if (d["mode"], d["group"], d["tolerance"]) != ("linked", "mixed", 0):
            continue
        operations = [rt.TARGETS[k] for k in d["ops"]]
        install(
            linked, operations, d["previous"], d["index"], supported(d["regular"]["alternatives"])
        )
        d0 = d["regular"]["decision"]
        annotate(
            linked, operations, d["previous"], d["timely"], d0.get("mask"), d0.get("level", -1) > 0
        )
    origins = {s["index"]: s for s in deployments()}
    for d in lines(root, "physical/audit"):
        if d["group"] != "mixed":
            continue
        i = d["index"]
        s = origins[i]
        if d["ops"] != s["ops"] or s["group"] != "mixed":
            raise ValueError("Unmatched native program")
        choices = {
            m: (d[k]["choices"] if k in d and d[k]["support"] else ())
            for m, k in zip(POLICY, ("fixed", "switch", "rule"), strict=True)
        }
        install(rerun, [rt.TARGETS[k] for k in d["ops"]], s["previous"], i, choices)
        annotate(
            rerun,
            [rt.TARGETS[k] for k in d["ops"]],
            s["previous"],
            d["timely"],
            d["mask"],
            d.get("rule", {}).get("complete", False),
        )
    return {"images": linked, "physical": rerun}


def influence(rows, width):
    ids = roster(rows, width)

    def totals(keep):
        subset = [v for (keys, _), v in rows.items() if set(keys) <= keep]
        counts = {p: sum(bool(r[p]) for r in subset) for p in POLICY}
        return {
            "n": len(subset),
            **counts,
            **{p + "_gain": counts["boundary"] - counts[p] for p in POLICY[:2]},
        }

    full = set(ids)
    report = {"full": totals(full), "omit": {k: totals(full - {k}) for k in ids}}
    if width == 8:
        combos = {c: totals(set(c)) for c in itertools.combinations(ids, 4)}
        report["halves"] = [{"keys": c, **v} for c, v in combos.items()]
        report["partitions"] = {}
        for p in POLICY[:2]:
            key = p + "_gain"
            values = [x[key] for x in combos.values()]
            pairs = [
                (v[key], combos[tuple(sorted(full - set(c)))][key])
                for c, v in combos.items()
                if c[0] == ids[0]
            ]
            report["partitions"][p] = {
                "minimum": min(values),
                "maximum": max(values),
                "positive": sum(v > 0 for v in values),
                "zero": values.count(0),
                "negative": sum(v < 0 for v in values),
                "both_positive": sum(x > 0 and y > 0 for x, y in pairs),
                "neither_positive": sum(x <= 0 and y <= 0 for x, y in pairs),
            }
    return report


def matching(collection):
    runs = list(collection)
    jobs = sorted(collection[runs[0]])
    if any(sorted(r) != jobs for r in collection.values()):
        raise ValueError("Unpaired input")
    summary = {}
    for method in POLICY:
        counts = Counter()
        patterns = Counter()
        for j in jobs:
            ms = [collection[n][j][method] for n in runs]
            which = "".join(str(int(bool(m))) for m in ms)
            patterns[which] += 1
            if not all(ms):
                continue
            counts["joint"] += 1
            counts["same"] += len(set(ms)) == 1
            counts["same_anchor"] += len({m[-1] for m in ms}) == 1
            counts["same_size"] += len({tuple(v.bit_count() for v in m) for m in ms}) == 1
            counts["joint_vary"] += all(len(set(m)) > 1 for m in ms)
            counts["same_vary"] += len(set(ms)) == 1 and len(set(ms[0])) > 1
            counts["cells"] += sum(len(set(a)) == 1 for a in zip(*ms, strict=True))
        summary[method] = {**counts, "patterns": dict(sorted(patterns.items()))}
    if all("status" in collection[n][j] for n in runs for j in jobs):
        summary["losses"] = {
            f"{a}_to_{b}": dict(
                Counter(
                    collection[b][j]["status"]
                    for j in jobs
                    if collection[a][j]["boundary"] and not collection[b][j]["boundary"]
                )
            )
            for a, b in itertools.permutations(runs, 2)
        }
        summary["changing"] = [
            {
                "ids": {n: collection[n][j]["index"] for n in runs},
                "key": j,
                "selected": {n: collection[n][j]["boundary"] for n in runs},
            }
            for j in jobs
            if all(collection[n][j]["boundary"] for n in runs)
            and len({collection[n][j]["boundary"] for n in runs}) > 1
        ]
    return summary


def analysis(root):
    python = {n: routine(root, n) for n in RUNS}
    images = native(root)
    return {
        "removal": {
            **{n: influence(x, 8) for n, x in python.items()},
            **{n: influence(x, 6) for n, x in images.items()},
        },
        "paired": {
            "repeat": matching({k: python[k] for k in RUNS[:2]}),
            "one": matching({k: python[k] for k in RUNS[::2]}),
            "all": matching(python),
            "held": matching(images),
        },
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("results"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    output = args.root / "consistency.json"
    result = json.loads(json.dumps(analysis(args.root)))
    if args.verify:
        if json.loads(output.read_text()) != result:
            raise ValueError("Comparison changed")
    else:
        with output.open("x") as f:
            f.write(json.dumps(result, indent=2) + "\n")
    for name, d in result["removal"].items():
        print(name, d["full"], d.get("partitions"))
    for name, d in result["paired"].items():
        print(name, d["boundary"])


if __name__ == "__main__":
    main()
