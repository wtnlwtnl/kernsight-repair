"""Run or reconstruct a fixed sequence of small KernSight updates."""

from __future__ import annotations

import argparse
import gzip
import json
import os
import random
import re
import time
from pathlib import Path

import self_runtime as runtime

speed = runtime.speed
SEED = 48159926
BATCH = 8
CHANGE = 23
LENGTHS = {"previous": CHANGE, "installed": 12, "pilot": 3, "confirm": 26, "assess": 20}
OUTPUT = "requests.jsonl.gz"
CHECK = "preflight.json"


def counts(base):
    return {
        s: base["phases"]["second-base-" + s]["csv"]["pyrca_root_metric_topk.csv"]["rows"]
        for s in runtime.SPLITS
    }


def inventory(root):
    location = root / "legacy-speed"
    speed.check_report(location)
    return json.loads((location / "comparison.json").read_text())


def order(seq, key):
    values = list(seq)
    random.Random(f"{SEED}/{key}").shuffle(values)
    return values


def positions(base):
    n = (1 + 8 * sum(LENGTHS.values())) * BATCH
    table = {}
    for name, count in counts(base).items():
        if count < n:
            raise ValueError("Too few distinct alerts")
        indices = order(range(count), "positions/" + name)
        table[name] = [sorted(indices[i : i + BATCH]) for i in range(0, n, BATCH)]
    return [
        dict(zip(runtime.SPLITS, batch, strict=True)) for batch in zip(*table.values(), strict=True)
    ]


def path(mask, action):
    """Only the workload executor sees which of the old code paths are active."""
    if any(type(m) is not int or not 0 <= m < 8 for m in (mask, action)):
        raise ValueError("Unknown installation or optimization")
    return mask & ~action


def requests(base):
    all_positions = positions(base)
    i = 0
    for state in order(range(8), "transitions"):
        for phase, n in LENGTHS.items():
            for j in range(n):
                i += 1
                size = {"previous": 1, "installed": 1, "assess": 8}.get(phase, 7)
                arms = order(range(size), f"arms/{i}")
                spec = {
                    "token": i,
                    "transition": state,
                    "phase": phase,
                    "index": j,
                    "arms": arms,
                    "batch": runtime.pairs.digest(all_positions[i]),
                }
                yield spec, all_positions[i]
    if i != len(all_positions) - 1:
        raise ValueError("Incomplete input partition")


def sources():
    files = [
        Path(__file__),
        Path(runtime.__file__),
        Path(runtime.pairs.__file__),
        Path(speed.__file__),
    ]
    return {p.name: speed.sha(p) for p in files}


def header(model, base):
    env = {k: os.environ.get(k) for k in base["env"]}
    if (
        len(os.sched_getaffinity(0)) != 1
        or env != base["env"]
        or model.meta["versions"] != base["versions"]
    ):
        raise ValueError("Use the ordered legacy environment and one CPU")
    return {
        "sources": sources(),
        "runtime": model.meta,
        "affinity": sorted(os.sched_getaffinity(0)),
        "env": env,
        "seed": SEED,
        "records": counts(base),
    }


def ok(row):
    for k in ("wall", "cpu"):
        if len(row[k]) != 3 or any(type(v) is not int or v <= 0 for v in row[k]):
            raise ValueError("Expected three positive observed durations")
    if len(row["output"]) != 3 or not all(
        re.fullmatch("[0-9a-f]{64}", v) for v in [row["weights"], *row["output"]]
    ):
        raise ValueError("Unknown stage signature")
    for s in (*runtime.SPLITS, "lagged"):
        totals = row["status"][s]
        if sum(totals.values()) != BATCH or any(
            type(n) is not int or n <= 0 for n in totals.values()
        ):
            raise ValueError("Missing alert status")
    return all(set(v).issubset({"ok", "skipped"}) for v in row["status"].values())


def same(a, b):
    return all(a[k] == b[k] for k in ("output", "weights", "status"))


def verify_header(doc, base):
    if doc["sources"] != sources() or doc["records"] != counts(base) or len(doc["affinity"]) != 1:
        raise ValueError("Self-study identity changed")
    if (
        doc["env"] != base["env"]
        or doc["seed"] != SEED
        or doc["runtime"]["versions"] != base["versions"]
    ):
        raise ValueError("Historical dependencies changed")
    files = doc["runtime"]["inputs"]
    if "unified_event_inputs.csv" not in files or not any(
        k.endswith(".csv.gz") or ".part-" in k for k in files
    ):
        raise ValueError("Incomplete historical inputs")
    if any(info != base["inputs"][k] for k, info in files.items()):
        raise ValueError("Historical records changed")
    for s, n in counts(base).items():
        role = doc["runtime"]["roles"][s]
        if (
            role["count"] != n
            or not re.fullmatch("[0-9a-f]{64}", role["alerts"])
            or min(role["nodes"], role["sensor_rows"]) <= 0
        ):
            raise ValueError("Invalid runtime inventory")


