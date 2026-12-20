"""Use the same strict assessment of every action policy and compare grouped trial costs."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import grade_study
import replication_study as rp
from compare_sets import PRIMARY

from kernsight import forecast, grouped, pilot, ranges
from kernsight.minimal import Target
from kernsight.monitor import Stream

SPANS = (1, 2, 4, 8)


def budgets(rows, goal, rank):
    pick = pilot.nominate(rows[:3], goal, rank, rule="separate")
    if not pick.mask:
        return {"complete": pick.executions, **{str(b): pick.executions for b in SPANS}}
    n = ranges.Trial(pick, 26).design.n
    draws = grade_study.schedule(n, rows[:10], rows[10:20], rows[20:])
    # Preserve the available horizon. Unused reserved tickets have no outcomes.
    schedule = {x.token: x for x in draws}
    tickets = list(schedule) + [x.token for x in rows[3:] if x.token not in schedule]
    if len(tickets) != 27 or len(schedule) != n:
        raise ValueError("Unexpected observation counts")
    verdicts = {}
    expected = None
    for b in SPANS:
        trial = grouped.Grouped(pick, tickets[:26], b)
        while trial.next is not None:
            group = trial.next
            trial.add([schedule[t].restrict(group.versions) for t in group.tickets])
        result = trial.result()
        if expected is None:
            expected = result.decision
        if result.decision != expected:
            raise ValueError("Batching changed the mathematical decision")
        verdicts[str(b)] = result.calls
    return {"complete": expected.full_cost, **verdicts}


def choices(spec, data):
    trace, rows, held = data
    st = Stream.from_records(trace)
    t = st.first("combined", "contract", 1.0)
    active = t is not None and t >= spec["change"]
    rank = st.rank(t) if active else (0, 1, 2)
    if active:
        snapshot = forecast.Snapshot(
            *(tuple(tuple(r) for r in x[t - 1 : t + 1]) for x in (st.times, st.expected))
        )
    for local in (True, False):
        target = Target(tuple((1.5 * st.expected[-1]).tolist()), rank[:2], local=local)
        settings = (
            rp.choose(rows, target, rank, snapshot)
            if active
            else dict.fromkeys(rp.NAMES, rp.Selection())
        )
        cost = budgets(rows, target, rank) if active else {}
        outcomes = rp.reference(held, target)
        geo = ranges.Geometry.from_target(target)
        verified = {m: ranges.dense(geo, m, held, 11) >= 0 for m in outcomes if m}
        for name, choice in settings.items():
            m = choice.keep
            status = outcomes[m]
            yield {
                "goal": "local" if local else "job",
                "name": name,
                "index": spec["index"],
                "keys": spec["keys"],
                "active": active,
                "eligible": bool(choice.choice),
                "kept": bool(m),
                "small": status.minimal,
                "supported": bool(m and verified[m]),
                "cost": choice.cost,
                "members": m.bit_count(),
                "overreach": status.feasible and not status.minimal,
                "hit_tie": bool(m and status.valid and status.timely == 10),
                "late": bool(m and status.valid and not status.feasible),
                "subset_unresolved": status.minimal and not verified[m],
                "invalid": bool(m and not status.valid),
                "budget": cost if name == "pilot" else {},
            }


def summarize(rows, base):
    n = len(rows)
    counts = {
        k: sum(r[k] for r in rows)
        for k in (
            "active",
            "eligible",
            "kept",
            "small",
            "supported",
            "cost",
            "overreach",
            "hit_tie",
            "late",
            "subset_unresolved",
            "invalid",
        )
    }
    if n != 336 or counts["kept"] != sum(
        counts[k] for k in ("supported", "overreach", "late", "subset_unresolved", "invalid")
    ):
        raise ValueError("Incomplete trial")
    differences = Counter()
    for x, y in zip(rows, base, strict=True):
        if x["index"] != y["index"] or x["goal"] != y["goal"]:
            raise ValueError("Unpaired policies")
        differences[x["supported"], y["supported"]] += 1
    leave = {}
    for k in sorted({a for x in rows for a in x["keys"]}):
        retained = [
            x["supported"] - y["supported"]
            for x, y in zip(rows, base, strict=True)
            if k not in x["keys"]
        ]
        if len(retained) != 210:
            raise ValueError("Unbalanced ablation")
        leave[k] = sum(retained)
    return {
        "n": n,
        **counts,
        "recovered": differences[True, False],
        "missed": differences[False, True],
        "both": differences[True, True],
        "without": leave,
    }


def study(root, source):
    buckets = {goal: {m: [] for m in rp.NAMES} for goal in ("local", "job")}
    for spec, data in rp.cases(root, source):
        if spec["kind"] in PRIMARY:
            for rec in choices(spec, data):
                buckets[rec["goal"]][rec["name"]].append(rec)
    previous = json.loads((root / "ranges" / (source + ".json")).read_text())
    result = {}
    for goal, policies in buckets.items():
        base = policies["pilot"]
        scores = {m: summarize(rows, base) for m, rows in policies.items()}
        sums = Counter()
        for r in base:
            sums.update(r["budget"])
        for key in ("pilot", "threshold"):
            old = previous["fixed/" + goal + "/" + key]["main"]
            if old["boxes"]["0"]["held"] != scores[key]["supported"]:
                raise ValueError("Different target evidence")
        old = previous["fixed/" + goal + "/pilot"]["main"]
        if old["full"] != sums["complete"] or sums["1"] != old["cost"]:
            raise ValueError("Cost differs from range study")
        result[goal] = {"policies": scores, "grouped": dict(sums)}
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("results"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    path = args.root / "ranges" / "policies.json"
    result = {s: study(args.root, s) for s in rp.SOURCES}
    if args.verify:
        if result != json.loads(path.read_text()):
            raise ValueError("Different outcomes")
    else:
        with path.open("x") as f:
            json.dump(result, f, allow_nan=False, indent=2)
            f.write("\n")
    for s, d in result.items():
        for k, v in d.items():
            print(s, k, {n: q["supported"] for n, q in v["policies"].items()}, v["grouped"])


if __name__ == "__main__":
    main()
