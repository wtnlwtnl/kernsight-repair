"""A fully randomized old/live monitor followed by fresh serial order confirmations."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import random
import secrets
import time
import zipfile
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path
from statistics import median

import order_trial
import requests

from kernsight import deadlines, minimal, monitor, order_rule, serial, shadow
from kernsight import policy_controls as pc

rt = order_trial.rt
p = order_trial.p
original = p.original
SEED = 20947129
FILE = "releases.jsonl.gz"
MANIFEST = Path(__file__).resolve().parents[1] / "manifests" / "div2k.json"
PANELS = {"bsds": p.HELD, "large": tuple(range(801, 901))}
AREA = 481 * 321
SHORT = ("top2", "time", "excess", "paired")
RULES = ("serial", "run", "two", "ordinary", "fixed", "switch", *SHORT)


def sources():
    paths = [Path(__file__), MANIFEST, Path(serial.__file__), Path(shadow.__file__)]
    return order_trial.sources() | {
        f.name: rt.sha(f.read_bytes().replace(b"\r\n", b"\n")) for f in paths
    }


def images():
    return json.loads(MANIFEST.read_text())


def add_large(engine, data, fetch):
    from PIL import Image

    desc = images()
    path = data / Path(desc["source"]).name
    if fetch and not path.exists():
        data.mkdir(parents=True, exist_ok=True)
        response = requests.get(desc["source"], timeout=150)
        response.raise_for_status()
        if rt.sha(response.content) != desc["sha256"]:
            raise ValueError("DIV2K archive changed")
        with path.open("xb") as f:
            f.write(response.content)
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != desc["sha256"]:
            raise ValueError("Wrong DIV2K archive")
    seen = {rt.sha(item[2]) for item in engine.inputs.values()}
    if len(seen) != 500 or set(engine.inputs) != set(range(500)):
        raise ValueError("Need separate BSDS300 and 200 test photos")
    code = hashlib.sha256()
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if n.endswith(".png")]
        if len(names) != 100:
            raise ValueError("Missing validation data")
        for key, (i, w, h, digest) in zip(PANELS["large"], desc["images"], strict=True):
            name = f"DIV2K_valid_LR_bicubic/X2/{i:04}x2.png"
            if key != i or name not in names:
                raise ValueError("Image identity changed")
            with Image.open(z.open(name)) as im:
                if (
                    im.mode != "RGB"
                    or im.size != (w, h)
                    or not (16 <= w <= 1024 and 16 <= h <= 1024)
                ):
                    raise ValueError("Wrong image input")
                pixels = im.convert("RGBA").tobytes()
            if rt.sha(pixels) != digest or digest in seen:
                raise ValueError("Different or duplicate pixels")
            seen.add(digest)
            engine.inputs[i] = (w, h, pixels)
            code.update(pixels)
    return code.hexdigest()


def rng(i, tag):
    return random.Random(f"{SEED}/{i}/{tag}")


def specifications():
    designs = original.deployments()
    rng(0, "series").shuffle(designs)
    for s in designs:
        i = s["index"]
        yield {
            **{k: s[k] for k in ("index", "group", "ops", "installed", "previous")},
            "m": rng(i, "change").randint(4, 12),
        }


class Choices:
    def __init__(self, record=None):
        if record is not None and type(record) is not list:
            raise ValueError("Expected archived bits")
        self.record = record
        self.values = []

    def draw(self):
        i = len(self.values)
        if self.record is None:
            bit = secrets.randbits(1)
        else:
            if i >= len(self.record):
                raise ValueError("Missing assignment")
            bit = self.record[i]
        if type(bit) is not int or bit not in (0, 1):
            raise ValueError("Invalid order bit")
        self.values.append(bit)
        return bit

    def close(self):
        if self.record is not None and self.record != self.values:
            raise ValueError("Unused assignments")


@dataclass
class Action:
    rows: list = field(default_factory=list)
    choices: list = field(default_factory=list)
    guards: dict = field(default_factory=dict)
    panels: dict = field(default_factory=dict)


@dataclass
class Episode:
    spec: dict
    ref: shadow.Reference
    monitor: list
    signals: dict
    rankings: dict
    plans: dict = field(default_factory=dict)
    actions: dict = field(default_factory=dict)


def paired_rank(pairs, reference):
    if len(pairs) != 8:
        raise ValueError("Eight observations needed")
    matrix = []
    for x, y in pairs:
        cost = max(4 * sum(x), 20 * sum(x) - 15 * sum(reference.twice))
        matrix.append(tuple(Fraction(20 * (a - b), cost) for a, b in zip(x, y, strict=True)))
    score = [median(column) for column in zip(*matrix, strict=True)]
    return tuple(sorted(range(3), key=lambda j: -score[j]))


def triggers(spec, base, observations):
    if len(base) != 16 or len(observations) != 24:
        raise ValueError("Incomplete monitored period")
    stream = monitor.Stream.from_records([*base, *(x for x, _ in observations)])
    ref = shadow.Reference.from_times([x.durations for x in base])
    watch = serial.Watch()
    simple = shadow.Watch()
    pairs = [(x.durations, y.durations) for x, y in observations]
    for x, y in pairs:
        value = ref.vote(x, y)
        if watch.alarm is None:
            watch.add(value)
        simple.add(value)
    two = stream.first("combined", "contract", 1)
    times = dict.fromkeys(RULES, watch.alarm)
    times.update(run=simple.first[8], two=two - 15 if two is not None else None)
    orders = {}
    for name, t in times.items():
        if t is None or t <= spec["m"] or spec["group"] == "sham":
            continue
        if name == "paired":
            order = paired_rank(pairs[t - 8 : t], ref)
        else:
            order = stream.rank(15 + t, name if name in ("excess", "time") else "projection")
        orders[name] = order
    return Episode(spec, ref, pairs, times, orders)


def nominate(episode, screen):
    for name, ranking in episode.rankings.items():
        rank = ranking[:2] if name in SHORT else ranking
        target = minimal.Target(tuple(v * 0.75 for v in episode.ref.twice), rank[:2])
        base = deadlines.plan(screen, target, rank)
        if not base:
            continue
        if name in ("fixed", "switch"):
            maps = pc.proposals(screen, target, rank, allow_open=False)
            base = p.alternative(base, maps[name])
        if name not in ("ordinary", "two"):
            base = serial.prepare(base, episode.signals[name])
        if not base:
            continue
        if base.cost != (64 if name in SHORT else 73):
            raise ValueError("Unexpected physical schedule")
        episode.plans[name] = base


def run(spec, traffic, bits):
    i = spec["index"]
    train = rng(i, "inputs").sample(range(200), 200)
    for token in train[:3]:
        traffic.ask("warm", token, [0])
    reference = [traffic.ask("prior", token, [0]) for token in train[3:19]]
    observations = []
    for j, token in enumerate(train[19:43]):
        label = "prior" if j < spec["m"] else "current"
        bit = bits.draw()
        order = ("prior", label) if bit else (label, "prior")
        slots = [traffic.ask(phase, token, [0]) for phase in order]
        observations.append((slots[bit], slots[1 - bit]))
    item = triggers(spec, reference, observations)
    if not item.rankings:
        return item
    pool = rng(i, "pilot")
    screen = [traffic.ask("pilot", t, pool.sample(range(7), 7)) for t in train[43:46]]
    nominate(item, screen)
    plans = {plan.rule.default: plan for plan in item.plans.values()}
    masks = sorted(plans)
    rng(i, "policies").shuffle(masks)
    for a in masks:
        plan = plans[a]
        action = item.actions[a] = Action()
        others = plan.arms[1:]
        pool = rng(i, f"confirm-{a}")
        for token in train[46 : 46 + plan.design.n]:
            template = (0, *pool.sample(others, len(others)))
            chosen = order_rule.Orientation(template, bits.draw())
            action.rows.append(traffic.ask("confirm", token, chosen.order))
            action.choices.append(chosen)
    for a in masks:
        guards = dict.fromkeys(plans[a].arms, True)
        pool = rng(i, f"guards-{a}")
        for token in rt.EDGES:
            ok = traffic.ask("edge", token, pool.sample(list(guards), len(guards)))
            guards = {k: v and ok[k] for k, v in guards.items()}
        item.actions[a].guards = guards
    order = rng(i, "panels").sample(list(PANELS), len(PANELS))
    for panel in order:
        pool = rng(i, panel)
        for a in pool.sample(masks, len(masks)):
            others = plans[a].arms[1:]
            pair = item.actions[a].panels[panel] = [[], []]
            for token in pool.sample(PANELS[panel], len(PANELS[panel])):
                template = (0, *pool.sample(others, len(others)))
                for bit in pool.sample((0, 1), 2):
                    arrangement = template[::-1] if bit else template
                    pair[bit].append(traffic.ask(panel, token, arrangement))
    return item


def record(spec, engine):
    traffic = p.Traffic(spec, engine=engine)
    bits = Choices()
    run(spec, traffic, bits)
    return {"spec": spec, "entries": traffic.entries, "bits": bits.values}


def replay(spec, doc):
    if spec != doc["spec"] or type(doc["bits"]) is not list:
        raise ValueError("Spec or orientations missing")
    traffic = p.Traffic(spec, record=doc["entries"])
    bits = Choices(doc["bits"])
    result = run(spec, traffic, bits)
    bits.close()
    traffic.close()
    return result


def stream(out):
    env = json.loads((out / "machine.json").read_text())
    if (
        env["programs"] != sources()
        or len(env["cpus"]) != 1
        or env["seed"] != SEED
        or env["archive"] != p.DIGEST
        or env["flags"] != list(rt.FLAGS)
        or not all(len(env[k]) == 64 for k in ("large", "pixels_sha", "additional_pixels"))
        or set(env["libraries"]) != set(rt.VERSIONS)
        or env["raw_sha256"] != rt.sha((out / FILE).read_bytes())
    ):
        raise ValueError("Different serial trial")
    with gzip.open(out / FILE, "rt") as f:
        for spec, line in zip(specifications(), f, strict=True):
            doc = json.loads(line)
            yield replay(spec, doc), doc


def collect(journal, engine):
    start = time.perf_counter()
    for index, spec in enumerate(specifications(), 1):
        path = journal / f"{index:03}.json.gz"
        lock = journal / f"{index:03}.pending"
        if path.exists():
            with gzip.open(path, "rt") as f:
                doc = json.load(f)
            replay(spec, doc)
        else:
            with lock.open("x") as f:
                f.write(json.dumps(spec) + "\n")
                f.flush()
                os.fsync(f.fileno())
            doc = record(spec, engine)
            replay(spec, doc)
            original.save(path, [doc])
            lock.unlink()
        print(
            index,
            "of 180",
            spec["group"],
            len(doc["bits"]),
            round(time.perf_counter() - start, 1),
            flush=True,
        )
        yield doc


def measure(args):
    out = args.out
    engine = rt.Engine(args.data)
    extra = p.add_test_set(engine, args.data, args.fetch)
    large = add_large(engine, args.div2k, args.fetch)
    print("Decoded the 600 separate images", large, flush=True)
    if args.check:
        return
    env = dict(
        rt.environment(args.data),
        programs=sources(),
        cpus=sorted(os.sched_getaffinity(0)),
        seed=SEED,
        pixels_sha=engine.pixel_sha,
        additional_pixels=extra,
        archive=p.DIGEST,
        large=large,
    )
    if len(env["cpus"]) != 1:
        raise ValueError("Use a single logical processor")
    out.mkdir(exist_ok=True, parents=True)
    journal = out / "journal"
    machine = out / "machine.json"
    if args.resume:
        if not journal.is_dir() or json.loads(machine.read_text()) != env:
            raise ValueError("Different trial source or environment")
    else:
        journal.mkdir()
        with machine.open("x") as f:
            f.write(json.dumps(env, indent=2) + "\n")
    original.save(out / FILE, collect(journal, engine))
    env["raw_sha256"] = rt.sha((out / FILE).read_bytes())
    done = out / "new.tmp"
    with done.open("x") as f:
        f.write(json.dumps(env, indent=2) + "\n")
    done.replace(machine)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data", type=Path, default=Path("runs/imaging-env"))
    cli.add_argument("--div2k", type=Path, default=Path("runs/div2k"))
    cli.add_argument("--out", type=Path, default=Path("runs/serial-images"))
    cli.add_argument("--fetch", action="store_true")
    options = cli.add_mutually_exclusive_group()
    options.add_argument("--check", action="store_true")
    options.add_argument("--resume", action="store_true")
    options.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    if not args.verify:
        measure(args)
    if not args.check:
        print(sum(1 for _ in stream(args.out)), "verified settings")
