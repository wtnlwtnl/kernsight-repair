"""Direct nomination at the alarm versus experimental search. See docs/projection.md."""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import grade_study as gs
import monitor_study as ms
import pandas as pd
import pilot_study as ps

from kernsight import assessment as sc
from kernsight import forecast as fc
from kernsight import grades as g
from kernsight import pilot
from kernsight.jobs import Observation
from kernsight.minimal import Target
from kernsight.monitor import Stream

FIXED = "combined/fixed/contract/projection"
PLUS = (FIXED, "combined/95/contract/projection", "combined/95/cusum/projection")
STRATEGIES = ("pilot", *(f"{k}-{b}" for k in fc.POLICIES for b in ("matched", "spend")))


def resolve(batches, target, rank, mask, use_pilot, spend):
    """Decide given a preselected direct mask or an instruction to run the pilot."""
    one, two, last = batches
    if use_pilot:
        pick = pilot.nominate(one[:3], target, rank, rule="separate")
    else:
        pick = fc.direct_choice(mask, target, rank)
    if not pick.mask:
        return g.decide(pick, (), 0)
    if spend and not use_pilot:
        available = len(one) + len(two) + len(last)
        n = g.Trial(pick, available).design.n
        fresh = (one + two + last)[-n:]
    else:
        available = (
            (26 if two else 17)
            if use_pilot
            else ((26 if pick.mask.bit_count() == 1 else 13) if two else 16)
        )
        fresh = gs.schedule(g.Trial(pick, available).design.n, one, two, last)
    result = g.decide(pick, iter(fresh), available)
    if (
        result.full_cost > 80
        or result.executions > result.full_cost
        or result.claim != gs.dense(pick, fresh, result, "levels")
    ):
        raise ValueError("Dense and sparse confirmation disagree")
    return result


def proposals(stream, detectors, switch, limits, batches, *, local, linked):
    """The switch gates eligibility only. Neither the policy nor the ranking reads a label."""
    cache = {}
    for key, ranking, t in detectors:
        enabled = t is not None and t >= switch
        methods = STRATEGIES if key in PLUS else ("pilot",)
        if enabled:
            costs, warm = (
                tuple(tuple(r) for r in x[t - 1 : t + 1]) for x in (stream.times, stream.expected)
            )
            shot = fc.Snapshot(costs, warm)
            if tuple(1.5 * v for v in warm[-1]) != limits:
                raise ValueError("Variable target")
            order = stream.rank(t, ranking)
            rank = (0, 1) if linked else order
            target = Target(limits, order[:2], local=local)
        for method in methods:
            mask = 0
            via_pilot = False
            if not enabled:
                decision = g.Decision(0, g.Level.NONE, 0, 0, 0, 0, 0, 0, False)
            else:
                via_pilot = method == "pilot"
                if not via_pilot:
                    plan, _ = method.split("-")
                    mask = shot.direct(plan, order, local)
                    if linked:
                        # Linked data store bits in the order determined at the fixed alarm.
                        mask = sum(1 << i for i, j in enumerate(order) if mask & (1 << j))
                    via_pilot = not mask and plan == "hybrid"
                spend = method.endswith("-spend") and not via_pilot
                token = rank, mask, via_pilot, spend
                if token not in cache:
                    cache[token] = resolve(batches, target, rank, mask, via_pilot, spend)
                decision = cache[token]
            yield key, method, decision, via_pilot, enabled, t


def evaluate(record, spec, cutoffs, linked):
    if linked:
        timing, (first, audit, held), guards = ps.linked.decode(record, spec)
        middle = []
        trace = [Observation(x, ps.linked.COUNTS) for x in timing]
        alarm, _, target = ps.linked.setup(spec, timing)
        kind = "changed" if spec["rep"] < 4 else "control"
    else:
        trace, (first, middle, audit, held) = ps.mixed.inspect_record(record, spec)
        guards = [True] * 8
        kind = spec["kind"]
    stream = Stream.from_records(trace)
    limits = tuple(1.5 * stream.expected[-1])
    if linked:
        t = stream.first("combined", "contract", 1)
        if t != (None if alarm is None else alarm.index) or (
            t is not None and t >= spec["change"] and stream.rank(t) != target.slots
        ):
            raise ValueError("Unexpected alarm or slot order")
        monitors = [(FIXED, "projection", t)]
    else:
        monitors = [
            (f"{group}/{level}/{chart}/{rank}", rank, t)
            for group, chart, level, rank, t in ms.methods(stream, cutoffs)
        ]
    batches = [[ps.block(r) for r in batch] for batch in (first, middle, audit)]
    tokens = [r.token for batch in batches for r in batch] + [r.seed for r in held]
    if len(tokens) != len(set(tokens)):
        raise ValueError("Overlapping observations")
    for local in (False,) if linked else (True, False):
        candidates = list(
            proposals(stream, monitors, spec["change"], limits, batches, local=local, linked=linked)
        )
        reference = []
        for row in held:
            b = ps.block(row)
            valid = {k: ok and guards[k] for k, ok in b.valid.items()}
            reference.append(ps.Full(b.token, b.order, b.elapsed, valid))
        stats = sc.evaluate(reference, Target(limits, (0, 1), local=local))
        for key, method, decision, search, enabled, t in candidates:
            active = decision.eligible
            keep = active if guards[active] else 0
            yield {
                "index": spec["index"],
                "kind": kind,
                "contract": "local" if local else "job",
                "monitor": key,
                "policy": method,
                "selected_mask": decision.mask,
                "held_mask": keep,
                "early": t is not None and not enabled,
                "timely": enabled,
                "pilot": search,
                "confirmed": bool(active),
                "veto": bool(active and not keep),
                **sc.score(stats, decision.mask, keep, decision.executions),
            }


