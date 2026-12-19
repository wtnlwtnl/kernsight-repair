"""Controlled report application and offline replay. See docs/processes.md."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import random
import time
from collections import Counter
from contextlib import ExitStack
from dataclasses import asdict
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from kernsight import attribution as at
from kernsight import pilot as p
from kernsight import pipelines as pl
from kernsight import replica as rp
from kernsight import transaction as tx

SEED = 753901
ALL = (1 << rp.SIZE) - 1
SHAMS = range(0, ALL + 1, 4)


def version():
    digest = hashlib.sha256()
    for k in (
        __file__,
        at.__file__,
        p.__file__,
        pl.__file__,
        rp.__file__,
        tx.__file__,
        Path(at.__file__).with_name("propagation.py"),
        Path(at.__file__).with_name("jobs.py"),
    ):
        digest.update(Path(k).read_bytes())
    return digest.hexdigest()


def schedule():
    rng = random.Random(SEED)
    units = list(product(rp.LAYOUTS, ("long", "mixture"), range(ALL + 1)))
    rows = [(*r, False) for r in units] + [(*r, True) for r in units if r[-1] in SHAMS]
    rng.shuffle(rows)
    for i, (layout, regime, start, sham) in enumerate(rows):
        r = random.Random(f"{SEED}:{regime}:{start}:{sham}")
        placement = list(pl.FAMILIES)
        r.shuffle(placement)
        yield {
            "index": i,
            "layout": layout,
            "regime": regime,
            "before": start,
            "after": start if sham else ALL ^ start,
            "change": r.randint(20, 28),
            "seed": r.getrandbits(60),
            "placement": placement,
        }


def sequences(spec):
    r = random.Random(spec["seed"])

    def draw(n):
        return tuple(r.getrandbits(60) for _ in range(n))

    prefix = draw(spec["change"] + 15)
    decisions = draw(17)
    fresh = draw(21)
    if len(set(prefix + decisions + fresh)) != len(prefix) + 38:
        raise ValueError("Request collision")
    return prefix, decisions, fresh, r.getrandbits(60)


class Log:
    """Acknowledge every activation. Replay uses only the saved logical outcomes and timings."""

    def __init__(self, spec, cluster=None, events=None):
        self.spec = spec
        self.live = cluster
        self.events = [] if events is None else events
        self.offset = 0
        self.active = -1
        self.request = None

    def emit(self, command, answer=None):
        if self.live is not None:
            self.events.append([command, answer])
        if self.offset >= len(self.events):
            raise ValueError("Incomplete transaction")
        q, record = self.events[self.offset]
        if q != command:
            raise ValueError("Action order changed")
        self.offset += 1
        return record

    def activate(self, mask):
        # Logical release selectors remain distinct on shams, although
        # each eventually resolves to exactly the same installed code.
        if type(mask) is not int or not 0 <= mask <= ALL:
            raise ValueError("Invalid logical version")
        value = self.spec["after"] ^ ((self.spec["before"] ^ self.spec["after"]) & mask)
        if self.live is not None:
            self.live.bind(self.spec["placement"], value)
        ack = self.emit(["bind", mask], value)
        if ack != value:
            raise ValueError("Wrong activated version")
        self.active = mask

    def measure(self, seed, edge=False, *, prefix=False):
        key = (seed, edge)
        row = None
        if self.live is not None:
            if key != self.request:
                self.live.prepare(seed, self.spec["regime"], edge)
            spans, outputs = self.live.call()
            times = spans if prefix else [a for a, _, _ in spans]
            token = hashlib.sha256(json.dumps(outputs, separators=(",", ":")).encode()).hexdigest()
            row = [times, token]
        self.request = key
        times, token = self.emit(["read", self.active, seed, edge, prefix], row)
        if len(token) != 64 or len(bytes.fromhex(token)) != 32 or len(times) != rp.SIZE:
            raise ValueError("Invalid report signature or missing times")
        if prefix:
            for position, (_, _, waits) in enumerate(times):
                if len(waits) != len(rp.LAYOUTS[self.spec["layout"]][position]):
                    raise ValueError("Child request missing")
            return times, token
        return tuple(times), token


def identity(k):
    return k


def assessment(adapter, seeds, retained):
    arms = {0}
    for mask in retained:
        if mask:
            arms.update(p.subsets(mask))
    if len(arms) == 1:
        return [], None
    fresh = [tx.replay_block(adapter, seed, arms, identity) for seed in seeds[:20]]
    guard = tx.replay_block(adapter, seeds[-1], arms, identity, edge=True)
    return fresh, guard


def outcome(rows, guard, target, mask):
    if not mask:
        return "no_action", "no_action", 0, 0
    if len(rows) != 20 or guard is None:
        raise ValueError("Reference calls missing")
    proper = set(p.subsets(mask)) - {mask}
    valid = {k: guard.valid[k] and all(b.valid[k] for b in rows) for k in proper | {mask}}
    hits = {
        k: sum(b.valid[k] and target.timely(b.elapsed[0], b.elapsed[k]) for b in rows)
        for k in proper | {mask}
    }
    count = sum(r.witness(mask, target, "joint")[0] for r in rows)
    status = "minimal"
    strong = "unresolved"
    if not valid[mask]:
        status = strong = "invalid"
    elif hits[mask] <= 10:
        status = "late"
        if hits[mask] <= 3:
            strong = "late"
    elif any(valid[k] and hits[k] > 10 for k in proper):
        status = "excess"
        if hits[mask] >= 17 and any(valid[k] and hits[k] >= 17 for k in proper):
            strong = "excess"
    elif hits[mask] >= 17 and all(valid[k] and hits[k] <= 3 for k in proper):
        strong = "minimal"
    return status, strong, hits[mask], count


def episode(log):
    spec = log.spec
    warm, tokens, fresh, shuffle = sequences(spec)
    log.activate(ALL)
    traces = []
    roots = []
    alarm = None
    for i, seed in enumerate(warm, start=-3):
        if i == spec["change"]:
            log.activate(0)
        spans, _ = log.measure(seed, prefix=True)
        if i >= 0:
            traces.append(spans)
            roots.append(spans[0][0])
            alarm = at.crossings(roots)
            if alarm is not None:
                break
    eligible = alarm is not None and alarm >= spec["change"]
    if alarm is not None:
        target, rankings, _ = at.shortlist(traces)
        if spec["layout"] == "chain" and rankings["exclusive"] != rankings["sum"]:
            raise ValueError("Single client union differs from duration sum")
    else:
        at.features(traces)
        target = None
        rankings = {m: () for m in at.METHODS}
    results = {}
    if eligible:
        selected = sorted(set(rankings.values()))
        random.Random(shuffle).shuffle(selected)
        for order in selected:
            log.activate(0)
            executions = log.offset
            result = tx.transact(log, 0, identity, target, order, tokens)
            visits = sum(k[0] == "read" for k, v in log.events[executions : log.offset])
            if visits != result.executions + result.guards or log.active != result.held:
                raise ValueError("Mismatch in transaction cost or final state")
            if result.executions > result.full_cost or result.full_cost > 73 or result.guards > 2:
                raise ValueError("Budget exceeded")
            results[order] = result
    adapter_calls = log.offset
    frozen = {m: results[order] if eligible else tx.Change() for m, order in rankings.items()}
    samples, guard = assessment(log, fresh, [r.held for r in frozen.values()])
    log.activate(0)
    if log.offset != len(log.events):
        raise ValueError("Extra observations after assessment")
    detail = []
    for m, decision in frozen.items():
        status, strong, hits, joint = outcome(samples, guard, target, decision.held)
        detail.append(
            {
                "index": spec["index"],
                "method": m,
                "alarm_index": -1 if alarm is None else alarm,
                "layout": spec["layout"],
                "regime": spec["regime"],
                "changed": spec["before"] != spec["after"],
                "before": spec["before"],
                "shortlist": ".".join(map(str, rankings[m])) if eligible else "",
                "alarm": eligible,
                "early": alarm is not None and not eligible,
                **asdict(decision),
                "outcome": status,
                "strong": strong,
                "reference_hits": hits,
                "joint_hits": joint,
            }
        )

    def count(events):
        return sum(k[0] == "read" for k, v in events)

    expense = {
        "prefix": len(traces) + 3,
        "distinct_transactions": len(results),
        "policy_calls": count(log.events[:adapter_calls]) - len(traces) - 3,
        "assessment_calls": count(log.events[adapter_calls:]),
    }
    return detail, expense


def stats(g):
    scores = g.outcome.value_counts()
    return {
        "n": len(g),
        "early": int(g.early.sum()),
        "alarm": int(g.alarm.sum()),
        "nominated": int((g.proposal != 0).sum()),
        "confirmed": int((g.confirmed != 0).sum()),
        "veto": int((g.reason == "behavior").sum()),
        "held": int((g.held != 0).sum()),
        **{k: int(scores.get(k, 0)) for k in ("invalid", "late", "excess", "minimal")},
        "strong_minimal": int((g.strong == "minimal").sum()),
        "unresolved": int((g.strong == "unresolved").sum()),
        "joint_majority": int(((g.joint_hits > 10) & g.outcome.eq("minimal")).sum()),
        "calls": int(g.executions.sum()),
        "max_calls": int(g.executions.max()),
        "guards": int(g.guards.sum()),
        "without_futility": int(g.full_cost.sum()),
    }


def matched(t):
    result = {}
    a = t.loc[t.method == "exclusive"].sort_values("index")
    for name, g in t.groupby("method"):
        b = g.sort_values("index")
        if not np.array_equal(a["index"], b["index"]):
            raise ValueError("Different report trials")
        x = a.outcome.eq("minimal").to_numpy()
        y = b.outcome.eq("minimal").to_numpy()
        result[name] = {
            "both": int((x & y).sum()),
            "exclusive_only": int((x & ~y).sum()),
            "other_only": int((y & ~x).sum()),
            "neither": int((~x & ~y).sum()),
            "different_shortlist": int((a.shortlist.to_numpy() != b.shortlist.to_numpy()).sum()),
        }
    return result


def rebuild(root):
    path = root / "processes.jsonl.gz"
    items = []
    costs = Counter()
    with gzip.open(path, "rt", encoding="utf8") as f:
        for line, spec in zip(f, schedule(), strict=True):
            unit = json.loads(line)
            if unit["spec"] != spec:
                raise ValueError("Changed deployment or layout")
            rows, expense = episode(Log(spec, events=unit["events"]))
            items.extend(rows)
            costs.update(expense)
    t = pd.DataFrame.from_records(items)
    if t.duplicated(["index", "method"]).any():
        raise ValueError("Repeated trial")
    report = {"costs": dict(costs)}
    for key, block in (("changes", t[t.changed]), ("shams", t[~t.changed])):
        groups = {
            "all": block,
            **dict(tuple(block.groupby("layout"))),
            **dict(tuple(block.groupby("regime"))),
        }
        report[key] = {
            name: {"scores": {m: stats(q) for m, q in g.groupby("method")}, "matched": matched(g)}
            for name, g in groups.items()
        }
    return report, t


def execute(out, resume):
    folder = out / "progress"
    marker = folder / "version"
    if (out / "processes.jsonl.gz").exists() or (out / "processes.json").exists():
        raise FileExistsError("Use a clean destination")
    if folder.exists():
        if not resume or marker.read_text() != version():
            raise ValueError("Resume only with the original runner")
    else:
        folder.mkdir(parents=True)
        marker.write_text(version())
    pieces = []
    start = time.perf_counter()
    with ExitStack() as stack:
        replicas = {k: stack.enter_context(rp.Cluster(k)) for k in rp.LAYOUTS}
        for spec in schedule():
            key = spec["index"]
            dest = folder / f"{key:03}.json.gz"
            pieces.append(dest)
            if resume and dest.exists():
                with gzip.open(dest, "rt") as f:
                    doc = json.load(f)
                if doc["spec"] != spec:
                    raise ValueError("Incompatible schedule")
                episode(Log(spec, events=doc["events"]))
                continue
            log = Log(spec, cluster=replicas[spec["layout"]])
            calculated = episode(log)
            doc = {"spec": spec, "events": log.events}
            line = json.dumps(doc, separators=(",", ":"), allow_nan=False)
            if episode(Log(spec, events=json.loads(line)["events"])) != calculated:
                raise ValueError("Live and offline results differ")
            draft = dest.with_suffix(".partial")
            with gzip.open(draft, "wt") as f:
                f.write(line + "\n")
            draft.replace(dest)
            print("complete", key + 1, round(time.perf_counter() - start, 1), flush=True)
    with (out / "processes.jsonl.gz").open("xb") as f:
        for dest in pieces:
            f.write(dest.read_bytes())


def main():
    p0 = argparse.ArgumentParser(description=__doc__)
    p0.add_argument("--out", type=Path, default=Path("runs/processes"))
    p0.add_argument("--decisions", type=Path)
    g = p0.add_mutually_exclusive_group()
    g.add_argument("--verify", action="store_true")
    g.add_argument("--resume", action="store_true")
    args = p0.parse_args()
    summary = args.out / "processes.json"
    with threadpool_limits(limits=1):
        if not args.verify:
            execute(args.out, args.resume)
        doc, table = rebuild(args.out)
    if args.verify:
        if json.loads(summary.read_text()) != doc:
            raise ValueError("Incorrect process results")
    else:
        summary.write_text(json.dumps(doc, indent=2, allow_nan=False) + "\n")
    if args.decisions:
        table.to_csv(args.decisions, index=False)
    print(pd.DataFrame(doc["changes"]["all"]["scores"]).T.to_string())


if __name__ == "__main__":
    main()
