"""Randomize a separate beneficial index without changing query volumes.

One deployment per period, one fair bit per pair of periods, fresh
bits in the monitor and the confirmation. See docs/retained-index.md.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import platform
import random
import secrets
import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path

import balance_sql_trial as bal

from kernsight import (
    catalog,
    deadlines,
    grades,
    jobs,
    minimal,
    monitor,
    order_game,
    order_range,
    order_rule,
    pilot,
    serial,
    shadow,
    stage_pilot,
)

SEED = 172640
GROUPS = ("pool", "raw")
KINDS = ("rule", "fixed", "switch")
VIEWS = tuple(range(7))
GUARDS = dict.fromkeys(VIEWS, True)
ROOT = Path("runs/retained-index")


def stamps():
    sources = (
        catalog,
        deadlines,
        grades,
        jobs,
        minimal,
        monitor,
        order_game,
        order_range,
        order_rule,
        pilot,
        serial,
        shadow,
        stage_pilot,
        bal,
    )
    files = [Path(s.__file__) for s in sources] + [Path(__file__)]
    return {
        f.name: hashlib.sha256(f.read_bytes().replace(b"\r\n", b"\n")).hexdigest() for f in files
    }


def roster(root):
    calibration = json.loads((root / "balance-sql" / bal.CALIBRATION).read_text())
    settings = bal.check_calibration(calibration)
    profiles = [s for s in settings if s["bonus"] == 30 and s["skew"] == 0 and not s["control"]]
    if len(profiles) != 28 or len({x["pair"] for x in profiles}) != 28:
        raise ValueError("Incomplete prior design")
    periods = []
    for p in sorted(profiles, key=lambda x: x["pair"]):
        e = next(j for j in range(8) if j not in p["columns"])
        info = {k: p[k] for k in ("pair", "columns", "positions", "calls", "flags")}
        for m in (0, 4, 8, 12, 24):
            periods.append(info | {"e": e, "m": m})
    random.Random(SEED).shuffle(periods)
    return [x | {"index": i} for i, x in enumerate(periods)]


def placements(s):
    a, b, _, _ = s["columns"]
    return tuple((a, b, s["e"])[i] for i in s["positions"])


def ab(s):
    return tuple(1 << s["positions"].index(j) for j in (0, 1))


def schema(s, m, treat):
    a, b, c, d = s["columns"]
    prior = catalog.ALL ^ ((1 << c) | (1 << d) | (1 << s["e"]))
    if m == -1:
        return prior
    if m not in VIEWS or s["m"] == 24 or type(treat) is not bool:
        raise ValueError("Invalid post-change binding")
    live = prior ^ ((1 << a) | (1 << b) | (1 << s["e"]) | ((1 << c) if treat else 0))
    flip = sum(1 << j for i, j in enumerate(placements(s)) if m & (1 << i))
    return live ^ flip


@dataclass
class Times:
    token: int
    template: tuple
    bit: int | None
    values: list

    def __post_init__(self):
        if (
            len(self.template) != len(self.values)
            or len(set(self.template)) != len(self.template)
            or any(
                len(v) != 3
                or any(len(z) != 2 or any(type(t) is not int or t <= 0 for t in z) for z in v)
                for v in self.values
            )
        ):
            raise ValueError("Wrong measurement shape")

    @property
    def order(self):
        return self.template[::-1] if self.bit else self.template

    def times(self, a, clock=0):
        return tuple(x[clock] for x in self.values[self.order.index(a)])

    def block(self, clock=0):
        return pilot.Block(
            self.token,
            self.order,
            {a: self.times(a, clock) for a in self.order},
            dict.fromkeys(self.order, True),
        )

    @property
    def orientation(self):
        return order_rule.Orientation(self.template, self.bit)


class Tape:
    def __init__(self, s, treat, store=None, log=None):
        if (store is None) == (log is None):
            raise ValueError("Supply one of store or replay")
        self.spec = s
        self.treat = treat
        self.store = store
        self.log = [] if log is None else log
        self.position = 0

    def ask(self, phase, token, order, flip=False, old=False):
        template = tuple(order)
        if self.store is None:
            label, t, view, bit, values = self.log[self.position]
            if (label, t, tuple(view)) != (phase, token, template) or (
                (type(bit) is not int or bit not in (0, 1)) if flip else bit is not None
            ):
                raise ValueError("Different job, randomization or phase order")
        else:
            spec = self.spec
            queries = [
                bal.events(self.store.oracle, i, n, token, phase == "guard")
                for i, n in zip(spec["columns"], spec["calls"], strict=True)
            ]
            stages = [queries[0], queries[1], queries[2] + queries[3]]
            bit = secrets.randbits(1) if flip else None
            values = []
            for m in template[::-1] if bit else template:
                flags = schema(spec, -1 if old else m, self.treat)
                db = self.store.db(flags)
                values.append([bal.timed(db, stages[j]) for j in spec["positions"]])
            self.log.append([phase, token, list(template), bit, values])
        self.position += 1
        return Times(token, template, bit, values)


@dataclass
class Outcome:
    s: dict
    treatment: bool | None
    prior: list[Times] = field(default_factory=list)
    history: list[Times] = field(default_factory=list)
    alarm: int | None = None
    rank: tuple = ()
    screen: list[Times] = field(default_factory=list)
    nominated: dict = field(default_factory=dict)
    ready: dict = field(default_factory=dict)
    confirm: dict = field(default_factory=dict)
    reports: dict = field(default_factory=dict)
    held: dict = field(default_factory=dict)

    def reference(self, clock=0):
        return shadow.Reference.from_times([v.times(-1, clock) for v in self.prior])

    def limits(self, clock=0):
        return tuple(t * 0.75 for t in self.reference(clock).twice)

    @property
    def active(self):
        return self.alarm is not None and self.alarm > self.s["m"]

    def prepare(self):
        history = [v.times(-1) for v in self.prior] + [v.times(0) for v in self.history]
        chart = monitor.Stream.from_records([jobs.Observation(v, (1, 1, 1)) for v in history])
        self.rank = chart.rank(len(history) - 1)
        target = minimal.Target(self.limits(), self.rank[:2])
        rows = [v.block() for v in self.screen]
        for method in GROUPS:
            choices = stage_pilot.choose(rows, target, self.rank, method)
            if not choices:
                continue
            for kind in KINDS:
                key = f"{method}/{kind}"
                p = getattr(choices, kind)
                self.nominated[key] = p
                ready = serial.prepare(p, self.alarm)
                if ready:
                    self.ready[key] = ready
                    if ready.cost != 73:
                        raise ValueError("Unexpected cost")

    def decide(self):
        for key, p in self.ready.items():
            times = self.confirm[p.rule.default]
            self.reports[key] = order_range.confirm(
                p, self.alarm, [v.block() for v in times], GUARDS, [v.orientation for v in times]
            )

    def summary(self):
        return {
            "first": self.alarm,
            "rank": list(self.rank),
            "nominated": sorted(self.nominated),
            "decisions": {
                k: {
                    "anchor": r.nominal.plan.rule.default,
                    "map": [list(x) for x in r.nominal.plan.rule.cases],
                    "level": r.nominal.level,
                    "radius": r.radius_bp,
                }
                for k, r in self.reports.items()
            },
        }


def run(tape):
    s = tape.spec
    pos = s["index"]
    a, b = ab(s)
    start = 10_000_000 + pos * 10_000
    result = Outcome(s, tape.treat)

    def ordering(tag):
        return random.Random(f"retained/{SEED}/{pos}/{tag}")

    for i in range(3):
        tape.ask("warm", start + i, (-1,))
    result.prior = [tape.ask("prior", start + 10 + i, (-1,)) for i in range(16)]
    ref = result.reference()
    watch = serial.Watch()
    for i in range(serial.HORIZON):
        v = tape.ask("monitor", start + 30 + i, (0, -1), True, old=i < s["m"])
        result.history.append(v)
        result.alarm = watch.add(ref.vote(v.times(0), v.times(-1)))
        if result.alarm:
            break
    if s["m"] == 24:
        return result
    for t in range(4):
        tape.ask("guard", t, ordering(f"guard/{t}").sample(VIEWS, 7))
    if result.active:
        result.screen = [
            tape.ask("pilot", start + 60 + i, ordering(f"pilot/{i}").sample(VIEWS, 7))
            for i in range(3)
        ]
        result.prepare()

    def family(m, tag):
        arms = tuple(pilot.subsets(m))
        return (0, *ordering(tag).sample(arms, len(arms)))

    anchors = sorted({p.rule.default for p in result.ready.values()})
    ordering("confirm").shuffle(anchors)
    for m in anchors:
        rows = []
        for i in range(52 // (1 << m.bit_count())):
            order = family(m, f"confirm/{m}/{i}")
            rows.append(tape.ask("confirm", start + 100 * m + i, order, True))
        result.confirm[m] = rows
    result.decide()
    # No assessment was measured until after the proposals had been decided.
    groups = sorted({a | b, *(p.rule.default for p in result.nominated.values())})
    ordering("assessment").shuffle(groups)
    for m in groups:
        sides = ([], [])
        for i in range(32):
            tag = f"assessment/{m}/{i}"
            view = family(m, tag)
            for side in ordering(tag + "/sides").sample((0, 1), 2):
                sides[side].append(tape.ask("held", start + 1000 + i, view[::-1] if side else view))
        result.held[m] = sides
    return result


def arm_order(s, bit):
    if s["m"] == 24:
        if bit is not None:
            raise ValueError("Do not assign treatment in shams")
        return (None,)
    if type(bit) is not int or bit not in (0, 1):
        raise ValueError("Missing randomized order")
    return (bool(bit), not bit)


def replay(s, record):
    if s != record["spec"]:
        raise ValueError("Unexpected profile")
    results = []
    for t, period in zip(arm_order(s, record["bit"]), record["periods"], strict=True):
        tape = Tape(s, t, log=period["log"])
        out = run(tape)
        if tape.position != len(tape.log) or period["decision"] != out.summary():
            raise ValueError("Wrong order or a decision changed")
        results.append(out)
    return results


def stream(root, out):
    env = json.loads((out / "machine.json").read_text())
    if env["code"] != stamps() or env["file"] != catalog.SHA or len(env["cpu"]) != 1:
        raise ValueError("Wrong provenance")
    with gzip.open(out / "periods.jsonl.gz", "rt") as f:
        for s, record in zip(roster(root), map(json.loads, f), strict=True):
            yield record, replay(s, record)


def write(path, value):
    with path.open("x") as f:
        json.dump(value, f, separators=(",", ":"), allow_nan=False)
        f.write("\n")


def collect(root, out, data):
    cpus = sorted(os.sched_getaffinity(0))
    if len(cpus) != 1:
        raise ValueError("Pin to one CPU")
    specs = roster(root)
    journal = out / "windows"
    journal.mkdir(parents=True, exist_ok=False)
    write(
        out / "machine.json",
        {
            "file": catalog.SHA,
            "code": stamps(),
            "cpu": cpus,
            "python": platform.python_version(),
            "sqlite": sqlite3.sqlite_version,
            "os": platform.system(),
            "arch": platform.machine(),
        },
    )
    then = time.monotonic()
    with catalog.Store(data / catalog.FILE) as store:
        for s in specs:
            bit = None if s["m"] == 24 else secrets.randbits(1)
            record = {"spec": s, "bit": bit, "periods": []}
            write(journal / f"{s['index']}.allocation", bit)
            for t in arm_order(s, bit):
                tape = Tape(s, t, store)
                result = run(tape)
                record["periods"].append({"log": tape.log, "decision": result.summary()})
            write(journal / f"{s['index']}.json", record)
            print(
                s["index"] + 1,
                "of",
                len(specs),
                "windows",
                round(time.monotonic() - then, 2),
                flush=True,
            )
    dst = out / "periods.jsonl.gz"
    with dst.open("xb") as w, gzip.GzipFile(fileobj=w, mode="wb", filename="", mtime=0) as f:
        for s in specs:
            p = journal / f"{s['index']}.json"
            raw = p.read_bytes()
            record = json.loads(raw)
            if record["bit"] != json.loads(p.with_suffix(".allocation").read_text()):
                raise ValueError("Wrong assignment")
            replay(s, record)
            f.write(raw)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=ROOT)
    cli.add_argument("--root", type=Path, default=Path("results"))
    cli.add_argument("--data", type=Path, default=Path("data/catalog"))
    cli.add_argument("--verify", action="store_true")
    arg = cli.parse_args()
    if arg.verify:
        print(sum(len(r) for _, r in stream(arg.root, arg.out)), "periods")
    else:
        collect(arg.root, arg.out, arg.data)
