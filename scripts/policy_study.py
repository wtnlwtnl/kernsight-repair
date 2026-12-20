"""Compare five pilot assignments under the same per-release execution budget."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import deadline_study as ds
import engine_trial as et
import grade_study

from kernsight import minimal
from kernsight import policy_controls as pc

SIZES = {k: v for k, v in ds.SIZES.items() if k != "pipelines"} | {"engine": et.COUNT}


@dataclass
class Case:
    spec: dict
    group: str
    active: bool
    limits: tuple
    rank: tuple
    rows: list
    guard: dict
    held: list
    legacy: bool = False

    def __post_init__(self):
        if self.active:
            if len({r.token for r in self.rows + self.held}) != len(self.rows) + len(self.held):
                raise ValueError("Missing separation across inputs")
            self.target = minimal.Target(tuple(self.limits), tuple(self.rank[:2]))
        else:
            self.target = None

    def fresh(self, n):
        if not self.legacy:
            selected = self.rows[3 : 3 + n]
        else:
            if n in (13, 16, 26):
                selected = grade_study.schedule(
                    n, self.rows[:10], self.rows[10:-10], self.rows[-10:]
                )
            elif n < 13:
                selected = self.fresh(13)[:n]
            elif n == 18:
                selected = self.rows[7:10] + self.rows[15:]
            else:
                raise ValueError("Unsupported legacy horizon")
        if len(selected) != n or {r.token for r in selected}.intersection(
            x.token for x in self.rows[:3]
        ):
            raise ValueError("Incomplete or reused request")
        return selected


def recordings(root, source):
    if source == "engine":
        for s, _, x in et.stream(root / "engine"):
            group = s["group"] + ("_sham" if s["sham"] else "")
            yield Case(s, group, bool(x.rank), x.target.limits, x.rank, x.decision, x.guard, x.held)
    else:
        for values in ds.panels(root, source):
            yield Case(*values)


def comparison(c, allow_open):
    result = {"index": c.spec["index"], "group": c.group, "active": c.active}
    if not c.active:
        return result
    variants = pc.proposals(c.rows[:3], c.target, c.rank, allow_open=allow_open)
    count = len(c.rank)
    result["screen"] = 3 * (7 if count == 3 else 4)
    if not variants:
        return result
    result["alternatives"] = {}
    boundary = variants["boundary"]
    result["rules"] = len({v for v in variants.values() if v})
    result["all_deadlines"] = boundary[-1]
    for key, mapping in variants.items():
        record = {
            "different": bool(mapping and mapping != boundary),
            "outside": bool(mapping and any(a & boundary[-1] != a for a in mapping)),
            "mapping": list(mapping),
        }
        if mapping:
            full = pc.schedule(mapping, candidates=count)
            held = pc.Counts(c.held, c.target, full.arms)
            record["supported"] = held.confirms(mapping, len(c.held) // 2 + 1, c.guard)
            for mode in ("budget", "common"):
                plan = pc.schedule(mapping, candidates=count, matched=mode == "common")
                evidence = pc.Counts(c.fresh(plan.n), c.target, plan.arms)
                record[mode] = {
                    "arms": len(plan.arms) + 1,
                    "n": plan.n,
                    "k": plan.k,
                    "cost": plan.cost,
                    "report": evidence.confirms(mapping, plan.k, c.guard),
                }
            if record["different"] and record["outside"] and key != "open":
                raise ValueError("Unexpected substitution")
        result["alternatives"][key] = record
    return result


def compare_prior(row, prior):
    if (
        row["index"] != prior["index"]
        or row["active"] != prior["active"]
        or row.get("all_deadlines", 0) != prior.get("mask", 0)
    ):
        raise ValueError("Original pilot no longer reproduced")
    if "alternatives" not in row:
        return
    for comp, key in (("fixed", "constant"), ("boundary", "level")):
        r = row["alternatives"][comp]
        if (
            r["budget"]["report"] != (prior[key] >= 1)
            or r["supported"] != (prior["held_" + key] >= 1)
            or r["budget"]["cost"] != prior["cost"]
        ):
            raise ValueError("Changed original decision or assessment")


def summarize(rows, allow_open):
    subset = [r for r in rows if "alternatives" in r]
    keys = ["fixed", "switch", "restricted", "boundary"] + (["open"] if allow_open else [])
    summary = {
        "n": len(rows),
        "timely": sum(c["active"] for c in rows),
        "proposal": len(subset),
        "diversity": dict(Counter(str(r["rules"]) for r in subset)),
        "policies": {},
    }
    for key in keys:
        choices = [r["alternatives"][key] for r in subset]
        info = {
            "absent": sum(not c["mapping"] for c in choices),
            "different": sum(c["different"] for c in choices),
            "outside": sum(c["outside"] for c in choices),
            "supported_proposal": sum(c.get("supported", False) for c in choices),
            "arms": dict(Counter(str(c["budget"]["arms"]) for c in choices if c["mapping"])),
        }
        for mode in ("budget", "common"):
            issued = 0
            cost = sum(c.get("screen", 0) for c in rows if "alternatives" not in c)
            counts = Counter()
            for c, record in zip(choices, subset, strict=True):
                ref = record["alternatives"]["boundary"]
                if c["mapping"]:
                    cost += c[mode]["cost"]
                    issued += c[mode]["report"]
                else:
                    cost += record["screen"]
                here = bool(c["mapping"] and c[mode]["report"] and c["supported"])
                there = ref[mode]["report"] and ref["supported"]
                counts[here, there] += 1
            info[mode] = {
                "calls": cost,
                "report": issued,
                "supported": counts[True, False] + counts[True, True],
                "both": counts[True, True],
                "comparator_only": counts[True, False],
                "boundary_only": counts[False, True],
            }
        summary["policies"][key] = info
    return summary


def analyze(root, source):
    engine = source == "engine"
    f = root / ("engine/decisions.json.gz" if engine else f"deadlines/{source}.json.gz")
    with gzip.open(f, "rt") as file:
        prior = {r["index"]: r for r in json.load(file)}
    rows = []
    for case in recordings(root, source):
        row = comparison(case, not engine)
        compare_prior(row, prior[row["index"]])
        rows.append(row)
    if (
        len(prior) != SIZES[source]
        or len(rows) != len(prior)
        or set(prior) != {c["index"] for c in rows}
    ):
        raise ValueError("Missing or duplicate trials")
    result = {
        k: summarize([c for c in rows if c["group"] == k], not engine)
        for k in sorted({r["group"] for r in rows})
    }
    if source == "catalog":
        result["standard"] = summarize([r for r in rows if r["group"] != "sham"], True)
    return result, rows


def archive(args, doc, rows):
    target = args.out / (args.source + ".json")
    evidence = args.out / (args.source + ".json.gz")
    if args.verify:
        with gzip.open(evidence, "rt") as f:
            if json.loads(target.read_text()) != doc or json.load(f) != rows:
                raise ValueError("Decision records disagree with archive")
    else:
        args.out.mkdir(exist_ok=True, parents=True)
        with evidence.open("xb") as f:
            f.write(
                gzip.compress(
                    json.dumps(rows, allow_nan=False, separators=(",", ":")).encode(), mtime=0
                )
            )
        with target.open("x") as f:
            json.dump(doc, f, allow_nan=False, indent=2)
            f.write("\n")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("results"))
    cli.add_argument("--out", type=Path, default=Path("runs/policies"))
    cli.add_argument("--source", choices=SIZES, required=True)
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    doc, rows = analyze(args.root, args.source)
    archive(args, doc, rows)
    chosen = doc["primary" if args.source == "engine" else "standard"]
    print(args.source, chosen["n"], chosen["diversity"])
    for name, data in chosen["policies"].items():
        print(name, data["different"], data["outside"], data["budget"], data["common"]["supported"])


if __name__ == "__main__":
    main()
