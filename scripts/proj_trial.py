"""A time-ordered upgrade of the full historical PROJ C++ upstream test workload."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import platform
import random
import subprocess
import tempfile
import time
from collections import Counter
from decimal import Decimal
from pathlib import Path

import proj_runtime as rt

from kernsight import deadlines, grades, jobs, minimal, monitor, pilot

SEED = 36294100
OLD = "3400000"
NEW = "3410000"
CHANGE = 23
AFTER = 12
DRAWS = 20
NAMES = ("CRS", "Operations", "Factories", "I/O", "Others")
ARCHIVE = "launches.jsonl.gz"


def signature(value):
    return hashlib.sha256(json.dumps(value, separators=(",", ":")).encode()).hexdigest()


def source():
    names = [
        Path(__file__),
        *(
            Path(m.__file__)
            for m in (rt, rt.build, rt.views, deadlines, grades, jobs, minimal, monitor, pilot)
        ),
    ]
    return {
        x.name: hashlib.sha256(x.read_bytes().replace(b"\r\n", b"\n")).hexdigest() for x in names
    }


def family(name):
    group = name.lower()
    if group == "crs":
        return 0
    if group == "operation":
        return 1
    if group in ("factory", "factorywithtmpdatabase"):
        return 2
    if group == "io" or group.startswith(("json", "wkt")):
        return 3
    return 4


def duration(value):
    if not isinstance(value, str) or not value.endswith("s"):
        raise ValueError("Missing suite time")
    t = Decimal(value[:-1]) * 1000
    if not t.is_finite() or t < 0 or int(t) != t:
        raise ValueError("Invalid millisecond resolution")
    return int(t)


def extract(doc):
    suites, roster = [], []
    for s in doc["testsuites"]:
        cases = s["testsuite"]
        if s["tests"] != len(cases):
            raise ValueError("Incomplete test list")
        suites.append([s["name"], len(cases), duration(s["time"])])
        for test in cases:
            roster.append(
                [
                    s["name"],
                    test["name"],
                    test["status"],
                    test["result"],
                    bool(test.get("failures")),
                ]
            )
    if doc["tests"] != len(roster) or not roster:
        raise ValueError("Incomplete run")
    if len({(x[0], x[1]) for x in roster}) != len(roster):
        raise ValueError("Repeated identifier")
    return {
        "suites": suites,
        "gtest_ms": duration(doc["time"]),
        "failures": doc["failures"],
        "errors": doc["errors"],
        "disabled": doc["disabled"],
        "signature": signature(roster),
    }, roster


def stages(record):
    times = [0] * 5
    for name, n, t in record["suites"]:
        if type(t) is not int or t < 0 or type(n) is not int or n <= 0:
            raise ValueError("Invalid suite time or size")
        times[family(name)] += t
    if any(t <= 0 for t in times):
        raise ValueError("Empty or unmeasurable suite group")
    if (
        type(record["wall_ns"]) is not int
        or type(record["gtest_ms"]) is not int
        or record["wall_ns"] < record["gtest_ms"] * 10**6
        or record["gtest_ms"] + 1 < sum(times)
    ):
        raise ValueError("Inconsistent process, suite or test times")
    return tuple(times)


def valid(record, reference):
    return (
        record["status"] == record["failures"] == record["errors"] == 0
        and record["signature"] == reference
    )


def call(root, out, version, key):
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        data = Path(tmp).resolve() / "result.json"
        command = [rt.binary(root), "--gtest_color=no", f"--gtest_output=json:{data}"]
        environment = rt.env(root, version, key)
        begin = time.perf_counter_ns()
        process = subprocess.run(
            command,
            cwd=root / "build/test/unit",
            text=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            env=environment,
            check=False,
        )
        wall = time.perf_counter_ns() - begin
        if process.returncode or not data.exists():
            error = out / f"failure-{version}-{key}-{begin}.log"
            error.write_bytes(process.stdout)
            print("Failure details retained locally in", error, flush=True)
        if not data.exists():
            raise ValueError("Process did not produce a test report")
        summary, roster = extract(json.loads(data.read_text()))
        return {**summary, "wall_ns": wall, "status": process.returncode}, roster


def specs(phase, i, arms, version=NEW):
    entries = [(version, m) for m in arms] if version else list(arms)
    random.Random(f"{SEED}/{phase}/{i}").shuffle(entries)
    return [[phase, i, v, m] for v, m in entries]


def initialize():
    yield ["warm", 0, OLD, 0]
    yield ["warm", 1, NEW, 0]
    for i in range(CHANGE + AFTER):
        yield ["monitor", i, OLD if i < CHANGE else NEW, 0]


def chart(rows):
    return monitor.Stream.from_records([jobs.Observation(v, (1,) * len(NAMES)) for v in rows])


def run(execute, guard):
    """The next phase is generated only from completed earlier phases."""
    _, rank = rt.ordering(guard)
    order = rank[:3]
    history = []
    for spec in initialize():
        times, good = execute(spec)
        if not good:
            raise ValueError("Failed control or differing test inventory")
        if spec[0] == "monitor":
            history.append(times)
    series = chart(history)
    alarm = series.first("combined", "contract", 1)
    target = minimal.Target(tuple(map(float, 1.5 * series.expected[0])), order[:2])

    def block(phase, ticket, arms):
        elapsed, checked = {}, {}
        for spec in specs(phase, ticket, arms):
            elapsed[spec[-1]], checked[spec[-1]] = execute(spec)
        return pilot.Block(ticket, tuple(elapsed), elapsed, checked)

    choices = (0, *pilot.family(order))
    screen = [block("pilot", i, choices) for i in range(pilot.PILOT)]
    plan = deadlines.plan(screen, target, order)
    fresh = []
    if plan:
        fresh = [block("confirmation", i + 100, plan.arms) for i in range(plan.design.n)]
    held = [block("assessment", i + 200, range(16)) for i in range(DRAWS)]
    other = []
    for i in range(5):
        rows = []
        for spec in specs("release", i, [(v, k) for v in rt.build.ENGINES for k in (0, 15)], None):
            times, ok = execute(spec)
            if not spec[-1] and not ok:
                raise ValueError("Failed control")
            rows.append([*spec[2:], list(times), ok])
        other.append(rows)
    return series, alarm, target, order, screen, plan, fresh, held, other


def read(out):
    guard = json.loads((out / "guard.json").read_text())
    rt.validate(guard)
    meta = json.loads((out / "machine.json").read_text())
    roster = json.loads((out / "roster.json").read_text())
    signature0 = signature(roster)
    counts = Counter(t[0] for t in roster)
    if (
        not roster
        or any(t[-1] for t in roster)
        or len({(t[0], t[1]) for t in roster}) != len(roster)
        or meta["programs"] != source()
        or meta["seed"] != SEED
        or meta["guards"] != signature(guard)
        or len(meta["cpus"]) != 1
        or set(meta["links"]) != set(rt.build.ENGINES)
        or any(r["libsqlite3.so"] != guard["libraries"][v] for v, r in meta["links"].items())
        or len({r["libproj.so"] for r in meta["links"].values()}) != 1
        or len({r["libtiff.so"] for r in meta["links"].values()}) != 1
    ):
        raise ValueError("Changed runtime, sources or test population")
    with gzip.open(out / ARCHIVE, "rt") as f:
        log = [json.loads(line) for line in f]
    it = iter(log)

    def execute(spec):
        record = next(it, None)
        if not record or record["spec"] != spec:
            raise ValueError("Unexpected launch sequence")
        good = valid(record, signature0)
        if good and (
            [[name, n] for name, n, _ in record["suites"]] != [list(x) for x in counts.items()]
            or record["disabled"] != log[0]["disabled"]
        ):
            raise ValueError("Changed GoogleTest selection")
        return stages(record), good

    trial = run(execute, guard)
    if next(it, None) is not None:
        raise ValueError("Additional unplanned launch")
    return guard, roster, log, trial


def save(path, value):
    temp = path.with_suffix(".part")
    temp.write_text(json.dumps(value, allow_nan=False) + "\n")
    if path.exists():
        raise FileExistsError(path)
    temp.replace(path)


def measure(root, out, resume, preflight):
    journal = out / "journal"
    if (out / ARCHIVE).exists() or (journal.exists() and not resume):
        raise FileExistsError("Use --resume on the same incomplete study")
    journal.mkdir(exist_ok=True)
    guard = json.loads((out / "guard.json").read_text())
    rt.validate(guard)
    cpus = sorted(os.sched_getaffinity(0))
    if len(cpus) != 1 or rt.lineage(root) != {k: v for k, v in guard.items() if k != "review"}:
        raise ValueError("Use one CPU with exactly the checked databases and libraries")
    machine = {
        "programs": source(),
        "seed": SEED,
        "test_program": rt.build.digest(rt.binary(root)),
        "links": rt.linkage(root),
        "python": platform.python_version(),
        "arch": platform.machine(),
        "cpus": cpus,
        "guards": signature(guard),
    }
    meta = out / "machine.json"
    if not meta.exists():
        save(meta, machine)
    elif json.loads(meta.read_text()) != machine:
        raise ValueError("Changed code or environment")
    census = out / "roster.json"
    reference = json.loads(census.read_text()) if census.exists() else None
    start = time.perf_counter()
    log = []

    def execute(spec):
        nonlocal reference
        i = len(log)
        path = journal / f"{i:04}.json"
        if path.exists():
            record = json.loads(path.read_text())
            if record["spec"] != spec or reference is None:
                raise ValueError("Mismatched journal")
        else:
            summary, roster = call(root, out, *spec[2:])
            if reference is None:
                if i or not valid(summary, signature(roster)):
                    raise ValueError("Reference did not pass")
                reference = roster
                save(census, reference)
            record = {"spec": spec, **summary}
            save(path, record)
            print(i, spec[0], spec[1], round(time.perf_counter() - start, 2), flush=True)
        log.append(record)
        return stages(record), valid(record, signature(reference))

    if preflight:
        for i, spec in enumerate(initialize()):
            if i == 2:
                break
            if not execute(spec)[1]:
                raise ValueError("Preflight did not pass")
        return
    run(execute, guard)
    if len(list(journal.glob("*.json"))) != len(log) or machine["links"] != rt.linkage(root):
        raise ValueError("Changed archive or libraries")
    if rt.lineage(root) != {k: v for k, v in guard.items() if k != "review"}:
        raise ValueError("A database or library changed during collection")
    text = "".join(json.dumps(doc, allow_nan=False) + "\n" for doc in log)
    (out / ARCHIVE).write_bytes(gzip.compress(text.encode(), mtime=0))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("runs/proj-env"))
    cli.add_argument("--out", type=Path, default=Path("runs/proj"))
    cli.add_argument("--preflight", action="store_true")
    cli.add_argument("--resume", action="store_true")
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    if not args.verify:
        measure(args.root.resolve(), args.out, args.resume, args.preflight)
    if not args.preflight or args.verify:
        print("Verified", len(read(args.out)[2]), "launches")
