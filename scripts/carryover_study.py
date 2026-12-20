"""Check exact two-parity cutoffs and replay the frozen complete-rule cohorts."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter, defaultdict
from dataclasses import asdict
from fractions import Fraction
from pathlib import Path

import policy_study
import waiver_study
from deadline_reference import Reference

from kernsight import carryover as c
from kernsight import deadlines, grades

ORDINARY = {13: 10, 16: 12, 26: 18}
SIZES = {
    "discovery": 336,
    "original": 336,
    "one": 336,
    "paths": 960,
    "duck": 56,
    "linked": 120,
    "separate": 120,
    "pipelines": 288,
}


def demonstration(n, k):
    odd, even = (n + 1) // 2, n // 2
    probability, joint = c.couple(n, k)
    # Check all marginal probabilities and the event directly.
    for parity, length in enumerate((odd, even)):
        observed = Counter()
        for xy, mass in joint.items():
            if mass <= 0:
                raise ValueError("Invalid mass")
            observed[xy[parity]] += mass
        if tuple(observed[i] for i in range(length + 1)) != c.counts(length, c.HALF):
            raise ValueError("Not a fair product marginal")
    cross = sum(w for (i, j), w in joint.items() if i + j >= k)
    if cross != probability or probability <= c.ALPHA:
        raise ValueError("Not a counterexample")
    return {
        "k": k,
        "probability": str(probability),
        "masses": [[i, j, str(p)] for (i, j), p in sorted(joint.items())],
    }


def proof(n):
    base = grades.Design(n, ORDINARY[n])
    design = c.design(n)
    cells = c.cover(n, design.k)
    if base.k - 1 < n * c.HALF:
        raise ValueError("Binomial tail not applicable")
    return {
        "ordinary": base.k,
        "robust": design.k,
        "n": n,
        "upper": str(max(a.bound for a in cells)),
        "intervals": [{k: str(v) for k, v in asdict(a).items()} for a in cells],
        "minus_one": demonstration(n, design.k - 1),
        "ordinary_witness": demonstration(n, base.k),
        "power_iid_0.8": {
            label: str(model.tail(Fraction(4, 5)))
            for label, model in (("ordinary", base), ("robust", design))
        },
    }


def roster(root):
    yield from waiver_study.series(root)
    for case in policy_study.recordings(root, "pipelines"):
        if case.group == "standard":
            yield "pipelines", case


def levels(p, fresh, guard, k):
    panel = deadlines.Panel(p, fresh, guard)
    other = Reference(p, fresh, guard)
    result = {}
    for name, constant in (("conditional", False), ("constant", True)):
        v = panel.level(k, constant=constant)
        other.verify(panel, k, v, constant=constant)
        result[name] = v
    return result


def evaluate(name, case):
    record = {"source": name, "index": case.spec["index"], "active": case.active}
    if not case.active:
        return record
    original = deadlines.plan(case.rows[:3], case.target, case.rank)
    if original is None:
        return record
    robust = c.robust(original)
    n = original.design.n
    if ORDINARY[n] != original.design.k or original.cost != robust.cost:
        raise ValueError("Changed horizon or original threshold")
    fresh = [r.restrict(original.arms) for r in case.fresh(n)]
    record.update(
        n=n,
        mask=original.rule.default,
        changed=bool(original.rule.cases),
        cost=original.cost,
        ordinary=levels(original, fresh, case.guard, original.design.k),
        robust=levels(robust, fresh, case.guard, robust.design.k),
    )
    if any(record["ordinary"][m] < v for m, v in record["robust"].items()):
        raise ValueError("Stricter threshold extended an answer")
    record["assessment"] = levels(original, case.held, case.guard, len(case.held) // 2 + 1)
    return record


def summarize(rows):
    offers = [r for r in rows if "n" in r]
    summary = {
        "n": len(rows),
        "active": sum(r["active"] for r in rows),
        "designs": dict(Counter(str(r["n"]) for r in offers)),
        "nominated": len(offers),
    }
    for label, policy, floor in (
        ("anchor", "conditional", 0),
        ("rule", "conditional", 1),
        ("five_points", "conditional", 501),
        ("fixed", "constant", 1),
    ):
        tally = {}
        for method in ("ordinary", "robust"):
            returns = [r for r in offers if r[method][policy] >= floor]
            valid = [r for r in returns if r["assessment"][policy] >= floor]
            tally[method] = {
                "issued": len(returns),
                "supported": len(valid),
                "unsupported": len(returns) - len(valid),
            }
        for key in ("supported", "unsupported"):
            tally["removed_" + key] = tally["ordinary"][key] - tally["robust"][key]
        summary[label] = tally
    return summary


def study(root):
    by = defaultdict(list)
    for key, case in roster(root):
        by[key].append(evaluate(key, case))
    if {k: len(v) for k, v in by.items()} != SIZES or any(
        len({r["index"] for r in group}) != len(group) for group in by.values()
    ):
        raise ValueError("Wrong or duplicate observations")
    doc = {name: summarize(rows) for name, rows in by.items()}
    doc["three"] = summarize([r for k, cases in by.items() if k != "pipelines" for r in cases])
    return doc, [r for cases in by.values() for r in cases]


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("results"))
    cli.add_argument("--out", type=Path, default=Path("runs/carryover"))
    cli.add_argument("--verify", action="store_true")
    opts = cli.parse_args()
    certificates = {str(n): proof(n) for n in ORDINARY}
    study_doc, rows = study(opts.root)
    folder = opts.out
    cases = folder / "cases.json.gz"
    if opts.verify:
        if json.loads(gzip.decompress(cases.read_bytes())) != rows:
            raise ValueError("Changed replay")
    else:
        folder.mkdir(exist_ok=True, parents=True)
        cases.write_bytes(gzip.compress(json.dumps(rows, sort_keys=True).encode(), mtime=0))
    for stem, doc in (("proof", certificates), ("study", study_doc)):
        path = folder / (stem + ".json")
        if opts.verify:
            if json.loads(path.read_text()) != doc:
                raise ValueError("Changed " + stem)
        else:
            path.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n")
    for k, v in study_doc.items():
        print(k, v["n"], v["rule"])


if __name__ == "__main__":
    main()
