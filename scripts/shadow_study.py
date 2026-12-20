"""Audit every first alarm through a pilot, a fixed rule and independent assessment."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from dataclasses import replace
from fractions import Fraction
from pathlib import Path
from statistics import median

import alarm_rules
import otava_study
import rank_study
import shadow_trial as trial

from kernsight import deadlines, grades, jobs, minimal, monitor
from kernsight import policy_controls as pc
from kernsight import shadow as s

READ_ONE = ("two", "three", "rank", "bayes", "two_full")
READ_PAIR = (*s.METHODS, "paired_rank")
STRATEGIES = (*READ_ONE, *READ_PAIR)
REPORTS = ("anchor", "fixed", "switch", "boundary")
PRIMARY = "coupled"
GUARDS = dict.fromkeys(range(7), True)


def no_assignment(prefix, d=8):
    """Fair reorientation risk if slot readings are fixed across *all* assignments."""
    q = [1] + [0] * (d - 1)
    total = 1
    for possible in prefix:
        if type(possible) is not bool:
            raise ValueError("Unknown orientation")
        if possible:
            q = [sum(q), *q[:-1]]
            total *= 2
        else:
            q = [sum(q)] + [0] * (d - 1)
    return Fraction(total - sum(q), total)


def timings(blocks, arms):
    return sum(sum(row.elapsed[a]) for row in blocks for a in arms)


def confirm(first, held, order, limits, method, t):
    if len(first) != 32 or len(held) != 20 or len({b.token for b in first + held}) != 52:
        raise ValueError("Need a complete table with disjoint tickets")
    target = minimal.Target(limits, order[:2])
    probe = first[:3]
    cost_ns = timings(probe, tuple(range(7)))
    choice = deadlines.plan(probe, target, order)
    if choice is None:
        return {"choice": 0, "decision": 21, "decision_ns": cost_ns}
    width = choice.rule.default.bit_count()
    if method in READ_ONE:
        design = (
            grades.best((80 - 21) // len(choice.arms)) if method == "two_full" else choice.design
        )
    else:
        schedule = PRIMARY if method == "paired_rank" else method
        design = s.designs(schedule, t)[width - 1]
    fixed = replace(choice, design=design)
    alternatives = pc.proposals(probe, target, order, allow_open=False)
    new = [b.restrict(fixed.arms) for b in first[3 : 3 + design.n]]
    result = fixed.confirm(new, GUARDS)
    issued = alarm_rules.verdicts(fixed, new, alternatives, target, GUARDS, design.k)
    if (
        (result.level >= 0) != issued["anchor"]
        or (result.level > 0) != issued["boundary"]
        or result.cost != 21 + len(fixed.arms) * design.n
        or result.cost > 80
    ):
        raise ValueError("Incorrect nominal test or charge")
    # Only the already issued claims can score. Never use assessment to
    # extend a range, improve a recommendation or make a second proposal.
    held = [r.restrict(fixed.arms) for r in held]
    support = alarm_rules.verdicts(fixed, held, alternatives, target, GUARDS, 11)
    box = result.level > 0 and deadlines.Panel(fixed, held, GUARDS).complete(11, result.level - 1)
    if box and not support["boundary"]:
        raise ValueError("Implied nominal check failed")
    return {
        "choice": fixed.rule.default,
        "cases": [list(label) for label in fixed.rule.cases],
        "n": design.n,
        "k": design.k,
        "decision": result.cost,
        "decision_ns": cost_ns + timings(new, fixed.arms),
        "level": result.level,
        "issued": issued,
        "held": support,
        "range_supported": box,
    }


def starts(history, votes):
    times = rank_study.first_signals(history)
    times["bayes"] = otava_study.posterior(history.times / history.expected)
    times["two_full"] = times["two"]
    out = {key: None if times[key] is None else times[key] - trial.WARM + 1 for key in READ_ONE}
    stream = s.Watch()
    for v in votes:
        stream.add(v)
    for method in READ_PAIR:
        which = {"fast": 2, "bet": "bet", "split": 9}.get(method, 8)
        out[method] = stream.first[which]
    return out


def one(spec, observations):
    reference, pairs, first, held = observations
    initial = spec["change"] - trial.WARM
    ref = s.Reference.from_times(reference)
    limits = tuple(0.75 * b for b in ref.twice)
    stream = monitor.Stream.from_records(
        [
            jobs.Observation(r, tuple(spec["counts"]))
            for r in [*reference, *(x for x, _, _ in pairs)]
        ]
    )
    votes = [ref.vote(x, y) for x, y, _ in pairs]
    opposite = [ref.vote(y, x) for x, y, _ in pairs]
    if any(a and b for a, b in zip(votes, opposite, strict=True)):
        raise ValueError("Double vote")
    onsets = starts(stream, votes)
    result = {}
    prior = {}
    for method, t in onsets.items():
        count = len(pairs) if t is None else t
        if not 1 <= count <= len(pairs):
            raise ValueError("Impossible alarm")
        prefix = pairs[:count]
        recorded = method in READ_PAIR
        # Comparators reading X alone don't inspect Y outputs as a gate.
        valid = not recorded or all(ok for _, _, ok in prefix)
        active = sum(sum(x) for x, _, _ in prefix)
        old = sum(sum(y) for _, y, _ in prefix) if recorded else 0
        row = {
            "t": t,
            "monitor": count * (1 + int(recorded)),
            "current_ns": active,
            "old_ns": old,
            "disagreement": not valid,
            "decision": 0,
            "decision_ns": 0,
            "choice": 0,
            "rank": [],
        }
        if t is not None and t > initial:
            order = (
                ref.rank([(x, y) for x, y, _ in prefix[-8:]])
                if method == "paired_rank"
                else stream.rank(trial.WARM + t - 1)
            )
            row["rank"] = list(order)
            if valid:
                schedule = PRIMARY if method == "paired_rank" else method
                key = (order, schedule, t)
                if key not in prior:
                    prior[key] = confirm(first, held, order, limits, schedule, t)
                row.update(prior[key])
        result[method] = row
    null = len(pairs) if spec["kind"] == "sham" else initial
    possible = [u or v for u, v in zip(votes[:null], opposite[:null], strict=True)]
    args = {
        "index": spec["index"],
        "kind": spec["kind"],
        "expected": spec["expected"],
        "initial": initial,
        "votes": list(map(int, votes)),
        "eligible": sum(possible),
        "null_rows": null,
        "pre_votes": sum(votes[:null]),
        "old_invalid": sum(not ok for _, _, ok in pairs),
        "action_invalid": sum(not v for r in first + held for v in r.valid.values()),
        "null_fixed": {str(d): str(no_assignment(possible, d)) for d in (2, 8, 9)},
        "algorithms": result,
    }
    return args


def win(x, key="boundary"):
    return x.get("issued", {}).get(key, False) and x["held"][key]


def counts(rows, method):
    chosen = [r["algorithms"][method] for r in rows]
    early = silent = hit1 = hitset = wrong = direction = 0
    lag = []
    for raw, row in zip(rows, chosen, strict=True):
        t = row["t"]
        if t is None:
            silent += 1
            continue
        if t <= raw["initial"]:
            early += 1
            continue
        lag.append(t - raw["initial"])
        expected = raw["expected"]
        if expected:
            top = row["rank"]
            k = expected.bit_count()
            hit1 += int(bool(expected & (1 << top[0])))
            hitset += int(sum(1 << j for j in top[:k]) == expected)
            direction += int(row["choice"] == expected)
            wrong += int(win(row) and row["choice"] != expected)
    if early + silent + len(lag) != len(rows):
        raise ValueError("Non-exhaustive flags")
    counter = Counter((r["n"], r["k"]) for r in chosen if r["choice"])
    out = {
        "early": early,
        "silent": silent,
        "post": len(lag),
        "alarm_in_null": sum(
            c["t"] is not None and c["t"] <= v["null_rows"]
            for c, v in zip(chosen, rows, strict=True)
        ),
        "median_changed": median(lag) if lag else None,
        "hit_first": hit1,
        "hit_set": hitset,
        "direction_matches": direction,
        "supported_different": wrong,
        "nominated": sum(bool(r["choice"]) for r in chosen),
        "tests": {f"{k}/{n}": cnt for (n, k), cnt in sorted(counter.items())},
        "issued": {k: sum(r.get("issued", {}).get(k, False) for r in chosen) for k in REPORTS},
        "supported": {k: sum(win(r, k) for r in chosen) for k in REPORTS},
        "range_supported": sum(r.get("range_supported", False) for r in chosen),
        "rule_only_vs_fixed": sum(win(r) and not win(r, "fixed") for r in chosen),
        "fixed_only_vs_rule": sum(not win(r) and win(r, "fixed") for r in chosen),
        "rule_only_vs_switch": sum(win(r) and not win(r, "switch") for r in chosen),
        "switch_only_vs_rule": sum(not win(r) and win(r, "switch") for r in chosen),
    }
    for key in ("monitor", "current_ns", "old_ns", "decision", "decision_ns", "disagreement"):
        out[key] = sum(r[key] for r in chosen)
    other = [r["algorithms"][PRIMARY] for r in rows]
    out["primary_only"] = sum(win(x) and not win(y) for x, y in zip(other, chosen, strict=True))
    out["other_only"] = sum(win(y) and not win(x) for x, y in zip(other, chosen, strict=True))
    if out["supported"]["boundary"] + out["primary_only"] - out["other_only"] != sum(
        win(r) for r in other
    ):
        raise ValueError("Unpaired change in support")
    return out


def tally(rows):
    return {
        "n": len(rows),
        "comparisons": {k: counts(rows, k) for k in STRATEGIES},
        "null_fixed_expected": {
            str(d): str(sum(Fraction(v["null_fixed"][str(d)]) for v in rows)) for d in (2, 8, 9)
        },
        **{
            k: sum(r[k] for r in rows)
            for k in ("pre_votes", "null_rows", "eligible", "old_invalid", "action_invalid")
        },
    }


def summarize(rows):
    if len(rows) != 448 or [r["index"] for r in rows] != list(range(448)):
        raise ValueError("Missing release in study")
    result = {}
    for key in ("mixed", "forward", "sham", "single", "double"):
        keep = {"single", "double"} if key == "mixed" else {key}
        data = [r for r in rows if r["kind"] in keep]
        result[key] = tally(data)
    if [v["n"] for v in result.values()] != [336, 56, 56, 168, 168]:
        raise ValueError("Unexpected cohort")
    return result


def store(out, verify):
    rows = []
    for spec, data in trial.stream(out):
        rows.append(one(spec, data))
        if len(rows) % 100 == 0:
            print("audited", len(rows), flush=True)
    results = summarize(rows)
    path = out / "decisions.jsonl.gz"
    summary = out / "study.json"
    if verify:
        with gzip.open(path, "rt") as f:
            if list(map(json.loads, f)) != rows:
                raise ValueError("Changed decision")
        if json.loads(summary.read_text()) != results:
            raise ValueError("Changed result")
    else:
        content = "".join(
            json.dumps(v, separators=(",", ":"), allow_nan=False) + "\n" for v in rows
        )
        with path.open("xb") as f:
            f.write(gzip.compress(content.encode(), mtime=0))
        with summary.open("x") as f:
            json.dump(results, f, indent=2, allow_nan=False)
            f.write("\n")
    for name in ("mixed", "forward", "sham"):
        print(
            name, {k: v["supported"]["boundary"] for k, v in results[name]["comparisons"].items()}
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=trial.ROOT)
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    store(args.out, args.verify)
