"""Replay predeclared SQL maintenance bundles across three DuckDB releases."""

from __future__ import annotations

import argparse
import contextlib
import gzip
import hashlib
import importlib.metadata
import json
import os
import platform
import random
import time
from dataclasses import asdict
from itertools import combinations
from pathlib import Path

import duck_runtime as dr

from kernsight import minimal, pilot, transaction
from kernsight import queries as q
from kernsight import service_levels as sl
from kernsight.jobs import Observation
from kernsight.monitor import Stream

HERE = Path(__file__).resolve().parent
START = 2348121
PANEL = (-1, -2, -3, -4)
PREVIOUS, CURRENT, PATCH = dr.ALL
SHADOW = tuple(range(7))
ALL = tuple(range(10))
COUNT = 70


def version():
    files = [
        HERE / name
        for name in ("duck_runtime.py", "duck_worker.py", "duck_trial.py", "../manifests/duck.json")
    ]
    files.extend(
        HERE.parent / "kernsight" / (f + ".py")
        for f in (
            "queries",
            "pilot",
            "minimal",
            "ranges",
            "service_levels",
            "jobs",
            "transaction",
            "monitor",
            "contrast",
            "verification",
        )
    )
    return {
        p.name: hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest() for p in files
    }


def schedule():
    rand = random.Random(START)
    specs = []
    for i, t in enumerate(combinations(q.TAGS, 3)):
        for fake in (False, True) if i % 4 == 0 else (False,):
            names = rand.sample(t, 3)
            specs.append(
                {
                    "keys": names,
                    "sham": fake,
                    "change": rand.randint(20, 28),
                    "seed": rand.getrandbits(62),
                }
            )
    rand.shuffle(specs)
    for i, item in enumerate(specs):
        yield dict(item, index=i)


def tickets(s):
    rand = random.Random(s["seed"])
    sizes = {"warm": 3, "timeline": s["change"] + 12, "live": 31, "shadow": 61, "held": 128}
    return {key: tuple(rand.getrandbits(62) for _ in range(n)) for key, n in sizes.items()}


def census():
    result = list(schedule())
    if len(result) != COUNT or len({tuple(sorted(x["keys"])) for x in result}) != 56:
        raise ValueError("Incomplete bundle list")
    seen = set()
    for s in result:
        for group in tickets(s).values():
            if len(set(group)) != len(group) or seen.intersection(group):
                raise ValueError("Overlapping request tokens")
            seen.update(group)
    return result


def oracle(keys, t):
    return tuple(q.oracle(key, t) for key in keys)


def fingerprint(answers):
    return hashlib.sha256(
        json.dumps(answers, allow_nan=False, separators=(",", ":")).encode()
    ).hexdigest()


def order(t, arms):
    return tuple(sorted(arms, key=lambda m: (random.Random(f"order:{t}:{m}").getrandbits(128), m)))


class Instance:
    def __init__(self, engines, spec):
        self.services = engines
        self.keys = tuple(spec["keys"])
        self.baseline = CURRENT if spec["sham"] else PREVIOUS
        self.active = 0
        self.previous = None
        self.hash = None
        self.faults = []
        self.witness = None

    def activate(self, mask):
        if type(mask) is not int or mask not in ALL:
            raise ValueError("Unknown statement binding")
        self.active = mask

    def measure(self, t, edge):
        if (t < 0) != edge:
            raise ValueError("Incorrect probe")
        if t != self.previous:
            self.witness = oracle(self.keys, t)
            self.hash = fingerprint(self.witness)
            self.previous = t
        m = self.active
        key = {8: self.baseline, 9: PATCH}.get(m, CURRENT)
        ns, answer = self.services[key].execute(self.keys, m if m < 8 else 0, t, True)
        actual = fingerprint(answer)
        if answer != self.witness or actual != self.hash:
            self.faults.append([t, m, actual])
            if m == 0:
                raise ValueError(
                    ("Installed result differs from independent reference", t, self.keys)
                )
        return ns, actual


