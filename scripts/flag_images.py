"""Compare flag reference calendars on the same new single-invocation measurements."""

from __future__ import annotations

import argparse
import gzip
import json
import os
import random
import secrets
import time
from dataclasses import replace
from functools import cache
from pathlib import Path

import neutral_images as mixed
import serial_images as src

from kernsight import flag_runs, monitor, neutral, order_range, order_rule, shadow

SEED = 52190141
ROOT = Path("runs/flag-images")
FLOORS = {"joint": 8, "minimax": 8, "band19": 19, "late": 24}
RULES = (*FLOORS, *("clock_" + name for name in FLOORS), "unpriced", "simple", "binary", "filtered")
p, rt = src.p, src.rt


def stamps():
    paths = [Path(__file__), Path(flag_runs.__file__), Path(order_range.__file__)]
    return mixed.stamps() | {x.name: rt.sha(x.read_bytes().replace(b"\r\n", b"\n")) for x in paths}


def rng(i, tag):
    return random.Random(f"{SEED}/{i}/{tag}")


def schedule():
    settings = []
    for row in src.original.deployments():
        i = row["index"]
        pool = rng(i, "sizes")
        small = [x for start in range(0, 48, 12) for x in pool.sample(range(start, start + 12), 4)]
        settings.append(
            {
                **{k: row[k] for k in ("index", "group", "ops", "installed", "previous")},
                "m": 24 if row["group"] == "sham" else 12,
                "small": sorted(small),
            }
        )
    rng(0, "order").shuffle(settings)
    if len(settings) != 180:
        raise ValueError("Missing native settings")
    return settings


@cache
def calendar(label):
    if label == "minimax":
        return flag_runs.minimax(24, flag_runs.schedule())[0]
    if label == "simple":
        return flag_runs.Policy((2,), 24, False)
    return flag_runs.calibrate(24, flag_runs.schedule(label))


def band(name, t):
    if name not in RULES or t is not None and (type(t) is not int or not 1 <= t <= 24):
        raise ValueError("Bad flag method or alarm")
    return None if t is None else max(FLOORS.get(name.removeprefix("clock_"), 8), t)


def alarms(held, live, signs=None):
    """Consume one Boolean at a time. Paired algorithms see only successive signs."""
    result = {}
    methods = tuple(FLOORS) if signs is None else (*FLOORS, "simple")
    for label in methods:
        watch = flag_runs.Watch(held if label != "simple" else [], calendar(label))
        evidence = []
        for pos, bit in enumerate(live, 1):
            if bit:
                evidence.append(pos)
            if t := watch.add(bit):
                result[label] = (t, tuple(evidence[-2:]))
                break
    if signs is not None:
        if "band19" in result:
            result["unpriced"] = result["band19"]
        paired, _ = mixed.monitor_trace(signs, [])
        for alias, k in (("binary", "binary"), ("filtered", "revised")):
            if k in paired:
                result[alias] = paired[k]
    return result


def triggers(spec, base, rows, permutation):
    """Freeze each alarm and its ranking before using onset labels for accounting."""
    n = spec["m"] + 24
    if (
        len(rows) != 48
        or type(permutation) is not list
        or any(type(i) is not int for i in permutation)
        or sorted(permutation) != list(range(n))
    ):
        raise ValueError("Expected one permutation of the healthy records")
    ref = shadow.Reference.from_times([r.durations for r in base])
    timings = [r.durations for r in rows]
    flags = [ref.pressure(t) > 1 for t in timings]
    signs = [
        neutral.sign(ref, timings[post], timings[old])
        for old, post in zip(permutation[:24], permutation[24:] + list(range(n, 48)), strict=True)
    ]
    signals = dict.fromkeys(RULES)
    orders = {}
    for prefix, ids, paired in (
        ("", permutation + list(range(n, 48)), signs),
        ("clock_", list(range(48)), None),
    ):
        ordered = [flags[x] for x in ids]
        stops = alarms(ordered[:24], ordered[24:], paired)
        for label, (t, (a, b)) in stops.items():
            name = prefix + label
            if not 1 <= a < b <= t or name not in RULES:
                raise ValueError("Invalid evidence positions")
            signals[name] = t
            observations = [*base, rows[ids[23 + a]], rows[ids[23 + b]]]
            orders[name] = monitor.Stream.from_records(observations).rank(17)
    # As before, no physical trial after a known premature first stop.
    rankings = {key: order for key, order in orders.items() if signals[key] > spec["m"]}
    return src.Episode(spec, ref, timings, signals, rankings)


def run(spec, ask, bits, permutation):
    i = spec["index"]
    train = rng(i, "inputs").sample(range(200), 200)
    for x in train[:3]:
        ask("warm", x, [0])
    base = [ask("prior", x, [0]) for x in train[3:19]]
    rows = [
        ask("prior" if j < 36 else "current", token + mixed.OFFSET * (j in spec["small"]), [0])
        for j, token in enumerate(train[19:67])
    ]
    # The sealed allocation is drawn after all monitored times are observed.
    if permutation is None:
        n = 24 + spec["m"]
        permutation = secrets.SystemRandom().sample(range(n), n)
    item = triggers(spec, base, rows, permutation)
    if not item.rankings:
        return item, permutation

    def pool(tag):
        return rng(i, "trial/" + tag)

    pilot = pool("pilot")
    screen = [ask("pilot", t, pilot.sample(range(7), 7)) for t in train[67:70]]
    priced = replace(
        item, signals={name: band(name, t) for name, t in item.signals.items()}, plans={}
    )
    src.nominate(priced, screen)
    item.plans = priced.plans

    distinct = {plan.rule.default: plan for plan in item.plans.values()}
    actions = sorted(distinct)
    pool("actions").shuffle(actions)
    for a in actions:
        plan = distinct[a]
        data = item.actions[a] = src.Action()
        draw = pool(f"confirm-{a}")
        others = plan.arms[1:]
        for token in train[70 : 70 + plan.design.n]:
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
    return item, permutation


def record(spec, engine):
    traffic = p.Traffic(spec, engine=engine)
    bits = src.Choices()
    _, permutation = run(spec, traffic.ask, bits, None)
    return {
        "spec": spec,
        "entries": traffic.entries,
        "bits": bits.values,
        "permutation": permutation,
    }


def replay(spec, doc):
    if spec != doc["spec"] or type(doc["bits"]) is not list or type(doc["permutation"]) is not list:
        raise ValueError("Changed allocation")
    traffic = p.Traffic(spec, record=doc["entries"])
    bits = src.Choices(doc["bits"])
    item, _ = run(spec, traffic.ask, bits, doc["permutation"])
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
            "of 180",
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
    mixed.add_regions(engine)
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
