"""Execute or replay the matched-versions trial on each eligible downstream package."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import random
import secrets
import time
from dataclasses import dataclass, field
from pathlib import Path

import downstream_trial as prior

from kernsight import deadlines, grades, minimal, order_rule, pilot, serial, shadow

rt = prior.rt
original = prior.old
SEED = 94782629
ARCHIVE = "blocks.jsonl.gz"


def panel(results):
    fedora = results / "fedora"
    owner, rows = original.qualification(fedora)
    guards = original.checks(owner, results / "live", results / "refresh")
    if not all(guards[a] for a in rt.ARMS):
        raise ValueError("A required compatibility check failed")
    summary = json.loads((fedora / "study.json").read_text())
    expected = {
        r["name"]: rt.signature(r["records"]["installed"])
        for r in rows
        if r["status"] == "eligible"
    }
    if (
        len(expected) != 25
        or len(rows) != 32
        or set(expected) != {k for k, s in summary["projects"].items() if s["status"] == "eligible"}
    ):
        raise ValueError("Original selection changed")
    return owner["runtime"], expected, summary


def identity(results):
    paths = [Path(__file__)]
    paths.extend(
        Path(m.__file__)
        for m in (minimal, pilot, deadlines, grades, order_rule, serial, shadow, prior)
    )
    return {
        "seed": SEED,
        "sources": prior.identity(results / "fedora")
        | {
            p.name: hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            for p in paths
        },
    }


def schedule(expected):
    names = sorted(expected)
    random.Random(SEED).shuffle(names)
    for name in names:
        yield name, random.Random(f"{SEED}/{name}/change").randint(4, 12)


@dataclass
class Episode:
    name: str
    change: int
    warm: list = field(default_factory=list)
    monitor: list = field(default_factory=list)
    pilot: list = field(default_factory=list)
    target: minimal.Target | None = None
    plan: deadlines.Plan | None = None
    choices: list = field(default_factory=list)
    rows: list = field(default_factory=list)
    assessment: list = field(default_factory=lambda: [[], []])
    launches: int = 0
    elapsed: int = 0
    failures: list = field(default_factory=list)
    clocks: list = field(default_factory=list)
    times: list = field(default_factory=list)


def decode(block, key, randomize, expected, trial):
    if block["spec"] != key or block["start"] <= 0:
        raise ValueError("Different workload, phase, input or template")
    bit = block["bit"]
    if randomize:
        if type(bit) is not int or bit not in (0, 1):
            raise ValueError("Missing recorded random bit")
    elif bit is not None:
        raise ValueError("Unexpected randomization")
    order = key[-1][::-1] if bit else key[-1]
    measured = []
    for arm, item in zip(order, block["items"], strict=True):
        if item["arm"] != arm:
            raise ValueError("Wrong execution order")
        result = item["result"]
        trial.launches += 1
        trial.elapsed += result["elapsed"]
        ok = (
            original.validate(result)
            and rt.signature(result) == expected
            and original.duration(result)
        )
        if not ok:
            trial.failures.append([*key[:3], arm])
        measured.append((arm, tuple(result["ns"][:2]) if ok else None))
        trial.clocks.append((item["before"], item["after"]))
        if ok:
            trial.times.append((key[1], arm, sum(result["ns"][:2])))
    return bit, measured


def episode(name, change, expected, obtain):
    trial = Episode(name, change)

    def ask(phase, i, arms, randomize=False):
        key = [name, phase, i, list(arms)]
        return decode(obtain(key, randomize), key, randomize, expected, trial)

    for j in range(16):
        _, pair = ask("warm", j, ["previous"])
        trial.warm.append(pair[0][1])
    for j in range(24):
        live = "previous" if j < change else "installed"
        bit, pair = ask("monitor", j, [live, "previous"], True)
        trial.monitor.append((bit, pair[bit][1], pair[1 - bit][1]))
    if trial.failures:
        return trial

    def bound(phase, i, template, randomize=False):
        bit, values = ask(phase, i, [rt.ARMS[a] for a in template], randomize)
        if randomize:
            trial.choices.append(order_rule.Orientation(template, bit))
        if any(t is None for _, t in values):
            return None
        elapsed = {rt.ARMS.index(a): t for a, t in values}
        return pilot.Block(i, tuple(elapsed), elapsed, dict.fromkeys(elapsed, True))

    def stream(tag):
        return random.Random(f"{SEED}/{name}/{tag}")

    ref = shadow.Reference.from_times(trial.warm)
    trial.target = minimal.Target(tuple(0.75 * v for v in ref.twice), (0, 1))
    rng = stream("pilot")
    trial.pilot = [bound("pilot", j, rng.sample(range(4), 4)) for j in range(3)]
    if trial.failures:
        return trial
    trial.plan = deadlines.plan(trial.pilot, trial.target, (0, 1))
    if not trial.plan or not serial.size(trial.plan.rule):
        return trial

    def ordered(rng):
        rest = trial.plan.arms[1:]
        return (0, *rng.sample(rest, len(rest)))

    rng = stream("confirm")
    n = 52 // len(trial.plan.arms)
    trial.rows = [bound("confirm", 3 + j, ordered(rng), True) for j in range(n)]
    rng = stream("assess")
    for i in range(20):
        template = ordered(rng)
        for bit in rng.sample((0, 1), 2):
            order = template[::-1] if bit else template
            trial.assessment[bit].append(bound("assess", 100 + i, order))
    return trial


def measured(key, randomize, runner):
    bit = secrets.randbits(1) if randomize else None
    order = key[-1][::-1] if bit else key[-1]
    items = []
    start = time.time_ns()
    for arm in order:
        before = prior.clock()
        result = runner.launch(key[0], arm)
        items.append({"arm": arm, "before": before, "result": result, "after": prior.clock()})
    return {"spec": key, "bit": bit, "items": items, "start": start}


def stream(out, results):
    _, expected, _ = panel(results)
    meta = json.loads((out / "machine.json").read_text())
    if len(meta["affinity"]) != 1 or meta != dict(identity(results), affinity=meta["affinity"]):
        raise ValueError("Different environment")
    with gzip.open(out / ARCHIVE, "rt") as f:

        def obtain(key, randomize):
            line = f.readline()
            if not line:
                raise ValueError("Measurement block missing")
            return json.loads(line)

        for name, m in schedule(expected):
            yield episode(name, m, expected[name], obtain)
        if f.readline():
            raise ValueError("Unexpected trailing records")


def run(args):
    out = args.out
    out.mkdir(exist_ok=True, parents=True)
    machine = out / "machine.json"
    journal = out / "journal.jsonl"
    lock = out / "pending.json"
    archive = out / ARCHIVE
    if (
        archive.exists()
        or lock.exists()
        or machine.exists() != args.resume
        or journal.exists() != args.resume
    ):
        raise ValueError("Wrong continuation state or interrupted trial")
    env, expected, _ = panel(args.results)
    meta = dict(identity(args.results), affinity=sorted(os.sched_getaffinity(0)))
    if len(meta["affinity"]) != 1:
        raise ValueError("Pin one logical CPU")
    with rt.setup(args) as (runner, runtime):
        if env != runtime:
            raise ValueError("Historical code, environment or package sources changed")
        if args.resume:
            if meta != json.loads(machine.read_text()):
                raise ValueError("Trial changed")
            previous = [json.loads(line) for line in journal.read_text().splitlines()]
        else:
            with machine.open("x") as f:
                f.write(json.dumps(meta, indent=2) + "\n")
            previous = []
        start = time.monotonic()
        pos = 0
        with journal.open("a") as f:

            def obtain(key, randomize):
                nonlocal pos
                pos += 1
                if pos <= len(previous):
                    return previous[pos - 1]
                with lock.open("x") as pending:
                    original.write(pending, {"index": pos, "spec": key})
                record = measured(key, randomize, runner)
                original.write(f, record)
                lock.unlink()
                if pos % 10 == 0:
                    print(pos, *key[:3], round(time.monotonic() - start, 2), flush=True)
                return record

            for j, (name, m) in enumerate(schedule(expected), 1):
                case = episode(name, m, expected[name], obtain)
                print(
                    "finished",
                    j,
                    "of",
                    len(expected),
                    name,
                    case.launches,
                    len(case.failures),
                    round(time.monotonic() - start, 2),
                    flush=True,
                )
            if pos < len(previous):
                raise ValueError("Unexpected extra blocks")
    temp = out / "new.tmp"
    temp.write_bytes(gzip.compress(journal.read_bytes(), mtime=0))
    temp.replace(archive)
    print("Verified launches", sum(t.launches for t in stream(out, args.results)))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    rt.arguments(cli)
    cli.add_argument("--results", type=Path, default=Path("results"))
    cli.set_defaults(out=Path("runs/serial-packages"))
    options = cli.add_mutually_exclusive_group()
    options.add_argument("--resume", action="store_true")
    options.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    if args.verify:
        print("Verified launches", sum(t.launches for t in stream(args.out, args.results)))
    else:
        run(args)