def check_preflight(doc, base):
    verify_header(doc["identity"], base)
    if doc["batch"] != runtime.pairs.digest(positions(base)[0]):
        raise ValueError("Unexpected functional input")
    checks = doc["checks"]
    if [r["path"] for r in checks] != list(range(8)):
        raise ValueError("Missing preflight binding")
    if not all(
        ok(r["observation"]) and same(checks[0]["observation"], r["observation"]) for r in checks
    ):
        raise ValueError("Preflight behavior mismatch")


def check_event(row, spec):
    if row["spec"] != spec or [v["arm"] for v in row["values"]] != spec["arms"]:
        raise ValueError("Wrong request order, binding or input")
    mask = spec["transition"] if spec["phase"] != "previous" else 0
    by = {}
    for v in row["values"]:
        if v["path"] != path(mask, v["arm"]):
            raise ValueError("Different code path")
        rec = v["observation"]
        ok(rec)
        by[v["arm"]] = rec
    return by


def read(out, base):
    doc = json.loads((out / "machine.json").read_text())
    check_preflight(doc, base)
    with gzip.open(out / OUTPUT, "rt") as f:
        for (spec, _), stored in zip(requests(base), map(json.loads, f), strict=True):
            yield spec, check_event(stored, spec)


def run(args):
    out = args.out.resolve()
    base = inventory(args.root.resolve())
    os.chdir(speed.RUNTIME)
    out.mkdir(exist_ok=True, parents=True)
    model = runtime.Update(base)
    info = header(model, base)
    close = out / CHECK
    if args.preflight:
        if close.exists() or args.resume:
            raise FileExistsError("A functional panel is already present")
        batch = positions(base)[0]
        records = []
        for mask in range(8):
            answer = model.execute(batch, mask, inspect=True)
            records.append({"path": mask, "observation": answer})
            print("Checked", mask, answer["status"], flush=True)
        verification = {"identity": info, "batch": runtime.pairs.digest(batch), "checks": records}
        close.write_text(json.dumps(verification, indent=2) + "\n")
        check_preflight(verification, base)
        return

    doc = json.loads(close.read_text())
    check_preflight(doc, base)
    if doc["identity"] != info:
        raise ValueError("Setup changed after functional panel")
    journal = out / "requests.jsonl"
    archive = out / OUTPUT
    machine = out / "machine.json"
    if archive.exists() or args.resume != journal.exists() or args.resume != machine.exists():
        raise FileExistsError("Choose a new directory or specify a matching continuation")
    if args.resume:
        if json.loads(machine.read_text()) != doc:
            raise ValueError("Runtime mismatch")
        history = list(map(json.loads, journal.read_text().splitlines()))
    else:
        machine.write_bytes(close.read_bytes())
        history = []
    start = time.monotonic()
    with journal.open("a") as f:
        for index, (spec, batch) in enumerate(requests(base)):
            if index < len(history):
                check_event(history[index], spec)
                continue
            mask = 0 if spec["phase"] == "previous" else spec["transition"]
            values = []
            for a in spec["arms"]:
                chosen = path(mask, a)
                values.append(
                    {"arm": a, "path": chosen, "observation": model.execute(batch, chosen)}
                )
            row = {"spec": spec, "values": values}
            f.write(json.dumps(row, separators=(",", ":"), allow_nan=False) + "\n")
            f.flush()
            os.fsync(f.fileno())
            check_event(row, spec)
            if index % 5 == 0:
                print(
                    index,
                    spec["transition"],
                    spec["phase"],
                    spec["index"],
                    round(time.monotonic() - start, 2),
                    flush=True,
                )
    if index + 1 < len(history):
        raise ValueError("Unexpected extra observations")
    tmp = out / "batches.partial"
    tmp.write_bytes(gzip.compress(journal.read_bytes(), mtime=0))
    tmp.replace(archive)
    print("Read back", sum(1 for _ in read(out, base)), "requests")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("results"))
    parser.add_argument("--out", type=Path, default=Path("runs/self"))
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--resume", action="store_true")
    run(parser.parse_args())


if __name__ == "__main__":
    main()
