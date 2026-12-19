"""Evaluate single-set confirmation without giving the pilot access to future trials."""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import linked_jobs as linked
import mixed_releases as mixed
import numpy as np
import pandas as pd
from compare_sets import Full

from kernsight import assessment as sc
from kernsight import minimal as mi
from kernsight import pilot as p
from kernsight.jobs import WARM, detect

PRIMARY = ("single", "double")
STRATEGIES = ("split", "split-pass", "split-separate", "split-strict", "two-gates")


def dense(choice, fresh):
    """Independent count check for a partial confirmation."""
    m = choice.mask
    if not m:
        return 0
    if not all(r.valid[m] for r in fresh):
        return 0
    events = [r.witness(m, choice.target, choice.rule) for r in fresh]
    threshold = p.REQUIRED[len(fresh)]
    return m if min(map(sum, zip(*events, strict=True))) >= threshold else 0


def split_policy(name, first, audit, target, rank):
    rule = {"split-pass": "pass", "split-separate": "separate"}.get(name, "joint")
    slots = rank[:2] if name == "top-two" else rank
    pilot = p.nominate(first[:3], target, slots, width=3 if name == "wide" else 2, rule=rule)
    fresh = audit if name == "split-strict" else first[-3:] + audit
    action = p.finish(pilot, fresh, blocks=len(fresh))
    if action.confirmed != dense(pilot, fresh):
        raise ValueError("Futility pruning changed confirmation")
    if name != "wide" and action.complete_cost > 80:
        raise ValueError("Exceeded the budget for two changes")
    return action


def two_gate(first, audit, target, rank):
    """The prespecified four-arm strategy. Convert GSO physical IDs to ranking order."""
    a, b = (1 << s for s in rank[:2])
    arms = (0, a, b, a | b)
    pos = {m: i for i, m in enumerate(arms)}

    def convert(rows):
        return [
            mi.Row(
                r.token,
                tuple(pos[m] for m in r.order if m in pos),
                {i: r.elapsed[m] for i, m in enumerate(arms)},
                {i: r.valid[m] for i, m in enumerate(arms)},
            )
            for r in rows
        ]

    choices = sc.decide(convert(first), convert(audit), target)
    sel, keep, n = choices["pruned"]
    return p.Decision(arms[sel], arms[keep], n, choices["joint"][2])


def block(r):
    if isinstance(r, mi.Row):
        return p.Block(r.seed, r.order, r.elapsed, r.valid)
    return p.Block(r.seed, tuple(r.order), dict(enumerate(r.elapsed)), dict(enumerate(r.outputs)))


def proposals(first, audit, target, rank, enabled):
    if len(first) != 10 or len(audit) != 10 or len({r.seed for r in first + audit}) != 20:
        raise ValueError("Need disjoint decision blocks")
    one, two = ([block(row) for row in rows] for rows in (first, audit))
    answers = {}
    keys = (*STRATEGIES, "top-two", "wide") if len(rank) == 3 else STRATEGIES
    for name in keys:
        if not enabled:
            answers[name] = p.Decision(0, 0, 0, 0)
        elif name == "two-gates":
            answers[name] = two_gate(one, two, target, rank)
        else:
            answers[name] = split_policy(name, one, two, target, rank)
    return answers


def confidence(stats, m):
    if not m:
        return "no_action"
    if not stats[m].valid:
        return "failed_output"
    if stats[m].timely <= 3:
        return "strong_late"
    if stats[m].timely >= 17:
        smaller = [stats[k] for k in p.subsets(m) if k != m]
        if any(k.valid and k.timely >= 17 for k in smaller):
            return "strong_excess"
        if all(k.valid and k.timely <= 3 for k in smaller):
            return "strong_minimal"
    return "unresolved"


def rows(unit, first, audit, held, target, rank, enabled, guard=None, truth=None):
    # Slots in a linked application are already expressed in rank order.
    choices = proposals(first, audit, target, rank, enabled)
    if len({r.seed for r in first + audit + held}) != 40:
        raise ValueError("The reference sample overlaps with the decision")
    assessed = []
    for r in held:
        sample = block(r)
        valid = {k: ok and (guard is None or guard[k]) for k, ok in sample.valid.items()}
        assessed.append(Full(sample.token, sample.order, sample.elapsed, valid))
    stats = sc.evaluate(assessed, target)
    avail = any(stats[k].feasible for k in p.family(rank, 2))
    for name, pick in choices.items():
        selected, confirmed = pick.nominee, pick.confirmed
        kept = confirmed if guard is None or guard[confirmed] else 0
        metric = sc.score(stats, selected, kept, pick.executions)
        strong = confidence(stats, kept)
        yield {
            **unit,
            "policy": name,
            "contract": "local" if target.local else "job",
            "alarm": enabled,
            "opportunity": avail,
            "selected_mask": selected,
            "held_mask": kept,
            "confirmed": bool(confirmed),
            "veto": bool(confirmed and not kept),
            "full_cost": pick.complete_cost,
            "strong_minimal": strong == "strong_minimal",
            "strong_excess": strong == "strong_excess",
            "strong_late": strong == "strong_late",
            "unresolved": strong == "unresolved",
            **(
                {}
                if truth is None
                else {"exact": bool(kept and kept == truth), "extra": bool(kept & ~truth)}
            ),
            **metric,
        }


