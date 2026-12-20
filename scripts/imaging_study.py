"""Assess linked and independent native image pipelines under exact and bounded output changes."""

from __future__ import annotations

import argparse
import gzip
import json
import statistics as st
from collections import Counter
from pathlib import Path

import deadline_study as ds
import imaging_trial as capture
import policy_study as controls
import structure_study as structure

from kernsight import deadline_trial as sparse
from kernsight import policy_controls as pc


def analyze(s, chart, decision, held, guard, t):
    limits = tuple(map(float, 1.5 * chart.expected[0]))
    active = t is not None and t >= s["change"]
    rank = chart.rank(t) if active else ()
    case = controls.Case(s, s["group"], active, limits, rank, decision, guard, held)
    info = ds._matched(s, s["group"], active, limits, rank, decision, guard, held)
    policy = controls.comparison(case, True)
    controls.compare_prior(policy, info)
    check = structure.inspect(case)
    if info.get("level") != check.get("level"):
        raise ValueError("Structural and numerical verdicts differ")
    costs = [info.get("cost", 0)] * 2
    if active:
        info["rank"] = list(rank)
        plan = capture.deadlines.plan(decision[:3], case.target, rank)
        if plan:
            for j, anchor in enumerate((True, False)):
                trial = sparse.Trial(plan, anchor_only=anchor)
                for block in decision[3 : 3 + plan.design.n]:
                    if not trial.needed:
                        break
                    trial.add(block.restrict(trial.needed))
                verdict = trial.result(guard)
                if verdict.level != (min(0, info["level"]) if anchor else info["level"]):
                    raise ValueError("Different verdict with pruning")
                costs[j] = verdict.cost
            if not 0 <= costs[1] - costs[0] <= (6 if plan.rule.default.bit_count() == 2 else 0):
                raise ValueError("Wrong sparse bound")
    return {"decision": info, "alternatives": policy, "structure": check, "cost": costs}


def examine(s, records):
    chart, decision, held, guards, invalid, maximum = records
    t = chart.first("combined", "contract", 1)
    marker = s["change"] + 1
    result = analyze(s, chart, decision, held, guards, t)
    marked = result if t == marker else analyze(s, chart, decision, held, guards, marker)
    target = ds.minimal.Target(tuple(map(float, 1.5 * chart.expected[0])), (0, 1))
    full = pc.Counts(held, target, tuple(range(1, 8)))
    available = [[a for a in range(1, 8) if guards[a] and full.passes(a, j, 51)] for j in range(8)]
    possible = all(any(a.bit_count() <= 2 for a in acts) for acts in available)
    stages = []
    for j, op in enumerate(s["ops"]):
        edit = 1 << j
        previous = edit if s["installed"] & edit else 0
        current = previous ^ edit
        stages.append(
            {
                "name": capture.rt.TARGETS[op],
                "failures": sum(not b.valid[edit] for b in held),
                "guard": guards[edit],
                "optimized_over_base": st.median(
                    b.elapsed[current][j] / b.elapsed[previous][j] for b in held
                ),
            }
        )
    return {
        **s,
        "invalid": invalid,
        "max_error": maximum,
        "guard_losses": sum(not v for v in guards.values()),
        "alarm": t,
        "early": t is not None and t < s["change"],
        "silent": t is None,
        "timely": result["decision"]["active"],
        "possible": possible,
        "available": available,
        "anchor_options": available[-1],
        "possible_anchor": any(a.bit_count() <= 2 for a in available[-1]),
        "possible_job": any(a.bit_count() <= 2 for a in available[0]),
        "regular": result,
        "marked": marked,
        "stages": stages,
    }


def report(acts):
    verdicts = ds.summary([x["decision"] for x in acts])
    comparisons = controls.summarize([x["alternatives"] for x in acts], True)
    audited = structure.summarize([x["structure"] for x in acts])
    verdicts["policies"] = comparisons["policies"]
    verdicts["shape"] = audited
    verdicts["pruned"] = [sum(x["cost"][i] for x in acts) for i in (0, 1)]
    for key in ("fixed", "boundary"):
        c = verdicts["policies"][key]["budget"]
        field = "constant" if key == "fixed" else "all"
        if [c["report"], c["supported"]] != verdicts["claims"][field] or c["calls"] != verdicts[
            "executions"
        ]:
            raise ValueError("Missing or inconsistent comparison")
    if verdicts["claims"]["all"][1] != audited["supported"]:
        raise ValueError("Support mismatch")
    return verdicts


