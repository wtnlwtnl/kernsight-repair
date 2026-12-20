"""Selection of reports at a batch error target from five fixed order panels.

Retain every mixed setting even if a method does not supply a rule.
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import neutral_images
import order_range_study as widths
import serial_images

from kernsight import batch


def streams(root, repeat):
    source = neutral_images if repeat else serial_images
    folder = root / ("neutral-images" if repeat else "serial-images")
    areas = {name: w * h for name, w, h, _ in serial_images.images()["images"]}
    with gzip.open(folder / "decisions.jsonl.gz", "rt") as decisions:
        for (item, _), prev in zip(source.stream(folder), map(json.loads, decisions), strict=True):
            s = item.spec
            if s != prev["spec"]:
                raise ValueError("Wrong setting")
            if s["group"] != "mixed":
                continue
            for key in ("binary", "revised") if repeat else ("serial",):
                p = prev["procedures"][key]
                if p["timely"] != (p["signal"] is not None and p["signal"] > s["m"]):
                    raise ValueError("Wrong deployment filter")
                record = {"id": s["index"], "timely": p["timely"]}
                if key in item.plans:
                    if not p["timely"]:
                        raise ValueError("An intervention without a timely alarm")
                    plan = item.plans[key]
                    obs = item.actions[plan.rule.default]
                    prior = {a: p[a] for a in ("issued", "opposite")}
                    prior.update({a: p["assessment"][a]["both"] for a in ("bsds", "large")})
                    panels = {
                        "bsds": (obs.panels["bsds"], None),
                        "large": (obs.panels["large"], areas),
                    }
                    checked = widths.inspect(
                        plan, p["signal"], obs.rows, obs.guards, obs.choices, panels, prior
                    )
                    if "votes" in checked:
                        record.update(
                            {a: checked[a] for a in ("valid", "level", "held", "n", "votes")}
                        )
                    else:
                        record.update(checked)
                elif p["issued"]:
                    raise ValueError("Report without an intervention")
                yield (s["load"] + "/" + key if repeat else "previous"), record


def supported(item, name, radius, field):
    checks = item["held"][name]
    n = 200 if name == "bsds" else 100
    if len(checks) != 2 or any(m["n"] != n for m in checks):
        raise ValueError("Incomplete evaluation of the two held orders")
    return all(m["valid"] and m[field] >= radius for m in checks)


def score(roster, selected, field):
    exact = {name: [] for name in ("bsds", "large", "both")}
    at_five = {name: [] for name in exact}
    for v, r in zip(roster, selected, strict=True):
        if r < 0:
            continue
        for d, threshold in ((exact, r), (at_five, 500)):
            if r < threshold:
                continue
            a, b = (supported(v, p, threshold, field) for p in ("bsds", "large"))
            for name, keep in zip(d, (a, b, a and b), strict=True):
                if keep:
                    d[name].append(v["id"])
    totals = {
        "issued": sum(x >= 0 for x in selected),
        "positive": sum(x > 0 for x in selected),
        "five": sum(x >= 500 for x in selected),
        "radius_sum": sum(max(0, x) for x in selected),
        "exact": {name: len(xs) for name, xs in exact.items()},
        "at_five": {name: len(xs) for name, xs in at_five.items()},
    }
    return {
        "totals": totals,
        "supported": exact,
        "supported_five": at_five,
        "selected": list(selected),
    }


def analyze(roster):
    ids = [i["id"] for i in roster]
    if len(roster) != 120 or len(set(ids)) != 120:
        raise ValueError("All 120 mixed trials must stay in the roster")
    out = {
        "ids": ids,
        "timely": sum(r["timely"] for r in roster),
        "nominated": sum("n" in r for r in roster),
        "eligible": sum(bool(r.get("valid")) for r in roster),
        "nominal": score(roster, [0 if r.get("level") else -1 for r in roster], "separate"),
    }
    for levels in (1, 2001):
        frontiers = []
        for item in roster:
            if not item.get("valid"):
                frontiers.append([])
                continue
            if len(item["votes"]) != item["n"] or not item["timely"]:
                raise ValueError("Incomplete confirmation")
            frontiers.append(sorted((min(levels - 1, x) for x in item["votes"]), reverse=True))
        c = {}
        for method in batch.METHODS:
            endpoints = batch.select(frontiers, model="serial", levels=levels, method=method)
            # Recompute all possible return counts using an unsorted roster.
            possible = {}
            for n in sorted({len(v) for v in frontiers if v}):
                need = batch.table(len(roster), n, "serial", levels, method)
                possible[n] = [
                    next((k for k, r in enumerate(need) if r <= s), n + 1)
                    for s in range(len(roster) + 1)
                ]
            for s in range(len(roster), -1, -1):
                targets = [(v + [-1])[possible[len(v)][s] - 1] if v else -1 for v in frontiers]
                if sum(x >= 0 for x in targets) >= s:
                    if endpoints != targets:
                        raise ArithmeticError("Distinct step-up interpretations")
                    break
            c[method] = score(roster, endpoints, "joint")
        if any(
            v < w for v, w in zip(c["filled"]["selected"], c["spread"]["selected"], strict=True)
        ):
            raise ArithmeticError("A fill discarded an offer")
        out[str(levels)] = c
    return out


def run(root, out, verify):
    datasets = {}
    for repeat in (False, True):
        for name, r in streams(root, repeat):
            datasets.setdefault(name, []).append(r)
    if len(datasets) != 5:
        raise ValueError("Incomplete set of panels")
    result = {name: analyze(sorted(x, key=lambda a: a["id"])) for name, x in datasets.items()}
    for name, g in result.items():
        print(name, "prior", g["nominal"]["totals"]["issued"])
        for levels in ("1", "2001"):

            def counts(m, g=g, levels=levels):
                t = g[levels][m]["totals"]
                return t["issued"], t["positive"], t["five"], t["exact"]["bsds"], t["exact"]["both"]

            print(levels, [counts(m) for m in batch.METHODS])
    path = out / "images.json"
    if verify:
        if result != json.loads(path.read_text()):
            raise ValueError("The archived batch decisions changed")
    else:
        out.mkdir(exist_ok=True, parents=True)
        with path.open("x") as f:
            json.dump(result, f, indent=2, allow_nan=False)
            f.write("\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--results", type=Path, default=Path("results"))
    p.add_argument("--out", type=Path, default=Path("results/batch"))
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    run(args.results, args.out, args.verify)
