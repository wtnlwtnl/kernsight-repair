"""Frozen comparisons on the default-family measurements of Stanojević et al."""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import replace
from itertools import product
from pathlib import Path

import bench_data as data
import numpy as np
import pairing_study as audit

from kernsight import deadlines as dd
from kernsight import grades, jobs, minimal, monitor, pilot
from kernsight import policy_controls as policies

SWITCH = 23
PRIOR = 35
TEST = 38
ASSESS = 54
END = 100
RANK = (0, 1)


def onset(entries):
    """Read one genuine program channel for individual results, or all channels jointly."""
    if len(entries) != PRIOR or jobs.WARM != 16:
        raise ValueError("Monitoring must precede the pilot")
    width = len(entries[0])
    ns = np.asarray(entries, dtype=float)
    base = np.median(ns[:16], axis=0)
    if width == 1:
        # The public multi-stage observation class requires >=2 stages.
        # For one stage, the job channel has the same input as its constituent.
        ratio = ns / base
        charts = monitor.scores(np.column_stack((ratio, ratio)))
        stream = monitor.Stream(ns, np.broadcast_to(base, ns.shape), charts)
    else:
        stream = monitor.Stream.from_records([jobs.Observation(v, (1,) * width) for v in entries])
    moment = stream.first("combined", "contract", 1)
    # Separate direct evaluation to check thresholds, adjacency and strictness.
    ratios = np.column_stack((ns.sum(1) / base.sum(), ns / base))
    med = np.median(ratios[:16], axis=0)
    cap = np.maximum(
        [1.25] + [1.5] * width, 1 + 4 * 1.4826 * np.median(abs(ratios[:16] - med), axis=0)
    )
    high = ratios > cap
    first = next((t for t in range(17, PRIOR) if np.any(high[t - 1] & high[t])), None)
    if moment != first or not np.array_equal(stream.expected[0], base):
        raise ValueError("Monitoring implementations disagree")
    limits = (1.5 * stream.expected[0]).tolist()
    return moment, tuple(limits * 2 if width == 1 else limits)


def block(square, deployed, i):
    times = {a: square[deployed ^ a][i] for a in range(4)}
    if len(times[0]) == 1:
        times = {a: t * 2 for a, t in times.items()}
    return pilot.Block(i, tuple(times), times, dict.fromkeys(times, True))


def switch(p, probe):
    """The one-deadline comparator for arbitrarily wide two-change squares."""
    cases = ()
    if p.rule.default == 3:
        target = minimal.Target(p.limits, RANK)

        def hits(a, mask):
            return sum(
                target.timely(row.elapsed[0], row.elapsed[a], total_only=True)
                and all(
                    not (mask >> i & 1) or t <= cap
                    for i, (t, cap) in enumerate(zip(row.elapsed[a], p.limits, strict=True))
                )
                for row in probe
            )

        for a in (1, 2):
            if all(row.valid[a] for row in probe) and hits(a, 0) >= 2:
                mask = max(
                    (p.rule.all ^ (1 << bit) for bit in range(p.rule.width)),
                    key=lambda m: hits(a, m),
                )
                cases = ((mask, a),)
                break
    return replace(p, rule=dd.Rule(p.rule.width, p.rule.default, cases))


def decision(square, deployed):
    where, caps = onset(square[deployed ^ 3][:SWITCH] + square[deployed][SWITCH:PRIOR])
    row = {"deployed": deployed, "alarm": where, "active": where is not None and where >= SWITCH}
    if not row["active"]:
        return row
    target = minimal.Target(caps, RANK)
    probe = [block(square, deployed, i) for i in range(PRIOR, TEST)]
    p = dd.plan(probe, target, RANK)
    if p is None:
        return row
    if p.design != grades.Design(16, 12):
        raise ValueError("Changed confirmation design")
    other = switch(p, probe)
    small = len(caps) <= 8
    if small:
        direct = policies.proposals(probe, target, RANK)
        for label, policy in (("boundary", p), ("switch", other)):
            if direct[label] != tuple(policy.rule.lookup(j) for j in range(policy.rule.all + 1)):
                raise ValueError("Different pilot assignments")
    row.update(
        mask=p.rule.default,
        cases=[list(q) for q in p.rule.cases],
        switch=[list(q) for q in other.rule.cases],
    )
    for name, lo, hi, k in (("confirm", TEST, ASSESS, 12), ("assess", ASSESS, END, 24)):
        rows = [block(square, deployed, i).restrict(p.arms) for i in range(lo, hi)]
        row[name] = audit.compare_panel(
            p, rows, dict.fromkeys(p.arms, True), k, switch=other, exhaustive=small
        )
        if len(square[0][0]) == 1:
            if p.rule.cases or other.rule.cases or caps[0] != caps[1]:
                raise ValueError("One program has redundant stage ceilings")
            for key in audit.METHODS:
                r = row[name][key]
                if r["job"] != r["anchor"] or r["anchor"] != (r["level"] > 0):
                    raise ValueError("Duplication changed a one-program claim")
    return row


