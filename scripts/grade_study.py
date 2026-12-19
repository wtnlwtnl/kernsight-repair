"""Do not use assessment outcomes to set the claim or sample size. See docs/grades.md."""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pilot_study as ps

from kernsight import grades
from kernsight import pilot as p

PRIMARY = "sized-levels"
SETTINGS = ("fixed", "sized")
SOURCES = ("mixed", "pipelines")


def reference(rows, mask, target):
    """Finite-sample descriptive match to each condition, with a whole-arm output veto."""
    if not mask or not all(row.valid[mask] for row in rows):
        return grades.Level.NONE
    evidence = [row.witness(mask, target, "separate") for row in rows]
    counts = list(map(sum, zip(*evidence, strict=True)))
    return grades.level(counts[0], counts[1:], sum(map(all, evidence)), 11)


def dense(choice, fresh, result, mode):
    mask = choice.mask
    if not mask:
        return grades.Level.NONE
    if len(fresh) != result.horizon or not all(x.valid[mask] for x in fresh):
        return grades.Level.NONE
    outputs = [r.witness(mask, choice.target, "separate") for r in fresh]
    tally = list(map(sum, zip(*outputs, strict=True)))
    k = result.threshold
    if mode == "pass":
        return grades.Level.RESTORE if tally[0] >= k else grades.Level.NONE
    matched = sum(map(all, outputs)) >= k
    if mode == "joint":
        return grades.Level.MATCHED if matched else grades.Level.NONE
    if matched:
        return grades.Level.MATCHED
    if min(tally) >= k:
        return grades.Level.MINIMAL
    if tally[0] >= k:
        return grades.Level.RESTORE
    return grades.Level.NONE


def schedule(n, first, second, audit):
    if n == 13:
        return first[-3:] + audit
    if n == 16:
        return first[-6:] + audit
    if n == 26 and len(second) == 10:
        return first[-6:] + second + audit
    raise ValueError("No fixed schedule for this horizon")


def propose(batches, target, rank, enabled):
    first, second, audit = batches
    cap = 26 if len(rank) == 3 else 17
    if (
        len(first) != 10
        or len(audit) != 10
        or len(second) != (10 if cap == 26 else 0)
        or len({z.token for z in first + second + audit}) != 20 + len(second)
    ):
        raise ValueError("Wrong number of fresh requests")
    output = {}
    for setting in SETTINGS:
        fixed = setting == "fixed"
        for mode, rule in grades.PURPOSE.items():
            key = f"{setting}-{mode}"
            if not enabled:
                output[key] = grades.Decision(0, grades.Level.NONE, 0, 0, 0, 0, 0, 0, False)
                continue
            choice = p.nominate(first[:3], target, rank, rule=rule)
            fresh = []
            if choice.mask:
                plans = grades.Trial(choice, cap, mode=mode, fixed=fixed)
                fresh = schedule(plans.design.n, first, second, audit)
            result = grades.decide(choice, iter(fresh), cap, mode=mode, fixed=fixed)
            if (
                result.claim != dense(choice, fresh, result, mode)
                or result.executions > result.full_cost
                or result.full_cost > 80
            ):
                raise ValueError("Incorrect stopping outcome or budget")
            if fixed:
                names = {"pass": "split-pass", "joint": "split", "levels": "split-separate"}
                old = ps.split_policy(names[mode], first, audit, target, rank)
                action = (choice.mask if result.claim else 0) if mode == "pass" else result.eligible
                if (choice.mask, action) != (old.nominee, old.confirmed):
                    raise ValueError("Different fixed-horizon action")
            output[key] = result
    return output


def rows(unit, batches, held, target, rank, enabled, guard=None, truth=None):
    # Pass no guard, labels, or final measurements to the decision function.
    selection = [[ps.block(row) for row in data] for data in batches]
    decisions = propose(selection, target, rank, enabled)
    if (
        {r.seed for r in held} & {r.token for batch in selection for r in batch}
        or len(held) != 20
        or len({z.seed for z in held}) != 20
    ):
        raise ValueError("Expected a separate assessment stream")
    checks = []
    for r in held:
        b = ps.block(r)
        valid = {k: v and (guard is None or guard[k]) for k, v in b.valid.items()}
        checks.append(p.Block(b.token, b.order, b.elapsed, valid))
    stats = ps.sc.evaluate([ps.Full(r.token, r.order, r.elapsed, r.valid) for r in checks], target)
    possible = any(stats[k].feasible for k in p.family(rank))
    for name, choice in decisions.items():
        criterion = grades.Level.RESTORE if name.endswith("-pass") else grades.Level.MINIMAL
        report = choice.claim
        activate = bool(report >= criterion)
        veto = bool(activate and guard is not None and not guard[choice.mask])
        keep = choice.mask if activate and not veto else 0
        metric = ps.sc.score(stats, choice.mask, keep, choice.executions)
        strong = ps.confidence(stats, keep)
        evidence = reference(checks, choice.mask, target)
        claimed = bool(report and not veto)
        out = {
            **unit,
            "contract": "local" if target.local else "job",
            "alarm": enabled,
            "opportunity": possible,
            "policy": name,
            "selected_mask": choice.mask,
            "held_mask": keep,
            "votes": choice.blocks,
            "subset_votes": choice.subset_blocks,
            "horizon": choice.horizon,
            "cutoff": choice.threshold,
            "claim": int(report),
            "held_claim": int(evidence),
            "claimed": claimed,
            "unmet_claim": bool(claimed and report > evidence),
            "kept_unmet": bool(keep and report > evidence),
            "restoration_only": report == grades.Level.RESTORE,
            "minimal_only": report == grades.Level.MINIMAL,
            "matched": report == grades.Level.MATCHED,
            "kept_matched": bool(keep and report == grades.Level.MATCHED),
            "kept_minimal_evidence": bool(keep and evidence >= grades.Level.MINIMAL),
            "audit_invalid": choice.invalid,
            "full_cost": choice.full_cost,
            "confirmed": activate,
            "veto": veto,
            "strong_minimal": strong == "strong_minimal",
            "strong_excess": strong == "strong_excess",
            "strong_late": strong == "strong_late",
            "unresolved": strong == "unresolved",
            **metric,
        }
        if truth is not None:
            out.update(exact=bool(keep and keep == truth), extra=bool(keep and keep & ~truth))
        yield out


