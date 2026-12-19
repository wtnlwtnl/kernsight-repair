"""Replay a source-level repair on the two teaching snapshots only.

Timing is real. No external application is loaded. Both input catalogues are
regenerated for every pair and no source change leaves the temporary workspace.
"""

from __future__ import annotations

import importlib.util
import json
import random
import shutil
import tempfile
import time
from dataclasses import asdict
from pathlib import Path

from kernsight import profiles, source_edits
from kernsight.jobs import Job
from kernsight.packages import threshold
from kernsight.verification import Gate, Pair, check

HERE = Path(__file__).resolve().parent


def module(folder):
    spec = importlib.util.spec_from_file_location("orders", folder / "orders.py")
    lib = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lib)
    return lib


def inputs(seed, duplicate=False):
    products = list(range(1800))
    random.Random(seed).shuffle(products)
    if duplicate:
        products[-1] = products[0]
    return products[::-1], products


def timed(fn, seed, duplicate=False):
    wanted, catalog = inputs(seed, duplicate)
    start = time.perf_counter_ns()
    out = fn(wanted, catalog)
    return time.perf_counter_ns() - start, out


def replay(out):
    report = {"status": "no_alarm", "trace_ns": []}
    old, new = HERE / "previous", HERE / "current"
    earlier, live = module(old), module(new)
    previous = (earlier.positions,)
    observed = (live.positions,)
    job = Job(previous)
    switch = 20
    rng = random.Random(803)
    for i in range(switch + 12):
        if i == switch:
            job.live = observed
        elapsed, _ = timed(job.live[0], rng.getrandbits(60))
        report["trace_ns"].append(elapsed)
        if i >= 15:
            detector = threshold(report["trace_ns"])
            if detector.alarm is not None:
                break
    report["monitor"] = asdict(detector)
    if detector.alarm is None or job.live is previous:
        report["status"] = "no_alarm" if detector.alarm is None else "early_alarm"
        return report
    request = rng.getrandbits(60)
    records = []
    for name, root, fn in (("previous", old, earlier.positions), ("current", new, live.positions)):
        args = inputs(request)
        _, p = profiles.capture(root, ["orders.py"], str(request), lambda f=fn, data=args: f(*data))
        (out / (name + ".json")).write_text(json.dumps(p, indent=2) + "\n", encoding="utf8")
        records.append(p["frames"])
    report["proposal"] = profiles.preview(old, new, out / "previous.json", out / "current.json")
    if report["proposal"]["candidate"] is None:
        report["status"] = "no_candidate"
        return report
    selected = source_edits.rank(old, new, ["orders.py"], *records)[0]
    patch = source_edits.propose(old, new, selected)

    def sample(candidate, audit):
        pairs = []
        batch = []
        for i in range(Gate().samples):
            seed = rng.getrandbits(60)
            duplicate = audit and i == 9
            first = bool(rng.getrandbits(1))
            arms = [None, None]
            for index in (1, 0) if first else (0, 1):
                arms[index] = timed((live.positions, candidate)[index], seed, duplicate)
            (c, x), (t, y) = arms
            pair = Pair(c, t, x == y, first)
            pairs.append(pair)
            batch.append({"seed": seed, "duplicate": duplicate, **asdict(pair)})
        ev = check(pairs, detector.limit_ns)
        report["audit" if audit else "screen"] = {
            "trials": batch,
            "result": asdict(ev),
            "reason": ev.reason,
        }
        return ev.accepted

    with tempfile.TemporaryDirectory() as folder:
        overlay = Path(folder) / "candidate"
        shutil.copytree(new, overlay, ignore=shutil.ignore_patterns("__pycache__"))
        source_edits.stage(patch, overlay)
        restored = module(overlay)
        if restored.describe(4) != live.describe(4):
            raise RuntimeError("Unrelated update lost")
        proposal = (restored.positions,)
        if not sample(proposal[0], False):
            report["status"] = "abstain"
        else:
            kept = job.commit(observed, proposal, lambda: sample(job.live[0], True))
            report["status"] = "kept" if kept else "rolled_back"
        # Independent illustration. It never changes the decision.
        report["duplicate_example"] = {
            "current": live.positions(["K"], ["K", "K"])[0],
            "candidate": restored.positions(["K"], ["K", "K"])[0],
        }
        report["original_binding_restored"] = job.live is observed
        report["first_index_for_duplicate"] = job.live[0](["K"], ["K", "K"])[0]
    return report


if __name__ == "__main__":
    out = Path("runs/source-demo")
    out.mkdir(parents=True, exist_ok=True)
    r = replay(out)
    (out / "evidence.json").write_text(json.dumps(r, indent=2) + "\n", encoding="utf8")
    print(r.get("monitor"))
    print(r.get("proposal", {}).get("candidate", {}).get("diff", ""))
    for stage in ("screen", "audit"):
        if stage in r:
            print(stage, r[stage]["reason"], r[stage]["result"])
    if "duplicate_example" in r:
        print("duplicate", r["duplicate_example"])
    print(r["status"], out / "evidence.json")
