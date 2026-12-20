"""Audit the width and reassessment of one order-robust rollback rule per trial.

The independent calculation here enumerates masks and uses integer products.
It does not reapply selection after observing the confirmation or assessment.
"""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from fractions import Fraction
from functools import cache
from pathlib import Path
from statistics import median

from kernsight import order_game, order_range, order_rule, range_game, serial

METHODS = ("adaptive", "union", "fixed5", "naive")
COHORTS = ("order-game", "serial-images", "serial-packages", "gems")
AREA = 481 * 321


@cache
def conditions(rule):
    """All literal hit and minimality implications, including redundant ones."""
    if rule.width > 3:
        raise ValueError("The exhaustive audit is for the two- and three-stage panels")
    terms = []
    for mask in range(1 << rule.width):
        a = rule.lookup(mask)
        terms.append((a, mask, True))
        terms.extend((s, mask, False) for s in range(1, a) if s & a == s)
    return tuple(terms)


def independent(plan, row, *, area=AREA):
    """Maximum radius per obligation by rational slack, independently of Panel."""
    if type(area) is not int or area <= 0:
        raise ValueError("Positive area required")
    limits = [Fraction(x) * area / AREA for x in plan.limits]
    total = sum(limits)
    base = sum(row.elapsed[0])

    def ceiling(time, b):
        return (15000 * (b.numerator - b.denominator * time)) // b.numerator

    active = {}
    for a in plan.arms[1:]:
        times = row.elapsed[a]
        elapsed = sum(times)
        job = min((8000 * base - 10000 * elapsed - 1) // base, ceiling(elapsed, total))
        active[a] = [
            min([job] + [ceiling(v, limits[i]) for i, v in enumerate(times) if mask & (1 << i)])
            for mask in range(1 << len(limits))
        ]
    values = []
    for a, m, is_hit in conditions(plan.rule):
        score = active[a][m]
        if not is_hit:
            score = -score - 1
        values.append(max(-1, min(score, 2000)) if row.valid[a] else -1)
    return tuple(values)


def scores(plan, rows, guards, pixels=None):
    """Panel joint endpoints, separate nominal counts, and validity of retained arms."""

    def row(record):
        raw = independent(plan, record, area=AREA if pixels is None else pixels[record.token])
        return raw

    if not rows or any(x is None for x in rows):
        return {"valid": False, "joint": -1, "separate": -1, "k0": 0, "n": len(rows)}, []
    if len(rows) != len({r.token for r in rows}) or any(r.token in plan.tokens for r in rows):
        raise ValueError("A panel reused a ticket")
    matrix = list(map(row, rows))
    joint = list(map(min, matrix))
    by_clause = list(zip(*matrix, strict=True))
    valid = all(guards[a] and all(x.valid[a] for x in rows) for a in plan.rule.outputs)
    mid = len(rows) // 2
    separate = min(sorted(col, reverse=True)[mid] for col in by_clause)
    together = sorted(joint, reverse=True)[mid]
    low = min(sum(v >= 0 for v in col) for col in by_clause)
    if together > separate or (low > mid) != (separate >= 0):
        raise ValueError("Inconsistent majority")
    return {
        "n": len(rows),
        "valid": valid,
        "k0": low,
        "joint": together,
        "separate": separate,
    }, joint


@cache
def spare(t, b):
    """Give each comparison the same timing envelope as the proposed rule."""
    d = serial.design(t, b)
    if b == 1:
        p = order_game.exact(26, 19, 1, strong=d.opposite)
    elif d.average == 11:
        p = order_game.exact(13, 11, b, strong=13)
    elif d.average == 12:
        # Use groups of four or the separate average + shared unanimity, whichever is cheaper.
        p = Fraction(min(76 * ((b + 3) // 4), 15 * b + 64), 8192)
    else:
        p = Fraction(1, 128)
    remaining = order_range.price(t) - p
    if remaining < 0:
        raise ArithmeticError("The nominal comparator exhausted the envelope")
    return remaining


def menus(t, b):
    d = serial.design(t, b)
    rem = spare(t, b)

    def simple(points):
        return next(
            (k for k in range(d.n // 2 + 1, d.n + 1) if points * order_game.single(d.n, k) <= rem),
            None,
        )

    return {"union": simple(2000), "fixed5": simple(1), "naive": d.average}


def enlarged(t):
    return Fraction(1, 20) if t <= 15 else order_range.price(t)


@cache
def extra_cutoffs(t, b):
    d = serial.design(t, b)
    n = d.n
    allowance = enlarged(t)
    remainder = spare(t, b) + allowance - order_range.price(t)

    def least(cost, cap):
        return next((c for c in range(1 + n // 2, n + 1) if cost(c) <= cap), None)

    base = least(lambda c: order_game.single(n, c), allowance)
    if base != (19 if n == 26 else 11):
        raise ArithmeticError("Single-question price changed")

    def width(k):
        prices = Counter({base: 1})
        prices[k] += 2000
        return Fraction(sum(range_game.split_bound(n, prices)), 1 << n)

    positive = next(k for k in range(base, n + 1) if width(k) <= allowance)
    return {
        "full_union": least(lambda c: 2000 * order_game.single(n, c), remainder),
        "full_fixed": least(lambda c: order_game.single(n, c), remainder),
        "only_five": base,
        "joint_zero": base,
        "joint_grid": positive,
    }


def extras(rec):
    cut = extra_cutoffs(rec["t"], rec["B"])
    values = sorted(rec["votes"], reverse=True)

    def at(method):
        k = cut[method]
        return values[k - 1] if k and rec["valid"] else -1

    nominal = bool(rec["level"])
    return {
        "thresholds": cut,
        "endpoints": {
            "full_union": max(0, at("full_union")) if nominal else -1,
            "full_fixed": (500 if at("full_fixed") >= 500 else 0) if nominal else -1,
            "only_five": 500 if at("only_five") >= 500 else -1,
            "joint_grid": max(0, at("joint_grid")) if at("joint_zero") >= 0 else -1,
        },
    }


def extra_comparison(rows, panels):
    out = {}
    for method in ("full_union", "full_fixed", "only_five", "joint_grid"):
        reaches = {r["id"]: r["extra"]["endpoints"][method] for r in rows if "extra" in r}
        base = {r["id"]: r["radii"]["adaptive"] for r in rows if r.get("level")}
        visible = {i for i, v in reaches.items() if v >= 0}
        entry = out[method] = {
            "issued": len(visible),
            "positive": sum(v > 0 for v in reaches.values()),
            "five": sum(v >= 500 for v in reaches.values()),
            "nominal_lost": sorted(base.keys() - visible),
            "nominal_added": sorted(visible - base.keys()),
        }
        for p in panels:

            def at_end(row, p=p, method=method, reaches=reaches):
                r = reaches[row["id"]]
                # The joint-grid alternative requires joint support even at zero.
                field = "joint" if r > 0 or method == "joint_grid" else "separate"
                return all(s["valid"] and s[field] >= r for s in row["held"][p])

            primary = {r["id"] for r in rows if base.get(r["id"], -1) >= 500 and kept(r, p, 500)}
            other = {r["id"] for r in rows if reaches.get(r["id"], -1) >= 500 and kept(r, p, 500)}
            endpoints = {r["id"] for r in rows if r["id"] in visible and at_end(r)}
            entry[p] = {
                "five": len(other),
                "gain_over_adaptive": sorted(other - primary),
                "loss_to_adaptive": sorted(primary - other),
                "exact": len(endpoints),
                "positive": sum(reaches[i] > 0 for i in endpoints),
            }
    return out


def inspect(plan, t, rows, guards, coins, panels, source):
    """Require agreement with the prior issuance and original nominal reassessment."""
    schedule = serial.prepare(plan, t)
    if not schedule:
        if source["issued"]:
            raise ValueError("A structurally impossible rule was issued")
        return {"excluded": "incompatible"}
    decision = order_range.confirm(schedule, t, rows, guards, coins)
    nominal = decision.nominal
    d = nominal.design
    stats, points = scores(schedule, rows, guards)
    if (
        stats["valid"] != nominal.valid
        or stats["k0"] != nominal.minimum
        or tuple(points) != decision.scores
        and all(guards[a] for a in schedule.rule.outputs)
    ):
        raise ValueError("Dense mask verification disagrees with the boundary check")
    if bool(nominal.level) != source["issued"] or (nominal.level == 2) != source["opposite"]:
        raise ValueError("Changed the nominal decision")
    rec = {
        "action": plan.rule.default,
        "n": d.n,
        "B": d.columns,
        "t": t,
        "k": d.average,
        "opposite": d.opposite,
        "minimum": stats["k0"],
        "valid": nominal.valid,
        "level": nominal.level,
        "votes": points,
    }
    rec["extra"] = extras(rec)
    cutoffs = menus(t, d.columns)
    rank = sorted(points, reverse=True)
    radii = {"adaptive": decision.radius_bp}
    for method in ("union", "naive"):
        k = cutoffs[method]
        radii[method] = max(0, rank[k - 1]) if k else 0
    fixed = cutoffs["fixed5"]
    radii["fixed5"] = 500 if fixed and rank[fixed - 1] >= 500 else 0
    # Exhaust all cutoffs independently, including the resolution jumps.
    grid = order_range.grid(t, d.columns)
    direct = max(
        (
            r
            for r in range(1, 2001)
            if sum(x >= r for x in points) >= min(k for step, k in grid if r % step == 0)
        ),
        default=0,
    )
    if nominal.level and direct != decision.radius_bp:
        raise ArithmeticError("Coarse endpoint lost")
    rec["held"] = {}
    if nominal.level:
        rec.update(cutoffs=cutoffs, radii=radii)
    for name, (sides, scale) in panels.items():
        if len(sides) != 2 or len(sides[0]) != len(sides[1]):
            raise ValueError("Need both assessment orders")
        if any(
            a is not None
            and b is not None
            and (a.token != b.token or a.order[0] != 0 or a.order != b.order[::-1])
            for a, b in zip(*sides, strict=True)
        ):
            raise ValueError("Order reversal or ticket changed")
        assessed = [scores(plan, rs, guards, scale)[0] for rs in sides]
        base = all(x["valid"] and x["separate"] >= 0 for x in assessed)
        if base != source[name]:
            raise ValueError(f"Assessment changed on {name}")
        rec["held"][name] = assessed
    return rec


def images(root, initial):
    if initial:
        import order_trial as trial

        path = root / "order-game"
        name = "audit.jsonl.gz"
        stream = trial.stream(path)
    else:
        import serial_images as trial

        path = root / "serial-images"
        name = "decisions.jsonl.gz"
        stream = (a for a, _ in trial.stream(path))
        areas = {token: w * h for token, w, h, _ in trial.images()["images"]}
    with gzip.open(path / name, "rt") as f:
        for item, old in zip(stream, map(json.loads, f), strict=True):
            s = item.spec
            rec = {"id": s["index"], "group": s["group"]}
            if initial:
                if rec["id"] != old["index"]:
                    raise ValueError("Different image ID")
                if item.plans:
                    p = old["policies"]["rule"]
                    src = {"issued": p["issued"]["average"], "opposite": p["issued"]["opposite"]}
                    src.update({panel: x["both"] for panel, x in p["assess"].items()})
                    plan = item.plans["rule"]
                    # Check that the nominal-only design agrees with the first serial price band.
                    report = order_rule.confirm(plan, item.rows, item.guards, item.assignments)
                    if report.level != src["issued"] + src["opposite"]:
                        raise ValueError("Initial decisions changed")
                    panels = {k: (v, None) for k, v in item.assessment.items()}
                    full = item.assessment["full"]
                    panels["scaled"] = (full, {x.token: 768 * 512 for x in full[0]})
                    rec.update(
                        inspect(plan, 8, item.rows, item.guards, item.assignments, panels, src)
                    )
            else:
                if s != old["spec"]:
                    raise ValueError("Different paired image ID")
                p = old["procedures"]["serial"]
                if "serial" in item.plans:
                    plan = item.plans["serial"]
                    obs = item.actions[plan.rule.default]
                    src = {k: p[k] for k in ("issued", "opposite")}
                    src.update({k: p["assessment"][k]["both"] for k in ("bsds", "large")})
                    panels = {
                        "bsds": (obs.panels["bsds"], None),
                        "large": (obs.panels["large"], areas),
                    }
                    rec.update(
                        inspect(plan, p["signal"], obs.rows, obs.guards, obs.choices, panels, src)
                    )
                elif p["issued"]:
                    raise ValueError("Missing paired image plan")
            yield rec


def packages(root):
    import serial_packages as trial

    path = root / "serial-packages"
    stats = json.loads((path / "study.json").read_text())["packages"]
    for case in trial.stream(path, root):
        ref = stats[case.name]
        rec = {"id": case.name, "group": ref["group"]}
        p = ref["plans"].get("serial")
        if p and p["timely"] and case.plan:
            if any(x is None for x in case.rows):
                rec["excluded"] = "interrupted"
            else:
                guards = dict.fromkeys(case.plan.arms, True)
                src = {"issued": p["issued"], "opposite": p["strong"], "tests": all(ref["held"])}
                rec.update(
                    inspect(
                        case.plan,
                        p["alarm"],
                        case.rows,
                        guards,
                        case.choices,
                        {"tests": (case.assessment, None)},
                        src,
                    )
                )
        if bool(rec.get("level")) != bool(p and p["issued"]):
            raise ValueError("Different package decision")
        yield rec


def gems(root):
    import gem_trial as trial

    path = root / "gems"
    stats = json.loads((path / "study.json").read_text())["records"]
    stream = trial.stream(path, root / "language")
    for (i, job, case, _), ref in zip(stream, stats, strict=True):
        if ref["id"] != i or ref["name"] != job[0]["name"] or ref["sham"] != job[1]:
            raise ValueError("Different nested-archive trial")
        if ref["sham"]:
            if case and case.results:
                raise ValueError("Sham with a decision")
            continue
        group = ref["group"]
        rec = {
            "id": ref["name"],
            "group": "popular" if group == "popular" else "bands",
            "stratum": group,
        }
        if case is None:
            rec["excluded"] = ref["excluded"]
        elif "rule" in case.results:
            plan = case.plans["rule"]
            guards = dict.fromkeys(plan.arms, True)
            policy = ref["methods"]["rule"]
            src = {k: policy[k] for k in ("issued", "opposite")}
            src["tests"] = "orders" in policy and all(s["separate"] > 10 for s in policy["orders"])
            held = case.held
            if any(len(rows) != 20 for rows in held):
                # Incomplete assessments count as unsupported in both orders.
                held = [[None] * 20 for _ in range(2)]
            rec.update(
                inspect(
                    plan,
                    case.alarm,
                    case.rows,
                    guards,
                    case.assignments,
                    {"tests": (held, None)},
                    src,
                )
            )
            if policy["radius"] != rec.get("radii", {}).get("adaptive", 0):
                raise ValueError("Different original nested-archive endpoint")
        elif case.failure:
            rec["excluded"] = "interrupted"
        if bool(rec.get("level")) != ref.get("methods", {}).get("rule", {}).get("issued", False):
            raise ValueError("Different nested-archive decision")
        yield rec


def kept(item, panel, r, weak=False):
    key = "separate" if not r or weak else "joint"
    return all(x["valid"] and x[key] >= r for x in item["held"][panel])


def summarize(rows, panels):
    issued = [item for item in rows if item.get("level")]
    counted = {
        "cases": len(rows),
        "confirmed": sum("level" in item for item in rows),
        "issued": len(issued),
        "opposite": sum(r["level"] == 2 for r in issued),
    }
    results = {}
    margins = {}
    for method in METHODS:
        radii = {r["id"]: r["radii"][method] for r in issued}
        margins[method] = radii
        record = {
            "positive": sum(x > 0 for x in radii.values()),
            "median": median(radii.values()) if radii else None,
            "sum": sum(radii.values()),
            "through": {
                str(k): sum(x >= k for x in radii.values()) for k in (100, 500, 1000, 2000)
            },
        }
        for p in panels:

            def selected(panel, threshold=0, at_end=False, weak=False, radii=radii):
                return [
                    r["id"]
                    for r in issued
                    if radii[r["id"]] >= threshold
                    and kept(r, panel, radii[r["id"]] if at_end else threshold, weak)
                ]

            record[p] = {
                "nominal": len(selected(p)),
                "exact": len(selected(p, 0, True)),
                "positive": len(selected(p, 1, True)),
                "positive_separate": len(selected(p, 1, True, True)),
                "through": {str(q): len(selected(p, q)) for q in (100, 500, 1000, 2000)},
            }
        results[method] = record
    contrasts = {}
    for other in METHODS[1:]:
        a = margins["adaptive"]
        b = margins[other]
        gains = {"wider": [i for i in a if a[i] > b[i]], "narrower": [i for i in a if a[i] < b[i]]}
        for p in panels:

            def diff(x, y, p=p):
                return [
                    r["id"]
                    for r in issued
                    if x[r["id"]] >= 500 and kept(r, p, 500) and y[r["id"]] < 500
                ]

            gains[p] = {"five_gain": diff(a, b), "five_loss": diff(b, a)}
        contrasts[other] = gains
    return {
        **counted,
        "methods": results,
        "comparison": contrasts,
        "extra": extra_comparison(rows, panels),
    }


def study(root, cohort):
    if cohort == "gems":
        records = list(gems(root))
        sizes = {"popular": 100, "bands": 60}
        panels = ["tests"]
    elif cohort == "serial-packages":
        records = list(packages(root))
        sizes = {"high": 13, "near": 12}
        panels = ["tests"]
    else:
        first = cohort == "order-game"
        records = list(images(root, first))
        sizes = {"mixed": 120, "forward": 20, "reversed": 20, "sham": 20}
        panels = ["bsds", "window", "full", "scaled"] if first else ["bsds", "large"]
    if Counter(x["group"] for x in records) != sizes or len({x["id"] for x in records}) != len(
        records
    ):
        raise ValueError("Different trial membership")
    summaries = {}
    for name in sizes:
        rows = [r for r in records if r["group"] == name]
        summaries[name] = {
            "all": summarize(rows, panels),
            **{str(n): summarize([r for r in rows if r.get("n") == n], panels) for n in (26, 13)},
        }
    if __package__:
        from . import serial_proof
    else:
        import serial_proof
    maximum = max(serial_proof.fees(serial_proof.burden(), {t: enlarged(t) for t in range(8, 25)}))
    if maximum > Fraction(1, 20):
        raise ValueError("Additional comparator envelope fails")
    return {"cohort": cohort, "groups": summaries, "records": records, "extra_bound": str(maximum)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("runs/order-range"))
    parser.add_argument("--results", type=Path, default=Path("results"))
    parser.add_argument("--cohort", choices=COHORTS, required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    value = study(args.results, args.cohort)
    path = args.out / (args.cohort + ".json")
    if args.verify:
        if json.loads(path.read_text()) != value:
            raise ValueError("Different range audit")
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x") as f:
            json.dump(value, f, indent=2)
            f.write("\n")
    for k, group in value["groups"].items():
        info = group["all"]
        print(k, info["cases"], info["issued"], info["methods"]["adaptive"])


if __name__ == "__main__":
    main()
