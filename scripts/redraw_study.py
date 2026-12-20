"""Exact re-confirmation on fixed assessment tables after freezing each proposal."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from fractions import Fraction
from functools import cache
from itertools import combinations
from pathlib import Path

import physical_trial
import schedule_study
import schedule_trial

from kernsight import grades, pilot
from kernsight.redraw import Ballots, timing_bound

IMAGE = ("rule", "fixed", "switch")
BASES = ("dedicated", "replicate")
REF = ("dedicated", "full1", "full8", "replicate")


def image_claims(choices):
    if len(choices) != 8 or not all(type(x) is int and 0 < x <= 7 for x in choices):
        raise ValueError("Unknown policy")
    atoms = set()
    for j, arm in enumerate(choices):
        for a in pilot.subsets(arm):
            atoms.add((a, j, a == arm))
    return tuple(sorted(atoms))


def database_claims(arm, level):
    """Success at all deadlines, failure of every proper subset with none."""
    return tuple((a, 63 if a == arm and level > 0 else 0, a == arm) for a in pilot.subsets(arm))


def ballots(data, atoms, limits, bp, guards):
    """Each required vote is a separate column. Never unpair the elapsed times."""
    required = {arm for arm, _, hit in atoms if hit}
    eligible = all(guards[a] for a in required)
    veto = 0
    columns = [0] * len(atoms)
    total = sum(limits)

    def cap(x, r):
        num, den = x.as_integer_ratio()
        return (15000 - r) * num // (15000 * den)

    bounds = {r: (cap(total, r), [cap(v, r) for v in limits]) for r in (-bp, bp)}
    tests = tuple(sorted({(a, hit) for a, _, hit in atoms}))
    for i, b in enumerate(data):
        if not all(b.valid[a] for a in required):
            veto |= 1 << i
        installed = sum(b.elapsed[0])
        missed = {}
        for a, hit in tests:
            shift = bp if hit else -bp
            t = b.elapsed[a]
            job, stages = bounds[shift]
            if sum(t) > job or sum(t) * 10000 >= (8000 - shift) * installed:
                missed[a, hit] = -1
            else:
                missed[a, hit] = sum(
                    1 << j for j, (x, y) in enumerate(zip(t, stages, strict=True)) if x > y
                )
        for j, (a, mask, hit) in enumerate(atoms):
            m = missed[a, hit]
            success = m >= 0 and m & mask == 0
            if not b.valid[a] or success != hit:
                columns[j] |= 1 << i
    return Ballots(tuple(b.token for b in data), tuple(columns), veto, eligible)


def image_tables(root):
    for r in physical_trial.stream(root / "physical"):
        case, d = r["case"], r["decision"]
        if case["group"] != "mixed":
            continue
        if not d.get("mask"):
            yield case["index"], 0, {}
            continue
        rows = []
        guard = dict.fromkeys(range(8), True)
        for key, (t, order, ns, changes) in r["log"]:
            if key not in ("edge", "held"):
                continue
            validity = dict(zip(order, [not any(x) for x in changes], strict=True))
            if key == "edge":
                for arm in order:
                    guard[arm] &= validity[arm]
            else:
                times = dict(zip(order, map(tuple, ns), strict=True))
                rows.append(pilot.Block(t, tuple(order), times, validity))
        if len(rows) != 200:
            raise ValueError("Incomplete photo population")
        panels = {}
        for tag, level in (("complete", 1), ("five", 501)):
            result = {}
            for method in IMAGE:
                choices = d["reports"][method]["choices"]
                outcome = ballots(rows, image_claims(choices), d["limits"], level - 1, guard)
                if outcome.supported != (r["held"][method] >= level):
                    raise ValueError("Assessment disagrees with original direct method")
                result[method] = outcome
            panels[tag] = result
        yield case["index"], d["mask"], panels


def schedule_tables(root):
    for case, _, rows in schedule_trial.stream(root / "schedule", root / "paths"):
        arm = case["arm"]
        guard = {arm: True}
        panels = {}
        for tag, level in (("statement", case["statement"]), ("job", 0)):
            result = {}
            for name, obs in rows.items():
                b = ballots(
                    obs, database_claims(arm, level), case["limits"], max(level - 1, 0), guard
                )
                counts = schedule_study.check_votes(case, obs, level)
                if tuple(counts.values()) != tuple(b.size - f.bit_count() for f in b.against):
                    raise ValueError("Vote vector disagrees with exact schedule comparison")
                result[name] = b
            panels[tag] = result
        yield case["index"], arm, panels


def contrasts(names):
    if "rule" in names:
        yield from combinations(IMAGE, 2)
    else:
        yield from (("dedicated", name) for name in names if name != "dedicated")
        yield "full1", "full8"


def evaluate(panels, n, k, replace):
    @cache
    def probability(b):
        out = b.ways(n, k, replace=replace)
        if not b.majority and out.probability > timing_bound(b.size, n, k, replace=replace):
            raise ArithmeticError("A false timing condition exceeded its possible rejection rate")
        return out

    marginal = {}
    for name, table in panels.items():
        p = probability(table)
        marginal[name] = {
            "minimum": table.minimum,
            "majority": table.majority,
            "vetoes": table.veto.bit_count(),
            "gate": table.eligible,
            "supported": table.supported,
            "passing": p.passing,
        }
    joint = {}
    for left, right in contrasts(panels):
        if panels[left] == panels[right]:
            j = probability(panels[left])
        else:
            j = probability(panels[left].both(panels[right]))
        x, y = marginal[left]["passing"], marginal[right]["passing"]
        if not max(0, x + y - j.total) <= j.passing <= min(x, y):
            raise ValueError("Invalid coupled distribution")
        joint[left + "/" + right] = j.passing
    probability.cache_clear()
    return {"total": p.total, "marginal": marginal, "common": joint}


def row(index, arm, panels):
    data = {"index": index, "arm": arm, "size": arm.bit_count()}
    if arm:
        design = grades.design(21, 1 << arm.bit_count(), 26)
        n, k = design.n, design.k
        if (n, k) != ((13, 10) if data["size"] == 2 else (26, 18)):
            raise ValueError("Unexpected confirmation budget")
        data.update(n=n, k=k)
        for key, samples in panels.items():
            data[key] = {mode: evaluate(samples, n, k, mode == "iid") for mode in ("subset", "iid")}
    return data


def rounded(record):
    return {key: float(x) if isinstance(x, Fraction) else x for key, x in record.items()}


def summarize(records):
    methods = {name: Counter() for name in records[0]["marginal"]}
    joints = {pair: Counter() for pair in records[0]["common"]}
    for rec in records:
        marg = rec["marginal"]
        p = {name: Fraction(x["passing"], rec["total"]) for name, x in marg.items()}
        for name, q in p.items():
            expected = marg[name]
            accepted = expected["supported"]
            methods[name].update(
                whole=int(accepted),
                passing=q,
                supported=q * accepted,
                unseen_veto=q * bool(expected["vetoes"]),
                false_timing=q * (not expected["majority"]),
                only_unseen=q * (expected["majority"] and not accepted),
                discordant=2 * q * (1 - q),
                lost=(1 - q) * accepted,
                uncertain=int(Fraction(1, 10) < q < Fraction(9, 10)),
                gate_fail=int(not expected["gate"]),
                vetoed=int(expected["vetoes"] > 0),
            )
        for pair, both in rec["common"].items():
            left, right = pair.split("/")
            a, b = p[left], p[right]
            x, y = (marg[who]["supported"] for who in (left, right))
            joint = Fraction(both, rec["total"])
            joints[pair].update(
                whole_disagree=int(x != y),
                common=a + b - 2 * joint,
                independent=a + b - 2 * a * b,
                common_both=joint,
                left_supported=a * x - joint * x * y,
                right_supported=b * y - joint * x * y,
            )
    return {
        "n": len(records),
        "methods": {k: rounded(v) for k, v in methods.items()},
        "pairs": {k: rounded(v) for k, v in joints.items()},
    }


def study(name, root):
    source, total, pair = {
        "physical": (image_tables, 120, 33),
        "schedule": (schedule_tables, 579, 44),
    }[name]
    all_rows = []
    for index, arm, panels in source(root):
        if len(all_rows) % 100 == 0:
            print(name, len(all_rows), flush=True)
        all_rows.append(row(index, arm, panels))
    selected = [doc for doc in all_rows if doc["arm"]]
    if (
        len({d["index"] for d in all_rows}) != len(all_rows)
        or len(all_rows) != total
        or len(selected) != (65 if name == "physical" else 579)
        or sum(x["size"] == 2 for x in selected) != pair
    ):
        raise ValueError("Cohort differs")
    size = 200 if name == "physical" else 64
    summary = {"deployments": total, "eligible": len(selected), "rows": size}
    for key in ("complete", "five") if name == "physical" else ("statement", "job"):
        panels = {}
        for mode in ("subset", "iid"):
            part = {}
            for scope, width in (("all", 0), ("single", 1), ("pair", 2)):
                rows = [d for d in selected if not width or d["size"] == width]
                part[scope] = summarize([d[key][mode] for d in rows])
                n, k = rows[0]["n"], rows[0]["k"]
                if width:
                    part[scope]["false_upper"] = float(
                        timing_bound(size, n, k, replace=mode == "iid")
                    )
            panels[mode] = part
        summary[key] = panels
    return all_rows, summary


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("results"))
    cli.add_argument("--out", type=Path, default=Path("runs/redraw"))
    cli.add_argument("--source", choices=["physical", "schedule"], required=True)
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    records, summary = study(args.source, args.root)
    path = args.out / (args.source + ".json")
    detail = args.out / (args.source + ".jsonl.gz")
    if args.verify:
        if summary != json.loads(path.read_text()):
            raise ValueError("Different aggregate sensitivity")
        with gzip.open(detail, "rt") as handle:
            if records != [json.loads(line) for line in handle]:
                raise ValueError("Different exact sample counts")
    else:
        args.out.mkdir(exist_ok=True, parents=True)
        raw = "".join(json.dumps(v, allow_nan=False) + "\n" for v in records)
        with detail.open("xb") as handle:
            handle.write(gzip.compress(raw.encode(), mtime=0))
        with path.open("x") as f:
            json.dump(summary, f, indent=2, allow_nan=False)
            f.write("\n")
    main_key = "complete" if args.source == "physical" else "statement"
    totals = summary[main_key]["subset"]["all"]
    for key, item in totals["methods"].items():
        print(key, item["whole"], round(item["supported"], 3), round(item["discordant"], 3))


if __name__ == "__main__":
    main()
