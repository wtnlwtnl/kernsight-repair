"""Erase matches within each phase of recorded decisions and audit every pairing."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from pathlib import Path
from statistics import median

if __package__:
    from .pairing_reference import Checked
else:
    from pairing_reference import Checked

from kernsight import deadlines as dd

SOURCES = ("discovery", "original", "one")
METHODS = ("matched", "every")


def endpoints(panel, k):
    """First and last settings independently, including strict subset evidence."""
    record = {}
    for key, mask in (("job", 0), ("anchor", panel.rule.all)):
        a = panel.rule.lookup(mask)
        if isinstance(panel, Checked):
            hit = panel.interval(a, mask).low
            misses = [
                panel.interval(b, mask).least_misses
                for b in panel.arms
                if b != a and dd.within(b, a)
            ]
        else:
            hit = panel.hits(a, mask)
            misses = [panel.misses(b, mask) for b in panel.arms if b != a and dd.within(b, a)]
        record[key] = panel.good[a] and hit >= k and all(v >= k for v in misses)
    return record


def compare_panel(plan, rows, guard, k, *, switch=None, exhaustive=False):
    """Two audits of the same decision. No new pilot, reranking or measurements."""
    outcomes = {}
    checks = 0
    for tag, cls in zip(METHODS, (dd.Panel, Checked), strict=True):
        panel = cls(plan, rows, guard)
        entry = endpoints(panel, k)
        entry["level"] = panel.level(k)
        entry["fixed"] = panel.level(k, constant=True)
        if entry["anchor"] != (entry["level"] >= 0) or (entry["level"] > 0 and not entry["job"]):
            raise ValueError("Point comparisons inconsistent with reported ranges")
        if switch is not None:
            if switch.rule == plan.rule:
                entry["switch"] = entry["level"]
            elif not switch.rule.cases:
                entry["switch"] = entry["fixed"]
            else:
                other = cls(switch, rows, guard)
                entry["switch"] = other.level(k)
                if tag == "every":
                    checks += other.conditions
        if tag == "every":
            if exhaustive:
                brute_check(panel, k)
            for key, value in entry.items():
                if value > outcomes["matched"][key]:
                    raise ValueError("An all-matching claim exceeds the observed pairing")
            previous = outcomes["matched"]["level"]
            if previous > entry["level"]:
                failure = panel.failure(entry["level"] + 1, k)
                if not failure or not failure.allowed or failure.votes >= k:
                    raise ValueError("Missing explanation for lost support")
                entry["failure"] = {
                    "level": entry["level"] + 1,
                    "arm": failure.arm,
                    "mask": failure.deadlines,
                    "hit": failure.needs_hit,
                    "votes": failure.votes,
                    "required": k,
                    "witness": list(failure.witness),
                }
            checks += panel.conditions
        outcomes[tag] = entry
    return outcomes | {"conditions": checks}


def brute_check(panel, k):
    """Enumerate all deadline masks, check monotonicity and complete coverage at r=0."""
    by_arm = {}
    for a in panel.arms:
        sequence = [panel.interval(a, d) for d in range(panel.rule.all + 1)]
        for mask, smaller in enumerate(sequence):
            for i in range(panel.rule.width):
                bigger = sequence[mask | (1 << i)]
                if bigger.low > smaller.low or bigger.high > smaller.high:
                    raise ValueError("Violation of deadline monotonicity")
        by_arm[a] = sequence
    for constant in (True, False):
        passes = True
        for mask in range(panel.rule.all + 1):
            a = panel.rule.default if constant else panel.rule.lookup(mask)
            if not panel.good[a] or by_arm[a][mask].low < k:
                passes = False
            for b in panel.arms:
                if b != a and dd.within(b, a) and by_arm[b][mask].least_misses < k:
                    passes = False
        if passes != (panel.failure(1, k, constant=constant) is None):
            raise ValueError("Compressed and explicit deadline checks disagree")


def summary(rows):
    selected = [r for r in rows if "confirm" in r]
    summary = {
        "n": len(rows),
        "timely": sum(r["active"] for r in rows),
        "proposals": len(selected),
        "pairs": sum(r["mask"].bit_count() > 1 for r in selected),
        "nonconstant": sum(bool(r["cases"]) for r in selected),
        "conditions": sum(r[t]["conditions"] for r in selected for t in ("confirm", "assess")),
    }
    for tag in METHODS:
        counts = Counter()
        radii = []
        for r in selected:
            c, a = (r[t][tag] for t in ("confirm", "assess"))
            for key in ("anchor", "job"):
                counts["issued_" + key] += int(c[key])
                counts[key] += int(c[key] and a[key])
            counts["both_endpoints"] += int(c["anchor"] and c["job"] and a["anchor"] and a["job"])
            for key in ("fixed", "switch", "level"):
                if key in c:
                    counts["issued_" + key] += int(c[key] > 0)
                    counts[key] += int(min(c[key], a[key]) > 0)
            counts["at_report"] += int(c["level"] > 0 and a["level"] >= c["level"])
            counts["issued_nonconstant"] += int(c["level"] > 0 and bool(r["cases"]))
            joint = min(c["level"], a["level"])
            counts["nonconstant"] += int(joint > 0 and bool(r["cases"]))
            counts["bp500"] += int(joint >= 501)
            if joint > 0:
                radii.append(joint - 1)
        summary[tag] = dict(counts) | {"median_bp": median(radii) if radii else None}
    breakdown = Counter()
    for r in selected:
        matched, every = (min(r[t][tag]["level"] for t in ("confirm", "assess")) for tag in METHODS)
        if matched > 0 and every < 1:
            breakdown["complete_lost"] += 1
            where = [t for t in ("confirm", "assess") if r[t]["every"]["level"] < 1]
            breakdown["+".join(where)] += 1
            for t in where:
                failure = r[t]["every"]["failure"]
                breakdown["hit" if failure["hit"] else "miss"] += 1
        if matched >= 0 and every < 0:
            breakdown["anchor_lost"] += 1
        if every > 0 and every < matched:
            breakdown["narrower"] += 1
        if r["confirm"]["matched"]["level"] > max(r["confirm"]["every"]["level"], 0):
            breakdown["issued_reduced"] += 1
    summary["loss"] = dict(breakdown)
    return summary


def study(root):
    import policy_study as ps

    document = {}
    rows = []
    for source in SOURCES:
        sample = []
        with gzip.open(root / "deadlines" / (source + ".json.gz"), "rt") as f:
            previous = json.load(f)
        for c, prior in zip(ps.recordings(root, source), previous, strict=True):
            if (c.spec["index"], c.group, c.active) != (
                prior["index"],
                prior["group"],
                prior["active"],
            ):
                raise ValueError("Recorded trigger mismatch")
            if c.group != "standard":
                continue
            row = {"source": source, "index": c.spec["index"], "active": c.active}
            sample.append(row)
            p = dd.plan(c.rows[:3], c.target, c.rank) if c.active else None
            if (p.rule.default if p else None) != prior.get("mask"):
                raise ValueError("Changed proposal")
            if p is None:
                continue
            row.update(mask=p.rule.default, cases=[list(z) for z in p.rule.cases])
            row["confirm"] = compare_panel(
                p, c.fresh(p.design.n), c.guard, p.design.k, exhaustive=True
            )
            row["assess"] = compare_panel(p, c.held, c.guard, len(c.held) // 2 + 1, exhaustive=True)
            for phase, prefix in (("confirm", ""), ("assess", "held_")):
                if (
                    row[phase]["matched"]["level"] != prior[prefix + "level"]
                    or row[phase]["matched"]["fixed"] != prior[prefix + "constant"]
                ):
                    raise ValueError("Changed recorded levels")
        if len(sample) != 336 or len({r["index"] for r in sample}) != len(sample):
            raise ValueError("Incomplete release schedule")
        document[source] = summary(sample)
        rows.extend(sample)
    return document, rows


def finish(out, document, records, verify):
    path = out / "study.json"
    data = out / "decisions.jsonl.gz"
    if verify:
        with gzip.open(data, "rt") as f:
            if json.loads(path.read_text()) != document or records != [json.loads(s) for s in f]:
                raise ValueError("Archived decisions or summaries disagree")
    else:
        out.mkdir(parents=True, exist_ok=True)
        with data.open("xb") as f:
            payload = b"".join(
                (json.dumps(r, allow_nan=False, separators=(",", ":")) + "\n").encode()
                for r in records
            )
            f.write(gzip.compress(payload, mtime=0))
        with path.open("x") as f:
            json.dump(document, f, indent=2, allow_nan=False)
            f.write("\n")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("results"))
    cli.add_argument("--out", type=Path, default=Path("runs/pairing"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    document, rows = study(args.root)
    finish(args.out, document, rows, args.verify)
    for key, info in document.items():
        print(key, info["matched"]["level"], info["every"]["level"], info["loss"])


if __name__ == "__main__":
    main()