def observe(run, t, arms):
    row = transaction.replay_block(run, t, arms, int, edge=t < 0)
    return [
        t,
        list(row.order),
        [list(row.elapsed[m]) for m in row.order],
        [row.valid[m] for m in row.order],
        run.hash,
    ]


def decode(x, keys, source=False):
    t, arms, ns, valid, digest = x
    if (
        len(digest) != 64
        or not set(digest) <= set("0123456789abcdef")
        or (source and digest != fingerprint(oracle(keys, t)))
        or any(len(v) != 3 for v in ns)
        or not set(arms) <= set(ALL)
        or tuple(arms) != order(t, arms)
    ):
        raise ValueError("Invalid deployment measurement")
    return pilot.Block(
        t,
        tuple(arms),
        dict(zip(arms, map(tuple, ns), strict=True)),
        dict(zip(arms, valid, strict=True)),
    )


def detect(trace, s):
    if len(trace) != s["change"] + 12 or any(len(row) != 3 for row in trace):
        raise ValueError("Incomplete job history")
    history = [Observation(tuple(row), (1, 1, 1)) for row in trace]
    stream = Stream.from_records(history)
    t = stream.first("combined", "contract", 1)
    rank = stream.rank(t) if t is not None else (0, 1, 2)
    target = minimal.Target(tuple(1.5 * stream.expected[0]), rank[:2], local=False)
    return t, rank, target


def install(run, rank, target, ids, record):
    def read(t, arms, edge):
        row = observe(run, t, arms)
        record.append(row)
        return decode(row, run.keys)

    kept = False
    try:
        run.activate(0)
        decision = sl.collect(rank, target, ids, PANEL, read)
        if decision.retained:
            run.activate(decision.retained)
            kept = True
        return decision
    finally:
        if not kept:
            run.activate(0)


def episode(spec, engines):
    run = Instance(engines, spec)
    ids = tickets(spec)
    run.activate(8)
    for t in ids["warm"]:
        run.measure(t, False)
    trace = []
    trail = []
    for i, t in enumerate(ids["timeline"]):
        if i == spec["change"]:
            run.activate(0)
        times, code = run.measure(t, False)
        if code != run.hash:
            raise ValueError("Different monitoring output")
        trace.append(list(times))
        trail.append(code)

    t, rank, target = detect(trace, spec)
    live = []
    active = t is not None and t >= spec["change"]
    reply = install(run, rank, target, ids["live"], live) if active else None
    installed = run.active
    if installed != (reply.retained if reply else 0):
        raise RuntimeError("Incorrect final state")
    run.activate(0)
    try:
        shadow = [observe(run, t, SHADOW) for t in ids["shadow"]] if active else []
        panel = [observe(run, t, ALL) for t in PANEL]
        held = [observe(run, t, ALL) for t in ids["held"]]
    finally:
        run.activate(0)
    return {
        "spec": spec,
        "times": trace,
        "expected": trail,
        "live": live,
        "decision": asdict(reply) if reply else None,
        "final": installed,
        "shadow": shadow,
        "panel": panel,
        "held": held,
        "mismatch": run.faults,
    }


def parse(doc, s, source=False):
    ids = tickets(s)
    if doc["spec"] != s or any(
        len(x) != 64 or (source and x != fingerprint(oracle(s["keys"], t)))
        for t, x in zip(ids["timeline"], doc["expected"], strict=True)
    ):
        raise ValueError("Different release history or answers")
    t, rank, target = detect(doc["times"], s)
    active = t is not None and t >= s["change"]
    lost = []

    def read(row, token, arms):
        b = decode(row, s["keys"], source=source)
        if b.token != token or set(b.order) != set(arms):
            raise ValueError("Unexpected ticket or action")
        lost.extend([b.token, m] for m in b.order if not b.valid[m])
        return b

    decision = None
    if active:
        it = iter(doc["live"])

        def observed(t, arms, edge):
            return read(next(it), t, arms)

        decision = sl.collect(rank, target, ids["live"], PANEL, observed)
        if (
            next(it, None) is not None
            or doc["decision"] != json.loads(json.dumps(asdict(decision)))
            or decision.cost > 78
            or sum(len(row[1]) for row in doc["live"])
            != decision.cost + 8 * int(decision.level >= 0)
        ):
            raise ValueError("Inconsistent sparse execution")
    elif doc["live"] or doc["decision"] is not None or doc["shadow"]:
        raise ValueError("Actions without a timely alarm")
    if doc["final"] != (decision.retained if active else 0):
        raise ValueError("Lost active version")

    def group(name, tokens, arms):
        return [read(row, key, arms) for row, key in zip(doc[name], tokens, strict=True)]

    shadow = group("shadow", ids["shadow"], SHADOW) if active else []
    panel = group("panel", PANEL, ALL)
    assessment = group("held", ids["held"], ALL)
    if lost != [x[:2] for x in doc["mismatch"]]:
        raise ValueError("Output checks disagree")
    return t, rank, target, decision, shadow, panel, assessment