def ambiguous(env, suite, family):
    return (env == "laptop" and suite == "dacapo" and family == "PH") or (
        "_UMA_" in env and suite == "dacapo_con_scala"
    )


def comparisons(durations):
    for env, suite in product(data.ENVS, data.SUITES):
        variants = {v: durations[env, suite, v] for v in data.OPTIONS}
        names = sorted(variants["base"])
        for program in (None, *names):
            selected = names if program is None else [program]
            vectors = {
                v: list(zip(*(s[t] for t in selected), strict=True)) for v, s in variants.items()
            }
            unit = {"env": env, "suite": suite, "program": program}
            if any(len(z) != END for z in vectors.values()):
                raise ValueError("Changed number of repetitions")
            for variant, values in vectors.items():
                yield unit | {"unchanged": variant, "alarm": onset(values[:PRIOR])[0]}
            for family, choices in data.FAMILIES.items():
                square = [vectors[v] for v in choices]
                for deployed in range(4):
                    yield (
                        unit
                        | {"family": family, "uncertain": ambiguous(env, suite, family)}
                        | decision(square, deployed)
                    )


def overview(rows):
    unmodified = [r for r in rows if "unchanged" in r]
    changes = [r for r in rows if "unchanged" not in r]
    summary = audit.summary(changes)
    summary["early"] = sum(not r["active"] and r["alarm"] is not None for r in changes)
    summary["unchanged"] = [sum(r["alarm"] is not None for r in unmodified), len(unmodified)]
    excluded = [r for r in changes if not r["uncertain"]]
    if len(excluded) < len(changes):
        summary["omit_ambiguous"] = audit.summary(excluded)
    return summary


def describe(rows):
    report = {}
    for env in data.ENVS:
        report[env] = {}
        for group, n in (("suite", 5), ("program", 66)):
            subset = [
                r for r in rows if r["env"] == env and (r["program"] is None) == (group == "suite")
            ]
            report[env][group] = info = overview(subset)
            if info["n"] != n * 8 or info["unchanged"][1] != n * 7:
                raise ValueError("Incomplete benchmark schedule")
    return report


def study(path):
    raw = data.read(path)
    rows = list(comparisons(data.verify(raw)))
    info = describe(rows)
    finer = list(comparisons(data.verify(raw, units=10**9)))
    distinct = Counter()
    changes = []
    for i, (r, s) in enumerate(zip(rows, finer, strict=True)):
        if r != s:
            changes.append({"index": i, "fine": s})
            distinct.update(k for k in (r.keys() | s.keys()) if r.get(k) != s.get(k))
    return {
        "nanoseconds": info,
        "picoseconds": describe(finer),
        "differences": dict(distinct),
        "changed_rows": changes,
    }, rows


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--inputs", type=Path, default=Path("results/bench"))
    cli.add_argument("--out", type=Path, default=Path("runs/bench"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    report, rows = study(args.inputs)
    audit.finish(args.out, report, rows, args.verify)
    for env, tests in report["nanoseconds"].items():
        for group, sample in tests.items():
            print(
                env,
                group,
                sample["timely"],
                sample["proposals"],
                sample["matched"].get("level", 0),
                sample["every"].get("level", 0),
            )
    print("Precision sensitivity", report["differences"])


if __name__ == "__main__":
    main()
