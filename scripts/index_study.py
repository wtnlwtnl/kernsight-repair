"""Verify the two optional forward edits against preserved names, tests and timing targets."""

from __future__ import annotations

import argparse
import json
import statistics as st
from collections import defaultdict
from dataclasses import asdict
from pathlib import Path

import fixture_study as fs
import index_trial as it

from kernsight import grades, packages, pilot, simultaneous


def guard(probes, panels, era):
    expectation = {}
    changed = {}
    for label in it.fi.PANELS[era]:
        base = [panels[era, 0, label, s] for s in it.SESSIONS]
        a, b = map(fs.passing, base)
        if not (a & b):
            raise ValueError("No stable witnesses")
        expectation[label] = a & b
        changed[label] = sorted(a ^ b)
    if any(probes[era, 0, k].get("exit") != 0 for k in it.ft.PROBES):
        raise ValueError("Invalid installed probe")
    roles = {}
    for arm in it.ROLES:
        observed = []
        for seed in it.SESSIONS:
            failed = []
            lost = set()
            discovery = []
            for label, expected in expectation.items():
                row = panels[era, arm, label, seed]
                if row.get("exit") not in (0, 1) or row["collection_errors"]:
                    failed.append(label)
                lost.update(expected - fs.passing(row))
                if row.get("collected") != panels[era, 0, label, seed]["collected"]:
                    discovery.append(label)
            observed.append({"bad": failed, "lost": sorted(lost), "order_changes": discovery})
        diff = [k for k in it.ft.PROBES if probes[era, 0, k] != probes[era, arm, k]]
        roles[str(arm)] = {
            "probe_changes": diff,
            "modules": observed,
            "compatible": not diff and all(not any(v.values()) for v in observed),
        }
    return {
        "stable": {k: len(v) for k, v in expectation.items()},
        "unstable": changed,
        "roles": roles,
    }


def choose(blocks, cap, rule):
    if len(blocks) != 29 or len({r[1] for r in blocks}) != 29:
        raise ValueError("Expected three plus 26 fresh requests")
    target = fs.Budget(cap)
    rejected = {"unavailable": True, "eligible": 0}
    if rule == "simultaneous":
        samples = [fs.make_block(x, range(4)) for x in blocks[:18]]
        if any(x is None for x in samples):
            return rejected
        answer = simultaneous.decide(samples, target, (0, 1))
        return {"unavailable": False, "eligible": answer.mask, **asdict(answer)}
    if rule != "split":
        raise ValueError("Unsupported strategy")
    screen = [fs.make_block(x, range(4)) for x in blocks[:3]]
    if any(x is None for x in screen):
        return rejected
    pick = pilot.nominate(screen, target, (0, 1), rule="separate")
    if pick.mask:
        trial = grades.Trial(pick, 26)
        for row in blocks[-trial.design.n :]:
            if not trial.needed:
                break
            b = fs.make_block(row, trial.needed)
            if b is None:
                return rejected
            trial.add(b)
        d = trial.result()
    else:
        d = grades.decide(pick, (), 26)
    return {
        "unavailable": False,
        "eligible": d.eligible,
        **asdict(d),
        "votes": {str(k): list(v) for k, v in pick.counts.items()},
    }


def assess(blocks, cap, guards):
    if len(blocks) != 49 or len({x[1] for x in blocks}) != 49:
        raise ValueError("Requires 20 additional unused requests")
    methods = {}
    for rule in ("split", "simultaneous"):
        d = choose(blocks[:29], cap, rule)
        offer = d["eligible"]
        retained = offer if offer and guards[str(offer)]["compatible"] else 0
        methods[rule] = {**d, "after_veto": retained}
    held = {str(m): fs.timing(blocks[29:], m, cap, 0) for m in it.ROLES}
    for m, b in held.items():
        b["qualifies"] = b["comparable"] == 20 and b["hits"] > 10
    for m in (1, 2, 3):
        obs = held[str(m)]
        obs["minimal"] = obs["qualifies"] and not any(
            held[str(k)]["qualifies"] for k in range(1, m) if k & m == k
        )
    return {"limit_ns": cap, "methods": methods, "held": held}