def by_stage(rows):
    doc = {}
    for op in capture.rt.TARGETS:
        points = [u for r in rows for u in r["stages"] if u["name"] == op]
        if not points:
            continue
        doc[op] = {
            "n": len(points),
            "ratio": st.median(p["optimized_over_base"] for p in points),
            "damaged": sum(p["failures"] > 0 for p in points),
            "bad_checks": sum(not p["guard"] for p in points),
            "invalid": sum(p["failures"] for p in points),
        }
    return doc


def supported(row, policy):
    choice = row["regular"]["alternatives"].get("alternatives", {}).get(policy, {})
    return bool(choice.get("mapping") and choice["budget"]["report"] and choice["supported"])


def omit(rows):
    result = {}
    for op, name in enumerate(capture.rt.TARGETS):
        rest = [r for r in rows if op not in r["ops"]]
        result[name] = {
            "n": len(rest),
            **{
                key: sum(supported(r, key) for r in rest) for key in ("fixed", "switch", "boundary")
            },
        }
    return result


def summarize(rows):
    return {
        "n": len(rows),
        "first": sum(r["first"] == r["mode"] for r in rows),
        **{
            key: sum(r[key] for r in rows)
            for key in (
                "timely",
                "silent",
                "early",
                "possible",
                "possible_anchor",
                "possible_job",
                "guard_losses",
            )
        },
        "failed": {
            key: sum(r["invalid"][key] for r in rows) for key in ("decision", "held", "check")
        },
        "maximum": dict(Counter(str(max(r["max_error"])) for r in rows)),
        "by_stage": by_stage(rows),
        "regular": report([r["regular"] for r in rows]),
        "marked": report([r["marked"] for r in rows]),
        "omit": omit(rows),
    }


def compare_modes(rows):
    matched = {
        k: {r["index"]: r for r in rows if r["mode"] == k and r["group"] == "mixed"}
        for k in capture.MODES
    }
    a, b = (matched[m] for m in capture.MODES)
    if set(a) != set(b) or len(a) != 120:
        raise ValueError("Unmatched input settings")
    counts = Counter((supported(a[i], "boundary"), supported(b[i], "boundary")) for i in a)
    return {
        "linked_only": counts[True, False],
        "separate_only": counts[False, True],
        "both": counts[True, True],
        "neither": counts[False, False],
    }


def run(out, verify):
    result = {}
    all_rows = []
    for tolerance in (0, 1):
        rows = [examine(s, data) for s, data in capture.stream(out, tolerance)]
        if len(rows) != 360:
            raise ValueError("Incomplete trial")
        all_rows.extend(dict(r, tolerance=tolerance) for r in rows)
        summaries = {}
        for mode in capture.MODES:
            summaries[mode] = {}
            for group in capture.GROUPS:
                selected = [r for r in rows if (r["mode"], r["group"]) == (mode, group)]
                doc = summarize(selected)
                summaries[mode][group] = doc
                print(
                    tolerance,
                    mode,
                    group,
                    doc["n"],
                    doc["timely"],
                    doc["regular"]["claims"]["all"],
                    doc["regular"]["claims"]["constant"],
                    flush=True,
                )
        result[str(tolerance)] = {**summaries, "paired": compare_modes(rows)}
    result = json.loads(json.dumps(result, allow_nan=False))
    raw = json.dumps(all_rows, separators=(",", ":"), allow_nan=False).encode()
    detail = out / "decisions.json.gz"
    archive = out / "study.json"
    if verify:
        with gzip.open(detail, "rb") as f:
            if json.load(f) != json.loads(raw) or json.loads(archive.read_text()) != result:
                raise ValueError("Image study differs")
    else:
        if archive.exists() or detail.exists():
            raise FileExistsError("Choose an empty output for analysis")
        archive.write_text(json.dumps(result, indent=2) + "\n")
        detail.write_bytes(gzip.compress(raw, mtime=0))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/imaging"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    run(args.out, args.verify)
