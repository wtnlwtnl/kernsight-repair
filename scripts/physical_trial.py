"""Run (or replay) six randomized confirmation procedures on native CPU pipelines.

The live recorder and the reader make each request in the same order.
Unrequested arms are never executed in a sparse period. The later assessment
is shared across the six procedures and cannot affect any timing decision.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
import random
import tarfile
import time
from dataclasses import replace
from pathlib import Path

import imaging_runtime as rt
import imaging_trial as original
import requests

from kernsight import deadline_trial, deadlines, grades, jobs, minimal, monitor, pilot, ranges
from kernsight import policy_controls as pc

SEED = 54810519
PERIODS = ("rule", "repeat", "fixed", "switch", "required", "eight")
FILE = "physical.jsonl.gz"
DATA = "https://www2.eecs.berkeley.edu/Research/Projects/CS/vision/grouping/BSR/BSR_bsds500.tgz"
DIGEST = "3a5389cbe5267104855491ad9bad1ba77c5c9d081ab34d9a4211a19cef3c9c5d"
HELD = tuple(range(300, 500))
ALL = tuple(range(8))


def sources():
    paths = [Path(__file__)]
    paths.extend(Path(m.__file__) for m in (deadline_trial, pc, minimal, grades, ranges))
    return original.sources() | {
        p.name: rt.sha(p.read_bytes().replace(b"\r\n", b"\n")) for p in paths
    }


def add_test_set(engine, base, fetch):
    from PIL import Image

    path = base / "bsds500.tgz"
    if path.exists():
        data = path.read_bytes()
    elif fetch:
        response = requests.get(DATA, timeout=150)
        response.raise_for_status()
        data = response.content
    else:
        raise FileNotFoundError(path)
    if data.startswith(b"\x1f\x8b"):
        data = gzip.decompress(data)
    if rt.sha(data) != DIGEST:
        raise ValueError("BSDS500 archive mismatch")
    if not path.exists():
        with path.open("xb") as f:
            f.write(data)
    pix = {rt.sha(v[2]) for v in engine.inputs.values()}
    with tarfile.open(fileobj=io.BytesIO(rt.content(base, "bsds")), mode="r:") as old:
        names = {
            Path(x.name).name
            for x in old
            if x.isfile() and x.name.startswith("BSDS300/images/") and x.name.endswith(".jpg")
        }
    if len(names) != 300 or len(pix) != 300 or set(engine.inputs) != set(range(300)):
        raise ValueError("Repeated or missing BSDS300 input")
    check = hashlib.sha256()
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as arc:
        members = sorted(
            (
                x
                for x in arc
                if x.isfile()
                and x.name.startswith("BSR/BSDS500/data/images/test/")
                and x.name.endswith(".jpg")
                and not Path(x.name).name.startswith(".")
            ),
            key=lambda x: x.name,
        )
        for token, m in zip(HELD, members, strict=True):
            with Image.open(io.BytesIO(arc.extractfile(m).read())) as im:
                if im.mode != "RGB" or im.size not in ((481, 321), (321, 481)):
                    raise ValueError("Unexpected test input")
                buf = im.convert("RGBA").tobytes()
                name = Path(m.name).name
                digest = rt.sha(buf)
                if name in names or digest in pix:
                    raise ValueError("Test input overlap")
                names.add(name)
                pix.add(digest)
                check.update(buf)
                engine.inputs[token] = (*im.size, buf)
    return check.hexdigest()


def stream_for(index, purpose):
    return random.Random(f"{SEED}/{index}/{purpose}")


def specifications():
    designs = original.deployments()
    stream_for(0, "series").shuffle(designs)
    for base in designs:
        i = base["index"]
        yield {
            **{k: base[k] for k in ("index", "ops", "installed", "previous", "group")},
            "change": stream_for(i, "change").randint(20, 28),
            "periods": stream_for(i, "periods").sample(PERIODS, len(PERIODS)),
        }


def priorities(index, purpose, n):
    rng = stream_for(index, purpose)
    return [rng.sample(ALL, len(ALL)) for _ in range(n)]


def alternative(plan, mapping):
    """Convert the fixed or one-switch mapping to its minimal exception."""
    action = plan.rule.default
    other = [j for j, value in enumerate(mapping) if value != action]
    if other:
        d = max(other, key=int.bit_count)
        cases = ((d, mapping[d]),)
    else:
        cases = ()
    rule = deadlines.Rule(3, action, cases)
    if tuple(rule.lookup(j) for j in ALL) != mapping:
        raise ValueError("Unexpected comparator")
    return replace(plan, rule=rule)


class Traffic:
    def __init__(self, spec, engine=None, record=None):
        self.spec = spec
        self.engine = engine
        self.entries = []
        if (engine is None) == (record is None):
            raise ValueError("Choose a recorder or a replay")
        self.archived = iter(record) if record is not None else None

    def ask(self, phase, token, order):
        phase_time = phase not in ("edge", "warm")
        binding = self.spec["previous" if phase in ("warm", "prior") else "installed"]
        if self.archived is None:
            item = self.engine.block(self.spec["ops"], True, token, order, binding, phase_time)
            self.entries.append([phase, item])
        else:
            tag, item = next(self.archived, (None, None))
            if tag != phase or item is None:
                raise ValueError("Missing or misplaced phase")
        t, arms, times, delta = item
        if t != token or list(arms) != list(order) or 0 not in arms or len(arms) != len(set(arms)):
            raise ValueError("Input or arm order changed")
        measured, valid = {}, {}
        for a, durations, differences in zip(arms, times, delta, strict=True):
            if (
                len(durations) != 3
                or len(differences) != 3
                or any(type(v) is not int or not 0 <= v <= 255 for v in differences)
                or any(type(v) is not int or (v <= 0 if phase_time else v != 0) for v in durations)
                or (a == 0 and any(differences))
            ):
                raise ValueError("Bad physical observation")
            measured[a] = tuple(durations)
            valid[a] = not any(differences)
        if not phase_time:
            return valid
        if phase in ("prior", "current"):
            return jobs.Observation(measured[0], (1, 1, 1))
        return pilot.Block(t, tuple(arms), measured, valid)

    def close(self):
        if self.archived is not None and any(True for _ in self.archived):
            raise ValueError("Extra output after the final observation")


def confirmation(traffic, name, plan, tokens, orders):
    """The branch for a sparse period reads only what the current trial needs."""
    dense = name in ("required", "eight")
    trial = deadline_trial.Trial(plan)
    taken = []
    cost = plan.screening
    start = time.perf_counter_ns()
    for t, ordering in zip(tokens[: plan.design.n], orders[: plan.design.n], strict=True):
        needed = (ALL if name == "eight" else plan.arms) if dense else trial.needed
        if not needed:
            break
        row = traffic.ask(name, t, [a for a in ordering if a in needed])
        cost += len(row.order)
        if dense:
            taken.append(row.restrict(plan.arms))
        else:
            trial.add(row)
    guard = dict.fromkeys(plan.arms, True)
    raw = plan.confirm(taken, guard) if dense else trial.result()
    elapsed = time.perf_counter_ns() - start
    if dense:
        # Outside the timed period. Cross-check against omission on this same table.
        for block in taken:
            if trial.needed:
                trial.add(block.restrict(trial.needed))
        if trial.result().level != raw.level:
            raise ValueError("Dense and sparse replay differ")
    if (name != "eight" and cost != raw.cost) or raw.cost > 73:
        raise ValueError("Incorrect call accounting")
    return trial, raw, elapsed, cost


def run(spec, traffic):
    i, change = spec["index"], spec["change"]
    learn = stream_for(i, "learning").sample(range(200), 200)
    for token in learn[:3]:
        traffic.ask("warm", token, [0])
    chart = monitor.Stream.from_records(
        [
            traffic.ask("prior" if j < change else "current", t, [0])
            for j, t in enumerate(learn[3 : change + 15])
        ]
    )
    t = chart.first("combined", "contract", 1)
    active = t is not None and t >= change
    summary = {"alarm": t, "timely": active}
    if not active:
        return summary, {}, {}
    rank = chart.rank(t)
    target = minimal.Target(tuple(map(float, 1.5 * chart.expected[0])), rank[:2])
    screen = [
        traffic.ask("pilot", token, [x for x in order if x != 7])
        for token, order in zip(learn[60:63], priorities(i, "pilot", 3), strict=True)
    ]
    base = deadlines.plan(screen, target, rank)
    summary.update(rank=list(rank), limits=list(target.limits))
    if not base:
        return summary, {}, {}
    maps = pc.proposals(screen, target, rank, allow_open=False)
    plans = {
        name: alternative(base, maps[name]) if name in ("switch", "fixed") else base
        for name in PERIODS
    }
    summary["mask"] = base.rule.default
    series = priorities(i, "confirmation", base.design.n)
    finished = {}
    for name in spec["periods"]:
        finished[name] = confirmation(traffic, name, plans[name], learn[63:89], series)

    guards = dict.fromkeys(base.arms, True)
    for token, order in zip(rt.EDGES, priorities(i, "edges", len(rt.EDGES)), strict=True):
        valid = traffic.ask("edge", token, [x for x in order if x in guards])
        guards = {a: ok and valid[a] for a, ok in guards.items()}
    wall = {}
    summary["reports"] = results = {}
    for name, (trial, raw, elapsed, cost) in finished.items():
        final = trial.result(guards)
        if final.level > raw.level:
            raise ValueError("Guards upgraded a report")
        wall[name] = elapsed
        results[name] = {
            "choices": [final.rule.lookup(j) for j in ALL],
            "level": final.level,
            "before_guards": raw.level,
            "calls": cost,
            "pruned": final.cost,
        }

    # The same assessment is used even if every period abstained.
    test = stream_for(i, "test").sample(HELD, len(HELD))
    assessment = [
        traffic.ask("held", token, [a for a in order if a in base.arms])
        for token, order in zip(test, priorities(i, "hold", len(HELD)), strict=True)
    ]
    explicit = pc.Counts(assessment, target, base.arms[1:])
    validation = {}
    for name, plan in plans.items():
        k = len(assessment) // 2 + 1
        held = deadlines.Panel(plan, assessment, guards).level(k)
        if (held >= 1) != explicit.confirms(results[name]["choices"], k, guards):
            raise ValueError("Explicit and compressed assessment differ")
        validation[name] = held
    return summary, wall, validation


def collect(s, engine):
    traffic = Traffic(s, engine=engine)
    decision, elapsed, held = run(s, traffic)
    traffic.close()
    return {"case": s, "log": traffic.entries, "decision": decision, "ns": elapsed, "held": held}


def replay(s, record):
    if record["case"] != s:
        raise ValueError("Schedule changed")
    traffic = Traffic(s, record=record["log"])
    decision, elapsed, held = run(s, traffic)
    traffic.close()
    if record["decision"] != decision or record["held"] != held:
        raise ValueError("Physical verdict changed")
    if set(record["ns"]) != set(elapsed) or any(
        type(t) is not int or t <= 0 for t in record["ns"].values()
    ):
        raise ValueError("Incomplete timer")
    return record


def stream(out):
    env = json.loads((out / "machine.json").read_text())
    if (
        env["programs"] != sources()
        or len(env["cpus"]) != 1
        or env["seed"] != SEED
        or env["archive"] != DIGEST
        or len(env["additional_pixels"]) != 64
        or set(env["libraries"]) != set(rt.VERSIONS)
        or env["flags"] != list(rt.FLAGS)
    ):
        raise ValueError("Measurement source or environment changed")
    with gzip.open(out / FILE, "rt") as f:
        for spec, line in zip(specifications(), f, strict=True):
            yield replay(spec, json.loads(line))


def measure(out, base, fetch, resume, check):
    engine = rt.Engine(base)
    extra = add_test_set(engine, base, fetch)
    print("Verified 500 unique identifiers and decoded inputs", extra, flush=True)
    if check:
        return
    meta = dict(
        rt.environment(base),
        programs=sources(),
        cpus=sorted(os.sched_getaffinity(0)),
        seed=SEED,
        pixels_sha=engine.pixel_sha,
        additional_pixels=extra,
        archive=DIGEST,
    )
    if len(meta["cpus"]) != 1:
        raise ValueError("Use a single logical CPU")
    out.mkdir(exist_ok=True, parents=True)
    journal = out / "journal"
    info = out / "machine.json"
    if resume:
        if not journal.is_dir() or json.loads(info.read_text()) != meta:
            raise ValueError("Cannot resume this trial")
    else:
        journal.mkdir()
        with info.open("x") as f:
            f.write(json.dumps(meta, indent=2) + "\n")
    started = time.perf_counter()

    def recorded():
        for i, s in enumerate(specifications()):
            path = journal / f"{i:03}.json.gz"
            if path.is_file():
                with gzip.open(path, "rt") as f:
                    doc = json.load(f)
                replay(s, doc)
            else:
                doc = collect(s, engine)
                replay(s, doc)
                original.save(path, [doc])
            if i % 5 == 4:
                print(i + 1, "of 180", round(time.perf_counter() - started, 2), flush=True)
            yield doc

    original.save(out / FILE, recorded())


if __name__ == "__main__":
    cmd = argparse.ArgumentParser(description=__doc__)
    cmd.add_argument("--base", type=Path, default=Path("runs/imaging-env"))
    cmd.add_argument("--out", type=Path, default=Path("runs/physical"))
    cmd.add_argument("--fetch", action="store_true")
    picks = cmd.add_mutually_exclusive_group()
    picks.add_argument("--check", action="store_true", help="Check decoded input identities only")
    picks.add_argument("--verify", action="store_true")
    picks.add_argument("--resume", action="store_true")
    args = cmd.parse_args()
    if not args.verify:
        measure(args.out, args.base, args.fetch, args.resume, args.check)
    if not args.check:
        print(sum(1 for _ in stream(args.out)), "verified settings")