def reading(record, spec, source):
    if source == "mixed":
        trace, (first, middle, audit, held) = ps.mixed.inspect_record(record, spec)
        alarm = ps.detect(trace, monitor_components=True)
        enabled = alarm is not None and alarm.index >= spec["change"]
        rank = alarm.order["projection"] if enabled else (0, 1, 2)
        hist = np.median([np.asarray(x.durations) / x.calls for x in trace[: ps.WARM]], axis=0)
        limits = tuple((1.5 * hist * spec["counts"]).tolist())
        if enabled and not np.allclose(limits, alarm.limits, atol=0, rtol=1e-12):
            raise ValueError("Different timing target")
        for local in (True, False):
            yield from rows(
                {"index": spec["index"], "kind": spec["kind"]},
                (first, middle, audit),
                held,
                ps.mi.Target(limits, rank[:2], local=local),
                rank,
                enabled,
                truth=spec["expected"],
            )
    else:
        trace, (first, audit, held), guard = ps.linked.decode(record, spec)
        _, enabled, target = ps.linked.setup(spec, trace)
        yield from rows(
            {
                "index": spec["index"],
                "kind": "changed" if spec["rep"] < 4 else "control",
                "family": spec["family"],
            },
            (first, [], audit),
            held,
            target,
            (0, 1),
            enabled,
            guard,
        )


def summary(frame):
    result = ps.summary(frame.drop(columns=["claim", "held_claim", "horizon", "cutoff"]))
    for name, values in result.items():
        if values["claimed"] + values["veto"] != sum(
            values[t] for t in ("restoration_only", "minimal_only", "matched")
        ):
            raise ValueError("Missing claim or veto")
        if values["full_cost"] < values["executions"]:
            raise ValueError("Invalid charge")
        if (
            name.endswith("-levels")
            and values["kept"] != values["minimal_only"] + values["matched"] - values["veto"]
        ):
            raise ValueError("Retained an insufficient claim")
    return result


def compare(frame):
    a = frame[frame.policy == PRIMARY].sort_values("index")
    result = {}
    for name, g in frame.groupby("policy"):
        if name == PRIMARY:
            continue
        b = g.sort_values("index")
        if not np.array_equal(a["index"], b["index"]) or a["index"].duplicated().any():
            raise ValueError("Unpaired results")
        metrics = {}
        for key in (
            "kept",
            "minimal",
            "overreach",
            "late",
            "invalid",
            "strong_minimal",
            "kept_minimal_evidence",
            "joint_majority",
        ):
            u = a[key].to_numpy(bool)
            v = b[key].to_numpy(bool)
            metrics[key] = [int(pair.sum()) for pair in ((u & v), (u & ~v), (v & ~u), (~u & ~v))]
        metrics["execution_difference"] = int(a.executions.sum() - b.executions.sum())
        result[name] = metrics
    return result


def calculate(root, source):
    linked = source == "pipelines"
    specs = list(ps.linked.schedule() if linked else ps.mixed.schedule())
    with gzip.open(root / source / (source + ".jsonl.gz"), "rt") as stream:
        frame = pd.DataFrame.from_records(
            r
            for spec, line in zip(specs, stream, strict=True)
            for r in reading(json.loads(line), spec, source)
        )
    if frame.duplicated(["index", "contract", "policy"]).any() or frame.isna().any().any():
        raise ValueError("Ambiguous decision index")
    out = {}
    for contract, g in frame.groupby("contract"):
        primary = g[g.kind == "changed"] if linked else g[g.kind.isin(ps.PRIMARY)]
        unit = {
            "primary": summary(primary),
            "paired": compare(primary),
            "kinds": {k: summary(t) for k, t in g.groupby("kind")},
            "omit": {},
        }
        if linked:
            unit["families"] = {k: summary(t) for k, t in primary.groupby("family")}
            for label in unit["families"]:
                unit["omit"][label] = summary(primary[primary.family != label])
        else:
            for label in ps.mixed.KEYS:
                selected = {spec["index"] for spec in specs if label not in spec["keys"]}
                unit["omit"][label] = summary(primary[primary["index"].isin(selected)])
        out[contract] = unit
    return out, frame


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("runs"))
    cli.add_argument("--source", required=True, choices=SOURCES)
    cli.add_argument("--verify", action="store_true")
    cli.add_argument("--decisions", type=Path)
    args = cli.parse_args()
    dest = args.root / args.source / "grades.json"
    output, frame = calculate(args.root, args.source)
    if args.verify:
        if json.loads(dest.read_text()) != output:
            raise ValueError("Different decision summary")
    else:
        with dest.open("x") as f:
            json.dump(output, f, indent=2, allow_nan=False)
            f.write("\n")
    if args.decisions:
        frame.to_csv(args.decisions, index=False)
    for group, m in output.items():
        print(group)
        for k, t in m["primary"].items():
            print(
                k,
                {
                    v: t[v]
                    for v in (
                        "n",
                        "kept",
                        "minimal",
                        "overreach",
                        "late",
                        "veto",
                        "kept_unmet",
                        "executions",
                    )
                },
            )


if __name__ == "__main__":
    main()
