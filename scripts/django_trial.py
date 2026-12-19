"""Replay public Django timing jumps with independent switches for version and call count."""

from __future__ import annotations

import argparse
import gzip
import json
import math
import random
import statistics
import time
from collections import Counter
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

import django_backend as backend
import django_data as d

from kernsight import attribution, batching, jobs, pilot

SEED = 470183
GRID = (1, 2, 4, 8, 16, 64, 256, 1024, 16384)
HOLD = 20
SIDES = ("old", "new")


def version():
    return backend.signature(
        (__file__, batching.__file__, attribution.__file__, jobs.__file__, pilot.__file__)
    )


def sequence(flags):
    """All jumps sharing a revision use one independent behavior panel."""
    r = random.Random(SEED)
    keys = sorted(d.PAIRS)
    r.shuffle(keys)
    for high in keys:
        chosen = [i for i, u in enumerate(flags) if u["revision_hi"] == high]
        r.shuffle(chosen)
        yield high, r.getrandbits(32), [(i, r.getrandbits(32)) for i in chosen]


def settings(case):
    return batching.Batches(case["old"]["number"], case["new"]["number"])


def requests(case, seed):
    """Reconstruct each command from the pinned flag and independent random seed."""
    rng = random.Random(seed)
    batches = settings(case)
    change = rng.randint(20, 28)
    tasks = []

    def step(stage, block, m, n=None):
        count = n if n is not None else batches.calls(m)
        side = "old" if m & batching.C else "new"
        tasks.append([stage, block, m, side, count])

    def shuffled(items):
        return rng.sample(items, len(items))

    for i in range(3):
        for m in shuffled(batches.arms):
            step("preheat", i, m)
    for i in range(change + 12):
        step("prefix", i, batches.arms[-1] if i < change else 0)
    for i in range(batching.HORIZON):
        for m in shuffled(batches.arms):
            step("matched", i, m)
    if case["revision_hi"] == 98569:
        for i in range(HOLD):
            for m, n in shuffled([(m, n) for m in (0, batching.C) for n in GRID]):
                step("curve", i, m, n)
    return change, tasks


def live(case, seed, exe, roots, suite):
    _, tasks = requests(case, seed)
    with ExitStack() as stack:
        clients = {
            side: stack.enter_context(backend.Backend(exe, roots[side], suite, seed=seed))
            for side in SIDES
        }
        for worker in clients.values():
            if worker.ask("load", case["test"]) != case["test"]:
                raise RuntimeError("Benchmark setup failed after successful preflight")
        rows = []
        for task in tasks:
            _, _, _, side, n = task
            reply = clients[side].ask("time", n)
            rows.append([task, reply])
            if isinstance(reply, dict):
                # A failed invocation invalidates this jump, including the other
                # choices. No attempt to replace a failed comparison by a miss.
                break
        return rows


def is_digest(s):
    return isinstance(s, str) and len(s) == 64 and len(bytes.fromhex(s)) == 32


def guard(panel):
    seen = panel["outputs"]
    if set(seen) != set(SIDES) or any(set(seen[k]) != set(d.METHODS) for k in SIDES):
        raise ValueError("Incomplete scope panel")
    changes, missing = [], []
    for name in d.METHODS:
        pair = [seen[side][name] for side in SIDES]
        for v in pair:
            if isinstance(v, dict) and list(v) == ["error"] and v["error"]:
                continue
            if not isinstance(v, list) or len(v) != 2 or not all(map(is_digest, v)):
                raise ValueError("Invalid observable")
        if any(isinstance(v, dict) or v[0] != v[1] for v in pair):
            missing.append(name)
        elif pair[0] != pair[1]:
            changes.append(name)
    return {
        "compatible": not (changes or missing),
        "different": changes,
        "missing": missing,
        "agree": len(d.METHODS) - len(changes) - len(missing),
    }


def replay(case, seed, entries, compatible):
    change, tasks = requests(case, seed)
    curve = []
    prefix = []
    saved = [[] for _ in range(batching.HORIZON)]
    if not 0 < len(entries) <= len(tasks):
        raise ValueError("Invalid record length")
    calls = 0
    for j, (task, answer) in enumerate(entries):
        if task != tasks[j]:
            raise ValueError("Code, count, stage or order changed")
        if isinstance(answer, dict):
            if list(answer) != ["error"] or not answer["error"] or j + 1 < len(entries):
                raise ValueError("Invalid failure record")
            return {"failed": answer["error"], "observations": j, "calls": calls}
        stage, i, m, side, n = task
        if type(answer) is not int or answer <= 0:
            raise ValueError("Invalid observation")
        calls += n
        if stage == "prefix":
            prefix.append(answer)
        elif stage == "matched":
            saved[i].append([m, answer])
        elif stage == "curve":
            curve.append((i, side, n, answer / n))
    if len(entries) != len(tasks):
        raise ValueError("Incomplete monitoring, trial, assessment or mechanism record")
    result = batching.analyze(settings(case), change, prefix, saved, compatible=compatible)
    result.update(failed=None, observations=len(entries), calls=calls, switch=change, curve=[])
    if curve:
        for n in GRID:
            row = {"number": n}
            for side in SIDES:
                x = [t for _, s, k, t in curve if s == side and k == n]
                if len(x) != HOLD:
                    raise ValueError("Incomplete curve")
                q = statistics.quantiles(x, n=4, method="inclusive")
                row[side] = {"median_ns": q[1], "q25": q[0], "q75": q[2]}
            result["curve"].append(row)
    return result