def metadata(engines):
    return {
        "seed": START,
        "python": platform.python_version(),
        "threads": 1,
        "cpus": sorted(os.sched_getaffinity(0)),
        "engines": {k: e.env for k, e in engines.items()},
        "implementation": version(),
        "wheel_manifest": dr.RELEASES["versions"],
        "controller_numpy": importlib.metadata.version("numpy"),
    }


def save(path, contents):
    temp = path.with_suffix(".part")
    with temp.open("wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0, filename="") as f:
        for row in contents:
            f.write((json.dumps(row, separators=(",", ":"), allow_nan=False) + "\n").encode())
    temp.replace(path)


def stream(out, source=False):
    env = json.loads((out / "machine.json").read_text())
    if env["implementation"] != version() or env["seed"] != START:
        raise ValueError("Different study version")
    with gzip.open(out / "trials.jsonl.gz", "rt") as f:
        for s, line in zip(census(), f, strict=True):
            doc = json.loads(line)
            yield s, doc, parse(doc, s, source)


def measure(out, envs, resume):
    start = time.perf_counter()
    out.mkdir(exist_ok=True, parents=True)
    work = out / "journal"
    info = out / "machine.json"
    archive = out / "trials.jsonl.gz"
    if archive.exists() or (work.exists() and not resume):
        raise FileExistsError("Use a fresh output directory or resume a partial session")
    work.mkdir(exist_ok=True)
    with contextlib.ExitStack() as stack:
        engines = {k: stack.enter_context(dr.engine(envs, k)) for k in dr.ALL}
        data = metadata(engines)
        if info.exists():
            if not resume or json.loads(info.read_text()) != data:
                raise ValueError("Unexpected measurement environment")
        else:
            with info.open("x") as f:
                json.dump(data, f, indent=2)
                f.write("\n")
        specs = census()
        for s in specs:
            idx = s["index"]
            path = work / f"{idx:03}.json.gz"
            if path.exists():
                if not resume:
                    raise FileExistsError(path)
                with gzip.open(path, "rt") as f:
                    doc = json.load(f)
            else:
                doc = episode(s, engines)
                save(path, [doc])
            parse(json.loads(json.dumps(doc)), s, source=True)
            print(
                "completed", idx + 1, "of", COUNT, round(time.perf_counter() - start, 1), flush=True
            )

    def read_all():
        for i in range(COUNT):
            with gzip.open(work / f"{i:03}.json.gz", "rt") as f:
                yield json.load(f)

    save(archive, read_all())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=Path("runs/duck"))
    p.add_argument("--envs", type=Path, default=Path("runs/duck-env"))
    g = p.add_mutually_exclusive_group()
    for name in ("preflight", "resume", "verify", "verify-source"):
        g.add_argument("--" + name, action="store_true")
    args = p.parse_args()
    if args.preflight:
        dr.preflight(args.envs)
        return
    if not (args.verify or args.verify_source):
        measure(args.out, args.envs, args.resume)
    print("Checked", sum(1 for _ in stream(args.out, args.verify_source)), "upgrades and controls")


if __name__ == "__main__":
    main()
