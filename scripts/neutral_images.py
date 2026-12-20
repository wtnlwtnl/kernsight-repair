"""New orders on all 180 settings for each of two native workload schedules."""

from __future__ import annotations

import argparse
import gzip
import json
import os
import random
import time
from pathlib import Path

import serial_images as src

from kernsight import monitor, neutral, order_rule, serial, shadow

SEED = 83157613
AREA = 64
OFFSET = 1000
PANEL = ("full", "mixed_sizes")
RULES = ("binary", "revised", "run", "known")
ROOT = Path("runs/neutral-images")
p, rt = src.p, src.rt


def stamps():
    paths = [Path(__file__), Path(neutral.__file__)]
    return src.sources() | {x.name: rt.sha(x.read_bytes().replace(b"\r\n", b"\n")) for x in paths}


def rng(i, tag):
    return random.Random(f"{SEED}/{i}/{tag}")


def schedule():
    settings = []
    for row in src.original.deployments():
        i = row["index"]
        for panel in PANEL:
            positions = rng(i, "sizes").sample(range(1, 25), 8) if panel == PANEL[1] else []
            settings.append(
                {
                    **{k: row[k] for k in ("index", "group", "ops", "installed", "previous")},
                    "m": rng(i, "change").randint(4, 12),
                    "load": panel,
                    "small": sorted(positions),
                }
            )
    rng(0, "series").shuffle(settings)
    if len(settings) != 360:
        raise ValueError("Incomplete study schedule")
    return settings


def add_regions(engine):
    for i in range(200):
        w, h, pixels = engine.inputs[i]
        if min(w, h) < AREA or len(pixels) != 4 * w * h or i + OFFSET in engine.inputs:
            raise ValueError("Different training inputs")
        region = b"".join(pixels[4 * j * w : 4 * (j * w + AREA)] for j in range(AREA))
        engine.inputs[i + OFFSET] = (AREA, AREA, region)


def monitor_trace(signs, small):
    if len(signs) != 24:
        raise ValueError("Need all 24 pairs for comparison")
    raw = serial.Watch()
    revised = neutral.Watch()
    preset = serial.Watch()
    consecutive = shadow.Watch()
    kept = []
    pairs = {}
    for t, sign in enumerate(signs, 1):
        plus = sign == 1
        if not raw.alarm and raw.add(plus):
            pairs["binary"] = (t, (t - 1, t))
        if not revised.alarm and revised.add(sign):
            pairs["revised"] = (t, revised.alarm.evidence)
        if not preset.alarm and t not in small:
            kept.append(t)
            if preset.add(plus):
                pairs["known"] = (t, tuple(kept[-2:]))
        consecutive.add(plus)
    if t_run := consecutive.first[8]:
        pairs["run"] = (t_run, (t_run - 1, t_run))
    if raw.alarm and (not revised.alarm or revised.alarm.position > raw.alarm):
        raise ValueError("Broken dominance")
    return pairs, revised.first


def triggers(spec, base, observations):
    ref = shadow.Reference.from_times([x.durations for x in base])
    pairs = [(x.durations, y.durations) for x, y in observations]
    alarms, _ = monitor_trace([neutral.sign(ref, x, y) for x, y in pairs], spec["small"])
    signals, rankings = dict.fromkeys(RULES), {}
    for method, (t, (j, k)) in alarms.items():
        signals[method] = t
        if t > spec["m"] and spec["group"] != "sham":
            stream = monitor.Stream.from_records(
                [*base, observations[j - 1][0], observations[k - 1][0]]
            )
            rankings[method] = stream.rank(17)
    return src.Episode(spec, ref, pairs, signals, rankings)


def run(spec, ask, bits):
    i = spec["index"]
    train = rng(i, "inputs").sample(range(200), 200)
    for x in train[:3]:
        ask("warm", x, [0])
    base = [ask("prior", x, [0]) for x in train[3:19]]
    observed = []
    for t, token in enumerate(train[19:43], 1):
        if t in spec["small"]:
            token += OFFSET
        live = "prior" if t <= spec["m"] else "current"
        bit = bits.draw()
        phases = ("prior", live) if bit else (live, "prior")
        rows = [ask(label, token, [0]) for label in phases]
        observed.append((rows[bit], rows[1 - bit]))
    item = triggers(spec, base, observed)
    if not item.rankings:
        return item

    def pool(tag):
        return rng(i, spec["load"] + "/" + tag)

    pilot = pool("pilot")
    src.nominate(item, [ask("pilot", x, pilot.sample(range(7), 7)) for x in train[43:46]])
    distinct = {plan.rule.default: plan for plan in item.plans.values()}
    actions = sorted(distinct)
    pool("actions").shuffle(actions)
    for a in actions:
        plan = distinct[a]
        data = item.actions[a] = src.Action()
        draw = pool(f"confirm-{a}")
        others = plan.arms[1:]
        for token in train[46 : 46 + plan.design.n]:
            template = (0, *draw.sample(others, len(others)))
            choice = order_rule.Orientation(template, bits.draw())
            data.rows.append(ask("confirm", token, choice.order))
            data.choices.append(choice)
    for a in actions:
        guards = dict.fromkeys(distinct[a].arms, True)
        draw = pool(f"edges-{a}")
        for token in rt.EDGES:
            ok = ask("edge", token, draw.sample(list(guards), len(guards)))
            guards = {k: v and ok[k] for k, v in guards.items()}
        item.actions[a].guards = guards
    for panel in pool("panels").sample(list(src.PANELS), 2):
        draw = pool(panel)
        for a in draw.sample(actions, len(actions)):
            others = distinct[a].arms[1:]
            results = item.actions[a].panels[panel] = [[], []]
            for token in draw.sample(src.PANELS[panel], len(src.PANELS[panel])):
                template = (0, *draw.sample(others, len(others)))
                for bit in draw.sample((0, 1), 2):
                    results[bit].append(ask(panel, token, template[::-1] if bit else template))
    return item