def ordinary(blocks):
    if len(blocks) != 12 or len({x[1] for x in blocks}) != 12:
        raise ValueError("Incorrect number of project collections")
    result = {}
    for m in range(4):
        paired = []
        signature = 0
        sizes = []
        peak = []
        for _, _, row in blocks:
            a, b = row[0], row[m]
            if "peak_kib" in b:
                peak.append(b["peak_kib"])
            if not all(
                v.get("exit") == 0 and v["ran"] == 0 and v["n"] and v["collection_errors"] == 0
                for v in (a, b)
            ):
                continue
            sizes.append(b["n"])
            if (a["order"], a["n"]) != (b["order"], b["n"]):
                continue
            signature += a["names"] == b["names"]
            paired.append(b["ns"] / a["ns"])
        result[str(m)] = {
            "comparable": len(paired),
            "sizes": sorted(set(sizes)),
            "identical_names": signature,
            "median_ratio": fs.center(paired),
            "median_peak_kib": fs.center(peak),
        }
    return result


def adapt(table):
    result = []
    for idx, value in sorted(table.items()):
        n, seed, row = value
        if idx != len(result):
            raise ValueError("Missing block")
        result.append((n, seed, row))
    return result


def analyze(doc):
    probes = {}
    panels = {}
    groups = defaultdict(dict)
    traces = defaultdict(list)
    profiles = defaultdict(dict)
    for item in doc["calls"]:
        group, i, (era, m, _mode, label, n, seed, _suite) = item["task"]
        row = item["answer"]
        if group == "check":
            probes[era, m, label] = row
        elif group == "panel":
            panels[era, m, label, seed] = row
        elif group == "monitor":
            if i >= 0:
                traces[label].append((m, row))
        elif group == "hot":
            profiles[label][era + "-" + str(m)] = row
        else:
            count, token, block = groups[era, label].setdefault(i, (n, seed, {}))
            if (count, token) != (n, seed) or m in block:
                raise ValueError("Not matched")
            block[m] = row
    checks = {e: guard(probes, panels, e) for e in it.STUDIES}
    reports = {}
    for label, history in traces.items():
        switch = sum(m == "previous" for m, _ in history)
        if not 20 <= switch <= 28 or len(history) != switch + 12:
            raise ValueError("Invalid release schedule")
        if not all(fs.ok(r, 1000) and r["order"] == history[0][1]["order"] for m, r in history):
            reports[label] = {"invalid_stream": True}
            continue
        times = [r["ns"] for _, r in history]
        test = packages.threshold(times)
        active = test.alarm is not None and test.alarm >= switch
        rec = {
            "switch": switch,
            "active": active,
            "threshold": asdict(test),
            "warm_ns": st.median(times[:16]),
            "installed_ns": st.median(times[switch:]),
            "profiles": profiles[label],
        }
        for era in it.STUDIES:
            study = assess(adapt(groups[era, label]), test.limit_ns, checks[era]["roles"])
            if era == "early":
                study["end_to_end"] = {
                    k: v["after_veto"] if active else 0 for k, v in study["methods"].items()
                }
            rec[era] = study
        reports[label] = rec
    return {
        "calls": len(doc["calls"]),
        "failed_calls": sum("failure" in row["answer"] for row in doc["calls"]),
        "edits": doc["signature"],
        "panels": checks,
        "large": reports,
        "ordinary": {k: ordinary(adapt(groups[k, "control"])) for k in it.STUDIES},
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/index"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    doc = analyze(it.read(args.out))
    path = args.out / "study.json"
    if args.verify:
        if json.loads(path.read_text()) != doc:
            raise ValueError("Index outcomes changed")
    else:
        with path.open("x") as f:
            json.dump(doc, f, allow_nan=False, indent=2)
            f.write("\n")
    for name, d in doc["large"].items():
        for era in it.STUDIES:
            if d.get("invalid_stream"):
                print(name, era, "invalid reference")
                continue
            print(
                name,
                era,
                d["active"],
                d[era]["methods"]["split"]["after_veto"],
                {k: v["hits"] for k, v in d[era]["held"].items()},
            )
    print("Verified", doc["calls"], "observations.")


if __name__ == "__main__":
    main()