def release(record, spec):
    trace, (first, _, audit, held) = mixed.inspect_record(record, spec)
    alarm = detect(trace, monitor_components=True)
    active = alarm is not None and alarm.index >= spec["change"]
    rank = alarm.order["projection"] if active else (0, 1, 2)
    hist = np.median([np.asarray(x.durations) / x.calls for x in trace[:WARM]], axis=0)
    limits = tuple((1.5 * hist * spec["counts"]).tolist())
    if active and not np.allclose(limits, alarm.limits):
        raise ValueError("Unaligned workload")
    for local in (True, False):
        target = mi.Target(limits, rank[:2], local=local)
        yield from rows(
            {"index": spec["index"], "kind": spec["kind"]},
            first,
            audit,
            held,
            target,
            rank,
            active,
            truth=spec["expected"],
        )


def application(record, spec):
    trace, (first, audit, held), guard = linked.decode(record, spec)
    _, active, target = linked.setup(spec, trace)
    unit = {
        "index": spec["index"],
        "kind": "changed" if spec["rep"] < 4 else "control",
        "family": spec["family"],
    }
    yield from rows(unit, first, audit, held, target, (0, 1), active, guard)


def summary(t):
    vals = {}
    for name, g in t.groupby("policy"):
        total = sc.summary(g)
        if total["kept"] != sum(
            total[x]
            for x in ("strong_minimal", "strong_excess", "strong_late", "invalid", "unresolved")
        ):
            raise ValueError("Strong assessment does not partition retained actions")
        total["peak_calls"] = int(g.executions.max())
        total["median_calls"] = float(g.executions.median())
        vals[name] = total
    return vals


def paired(t):
    a = t[t.policy == "split"].sort_values("index")
    result = {}
    for p0, g in t.groupby("policy"):
        if p0 == "split":
            continue
        b = g.sort_values("index")
        if a["index"].duplicated().any() or not np.array_equal(a["index"], b["index"]):
            raise ValueError("Mismatched paired decisions")
        matches = {}
        for col in ("kept", "minimal", "overreach", "late", "strong_minimal", "joint_majority"):
            x, y = a[col].to_numpy(bool), b[col].to_numpy(bool)
            matches[col] = [
                int((x & y).sum()),
                int((x & ~y).sum()),
                int((y & ~x).sum()),
                int((~x & ~y).sum()),
            ]
        matches["executions_delta"] = int(a.executions.sum() - b.executions.sum())
        result[p0] = matches
    return result


def rebuild(root, source):
    application_mode = source == "pipelines"
    specs = list(linked.schedule() if application_mode else mixed.schedule())
    run = application if application_mode else release
    path = root / source / (source + ".jsonl.gz")
    with gzip.open(path, "rt") as f:
        table = pd.DataFrame.from_records(
            r for spec, line in zip(specs, f, strict=True) for r in run(json.loads(line), spec)
        )
    if table.duplicated(["index", "policy", "contract"]).any() or table.isna().any().any():
        raise ValueError("Malformed study")
    outcomes = {}
    for name, t in table.groupby("contract"):
        primary = t[t.kind == "changed"] if application_mode else t[t.kind.isin(PRIMARY)]
        unit = {
            "primary": summary(primary),
            "paired": paired(primary),
            "kinds": {k: summary(g) for k, g in t.groupby("kind")},
        }
        if application_mode:
            unit["families"] = {k: summary(g) for k, g in primary.groupby("family")}
        else:
            unit["omit"] = {}
            for key in mixed.KEYS:
                ids = {spec["index"] for spec in specs if key not in spec["keys"]}
                unit["omit"][key] = summary(primary[primary["index"].isin(ids)])
        outcomes[name] = unit
    return outcomes, table


def main():
    p0 = argparse.ArgumentParser(description=__doc__)
    p0.add_argument("--root", type=Path, default=Path("runs"))
    p0.add_argument("--source", choices=("mixed", "pipelines"), required=True)
    p0.add_argument("--verify", action="store_true")
    p0.add_argument("--decisions", type=Path)
    args = p0.parse_args()
    doc, table = rebuild(args.root, args.source)
    target = args.root / args.source / "pilot.json"
    if args.verify:
        if json.loads(target.read_text()) != doc:
            raise ValueError("Single-confirmation results differ")
    else:
        with target.open("x", encoding="utf8") as f:
            print(json.dumps(doc, indent=2, allow_nan=False), file=f)
    if args.decisions:
        table.to_csv(args.decisions, index=False)
    for name, x in doc.items():
        print(
            name,
            pd.DataFrame(x["primary"])
            .T[
                [
                    "n",
                    "chosen",
                    "kept",
                    "minimal",
                    "overreach",
                    "late",
                    "strong_minimal",
                    "unresolved",
                    "executions",
                ]
            ]
            .to_string(),
        )


if __name__ == "__main__":
    main()
