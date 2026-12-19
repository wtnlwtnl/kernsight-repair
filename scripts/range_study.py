"""Post-alarm minimality over nested sets of targets. Rebuild from immutable block records."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import defaultdict
from pathlib import Path

import brotli_trial as native
import grade_study as gs
import pilot_study as ps
import replication_study as rep

from kernsight import forecast, grades, optimality, pilot, resources
from kernsight import ranges as rg
from kernsight.monitor import Stream

SOURCES = ("discovery", "original", "one", "pipelines", "brotli")
ARM_COUNTS = {"discovery": 504, "original": 448, "one": 448, "pipelines": 360, "brotli": 420}
FREE = ("point", "two-sides", "conditions")


def levels(geo, mask, rows):
    records = [geo.votes(r, mask) for r in rows]
    vals, intervals = zip(*records, strict=True)
    return vals, intervals, all(r.valid[mask] for r in rows)


def summarize_votes(vals, k):
    return [rg.kth(col, k) for col in zip(*vals, strict=True)]


def compare(pick, rows, available):
    """Run on fresh blocks only. No held-out requests, late checks or fault labels here."""
    if not pick.mask:
        return {"nominee": 0, "cost": pick.executions, "full": pick.executions}
    trial = rg.Trial(pick, available)
    n, k = trial.design.n, trial.design.k
    if (
        len(rows) != n
        or len({r.token for r in rows}) != n
        or pick.tokens.intersection(r.token for r in rows)
    ):
        raise ValueError("Incomplete confirmation or overlap")
    requested = []
    for row in rows:
        if not trial.needed:
            break
        requested.append(tuple(trial.arms.index(a) for a in trial.needed[1:]))
        trial.add(row.restrict(trial.needed))
    outcome = trial.result()
    point = grades.decide(pick, rows, available)
    if (
        outcome.confirmed != point.eligible
        or outcome.full_cost > 80
        or outcome.cost > outcome.full_cost
    ):
        raise ValueError("Target change altered pointwise retention or exceeded the budget")
    geo = trial.geometry
    v, b, valid = levels(geo, pick.mask, rows)
    m = len(v[0])
    veto = [not row.valid[pick.mask] for row in rows]
    certificate = pick.executions + optimality.certificate(v, k, veto)
    forced = optimality.compulsory(v, k, veto)
    binary = [tuple(min(0, val) for val in ballot) for ballot in v]
    minimal_point = optimality.compulsory(binary, k, veto, last=0)
    binary_cost = pick.executions + sum(len(cell) + 1 for cell in minimal_point if cell)
    if any(
        not set(s) <= set(t) for s, t in zip(minimal_point, forced, strict=True)
    ) or not 0 <= outcome.cost - binary_cost <= (m - 1) * (n - k):
        raise ValueError("Range omitted information necessary for its anchor")
    if (
        tuple(requested + [()] * (n - len(requested))) != forced
        or certificate > outcome.cost
        or pick.executions + sum(len(cell) + 1 for cell in forced if cell) != outcome.cost
    ):
        raise ValueError("Scheduled arms differ from the mandatory observations")

    def score(required, matched=False):
        return rg.level(v, required, matched) if valid else -1

    result = score(k)
    if outcome.level != result:
        raise ValueError("Skipping observations altered the reported level")
    for block, ballot in zip(rows, v, strict=True):
        if tuple(x >= 0 for x in ballot) != block.witness(pick.mask, pick.target, "separate"):
            raise ValueError("Point target changed")
    data = {
        "nominee": pick.mask,
        "n": n,
        "k": k,
        "cost": outcome.cost,
        "full": outcome.full_cost,
        "point_cost": point.executions,
        "certificate": certificate,
        "binary_cost": binary_cost,
        "valid": valid,
        "levels": summarize_votes(v, k),
        "scope": result,
        "matched": score(k, True),
        "six": score(rg.threshold(n, 6)),
        "grid": score(rg.threshold(n, rg.LAST + 1)),
    }
    for name, mult in zip(FREE, (1, min(m, 2), m), strict=True):
        bounds = rg.free(b, rg.threshold(n, mult)) if valid else None
        data[name] = list(bounds) if bounds is not None else []
    if (result >= 0) != bool(data["point"] and data["point"][0] <= 2000 <= data["point"][1]):
        raise ValueError("Free post-hoc interval disagrees with fixed target at its own cutoff")
    return data


def evaluate(pick, rows, available, held, guard):
    if (
        len(held) != 20
        or len({a.token for a in held}) != 20
        or {a.token for a in held}.intersection({a.token for a in rows} | pick.tokens)
    ):
        raise ValueError("Expected 20 unused blocks")
    data = compare(pick, rows, available)
    m = pick.mask
    if not m:
        return data
    geo = rg.Geometry.from_target(pick.target)
    v, b, valid = levels(geo, m, held)
    for block, ballot in zip(held, v, strict=True):
        if tuple(x >= 0 for x in ballot) != block.witness(m, pick.target, "separate"):
            raise ValueError("Different assessment predicate")
    data.update(
        compatible=guard[m],
        held_valid=valid,
        guarded_subsets=all(guard[i] for i in pilot.subsets(m) if i != m),
        consistent=[guard[j] and all(x.valid[j] for x in held) for j in pilot.subsets(m)],
    )
    for k in (10, 11, 17):
        data[f"votes{k}"] = summarize_votes(v, k)
        data[f"scope{k}"] = min(data[f"votes{k}"]) if valid else -1
        data[f"joint{k}"] = rg.level(v, k, True) if valid else -1
    answer = rg.free(b, 11) if valid else None
    data["interval"] = list(answer) if answer is not None else []
    return data


def evaluate_one(info, screen, rank, goal, available, make, held, guard):
    pick = pilot.nominate(screen[:3], goal, rank, rule="separate")
    sample = make(grades.Trial(pick, available).design.n) if pick.mask else []
    return {**info, **evaluate(pick, sample, available, held, guard)}


def abstain(info):
    return {**info, "nominee": 0, "cost": 0, "full": 0}


def releases(root, source):
    cutoff = json.loads((root / "monitors/calibration.json").read_text())["cutoffs"]["95"][
        "combined"
    ]["cusum"]
    for spec, (trace, rows, held) in rep.cases(root, source):
        if len({r.token for r in rows + held}) != 50:
            raise ValueError("Invalid mixed observations")
        stream = Stream.from_records(trace)
        for clock, t in [
            ("fixed", stream.first("combined", "contract", 1)),
            ("cusum", stream.first("combined", "cusum", cutoff)),
        ]:
            active = t is not None and t >= spec["change"]
            if active:
                rank = stream.rank(t)
                shot = forecast.Snapshot(
                    *(
                        tuple(tuple(z) for z in x[t - 1 : t + 1])
                        for x in (stream.times, stream.expected)
                    )
                )
            for contract in ("local", "job"):
                local = contract == "local"
                for policy in ("pilot", "threshold"):
                    info = {
                        "index": spec["index"],
                        "primary": spec["kind"] in ps.PRIMARY,
                        "kind": spec["kind"],
                        "policy": policy,
                        "clock": clock,
                        "target": contract,
                        "active": active,
                    }
                    if not active:
                        yield abstain(info)
                        continue
                    target = ps.mi.Target(tuple(1.5 * stream.expected[t]), rank[:2], local=local)
                    if policy == "pilot":
                        pick = pilot.nominate(rows[:3], target, rank, rule="separate")
                        available = 26
                        draw = (
                            gs.schedule(
                                grades.Trial(pick, available).design.n,
                                rows[:10],
                                rows[10:20],
                                rows[20:],
                            )
                            if pick.mask
                            else []
                        )
                    else:
                        pick = forecast.direct_choice(
                            shot.direct("threshold", rank, local), target, rank
                        )
                        available = 30
                        draw = rows[-grades.Trial(pick, available).design.n :]
                    yield {
                        **info,
                        **evaluate(pick, draw, available, held, dict.fromkeys(range(7), True)),
                    }


def linked(root):
    with gzip.open(root / "pipelines/pipelines.jsonl.gz", "rt") as f:
        for spec, line in zip(ps.linked.schedule(), f, strict=True):
            trace, batches, guards = ps.linked.decode(json.loads(line), spec)
            _, enabled, goal = ps.linked.setup(spec, trace)
            info = {
                "index": spec["index"],
                "primary": spec["rep"] < 4,
                "kind": spec["family"],
                "clock": "fixed",
                "target": "job",
                "policy": "pilot",
                "active": enabled,
            }
            if not enabled:
                yield abstain(info)
                continue
            a, b, held = ([ps.block(x) for x in batch] for batch in batches)
            if len({x.token for x in a + b + held}) != 40:
                raise ValueError("Overlapping linked requests")
            yield evaluate_one(
                info,
                a,
                (0, 1),
                goal,
                17,
                lambda n, a=a, b=b: gs.schedule(n, a, [], b),
                held,
                guards,
            )


def encoder(root):
    for _, spec, (enabled, limit, _, rows, held, checks) in native.stream(root / "brotli"):
        info = {
            "index": spec["index"],
            "primary": not spec["sham"],
            "kind": str(spec["interval"]),
            "target": "bytes",
            "clock": "fixed",
            "policy": "pilot",
            "active": enabled,
        }
        if not enabled:
            yield abstain(info)
            continue
        guard = {m: all(x.valid[m] for x in checks) for m in range(7)}
        yield evaluate_one(
            info,
            rows,
            native.RANK,
            resources.EncodingTarget(limit),
            26,
            lambda n, rows=rows: rows[3 : 3 + n],
            held,
            guard,
        )


def covers(a, b):
    return bool(b and b[0] <= a[0] and b[1] >= a[1])


def changed(rows, q):
    # At the easiest endpoint an output-valid subset with <10 misses
    # has a strict majority of hits. Use only actions supported at the anchor.
    src = [x for x in rows if x["scope11"] >= 0]
    counts = defaultdict(int)
    counts["attested_at_anchor"] = len(src)
    for x in src:
        smaller = any(
            yes and v < q for yes, v in zip(x["consistent"][1:], x["votes10"][1:], strict=True)
        )
        late = x["votes10"][0] < q
        ran = x["scope"] >= q
        counts["proper_pass"] += smaller
        counts["full_miss"] += late
        counts["both"] += smaller and late
        counts["no_majority_reversal"] += not smaller and not late and x["scope11"] < q
        counts["claimed_despite"] += ran and (smaller or late)
        counts["unclaimed_despite_support"] += not ran and x["scope11"] >= q
    return dict(counts)


def tally(rows):
    selected = [x for x in rows if x["nominee"]]
    actions = [x for x in selected if x["compatible"] and x["scope"] >= 0]
    result = {
        "n": len(rows),
        "active": sum(x["active"] for x in rows),
        "chosen": len(selected),
        "control_veto": sum(not x["compatible"] and x["scope"] >= 0 for x in selected),
        "cost": sum(x["cost"] for x in rows),
        "full": sum(x["full"] for x in rows),
        "binary_cost": sum(x.get("binary_cost", x["cost"]) for x in rows),
        "richer_costs_more": sum(x["binary_cost"] < x["cost"] for x in selected),
        "certificate": sum(x.get("certificate", x["cost"]) for x in rows),
        "point_cost": sum(x.get("point_cost", x["cost"]) for x in rows),
        "returned": len(actions),
        "uncertain_subset": sum(not x["guarded_subsets"] for x in actions),
        "exact_supported": sum(x["scope11"] >= x["scope"] for x in actions),
        "exact_strong": sum(x["scope17"] >= x["scope"] for x in actions),
        "free": {},
        "boxes": {},
    }
    for key in FREE:
        a = [x for x in selected if x[key] and x["compatible"]]
        result["free"][key] = {
            "nonempty": len(a),
            "contains_anchor": sum(x[key][0] <= 2000 <= x[key][1] for x in a),
            "contained_on_held": sum(covers(x[key], x["interval"]) for x in a),
            "sum_grid_points": sum(x[key][1] - x[key][0] + 1 for x in a),
        }
    for q in rg.REPORT:
        has = [x for x in actions if x["scope"] >= q]
        joint = [x for x in actions if x["matched"] >= q]
        failed = [x for x in actions if x["scope"] < q]
        failure = [x for x in has if x["scope11"] < q]
        result["boxes"][str(q)] = {
            "switch": changed(actions, q),
            "claimed": len(has),
            "held": sum(x["scope11"] >= q for x in has),
            "strong": sum(x["scope17"] >= q for x in has),
            "matched": len(joint),
            "held_matched": sum(x["joint11"] >= q for x in joint),
            "correct_six": sum(x["six"] >= q for x in actions),
            "correct_grid": sum(x["grid"] >= q for x in actions),
            "lost_nominee": sum(x["levels"][0] < q for x in failed),
            "lost_subset": sum(min(x["levels"][1:], default=rg.LAST) < q for x in failed),
            "lost_both": sum(
                x["levels"][0] < q and min(x["levels"][1:], default=rg.LAST) < q for x in failed
            ),
            "held_miss_nominee": sum(x["votes11"][0] < q or not x["held_valid"] for x in failure),
            "held_miss_subset": sum(min(x["votes11"][1:], default=rg.LAST) < q for x in failure),
            "held_possible": sum(x["scope11"] >= q for x in actions),
        }
    return result


def summarize(rows, source):
    result = {}
    by = defaultdict(list)
    for r in rows:
        by["/".join([r["clock"], r["target"], r["policy"]])].append(r)
    if len(by) != (8 if source in rep.SOURCES else 1):
        raise ValueError("Incorrect outcome groups")
    for group, part in by.items():
        if len(part) != ARM_COUNTS[source] or len({x["index"] for x in part}) != len(part):
            raise ValueError("Wrong number of episodes")
        main = [x for x in part if x["primary"]]
        result[group] = {
            "main": tally(main),
            "controls": tally([x for x in part if not x["primary"]]),
            "by_size": {
                str(i): tally([x for x in main if x["nominee"].bit_count() == i]) for i in (1, 2)
            },
        }
        doc = result[group]["main"]
        if sum(p["returned"] for p in result[group]["by_size"].values()) != doc["returned"]:
            raise ValueError("Size mismatch")
        if any(
            value["claimed"] + value["lost_nominee"] + value["lost_subset"] - value["lost_both"]
            != doc["returned"]
            for value in doc["boxes"].values()
        ):
            raise ValueError("Incomplete accounting of the two endpoints")
    return result


def run(root, source):
    if source in rep.SOURCES:
        results = list(releases(root, source))
    else:
        results = list((linked if source == "pipelines" else encoder)(root))
    doc = summarize(results, source)
    for name, part in sorted(doc.items()):
        row = part["main"]
        print(
            source,
            name,
            row["returned"],
            row["cost"],
            row["full"],
            [(r["claimed"], r["held"]) for r in row["boxes"].values()],
            row["exact_supported"],
        )
    return results, doc


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("runs"))
    cli.add_argument("--source", choices=SOURCES, required=True)
    cli.add_argument("--out", type=Path)
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    rows, doc = run(args.root, args.source)
    out = args.out or args.root / "ranges"
    summary = out / (args.source + ".json")
    detail = out / (args.source + ".json.gz")
    if args.verify:
        with gzip.open(detail, "rt") as f:
            if json.loads(summary.read_text()) != doc or json.load(f) != rows:
                raise ValueError("Incorrect range or cost reconstruction")
    else:
        out.mkdir(exist_ok=True, parents=True)
        with summary.open("x") as fp:
            json.dump(doc, fp, allow_nan=False, indent=2)
            fp.write("\n")
        with gzip.open(detail, "xt") as f:
            json.dump(rows, f, separators=(",", ":"), allow_nan=False)


if __name__ == "__main__":
    main()
