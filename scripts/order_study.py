"""Recount one common reversal trial and audit it against eight explicit decisions."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from dataclasses import replace
from functools import cache
from pathlib import Path

import order_bounds
import order_trial as trial

from kernsight import carryover, deadlines, order_rule
from kernsight import policy_controls as pc

AUDIT = "audit.jsonl.gz"
STUDY = "study.json"
CONTRACTS = ("bsds", "window", "full", "scaled")
TESTS = ("ordinary", "parity", "sum", "average", "opposite")
POLICIES = ("rule", "fixed", "switch")


def mapping(plan):
    return tuple(plan.rule.lookup(j) for j in range(8))


def check(plan, target, rows, guards, cutoffs):
    """Count all 8 mask decisions including every strict subset, without using forces."""
    explicit = pc.Counts(rows, target, plan.arms[1:])
    table = mapping(plan)
    votes, valid = order_rule.summarize(plan, rows, guards)
    panel = deadlines.Panel(plan, rows, guards)
    for k in cutoffs:
        if len(rows) < k:
            raise ValueError("Missing requests")
        ok = valid and min(votes) >= k
        if explicit.confirms(table, k, guards) != ok or panel.complete(k) != ok:
            raise ValueError("Boundary and exhaustive decisions disagree")
    return votes, valid


def pair(plan, target, panel, guards):
    forward, reverse = panel
    if len(forward) != len(reverse) or any(
        x.token != y.token or x.order[0] != 0 or x.order[::-1] != y.order
        for x, y in zip(forward, reverse, strict=True)
    ):
        raise ValueError("Need both orders on each assessment photo")
    n = len(forward)
    # A second observation on the same photo. Use a separate ticket only for indexing.
    pooled = forward + [replace(row, token=row.token + 1000) for row in reverse]
    result = {}
    for name, rows in (("first", forward), ("last", reverse), ("pooled", pooled)):
        k = len(rows) // 2 + 1
        votes, valid = check(plan, target, rows, guards, (k,))
        result[name] = {"valid": valid, "votes": list(votes), "pass_all": valid and min(votes) >= k}
    if any(h + t != p for h, t, p in zip(*(v["votes"] for v in result.values()), strict=True)):
        raise ValueError("Pooled count mismatch")
    both = result["first"]["pass_all"] and result["last"]["pass_all"]
    if both and not result["pooled"]["pass_all"]:
        raise AssertionError("Two majorities imply a pooled majority")
    return dict(result, n=n, both=both)


@cache
def thresholds(n, width):
    limits = order_bounds.outcome(n, width)
    return {
        "ordinary": limits["ordinary"],
        "parity": carryover.design(n).k,
        "sum": limits["union_average"],
        "average": limits["average"],
        "opposite": limits["opposite"],
    }


def policy(release, name):
    plan = release.plans[name]
    report = order_rule.confirm(plan, release.rows, release.guards, release.assignments)
    d = report.design
    ks = thresholds(d.n, d.columns)
    votes, valid = check(plan, release.target, release.rows, release.guards, set(ks.values()))
    issued = {k: valid and min(votes) >= limit for k, limit in ks.items()}
    if (
        votes != report.votes
        or valid != report.valid
        or issued["average"] + issued["opposite"] != report.level
        or issued["sum"]
        and not issued["average"]
    ):
        raise ValueError("Report discrepancy")
    panels = {}
    for panel in CONTRACTS:
        if panel == "scaled":
            limits = tuple(t * trial.SCALE for t in plan.limits)
            panels[panel] = pair(
                replace(plan, limits=limits),
                replace(release.target, limits=limits),
                release.assessment["full"],
                release.guards,
            )
        else:
            panels[panel] = pair(plan, release.target, release.assessment[panel], release.guards)
    choices = mapping(plan)
    return {
        "mapping": list(choices),
        "smaller": sum(m != plan.rule.default for m in choices),
        "columns": [list(t) for t in order_rule.columns(plan.rule)],
        "votes": list(report.votes),
        "valid": report.valid,
        "issued": issued,
        "assess": panels,
    }


def audit(release):
    s = release.spec
    rec = {
        **{k: s[k] for k in ("index", "group", "ops", "installed", "change")},
        **release.info,
        "bits": len(release.assignments),
        "ones": sum(i.bit for i in release.assignments),
        "policies": {name: policy(release, name) for name in release.plans},
    }
    if release.plans:
        rec["n_arms"] = len(release.plans["rule"].arms)
        if rec["bits"] * rec["n_arms"] + 21 != 73:
            raise AssertionError("Wrong fixed execution count")
    return rec


def supported(row, name="rule", test="average", panel="bsds"):
    item = row["policies"][name]
    return item["issued"][test] and item["assess"][panel]["both"]


def outcome(items, name, test):
    issued = [r["policies"][name] for r in items if r["policies"][name]["issued"][test]]
    groups = {}
    for panel in CONTRACTS:
        passed = [p for p in issued if p["assess"][panel]["both"]]
        validated = [p["assess"][panel] for p in issued]
        groups[panel] = {
            "both": len(passed),
            **{k: sum(v[k]["pass_all"] for v in validated) for k in ("first", "last", "pooled")},
            "valid": sum(v["first"]["valid"] and v["last"]["valid"] for v in validated),
            "with_smaller": sum(p["smaller"] > 0 for p in passed),
            "masks_smaller": sum(p["smaller"] for p in passed),
        }
    return dict(
        issued=len(issued),
        both_content=sum(
            p["assess"]["bsds"]["both"] and p["assess"]["window"]["both"] for p in issued
        ),
        all_original=sum(all(p["assess"][n]["both"] for n in trial.PANELS) for p in issued),
        **groups,
    )


def contrast(items, name, test):
    result = {}
    for label in ("issued", *CONTRACTS):

        def event(r, a="rule", t="average", label=label):
            if label == "issued":
                return r["policies"][a]["issued"][t]
            return supported(r, a, t, label)

        gains = [r["index"] for r in items if event(r) and not event(r, name, test)]
        losses = [r["index"] for r in items if not event(r) and event(r, name, test)]
        result[label] = {"gain": gains, "loss": losses}
    return result


def group(rows):
    cases = [r for r in rows if r["policies"]]
    shape = Counter(len(r["policies"]["rule"]["votes"]) for r in cases)
    return {
        "settings": len(rows),
        "silent": sum(r["alarm"] is None for r in rows),
        "early": sum(r["alarm"] is not None and not r["timely"] for r in rows),
        "timely": sum(r["timely"] for r in rows),
        "nominees": len(cases),
        "columns": {str(k): v for k, v in sorted(shape.items())},
        "order_bits": sum(r["bits"] for r in rows),
        "control_last": sum(r["ones"] for r in rows),
        "decision_calls": sum(21 * r["timely"] + r["bits"] * r.get("n_arms", 0) for r in rows),
        "assessment_calls": sum(r["n_arms"] * 496 for r in cases),
        "policies": {
            name: {test: outcome(cases, name, test) for test in TESTS} for name in POLICIES
        },
        "average_minus": {
            **{test: contrast(cases, "rule", test) for test in TESTS if test != "average"},
            **{name: contrast(cases, name, "average") for name in POLICIES if name != "rule"},
        },
    }


def summarize(rows):
    if len(rows) != 180 or {r["index"] for r in rows} != set(range(180)):
        raise ValueError("Different linked settings")
    return {g: group([r for r in rows if r["group"] == g]) for g in trial.original.GROUPS}


def process(out, verify):
    path = out / AUDIT
    src = (audit(release) for release in trial.stream(out))
    if verify:
        with gzip.open(path, "rt") as f:
            for row, line in zip(src, f, strict=True):
                if row != json.loads(line):
                    raise ValueError("Order audit changed")
    else:
        trial.original.save(path, src)
    with gzip.open(path, "rt") as f:
        data = summarize([json.loads(line) for line in f])
    summary = out / STUDY
    if verify:
        if data != json.loads(summary.read_text()):
            raise ValueError("Order results changed")
    else:
        with summary.open("x") as f:
            json.dump(data, f, indent=2, allow_nan=False)
            f.write("\n")
    for g, stats in data.items():
        print(g, stats["timely"], stats["nominees"])
        for test, val in stats["policies"]["rule"].items():
            print(test, val["issued"], *(val[name]["both"] for name in CONTRACTS))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/order-game"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    process(args.out, args.verify)
