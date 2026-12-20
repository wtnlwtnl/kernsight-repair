"""One preferred 500-bp extension on each archived serial report."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import median

if __package__:
    from . import order_range_study as audit
else:
    import order_range_study as audit

from kernsight import order_range, priority, serial

POINT = 500
CHOICE = priority.Priority(POINT)
METHODS = ("adaptive", "full_fixed", "priority")


def endpoints(r):
    """Verify every endpoint against the original published decision."""
    if not r.get("level"):
        return dict.fromkeys(METHODS, -1)
    t, b = r["t"], r["B"]
    design = serial.design(t, b)
    if (
        not r["valid"]
        or r["minimum"] < design.average
        or design.average != r["k"]
        or r["n"] != design.n
        or r["level"] != 1 + (r["minimum"] >= design.opposite)
    ):
        raise ValueError("Changed nominal approval")
    votes = r["votes"]
    base = order_range.endpoint(votes, order_range.grid(t, b))
    revised = CHOICE.endpoint(t, b, votes)
    fixed_cut = r["extra"]["thresholds"]["full_fixed"]
    support = sum(v >= POINT for v in votes)
    fixed = POINT if fixed_cut and support >= fixed_cut else 0
    expected = max(base, POINT if support >= CHOICE.cutoff(t, b) else 0)
    if (
        base != r["radii"]["adaptive"]
        or fixed != r["extra"]["endpoints"]["full_fixed"]
        or revised != expected
        or revised < fixed
    ):
        raise ValueError("Changed endpoint or lost a fixed-point decision")
    return dict(zip(METHODS, (base, fixed, revised), strict=True))


def summarize(rows, panels):
    observations = [(r, endpoints(r)) for r in rows]
    gains = [r for r, v in observations if v["priority"] > v["adaptive"]]
    counted = {
        "cases": len(rows),
        "confirmed": sum("level" in item for item in rows),
        "issued": sum(bool(r.get("level")) for r in rows),
        "opposite": sum(r.get("level") == 2 for r in rows),
        "widened": [r["id"] for r in gains],
        "above_fixed": [r["id"] for r, v in observations if v["priority"] > v["full_fixed"]],
    }
    for p in panels:
        counted[p] = {
            "widened_supported": [r["id"] for r in gains if audit.kept(r, p, POINT)],
            "widened_unsupported": [r["id"] for r in gains if not audit.kept(r, p, POINT)],
            "old_only": [
                r["id"]
                for r in gains
                if not audit.kept(r, p, POINT) and audit.kept(r, p, r["radii"]["adaptive"])
            ],
        }
    methods = {}
    for m in METHODS:
        approved = [(r, v[m]) for r, v in observations if v[m] >= 0]
        stats = {
            "positive": sum(v > 0 for _, v in approved),
            "through": sum(v >= POINT for _, v in approved),
            "median": median(v for _, v in approved) if approved else None,
            "sum": sum(v for _, v in approved),
        }
        if len(approved) != counted["issued"]:
            raise ValueError("Inconsistent number of nominal decisions")
        for p in panels:
            kept = [v for r, v in approved if audit.kept(r, p, v)]
            stats[p] = {
                "nominal": sum(audit.kept(r, p, 0) for r, _ in approved),
                "exact": len(kept),
                "positive": sum(v > 0 for v in kept),
                "through": sum(v >= POINT and audit.kept(r, p, POINT) for r, v in approved),
            }
        methods[m] = stats
    return {**counted, "methods": methods}


def study(root, cohort):
    archive = json.loads((root / "order-range" / f"{cohort}.json").read_text())
    if archive["cohort"] != cohort:
        raise ValueError("Wrong cohort")
    rows = archive["records"]
    panels = {
        "order-game": ("bsds", "window", "full", "scaled"),
        "serial-images": ("bsds", "large"),
        "serial-packages": ("tests",),
        "gems": ("tests",),
    }[cohort]
    groups = {}
    for name, old in archive["groups"].items():
        data = [r for r in rows if r["group"] == name]
        if len(data) != old["all"]["cases"]:
            raise ValueError("Changed sample")
        groups[name] = {
            "all": summarize(data, panels),
            **{str(n): summarize([r for r in data if r.get("n") == n], panels) for n in (26, 13)},
        }
        for size, new in groups[name].items():
            if any(new[k] != old[size][k] for k in ("cases", "confirmed", "issued", "opposite")):
                raise ValueError("Changed decisions")
            for p in panels:
                prev = old[size]["methods"]["adaptive"][p]
                if new["methods"]["adaptive"][p]["exact"] != prev["exact"]:
                    raise ValueError("Changed old reassessment")
                fixed = old[size]["extra"]["full_fixed"][p]
                if new["methods"]["full_fixed"][p]["through"] != fixed["five"]:
                    raise ValueError("Changed fixed comparison")
    return {
        "cohort": cohort,
        "preferred_bp": POINT,
        "groups": groups,
        "endpoints": [{"id": r["id"], **endpoints(r)} for r in rows],
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/priority"))
    cli.add_argument("--results", type=Path, default=Path("results"))
    cli.add_argument("--cohort", choices=audit.COHORTS, required=True)
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    doc = study(args.results, args.cohort)
    path = args.out / f"{args.cohort}.json"
    if args.verify:
        if json.loads(path.read_text()) != doc:
            raise ValueError("Different priority audit")
    else:
        args.out.mkdir(parents=True, exist_ok=True)
        with path.open("x") as f:
            json.dump(doc, f, indent=2)
            f.write("\n")
    for name, group in doc["groups"].items():
        r = group["all"]
        print(name, r["cases"], r["issued"], r["widened"], r["methods"]["priority"])


if __name__ == "__main__":
    main()
