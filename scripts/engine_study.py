"""Independent comparisons for the Polars engine migration. No Polars import."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from pathlib import Path
from statistics import median

import deadline_study as ds
import engine_trial as et
from grouping_study import paired_test

from kernsight import engine_inputs as data


def panel(x):
    """Enumerate all interventions, including the option outside the two-edit search."""
    k = len(x.held) // 2 + 1
    d = len(x.target.limits)
    arms = range(1, 1 << d)
    full = (1 << d) - 1
    if any(set(z.order) != set(range(1 << d)) for z in x.held):
        raise ValueError("Incomplete full panel")
    good = {a: x.guard[a] and all(z.valid[a] for z in x.held) for a in arms}
    valid = {a: sum(z.valid[a] for z in x.held) for a in arms}
    answer = []
    for j in range(1 << d):
        hits = {
            a: sum(
                z.valid[a]
                and x.target.timely(z.elapsed[0], z.elapsed[a], total_only=True)
                and all(
                    not j & (1 << i) or v <= cap
                    for i, (v, cap) in enumerate(zip(z.elapsed[a], x.target.limits, strict=True))
                )
                for z in x.held
            )
            for a in arms
        }
        enough = [a for a in arms if good[a] and hits[a] >= k]
        minimal = [
            a for a in enough if all(valid[b] - hits[b] >= k for b in arms if a != b and a & b == b)
        ]
        top = (1 << x.rank[0]) if x.rank else None
        width = min((a.bit_count() for a in enough), default=0)
        answer.append(
            {
                "met": enough,
                "minimal": minimal,
                "size": width,
                "all": full in enough,
                "redundant": full in enough and width < d,
                "excess": d - width if full in enough else 0,
                "top_works": top in enough,
                "top_required": bool(top and enough and all(top & a for a in enough)),
                "top_decidable": bool(top and enough),
                "hits": list(hits.values()),
                "tied": [a for a in arms if good[a] and hits[a] * 2 == len(x.held)],
                "invalid": [a for a in arms if not good[a]],
            }
        )
    return answer


def measurements(s, x):
    """One observation per report and job, regardless of whether a claim was made."""
    medians = {}
    for i, q in enumerate(s["keys"]):
        previous = median(z.durations[i] for z in x.trace[:16])
        next12 = median(z.durations[i] for z in x.trace[s["change"] :])
        base = median(z.elapsed[0][i] for z in x.held)
        explicit = median(z.elapsed[1 << i][i] for z in x.held)
        medians[q] = {
            "initial": previous,
            "installed": next12,
            "held": base,
            "override": explicit,
            "change_ratio": next12 / previous,
            "override_ratio": explicit / base,
            "local": int(next12 > x.target.limits[i]),
            "ranked": int(bool(x.rank) and x.rank[0] == i),
        }
    return medians


def evaluate(s, doc, x):
    live = doc["result"]
    result = {
        "group": s["group"],
        "index": s["index"],
        "sham": s["sham"],
        "keys": s["keys"],
        "priority": list(x.rank),
        "early": x.t is not None and x.t < s["change"],
        "delay": x.t - s["change"] if x.rank else None,
        "active": bool(x.rank),
        "calls": x.calls,
        "invalid": x.invalid,
        "boundary": live["checks"],
        "cost": live["cost"],
        "small_first": s["small_first"],
        "results": panel(x),
        "times": measurements(s, x),
    }
    if bool(x.small) != (s["group"] == "primary" and x.level >= 1):
        raise ValueError("Secondary evaluation eligibility changed")
    if not x.rank:
        return result
    decision, p = ds.decision(x.decision, x.target, x.rank, x.guard, False)
    if p != x.fixed or decision.get("level", -1) != x.level or live["cost"] != decision["cost"]:
        raise ValueError("Live claim disagrees with an independent replay")
    if not p:
        return result
    check = ds.assessment(p, x.held, x.guard, x.level)
    summary = result["results"]
    if (check["held_level"] >= 0) != (p.rule.default in summary[-1]["minimal"]):
        raise ValueError("Different all-stage verdicts")
    matches = sum(p.rule.lookup(j) in item["minimal"] for j, item in enumerate(summary))
    if matches != check["held"].get("supported", 0):
        raise ValueError("Different answers for a subset of deadlines")
    if check["eligible"] != sum(any(a in p.arms for a in info["minimal"]) for info in summary):
        raise ValueError("Discrepancy in availability among subsets")
    if x.small:
        for z, w in zip(x.held, x.small, strict=True):
            if z.token != w.token or z.restrict(p.arms).order != w.order:
                raise ValueError("Secondary panel has a different input or relative order")
        result["subset"] = ds.assessment(p, x.small, x.guard, x.level)
    return {**result, **decision, **check}


def outcome(rows, j):
    issues = [r["results"][j] for r in rows]
    anchor = [r for r in rows if r.get("level", -1) >= 0] if j == -1 else []
    return {
        "met": sum(bool(x["met"]) for x in issues),
        "eligible": sum(bool(x["minimal"]) for x in issues),
        "size": dict(Counter(str(x["size"]) for x in issues)),
        "eligible_sizes": dict(
            Counter(str(min((a.bit_count() for a in x["minimal"]), default=0)) for x in issues)
        ),
        "tied_jobs": sum(bool(x["tied"]) for x in issues),
        "invalid_jobs": sum(bool(x["invalid"]) for x in issues),
        "three_only": sum(x["size"] == 3 for x in issues),
        "override_all": sum(x["all"] for x in issues),
        "unneeded": sum(x["redundant"] for x in issues),
        "excess": sum(x["excess"] for x in issues),
        "top": sum(x["top_works"] for x in issues),
        "required": sum(x["top_required"] for x in issues),
        "alert_has_choice": sum(x["top_decidable"] for x in issues),
        "top_selected": sum(bool(r["mask"] & (1 << r["priority"][0])) for r in anchor),
    }


def support(r, which="level", lower=1):
    return r.get(which, -1) >= lower and r.get("held_" + which, -1) >= lower


def endpoints(rows):
    eligible = [r for r in rows if r.get("level", -1) >= 1]
    obj = {}
    for name, level in (("nominal", 1), ("five", 501), ("exact", None)):
        selected = [r for r in eligible if level is None or r["level"] >= level]
        issues = Counter(
            key
            for r in selected
            for key in (r["held"] if level == 1 else r["held_at_report"] if level is None else {})
            if key != "supported"
        )
        obj[name] = {
            "n": len(selected),
            "support": sum(r["held_level"] >= (level or r["level"]) for r in selected),
            "jobs_by_reason": dict(issues) if level != 501 else None,
        }
    return obj


def describe(rows):
    c = ds.summary(rows)
    live = [r for r in rows if r.get("level", -1) >= 1]
    actions = [r for r in live if support(r)]
    c.update(
        {
            "early": sum(r["early"] for r in rows),
            "silent": sum(not r["active"] and not r["early"] for r in rows),
            "delay": dict(Counter(str(r["delay"]) for r in rows if r["active"])),
            "all_calls": sum(r["calls"] for r in rows),
            "invalid": sum(r["invalid"] for r in rows),
            "extra_checks": sum(r["boundary"] for r in rows),
            "whole_job": outcome(rows, 0),
            "anchor": outcome(rows, -1),
            "all_masks": sum(all(x["minimal"] for x in r["results"]) for r in rows),
            "all_masks_two": sum(
                all(any(a.bit_count() <= 2 for a in x["minimal"]) for x in r["results"])
                for r in rows
            ),
            "constant_actual": sum(not r["cases"] for r in actions),
            "gate_actual": sum(bool(r["single_gate"]) for r in actions),
            "other_actual": sum(bool(r["cases"]) and not r["single_gate"] for r in actions),
            "avoidable_pins_anchor": sum(
                len(r["keys"]) - r["mask"].bit_count() for r in actions if r["results"][-1]["all"]
            ),
            "claims_audit": endpoints(rows),
        }
    )
    if (
        sum(c[k] for k in ("constant_actual", "gate_actual", "other_actual"))
        != c["claims"]["all"][1]
    ):
        raise ValueError("Bad classification of supported actions")
    return c


def reports(rows):
    items = {}
    for q in data.TASKS:
        series = [r["times"][q] for r in rows if q in r["times"]]
        items[q] = {
            "jobs": len(series),
            "local": sum(x["local"] for x in series),
            "ranked": sum(x["ranked"] for x in series),
            **{
                k: median(x[k] for x in series)
                for k in (
                    "initial",
                    "installed",
                    "held",
                    "override",
                    "change_ratio",
                    "override_ratio",
                )
            },
        }
    return items


def paired(rows):
    result = {}
    for name, level in (("nominal", 1), ("five", 501), ("exact", None)):
        cases = [r for r in rows if "subset" in r and r["level"] >= (level or 1)]
        views = {}
        for tag, sub in [
            ("complete", cases),
            ("small_first", [r for r in cases if r["small_first"]]),
            ("large_first", [r for r in cases if not r["small_first"]]),
        ]:
            counts = Counter(
                (
                    r["held_level"] >= (level or r["level"]),
                    r["subset"]["held_level"] >= (level or r["level"]),
                )
                for r in sub
            )
            views[tag] = {
                "n": len(sub),
                "both": counts[True, True],
                "neither": counts[False, False],
                "full_only": counts[True, False],
                "small_only": counts[False, True],
            }
        m = views["complete"]
        if name == "nominal":
            views["paired"] = paired_test(m["small_only"], m["full_only"])
        result[name] = views
    return result


def summarize(rows):
    if len(rows) != et.COUNT or [r["index"] for r in rows] != list(range(et.COUNT)):
        raise ValueError("Missing or duplicate jobs")
    doc = {}
    for group in et.PROFILES:
        changed = [r for r in rows if r["group"] == group and not r["sham"]]
        sham = [r for r in rows if r["group"] == group and r["sham"]]
        omissions = {}
        for q in data.TASKS:
            remain = [r for r in changed if q not in r["keys"]]
            both = sum(support(r) and support(r, "constant") for r in remain)
            a = sum(support(r) for r in remain)
            b = sum(support(r, "constant") for r in remain)
            omissions[q] = {
                "n": len(remain),
                "rule": a,
                "constant": b,
                "gain": a - both,
                "loss": b - both,
            }
        doc[group] = {
            "change": describe(changed),
            "sham": describe(sham),
            "omitting": omissions,
            "queries": reports(changed),
        }
        if group == "primary":
            doc[group]["paired"] = paired(changed)
            doc[group]["sham_paired"] = paired(sham)
    return doc


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/engine"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    rows = [evaluate(*args) for args in et.stream(args.out)]
    doc = summarize(rows)
    summary = args.out / "study.json"
    decisions = args.out / "decisions.json.gz"
    if args.verify:
        with gzip.open(decisions, "rt") as file:
            if json.loads(summary.read_text()) != doc or json.load(file) != rows:
                raise ValueError("Archived study disagrees with measurements")
    else:
        content = json.dumps(rows, separators=(",", ":"), allow_nan=False).encode()
        with decisions.open("xb") as file:
            file.write(gzip.compress(content, mtime=0))
        with summary.open("x") as file:
            json.dump(doc, file, indent=2, allow_nan=False)
            file.write("\n")
    for tag, obj in doc.items():
        print(tag, obj["change"]["claims"], obj["change"]["contrast"], flush=True)


if __name__ == "__main__":
    main()
