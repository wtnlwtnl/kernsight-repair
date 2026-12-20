"""Draw fresh template reversals and record native confirmations plus paired diagnostics."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
import random
import time
from dataclasses import dataclass
from pathlib import Path

import imaging_runtime as rt
import imaging_trial as original
import physical_trial as p
import requests

from kernsight import deadlines, minimal, monitor, necessity, order_game, order_rule
from kernsight import policy_controls as pc

SEED = 78154197
FILE = "photos.jsonl.gz"
KODAK = Path(__file__).resolve().parents[1] / "manifests" / "kodak.json"
PANELS = {"bsds": p.HELD, "window": tuple(range(500, 524)), "full": tuple(range(524, 548))}
SCALE = 768 * 512 / (481 * 321)


def sources():
    paths = [Path(__file__), KODAK]
    paths.extend(Path(m.__file__) for m in (order_game, order_rule, necessity))
    return p.sources() | {
        path.name: rt.sha(path.read_bytes().replace(b"\r\n", b"\n")) for path in paths
    }


def window(w, h, buf):
    """Extract a contiguous numerical benchmark input, taking the lower tie."""
    if (w, h) not in ((768, 512), (512, 768)) or len(buf) != 4 * w * h:
        raise ValueError("Unexpected input dimensions")
    a, b = (481, 321) if w > h else (321, 481)
    left, top = (w - a) // 2, (h - b) // 2
    part = b"".join(buf[4 * (y * w + left) : 4 * (y * w + left + a)] for y in range(top, top + b))
    return a, b, part


def add_kodak(engine, base, fetch):
    from PIL import Image

    manifest = json.loads(KODAK.read_text())
    seen = {rt.sha(v[2]) for v in engine.inputs.values()}
    if len(seen) != 500 or set(engine.inputs) != set(range(500)):
        raise ValueError("Expect BSDS300 and 200 separate photographs first")
    if fetch:
        base.mkdir(exist_ok=True, parents=True)
    digest = hashlib.sha256()
    for ticket, item in zip(PANELS["window"], manifest["images"], strict=True):
        name = f"kodim{ticket - 499:02}.png"
        if item["name"] != name:
            raise ValueError("Unexpected source name")
        file = base / name
        if not file.is_file() and fetch:
            obj = requests.get(manifest["base"] + name, timeout=90)
            obj.raise_for_status()
            data = obj.content
        else:
            data = file.read_bytes()
        if rt.sha(data) != item["sha256"]:
            raise ValueError(f"Unexpected source bytes in {name}")
        with Image.open(io.BytesIO(data)) as im:
            if im.mode != "RGB" or im.size != (item["width"], item["height"]):
                raise ValueError("Unexpected source data")
            full = (*im.size, im.convert("RGBA").tobytes())
        if rt.sha(full[2]) != item["pixels"]:
            raise ValueError("Unexpected decoded data")
        for token, entry in ((ticket, window(*full)), (ticket + 24, full)):
            code = rt.sha(entry[2])
            if code in seen or token in engine.inputs:
                raise ValueError("Photo overlap")
            seen.add(code)
            engine.inputs[token] = entry
            digest.update(entry[2])
        if not file.exists():
            with file.open("xb") as f:
                f.write(data)
    return digest.hexdigest()


def rng(i, purpose):
    return random.Random(f"{SEED}/{i}/{purpose}")


def specifications():
    designs = original.deployments()
    rng(0, "series").shuffle(designs)
    for base in designs:
        i = base["index"]
        yield {
            **{k: base[k] for k in ("index", "ops", "installed", "previous", "group")},
            "change": rng(i, "change").randint(20, 28),
            "panels": rng(i, "panels").sample(list(PANELS), len(PANELS)),
        }


@dataclass
class Release:
    spec: dict
    info: dict
    plans: dict
    target: minimal.Target | None
    assignments: list
    rows: list
    guards: dict
    assessment: dict


def run(spec, traffic, recorded=None):
    """The replay consumes archived choices and never obtains fresh random bits."""
    i, change = spec["index"], spec["change"]
    learn = rng(i, "learning").sample(range(200), 200)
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
    release = Release(spec, {"alarm": t, "timely": active}, {}, None, [], [], {}, {})
    if not active:
        return release
    rank = chart.rank(t)
    target = release.target = minimal.Target(tuple(map(float, 1.5 * chart.expected[0])), rank[:2])
    pool = rng(i, "pilot")
    screen = [traffic.ask("pilot", token, pool.sample(range(7), 7)) for token in learn[60:63]]
    base = deadlines.plan(screen, target, rank)
    release.info.update(rank=list(rank), limits=list(target.limits))
    if not base:
        return release
    maps = pc.proposals(screen, target, rank, allow_open=False)
    release.plans = {
        "rule": base,
        "fixed": p.alternative(base, maps["fixed"]),
        "switch": p.alternative(base, maps["switch"]),
    }
    release.info["mask"] = base.rule.default
    others = base.arms[1:]
    pool = rng(i, "confirmation")
    for j, token in enumerate(learn[63 : 63 + base.design.n]):
        template = (0, *pool.sample(others, len(others)))
        if recorded is None:
            assignment = order_rule.Orientation.draw(template)
        else:
            if j >= len(recorded):
                raise ValueError("Missing order choice")
            assignment = order_rule.Orientation(template, recorded[j])
        release.rows.append(traffic.ask("confirm", token, assignment.order))
        release.assignments.append(assignment)
    guards = dict.fromkeys(base.arms, True)
    pool = rng(i, "edges")
    for token in rt.EDGES:
        validity = traffic.ask("edge", token, pool.sample(base.arms, len(base.arms)))
        guards = {a: value and validity[a] for a, value in guards.items()}
    release.guards = guards

    for name in spec["panels"]:
        pool = rng(i, name)
        panel = release.assessment[name] = [[], []]
        for token in pool.sample(PANELS[name], len(PANELS[name])):
            template = (0, *pool.sample(others, len(others)))
            for bit in pool.sample((0, 1), 2):
                order = order_rule.Orientation(template, bit).order
                panel[bit].append(traffic.ask(name, token, order))
    return release


def record(spec, engine):
    traffic = p.Traffic(spec, engine=engine)
    outcome = run(spec, traffic)
    return {
        "spec": spec,
        "info": outcome.info,
        "bits": [a.bit for a in outcome.assignments],
        "entries": traffic.entries,
    }


def replay(spec, doc):
    if doc["spec"] != spec or type(doc["bits"]) is not list:
        raise ValueError("Different setting or missing bit record")
    traffic = p.Traffic(spec, record=doc["entries"])
    result = run(spec, traffic, doc["bits"])
    traffic.close()
    if doc["info"] != result.info or len(doc["bits"]) != len(result.assignments):
        raise ValueError("Different alarm, nomination or bit count")
    return result


def stream(out):
    env = json.loads((out / "machine.json").read_text())
    if (
        env["programs"] != sources()
        or len(env["cpus"]) != 1
        or env["seed"] != SEED
        or env["archive"] != p.DIGEST
        or not all(len(env[k]) == 64 for k in ("kodak", "additional_pixels", "pixels_sha"))
        or set(env["libraries"]) != set(rt.VERSIONS)
        or env["flags"] != list(rt.FLAGS)
        or env["raw_sha256"] != rt.sha((out / FILE).read_bytes())
    ):
        raise ValueError("Measurement source or environment changed")
    with gzip.open(out / FILE, "rt") as f:
        for spec, line in zip(specifications(), f, strict=True):
            yield replay(spec, json.loads(line))


def journaled(journal, engine):
    started = time.perf_counter()
    for j, spec in enumerate(specifications()):
        dest = journal / f"{j:03}.json.gz"
        pending = journal / f"{j:03}.pending"
        if dest.is_file():
            with gzip.open(dest, "rt") as f:
                doc = json.load(f)
            replay(spec, doc)
        else:
            with pending.open("x") as f:
                f.write(json.dumps(spec) + "\n")
                f.flush()
                os.fsync(f.fileno())
            doc = record(spec, engine)
            replay(spec, doc)
            original.save(dest, [doc])
            pending.unlink()
        print(
            j + 1,
            "of 180",
            spec["group"],
            len(doc["bits"]),
            round(time.perf_counter() - started, 2),
            flush=True,
        )
        yield doc


def measure(out, base, kodak, fetch, resume, check):
    engine = rt.Engine(base)
    extra = p.add_test_set(engine, base, fetch)
    code = add_kodak(engine, kodak, fetch)
    print("Verified 500 BSDS and 24 Kodak photographs at two resolutions", code, flush=True)
    if check:
        return
    meta = dict(
        rt.environment(base),
        programs=sources(),
        cpus=sorted(os.sched_getaffinity(0)),
        seed=SEED,
        pixels_sha=engine.pixel_sha,
        additional_pixels=extra,
        archive=p.DIGEST,
        kodak=code,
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
    original.save(out / FILE, journaled(journal, engine))
    meta["raw_sha256"] = rt.sha((out / FILE).read_bytes())
    done = out / "complete.tmp"
    with done.open("x") as f:
        f.write(json.dumps(meta, indent=2) + "\n")
    done.replace(info)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data", type=Path, default=Path("runs/imaging-env"))
    cli.add_argument("--kodak", type=Path, default=Path("runs/kodak"))
    cli.add_argument("--out", type=Path, default=Path("runs/order-game"))
    cli.add_argument("--fetch", action="store_true")
    picks = cli.add_mutually_exclusive_group()
    picks.add_argument("--check", action="store_true")
    picks.add_argument("--resume", action="store_true")
    picks.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    if not args.verify:
        measure(args.out, args.data, args.kodak, args.fetch, args.resume, args.check)
    if not args.check:
        print(sum(1 for _ in stream(args.out)), "verified settings")
