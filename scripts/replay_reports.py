"""Reported regressions. Reconstruct every alarm, source split, trial and final veto."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import random
import time
from collections import Counter
from contextlib import nullcontext
from dataclasses import asdict
from functools import partial
from pathlib import Path
from statistics import median

from report_calls import invoke
from report_data import (
    PLAN,
    ROOT,
    SIDE,
    check_env,
    config,
    digest,
    env,
    files,
    inventory,
    locate,
    schedule,
    split,
    trees,
)

from kernsight import whole as w
from kernsight.jobs import WARM, Job
from kernsight.packages import threshold
from kernsight.source_edits import counters

HERE = Path(__file__).resolve().parent


def source_version():
    hashes = hashlib.sha256()
    items = [
        Path(__file__),
        PLAN,
        *sorted(HERE.glob("report_*.py")),
        HERE / "replay_history.py",
        HERE / "history_worker.py",
        HERE / "package_data.py",
        ROOT / "manifests/diff-input.json",
        *sorted((ROOT / "manifests/report-env").glob("*.txt")),
    ]
    items.extend(
        ROOT / "kernsight" / (k + ".py")
        for k in ("whole", "jobs", "packages", "minimal", "source_edits", "verification")
    )
    for path in items:
        hashes.update(path.read_bytes())
    return hashes.hexdigest()


def compatible(recorded):
    """The first recorder wrote correct JSON but compared tuples with lists on read."""
    current = source_version()
    if current == recorded:
        return True
    change = json.loads((ROOT / "manifests/reports-replay.json").read_text())
    return recorded == change["recorded"] and current == change["reader"]


def validate(answer, mode):
    if "failure" in answer:
        if (
            set(answer) != {"failure"}
            or not isinstance(answer["failure"], str)
            or not answer["failure"]
        ):
            raise ValueError("Malformed failure")
    elif mode == "profile":
        if set(answer) != {"frames"}:
            raise ValueError("Missing profile")
        counters(answer["frames"])
    elif mode == "panel":
        if answer != {"passed": True}:
            raise ValueError("Missing functionality outcome")
    elif (
        mode != "time"
        or set(answer) != {"ns"}
        or type(answer["ns"]) is not int
        or answer["ns"] <= 0
    ):
        raise ValueError("Missing timing")


class Record:
    def __init__(self, doc, roots=None, live=None, journal=None):
        self.doc = doc
        self.pos = 0
        self.roots = roots
        self.live = live
        self.journal = journal

    def call(self, role, mode, seed, test=""):
        trace = self.doc["calls"]
        request = [role, mode, seed, test]
        if self.pos < len(trace):
            rec = trace[self.pos]
            if rec["request"] != request:
                raise ValueError("Mismatched request, seed, role or order")
            answer = rec["answer"]
        else:
            if not self.live:
                raise ValueError("Missing call")
            answer = self.live(role, mode, seed, test)
            validate(answer, mode)
            rec = {"request": request, "answer": answer}
            trace.append(rec)
            with self.journal.open("a") as f:
                f.write(json.dumps(rec, allow_nan=False) + "\n")
                f.flush()
            if self.pos % 20 == 0:
                print(self.doc["name"], self.pos, mode, role, flush=True)
        validate(answer, mode)
        self.pos += 1
        return answer

    def pair(self, hit):
        if self.roots is not None:
            decision = split(self.roots, self.doc["sources"], hit)
            if self.live:
                self.doc["pair"] = decision
            elif decision != self.doc["pair"]:
                raise ValueError("Complementary source edits differ")
        if not hit and self.doc["pair"] is not None:
            raise ValueError("Unsupported source proposal")
        return self.doc["pair"]


def draw(rng, used):
    seed = rng.getrandbits(32)
    while seed in used:
        seed = rng.getrandbits(32)
    used.add(seed)
    return seed


def intervention(episode, job, versions, observation, rng, used):
    info = episode.doc["sources"]
    seed = draw(rng, used)
    profiles = {k: versions[k]("profile", seed) for k in SIDE}
    hit = locate(info, profiles)
    pair = episode.pair(hit)
    if pair:
        versions.update({k: partial(episode.call, k) for k in w.SMALL})
    roles = tuple(versions)
    cost = {w.FULL: info["changed"]}
    if pair:
        cost.update(pair["edits"])
    changes = {
        k: {"files": len(v), "lines": sum(r["lines"] for r in v.values())} for k, v in cost.items()
    }
    limit = observation.limit_ns
    # Sample schedules before inspecting any arm. Extra observations are
    # for retrospective comparison and never used to choose new proposals.
    batches = []
    for n in (10, 10, 20):
        group = []
        for _ in range(n):
            order = list(roles)
            rng.shuffle(order)
            group.append((draw(rng, used), order))
        batches.append(group)
    tests = info["panel"]["used"]
    if len(set(tests)) != len(tests):
        raise ValueError("Repeated functionality test")
    checks = [(test, draw(rng, used)) for test in tests]

    def run(rnd, selected=None):
        data = []
        for request, order in batches[rnd]:
            row = {}
            for role in order:
                call = job.live[0] if role == selected else versions[role]
                row[role] = call("time", request).get("ns")
            data.append(row)
        return w.contrasts(data, limit)

    first = run(0)
    choices = {key: w.choose(first, key) for key in w.POLICIES}
    action = choices["joint"]
    confirm = {}
    guard = {}
    verdicts = {}

    def audit():
        confirm.update(run(1, action))
        tally = Counter()
        witnesses = 0
        reasons = {role: Counter() for role in roles}
        for task, seed_ in checks:
            outcomes = {}
            for role in roles:
                call = job.live[0] if role == action else versions[role]
                outcomes[role] = call("panel", seed_, task).get("failure")
                if outcomes[role] is not None:
                    reasons[role][outcomes[role]] += 1
            if outcomes[w.LIVE] is None:
                witnesses += 1
                for role in roles:
                    tally[role] += outcomes[role] is not None
        losses = {role: tally[role] for role in roles}
        guard.update(
            tests=len(checks),
            witnesses=witnesses,
            losses=losses,
            failures={role: dict(v) for role, v in reasons.items()},
        )
        for k, proposal in choices.items():
            verdicts[k] = w.decision(k, proposal, confirm, witnesses, losses)
        return verdicts["joint"]["kept"]

    if action:
        kept = job.commit(job.live, (versions[action],), audit)
    else:
        kept = audit()
    active = action if kept else w.LIVE
    if job.live[0] is not versions[active]:
        raise RuntimeError("Unexpected binding after confirmation")

    # No held-out measurement is available during screening or confirmation.
    reference = run(2)
    stats = {k: w.assess(result, reference) for k, result in verdicts.items()}
    return {
        "hit": hit,
        "profile_errors": {k: r["failure"] for k, r in profiles.items() if "failure" in r},
        "split": pair["unit"] if pair else None,
        "scope": changes,
        "evidence": {
            phase: {role: asdict(v) for role, v in values.items()}
            for phase, values in [("screen", first), ("audit", confirm), ("reference", reference)]
        },
        "behavior": guard,
        "policies": stats,
        "active": active,
        "opportunity": any(v.feasible for v in reference.values()),
    }


def run(episode, case, seed):
    doc = episode.doc
    if doc["name"] != case["name"] or doc["seed"] != seed:
        raise ValueError("Changed case or randomization seed")
    rng = random.Random(seed)
    used = set()
    switch = rng.randint(18, 22)
    versions = {role: partial(episode.call, role) for role in SIDE}
    job = Job((versions[w.FULL],))
    trace = []
    alarm = None
    result = {
        "name": case["name"],
        "issue": case["issue"],
        "project": case["project"],
        "production_files": len(doc["sources"]["changed"]),
        "switch": switch,
        "failure": None,
        "early": False,
        "timely": False,
        "intervention": None,
    }
    for i in range(switch + 12):
        if i == switch:
            job.live = (versions[w.LIVE],)
        obs = job.live[0]("time", draw(rng, used))
        if "failure" in obs:
            result["failure"] = obs["failure"]
            break
        trace.append(obs["ns"])
        if len(trace) >= WARM:
            alarm = threshold(trace)
            if alarm.alarm is not None:
                break
    if alarm:
        result["alarm"] = asdict(alarm)
    if len(trace) >= WARM:
        result["warm_ns"] = median(trace[:WARM])
    if len(trace) > switch:
        result["new_ns"] = median(trace[switch:])
    if alarm and alarm.alarm is not None:
        if alarm.alarm < switch:
            result["early"] = True
        else:
            result["timely"] = True
            result["intervention"] = intervention(episode, job, versions, alarm, rng, used)
    if episode.pos != len(doc["calls"]) or (not result["timely"] and doc["pair"] is not None):
        raise ValueError("Unexpected observations or source edits")
    result["calls"] = episode.pos
    return result


def summarize(units):
    actions = [q["intervention"] for q in units if q["timely"]]
    summary = {
        "n": len(units),
        "projects": len({q["project"] for q in units}),
        "failures": sum(q["failure"] is not None for q in units),
        "early": sum(q["early"] for q in units),
        "timely": len(actions),
        "split": sum(x["split"] is not None for x in actions),
        "available": sum(x["opportunity"] for x in actions),
        "calls": sum(q["calls"] for q in units),
        "policies": {},
    }
    for rule in w.POLICIES:
        rows = [q["policies"][rule] for q in actions]
        tally = Counter()
        for q, r in zip(actions, rows, strict=True):
            tally["tried"] += r["choice"] is not None
            for k, v in r.items():
                if k != "choice":
                    tally[k] += int(v)
            if r["kept"]:
                for k, v in q["scope"][r["choice"]].items():
                    tally[k] += v
        summary["policies"][rule] = dict(tally)
    return summary


def trial(out, case, seed, args):
    name = case["name"]
    path = out / f"{name}.json.gz"
    journal = out / f"{name}.calls.jsonl"
    marker = out / f"{name}.version"
    if path.is_file() or args.verify or args.verify_source:
        if not (args.verify or args.verify_source or args.resume):
            raise FileExistsError("Use a fresh output path")
        with gzip.open(path, "rt") as f:
            doc = json.load(f)
        if not compatible(doc["source_version"]):
            raise ValueError("Different case-series code")
        with trees(args.data, case) if args.verify_source else nullcontext() as roots:
            if roots and inventory(roots, case) != doc["sources"]:
                raise ValueError("Source inventory changed")
            return run(Record(doc, roots), case, seed)

    with trees(args.data, case) as roots:
        sources = inventory(roots, case)
        version = source_version()
        identity = digest(json.dumps([sources, name, seed, version], sort_keys=True).encode())
        doc = {
            "name": name,
            "seed": seed,
            "source_version": version,
            "sources": sources,
            "calls": [],
            "pair": None,
        }
        if journal.exists():
            if not args.resume or marker.read_text() != identity:
                raise FileExistsError("Unmatched case, sources or runner. Use a new output folder.")
            doc["calls"] = [json.loads(z) for z in journal.read_text().splitlines()]
        else:
            marker.write_text(identity)
        python = env(args.envs, case["environment"])

        def measure(role, mode, seed_, test):
            return invoke(python, args.data, roots, role, name, mode, seed_, test)

        result = run(Record(doc, roots, measure, journal), case, seed)
        if run(Record(doc), case, seed) != result:
            raise ValueError("Live and replay decisions differ")
        tmp = path.with_suffix(".partial")
        with gzip.open(tmp, "wt") as f:
            json.dump(doc, f, allow_nan=False)
        os.replace(tmp, path)
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/reports"))
    parser.add_argument("--out", type=Path, default=Path("runs/reports"))
    parser.add_argument("--envs", type=Path, default=Path("runs/report-env"))
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--resume", action="store_true")
    group.add_argument("--verify", action="store_true")
    group.add_argument("--verify-source", action="store_true")
    args = parser.parse_args()
    check = args.verify or args.verify_source
    if not args.verify:
        files(args.data)
    if not check:
        check_env(args.envs)
        args.out.mkdir(parents=True, exist_ok=True)
    report = args.out / "reports.json"
    if report.exists() and not check:
        raise FileExistsError("Complete results are already present")
    start = time.monotonic()
    units = []
    for case, seed in schedule():
        print(case["name"], "elapsed", round(time.monotonic() - start, 1), flush=True)
        units.append(trial(args.out, case, seed, args))
    doc = {"seed": config()["seed"], "units": units, "results": summarize(units)}
    if check:
        if json.loads(json.dumps(doc, allow_nan=False)) != json.loads(report.read_text()):
            raise ValueError("Reported regression replay differs")
    else:
        report.write_text(json.dumps(doc, indent=2, allow_nan=False) + "\n")
    print(json.dumps(doc["results"], indent=2))


if __name__ == "__main__":
    main()