def check_interval(row, high, seed, units, flags):
    if row["revision_hi"] != high or row["guard_seed"] != seed:
        raise ValueError("Observation belongs to a different interval")
    if [x[0] for x in units] != [g["index"] for g in row["units"]]:
        raise ValueError("Wrong flags in interval")
    if set(row["sources"]) != set(SIDES):
        raise ValueError("Missing package provenance")
    for v in row["sources"].values():
        if v["files"] < 1 or not is_digest(v["digest"]):
            raise ValueError("Missing package digest")
    checked = guard(row["panel"])
    decisions = {}
    for (idx, s), record in zip(units, row["units"], strict=True):
        decisions[idx] = replay(flags[idx], s, record["entries"], checked["compatible"])
    return checked, decisions


def summarize(flags, units, panels):
    if list(range(len(flags))) != sorted(units):
        raise ValueError("Repeated or missing jump")
    groups = {}
    rows = []
    for i, f in enumerate(flags):
        unit = units[i]
        info = {
            "index": i,
            "revision_hi": f["revision_hi"],
            "method": f["test"].split(".")[-1],
            "number_before": f["old"]["number"],
            "number_after": f["new"]["number"],
            "ratio_asv": f["new"]["fit_s"] / f["old"]["fit_s"],
            "ratio_raw": f["new"]["median_s"] / f["old"]["median_s"],
            **unit,
        }
        if not unit["failed"]:
            ref = unit["assessment"]
            good = [k for k, v in ref["cells"].items() if v["minimal"]]
            info["supported"] = "+".join(sorted(good)) or "none"
        else:
            info["supported"] = "failed"
        groups.setdefault(d.key(f)[:2], []).append(info)
        rows.append(info)
    done = [v for v in rows if not v["failed"]]
    methods = {}
    for name in ["joint", "code", "bundle"]:
        z = [u["methods"][name] for u in done]
        best = {}
        for status in ["nominee", "confirmed", "retained"]:
            best[status] = dict(Counter(batching.LABEL[v[status]] for v in z))
        best.update(
            {
                k: sum(v[k] for v in z)
                for k in ("veto", "minimal", "strong_minimal", "excess", "late", "executions")
            }
        )
        best["code_candidates"] = sum(v["retained"] == batching.C and v["minimal"] for v in z)
        methods[name] = best
    groups_summary = []
    for (high, method), vals in sorted(groups.items()):
        groups_summary.append(
            {
                "revision_hi": high,
                "test": method,
                "jumps": [v["index"] for v in vals],
                "eligible": sum(bool(v.get("eligible")) for v in vals),
                "evidence": sorted({v["supported"] for v in vals}),
                "confirmed": sorted(
                    {
                        batching.LABEL[v["methods"]["joint"]["confirmed"]]
                        for v in vals
                        if not v["failed"]
                    }
                ),
            }
        )
    totals = {
        "jumps": len(rows),
        "intervals": len(panels),
        "tests": len(d.METHODS),
        "unique": len(groups),
        "executed": len(done),
        "number_changed": sum(v["number_before"] != v["number_after"] for v in rows),
        "driver_changed": sum(f["old"]["driver"] != f["new"]["driver"] for f in flags),
        "observations": sum(v["observations"] for v in rows),
        "calls": sum(v["calls"] for v in rows),
        "early": sum(v["early"] for v in done),
        "eligible": sum(v["eligible"] for v in done),
        "eligible_unique": sum(g["eligible"] > 0 for g in groups_summary),
        "agreement": sum(g["agree"] for g in panels.values()),
        "panels_passed": sum(g["compatible"] for g in panels.values()),
        "assessment": dict(Counter(v["supported"] for v in done)),
        "assessment_unique": dict(Counter("|".join(g["evidence"]) for g in groups_summary)),
        "code_at_old": sum(v["assessment"]["code_at_old_number"]["majority"] for v in done),
        "methods": methods,
    }
    return {"summary": totals, "groups": groups_summary, "panels": panels, "records": rows}