def record(spec, engine):
    traffic = p.Traffic(spec, engine=engine)
    bits = src.Choices()
    run(spec, traffic.ask, bits)
    return {"spec": spec, "entries": traffic.entries, "bits": bits.values}


def replay(spec, doc):
    if spec != doc["spec"] or type(doc["bits"]) is not list:
        raise ValueError("Changed physical schedule")
    traffic = p.Traffic(spec, record=doc["entries"])
    bits = src.Choices(doc["bits"])
    item = run(spec, traffic.ask, bits)
    bits.close()
    traffic.close()
    return item


def stream(out):
    env = json.loads((out / "machine.json").read_text())
    if (
        env["programs"] != stamps()
        or env["seed"] != SEED
        or len(env["cpus"]) != 1
        or env["archive"] != p.DIGEST
        or env["flags"] != list(rt.FLAGS)
        or not all(len(env[k]) == 64 for k in ("large", "pixels_sha", "additional_pixels"))
        or set(env["libraries"]) != set(rt.VERSIONS)
        or env["raw_sha256"] != rt.sha((out / src.FILE).read_bytes())
    ):
        raise ValueError("Different native experiment")
    with gzip.open(out / src.FILE, "rt") as f:
        for spec, line in zip(schedule(), f, strict=True):
            doc = json.loads(line)
            yield replay(spec, doc), doc


def collect(journal, engine):
    start = time.perf_counter()
    for j, spec in enumerate(schedule(), 1):
        path = journal / f"{j:03}.json.gz"
        lock = journal / f"{j:03}.pending"
        if lock.exists():
            raise ValueError(f"Unresolved attempt {j}")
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
            src.original.save(path, [doc])
            lock.unlink()
        print(
            j,
            "of 360",
            spec["load"],
            spec["group"],
            len(doc["bits"]),
            round(time.perf_counter() - start, 2),
            flush=True,
        )
        yield doc


def measure(args):
    engine = rt.Engine(args.data)
    more = p.add_test_set(engine, args.data, args.fetch)
    large = src.add_large(engine, args.div2k, args.fetch)
    add_regions(engine)
    env = dict(
        rt.environment(args.data),
        seed=SEED,
        programs=stamps(),
        cpus=sorted(os.sched_getaffinity(0)),
        pixels_sha=engine.pixel_sha,
        additional_pixels=more,
        archive=p.DIGEST,
        large=large,
    )
    if len(env["cpus"]) != 1:
        raise ValueError("Use one CPU")
    print("Loaded the 600 inputs and the 200 regions", large, flush=True)
    if args.check:
        return
    out = args.out
    out.mkdir(exist_ok=True, parents=True)
    journal, machine = out / "journal", out / "machine.json"
    if args.resume:
        if not journal.is_dir() or json.loads(machine.read_text()) != env:
            raise ValueError("Different trial source or host")
    else:
        journal.mkdir()
        with machine.open("x") as f:
            f.write(json.dumps(env, indent=2) + "\n")
    src.original.save(out / src.FILE, collect(journal, engine))
    env["raw_sha256"] = rt.sha((out / src.FILE).read_bytes())
    done = out / "new.tmp"
    with done.open("x") as f:
        f.write(json.dumps(env, indent=2) + "\n")
    done.replace(machine)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT)
    parser.add_argument("--data", type=Path, default=Path("runs/imaging-env"))
    parser.add_argument("--div2k", type=Path, default=Path("runs/div2k"))
    parser.add_argument("--fetch", action="store_true")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true")
    group.add_argument("--resume", action="store_true")
    group.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if not args.verify:
        measure(args)
    if not args.check:
        print(sum(1 for _ in stream(args.out)), "verified settings")