def summarize(frame):
    return {method: sc.summary(t) for method, t in frame.groupby("policy")}


def comparisons(frame):
    reference = frame[frame.policy == "pilot"].set_index("index").sort_index()
    results = {}
    for policy, group in frame.groupby("policy"):
        trial = group.set_index("index").sort_index()
        if not reference.index.equals(trial.index) or trial.index.has_duplicates:
            raise ValueError("Unpaired comparisons")
        a, b = reference.minimal, trial.minimal
        results[policy] = {
            "both": int((a & b).sum()),
            "pilot_only": int((a & ~b).sum()),
            "direct_only": int((b & ~a).sum()),
            "neither": int((~a & ~b).sum()),
            "different_nominees": int((reference.selected_mask != trial.selected_mask).sum()),
            "different_actions": int((reference.held_mask != trial.held_mask).sum()),
        }
    return results


def run(root, source):
    linked = source == "pipelines"
    cutoffs = json.loads((root / "monitors/calibration.json").read_text())["cutoffs"]
    schedule = list(ps.linked.schedule() if linked else ps.mixed.schedule())
    base = root / source
    with gzip.open(base / (source + ".jsonl.gz"), "rt") as f:
        frame = pd.DataFrame(
            r
            for spec, line in zip(schedule, f, strict=True)
            for r in evaluate(json.loads(line), spec, cutoffs, linked)
        )
    if (
        frame.duplicated(["index", "policy", "contract", "monitor"]).any()
        or frame.isna().any().any()
        or not frame.groupby(["contract", "monitor", "policy"]).size().eq(len(schedule)).all()
    ):
        raise ValueError("Missing or duplicate outcomes")
    original = json.loads((base / "grades.json").read_text())
    result = {}
    for name, x in frame.groupby("contract"):
        primary = x[x.kind == "changed"] if linked else x[x.kind.isin(ps.PRIMARY)]
        unit = {
            "primary": {k: summarize(v) for k, v in primary.groupby("monitor")},
            "kinds": {
                kind: {k: summarize(v) for k, v in part.groupby("monitor")}
                for kind, part in x.groupby("kind")
            },
            "paired": {
                k: comparisons(v) for k, v in primary[primary.monitor.isin(PLUS)].groupby("monitor")
            },
        }
        for stratum in ("primary", *unit["kinds"]):
            if stratum == "primary":
                earlier = original[name]["primary"]
                observed = unit["primary"]
            else:
                earlier = original[name]["kinds"][stratum]
                observed = unit["kinds"][stratum]
            baseline = earlier["sized-levels"]
            for k, v in observed[FIXED]["pilot"].items():
                if k in baseline and baseline[k] != v:
                    raise ValueError(f"Different baseline {k}, {v} versus {baseline[k]}")
        groups = sorted({t["family"] for t in schedule}) if linked else ps.mixed.KEYS
        unit["omit"] = {}
        for label in groups:
            ids = [
                s["index"]
                for s in schedule
                if (s["family"] != label if linked else label not in s["keys"])
            ]
            sensitivity = primary[(primary.monitor == FIXED) & primary["index"].isin(ids)]
            unit["omit"][label] = summarize(sensitivity)
        result[name] = unit
    return result, frame


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("runs"))
    cli.add_argument("--verify", action="store_true")
    cli.add_argument("--decisions", type=Path)
    args = cli.parse_args()
    dest = args.root / "monitors/forecast.json"
    doc, frames = {}, []
    for source in ("mixed", "pipelines"):
        report, tab = run(args.root, source)
        doc[source] = report
        frames.append(tab.assign(study=source))
        for key, data in report.items():
            print(source, key)
            view = pd.DataFrame(data["primary"][FIXED]).T
            print(view[["pilot", "kept", "minimal", "overreach", "late", "veto", "executions"]])
    if args.verify:
        if json.loads(dest.read_text()) != doc:
            raise ValueError("Forecast results changed")
    else:
        with dest.open("x") as stream:
            json.dump(doc, stream, indent=2, allow_nan=False)
            stream.write("\n")
    if args.decisions:
        pd.concat(frames).to_csv(args.decisions, index=False, mode="x")


if __name__ == "__main__":
    main()