def rebuild(doc):
    flags = d.check(doc["flags"])
    if doc["version"] != version():
        raise ValueError("Different Django study version")
    if not is_digest(doc["benchmark"]["digest"]) or not doc["environment"]["python"].startswith(
        "3.12."
    ):
        raise ValueError("Unexpected benchmark environment")
    locks = dict(line.split("==") for line in d.LOCK.read_text().splitlines() if line)
    if doc["environment"]["dependencies"] != locks:
        raise ValueError("Dependencies differ from those in the study")
    units, panels = {}, {}
    for row, (hi, seed, block) in zip(doc["intervals"], sequence(flags), strict=True):
        summary, chosen = check_interval(row, hi, seed, block, flags)
        panels[str(hi)] = summary
        units.update(chosen)
    result = summarize(flags, units, panels)
    if any(not math.isfinite(t["ratio_asv"]) for t in result["records"]):
        raise ValueError("Nonfinite ASV estimates")
    return result


def save(path, doc):
    temp = path.with_suffix(".partial")
    with gzip.open(temp, "wt", encoding="utf8") as f:
        json.dump(doc, f, separators=(",", ":"), allow_nan=False)
    temp.replace(path)


def read(path):
    with gzip.open(path, "rt", encoding="utf8") as f:
        return json.load(f)


def run(out, folder, env, resume):
    temp = out / "progress"
    digest = version()
    exe, info = backend.environment(env)
    identity = temp / "version"
    if temp.exists():
        if not resume or identity.read_text() != digest:
            raise ValueError("Resume only using unchanged study code")
    else:
        temp.mkdir(parents=True)
        identity.write_text(digest)
    flags = d.observations(folder)
    intervals = []
    start = time.monotonic()
    with TemporaryDirectory() as workspace:
        suite = Path(workspace)
        bench = d.unpack(folder, suite)
        for hi, seed, group in sequence(flags):
            file = temp / f"{hi}.json.gz"
            if file.exists():
                row = read(file)
            else:
                with backend.workspace(folder, d.PAIRS[hi]) as (roots, sources):
                    # Compute behavior on separate processes. It is not passed
                    # to live() and cannot influence ordering or timing selection.
                    panel = backend.panel(exe, roots, suite, seed)
                    records = [
                        {"index": k, "entries": live(flags[k], s, exe, roots, suite)}
                        for k, s in group
                    ]
                    row = {
                        "revision_hi": hi,
                        "guard_seed": seed,
                        "panel": panel,
                        "sources": sources,
                        "units": records,
                    }
                save(file, row)
            check_interval(row, hi, seed, group, flags)
            intervals.append(row)
            print("Interval", hi, len(intervals), round(time.monotonic() - start, 1), flush=True)
    return {
        "version": digest,
        "benchmark": bench,
        "environment": info,
        "flags": flags,
        "intervals": intervals,
    }


def check_source(folder, doc):
    d.prepare(folder)
    if d.observations(folder) != doc["flags"]:
        raise ValueError("Raw ASV data differ from archived settings")
    with TemporaryDirectory() as tmp:
        if d.unpack(folder, Path(tmp)) != doc["benchmark"]:
            raise ValueError("Benchmark source differs")
    for row in doc["intervals"]:
        with backend.workspace(folder, d.PAIRS[row["revision_hi"]]) as (_, sources):
            if row["sources"] != sources:
                raise ValueError("Framework code differs")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/django"))
    parser.add_argument("--env", type=Path, default=Path("runs/django-env"))
    parser.add_argument("--out", type=Path, default=Path("runs/django"))
    group = parser.add_mutually_exclusive_group()
    for k in ("check-only", "preflight", "resume", "verify", "verify-source"):
        group.add_argument(f"--{k}", action="store_true")
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    archive = args.out / "django.json.gz"
    summary = args.out / "django.json"
    if args.verify or args.verify_source:
        if args.fetch:
            parser.error("Verify only, without fetching data")
        doc = read(archive)
        if args.verify_source:
            check_source(args.data, doc)
        result = rebuild(doc)
        if json.loads(summary.read_text()) != result:
            raise ValueError("Recorded decisions differ from confirmed ones")
    else:
        d.prepare(args.data, args.fetch)
        if args.check_only:
            print("Verified", len(d.observations(args.data)), "Django ASV jumps")
            return
        if args.preflight:
            backend.preflight(args.data, args.env)
            return
        if summary.exists() or archive.exists():
            raise FileExistsError("Choose a new destination")
        doc = run(args.out, args.data, args.env, args.resume)
        result = rebuild(doc)
        save(archive, doc)
        summary.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    main()
