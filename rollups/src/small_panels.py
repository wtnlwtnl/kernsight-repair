"""Full reruns on inexpensive service keys, including events with no member values."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from itertools import product
from pathlib import Path

from bounds import gain_bounds
from records import check
from score import write
from small_inputs import HERE, OLD, panels
from transport import MARGINS, verified


def exceeds(value, parent, bp):
    return value > parent and 10000 * (value - parent) >= bp * parent


def states(key, bp):
    """Rows of possible member matches for one key. 2 means freely selectable.

    The parent is shared by every test, and W either retains the whole key or
    loses it. Conditional on one P and the W decision, each T varies separately.
    """
    p, w, *members = key
    options = set()
    for x in p:
        if not exceeds(w.low, x, bp):
            options.add((0,) * len(members))
        if exceeds(w.high, x, bp):
            options.add(
                tuple(
                    1 if exceeds(m.low, x, bp) else 2 if exceeds(m.high, x, bp) else 0
                    for m in members
                )
            )
    return sorted(options)


def range_gain(table, bp):
    """Sharp extrema over one observed count per version and key."""
    choices = [states(key, bp) for key in table]
    lower, upper = len(table), 0
    for columns in product(*choices):
        rows = list(zip(*columns, strict=True))

        def masks(code, rows=rows):
            return [sum(1 << i for i, v in enumerate(row) if v == code) for row in rows]

        b = gain_bounds(masks(1), masks(2))
        lower = min(lower, b.gain_low)
        upper = max(upper, b.gain_high)
    return lower, upper


def score(hits):
    best = max(map(sum, zip(*hits, strict=True)))
    union = sum(any(key) for key in hits)
    return best, union, union - best


def point(table, bp):
    whole, hits = [], []
    for p, w, *members in table:
        whole.append(exceeds(w.mid, p.mid, bp))
        hits.append([whole[-1] and exceeds(m.mid, p.mid, bp) for m in members])
    return whole, hits


def panel(event, group, roles, measured):
    members = sorted(int(r[1:]) for r in roles if r.startswith("m"))
    order = ["p", "w"] + [f"m{i}" for i in members]
    coverage = group[0]["coverage"]
    check(all(r["coverage"] == coverage for r in group), "service coverage")
    variants = [("all", group)]
    if any(r["benchmark"] == OLD for r in group):
        variants.append(("distinct", [r for r in group if r["benchmark"] != OLD]))
    by_key, by_rollup = [], []
    for subset, keys in variants:
        archive = [set(int(s) for s in r["service_matches"].split()) for r in keys]
        check(all(v.issubset(members) for v in archive), "invalid service member")
        service = (
            score([[m in v for m in members] for v in archive])
            if coverage == "complete"
            else (None,) * 3
        )
        table = [[measured[int(r["cell"]), role] for role in order] for r in keys]
        for bp in MARGINS:
            whole, hits = point(table, bp)
            best, union, gain = score(hits)
            lower, upper = range_gain(table, bp)
            check(0 <= lower <= gain <= upper < len(keys), "range")
            common = dict(
                window=group[0]["window"], event=event, coverage=coverage, subset=subset, bp=bp
            )
            by_rollup.append(
                dict(
                    **common,
                    members=len(members),
                    keys=len(keys),
                    service_best=service[0],
                    service_union=service[1],
                    service_gain=service[2],
                    whole=sum(whole),
                    eligible=int(sum(whole) >= 2),
                    best=best,
                    union=union,
                    gain=gain,
                    range_low=lower,
                    range_high=upper,
                )
            )
            if subset != "all":
                continue
            for key, row, keep, flags in zip(keys, table, whole, hits, strict=True):
                p, w, *ms = row
                by_key.append(
                    dict(
                        **common,
                        cell=key["cell"],
                        benchmark=key["benchmark"],
                        profile=key["profile"],
                        scenario=key["scenario"],
                        p=p.mid,
                        w=w.mid,
                        delta_pct=100 * (w.mid - p.mid) / p.mid,
                        whole=int(keep),
                        above=sum(exceeds(m.mid, p.mid, bp) for m in ms),
                        hits=sum(flags),
                        matches=" ".join(
                            str(m) for m, yes in zip(members, flags, strict=True) if yes
                        ),
                        service_matches=key["service_matches"],
                    )
                )
    return by_key, by_rollup


def acquire(observed, partial=False):
    inputs = json.loads((HERE / "inputs.json").read_bytes())
    output = defaultdict(list)
    found = set()
    archives = {}
    tools = set()
    for n, group, sequence in panels():
        measured = {}
        commands = defaultdict(set)
        complete = True
        for position, role in sequence:
            for r in group:
                k = int(r["cell"])
                path = observed / f"{n}-{role}-{k}.json"
                if not path.exists() and partial:
                    complete = False
                    continue
                rec = json.loads(path.read_bytes())
                point, cmd = verified(rec, r, role, position, inputs, True)
                check(rec["accumulated"] is True, "scenario setup")
                check(archives.setdefault(rec["sha"], rec["archives"]) == rec["archives"], "archives")
                tools.add((rec["cargo"], rec["valgrind"]))
                commands[k].add(cmd)
                found.add(path.name)
                measured[k, role] = point
                output["small_costs"].append(
                    dict(
                        event=n,
                        cell=k,
                        position=position,
                        role=role,
                        sha=rec["sha"],
                        command=cmd,
                        **point._asdict(),
                    )
                )
        check(all(len(s) == 1 for s in commands.values()), f"leaf command changed within rollup {n}")
        if complete:
            if n == 167679:
                check(commands[299] == commands[321], "solver alias command")
            keys, pan = panel(n, group, [v for _, v in sequence], measured)
            output["small_keys"].extend(keys)
            output["small_panels"].extend(pan)
    if not partial:
        check({p.name for p in observed.glob("*.json")} == found and len(found) == 242, "inventory")
        check(len(output["small_panels"]) == 40 and len(output["small_keys"]) == 108, "tables")
    check(len(tools) <= 1, "measurement environment")
    return output


def summarize(raw):
    for bp in MARGINS:
        for scope in ("all", "complete", "absent"):
            r = [
                x
                for x in raw
                if x["subset"] == "all" and x["bp"] == bp and scope in ("all", x["coverage"])
            ]
            if not r:
                continue
            yield dict(
                scope=scope,
                bp=bp,
                events=len(r),
                keys=sum(x["keys"] for x in r),
                whole=sum(x["whole"] for x in r),
                eligible=sum(x["eligible"] for x in r),
                gain=sum(x["gain"] > 0 for x in r),
                positive_min=sum(x["range_low"] > 0 for x in r),
                positive_max=sum(x["range_high"] > 0 for x in r),
            )


def repeated_key(observed):
    """Descriptive alignment at the intersection of two workload samples."""
    import csv
    import gzip

    from decisions import cost
    from records import ROOT, rows

    numbers = {str(n) for n, _, _ in panels()}
    selections = [x for x in rows(HERE.parent / "cases.csv") if x["event"] in numbers]
    check(len(selections) == 1, "unexpected meeting of studies")
    row = selections[0]
    n, k = row["event"], row["cell"]
    check((n, k) == ("163111", "243"), "key in common")
    comp = next(x for x in rows(HERE.parent / "comparators.csv") if x["event"] == n)
    selected = {
        "p": "p",
        "w": "w",
        "m" + row["best"]: "a",
        "m" + row["other"]: "b",
        "m" + comp["comparator"]: "c",
    }
    with gzip.open(ROOT / "archive/instructions.csv.gz", "rt") as f:
        columns = f.readline().strip().split(",")
        records = csv.DictReader((ln for ln in f if ln.startswith(n + ",")), fieldnames=columns)
        archive = {x["variant"]: x for x in records if x["cell"] == k}
    reference = int(archive[n]["base"])
    versions = {"p": None, "w": n}
    versions.update({"m" + pr: pr for pr in sorted(archive) if pr != n})
    check(len(versions) == 12 and selected.keys() <= versions.keys(), "incomplete overlap")

    def load(folder, suffix):
        return json.loads((folder / f"{n}-{suffix}.json").read_bytes())

    p = cost(load(observed, "p-" + k)["runs"])
    initial = cost(load(HERE.parent / "controlled", "p")["runs"])
    for role, pr in versions.items():
        rec = load(observed, role + "-" + k)
        point = cost(rec["runs"])
        label = selected.get(role)
        original = ""
        if label:
            old = load(HERE.parent / "controlled", label)
            for field in (
                "event",
                "cell",
                "sha",
                "input",
                "source",
                "archives",
                "compiler",
                "argv",
                "controls",
                "tool",
                "cargo",
                "cargo_args",
                "valgrind",
            ):
                check(old[field] == rec[field], f"mismatch on {field} between the two studies")
            original = 10000 * (cost(old["runs"]).mid - initial.mid) / initial.mid
        reported = int(archive[pr]["value"]) if pr else reference
        yield dict(
            event=n,
            cell=k,
            role=role,
            selection=label or "",
            service_bp=10000 * (reported - reference) / reference,
            earlier_bp=original,
            complete_bp=10000 * (point.mid - p.mid) / p.mid,
            clears20=int(exceeds(point.mid, p.mid, 20)),
        )


def main(observed, output, partial):
    check(
        not partial or output.resolve() != (HERE.parent / "results").resolve(),
        "separate partial output",
    )
    tables = acquire(observed, partial)
    tables["small_totals"] = list(summarize(tables["small_panels"]))
    if not partial:
        tables["small_overlap"] = list(repeated_key(observed))
    for k, records in tables.items():
        print(k, len(records))
        write(output / (k + ".csv"), records)
    for t in tables["small_panels"]:
        if t["bp"] == 20:
            print(
                t["event"],
                t["subset"],
                t["coverage"],
                "keys, W, M, U, G, low, high:",
                *[
                    t[q]
                    for q in ("keys", "whole", "best", "union", "gain", "range_low", "range_high")
                ],
            )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--observed", type=Path, default=HERE / "observations")
    p.add_argument("--output", type=Path, default=HERE.parent / "results")
    p.add_argument("--partial", action="store_true")
    a = p.parse_args()
    main(a.observed, a.output, a.partial)
