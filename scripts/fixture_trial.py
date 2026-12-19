"""Record and check new process-level observations for pytest issue 4824."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import random
import time
from pathlib import Path

import fixture_calls as fc
import fixture_inputs as fi
from fixture_child import PROBES

HERE = Path(__file__).resolve().parent
ROOT = Path("runs/fixtures")
SEED = 7659341
SESSIONS = (454144787, 3043983167)
MEASURES = ("unittest", "xunit", "mixed")
ARCHIVE = "fixture.json.gz"


def version():
    files = [
        HERE / x
        for x in ("fixture_trial.py", "fixture_inputs.py", "fixture_child.py", "fixture_calls.py")
    ]
    files += [HERE.parent / "kernsight" / "fixture_names.py"]
    files += [fi.PLANS / x for x in ("fixtures.json", "fixtures-env.txt", "report-env/old.txt")]
    return hashlib.sha256(
        b"".join(x.read_bytes().replace(b"\r\n", b"\n") for x in files)
    ).hexdigest()


def checks():
    for era, roles in fi.CASES.items():
        for name in PROBES:
            for role in roles:
                yield (era, role, "probe", name, 0, SESSIONS[0], era)
    for seed in SESSIONS:
        for suite, modules in fi.PANELS.items():
            era = "early" if suite == "early" else "later"
            for label in modules:
                for role in fi.CASES[era]:
                    yield (era, role, "module", label, 0, seed, suite)


def timetable():
    rng = random.Random(SEED)
    used = set(SESSIONS)

    def ticket():
        k = rng.getrandbits(32)
        if k in used:
            raise ValueError("Duplicate request ticket")
        used.add(k)
        return k

    # The scope and probes are frozen for every workload before evaluation.
    for label in MEASURES:
        for i in range(16):
            yield "reference", i, ("early", "previous", "measure", label, 1000, ticket(), "early")
    # Interleave the distinct operations while preserving each operation's block order.
    queue = ["early"] * 33 + list(MEASURES) * 49
    rng.shuffle(queue)
    counters = {key: 0 for key in ("early", *MEASURES)}
    for key in queue:
        i = counters[key]
        counters[key] += 1
        seed = ticket()
        if key == "early":
            group = "local" if i < 13 else "transfer"
            n = 1000 if i < 13 else (250, 500, 1000, 1500)[(i - 13) % 4]
            roles = ["installed", "local"] if i < 13 else ["installed", "local", "previous"]
            era, label = "early", "unittest"
        else:
            group = "cube"
            n = 1000
            era, label = "later", key
            roles = list(fi.CASES["later"])
        rng.shuffle(roles)
        for role in roles:
            yield group, i, (era, role, "measure", label, n, seed, era)


def tasks():
    for i, probe in enumerate(checks()):
        yield "check", i, probe
    yield from timetable()


def inspect(task, answer):
    _, _, (_, _, mode, label, _, _, _) = task
    if set(answer) == {"failure"}:
        if not isinstance(answer["failure"], str) or not answer["failure"]:
            raise ValueError("Missing failure category")
        return
    if type(answer["exit"]) is not int or type(answer["collection_errors"]) is not int:
        raise ValueError("Invalid session status")
    if mode == "measure":
        if (
            set(answer) != {"exit", "collection_errors", "n", "order", "ns", "ran"}
            or any(type(answer[k]) is not int or answer[k] < 0 for k in ("n", "ns", "ran"))
            or answer["ns"] == 0
            or len(answer["order"]) != 64
            or len(bytes.fromhex(answer["order"])) != 32
        ):
            raise ValueError("Invalid collection observation")
        return
    wanted = {"exit", "collection_errors", "collected", "reports"}
    if mode == "probe":
        wanted |= {"names", "events"}
        if label not in PROBES or not all(type(x) is str for x in answer["events"]):
            raise ValueError("Invalid sentinel")
    if set(answer) != wanted or not all(type(k) is str for k in answer["collected"]):
        raise ValueError("Invalid test inventory")
    for name, entry in answer["reports"].items():
        if not name or any(
            k not in ("setup", "call", "teardown")
            or v not in ("passed", "failed", "skipped", "expected")
            for k, v in entry
        ):
            raise ValueError("Invalid test reports")


def read(path):
    with gzip.open(path / ARCHIVE, "rt") as f:
        doc = json.load(f)
    if doc["version"] != version() or doc["seed"] != SEED:
        raise ValueError("Unrecognized driver")
    for task, record in zip(tasks(), doc["calls"], strict=True):
        if json.dumps(task) != json.dumps(record["task"]):
            raise ValueError("Unplanned observation")
        inspect(task, record["answer"])
    return doc


def measure(out, data, envs, reports, resume):
    out.mkdir(exist_ok=True, parents=True)
    journal = out / "journal.jsonl"
    if (out / ARCHIVE).exists() or journal.exists() and not resume:
        raise FileExistsError("Use --resume for interrupted runs or a fresh destination")
    py = fi.interpreters(envs)
    start = time.perf_counter()
    with fi.materialize(data, reports) as (roots, panels, signature):
        doc = {"seed": SEED, "version": version(), "signature": signature}
        meta = out / "meta.json"
        if journal.exists():
            if json.loads(meta.read_text()) != doc:
                raise ValueError("Different experiment or candidate sources")
            calls = [json.loads(x) for x in journal.read_text().splitlines()]
        else:
            calls = []
            meta.write_text(json.dumps(doc, indent=2) + "\n")
        schedule = list(tasks())
        if len(calls) > len(schedule):
            raise ValueError("Unexpected measurements")
        with journal.open("a") as f:
            for pos, task in enumerate(schedule):
                phase, block, request = task
                if pos < len(calls):
                    if json.dumps(task) != json.dumps(calls[pos]["task"]):
                        raise ValueError("Inconsistent replay order")
                    inspect(task, calls[pos]["answer"])
                    continue
                result = fc.call(py, roots, panels, request)
                inspect(task, result)
                line = {"task": task, "answer": result}
                f.write(json.dumps(line, separators=(",", ":"), allow_nan=False) + "\n")
                f.flush()
                calls.append(line)
                if pos % 10 == 0 or "failure" in result:
                    print(
                        pos + 1,
                        len(schedule),
                        phase,
                        block,
                        request[:4],
                        result.get("failure", result.get("exit")),
                        round(time.perf_counter() - start, 1),
                        flush=True,
                    )
        doc["calls"] = calls
        tmp = out / (ARCHIVE + ".partial")
        with gzip.open(tmp, "wt") as f:
            json.dump(doc, f, separators=(",", ":"), allow_nan=False)
        tmp.replace(out / ARCHIVE)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=ROOT)
    cli.add_argument("--reports", type=Path, default=Path("results/reports"))
    cli.add_argument("--envs", type=Path, default=Path("runs/report-env"))
    cli.add_argument("--data", type=Path, default=Path("data/reports"))
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--resume", action="store_true")
    group.add_argument("--verify", action="store_true")
    group.add_argument("--verify-source", action="store_true")
    args = cli.parse_args()
    if not (args.verify or args.verify_source):
        measure(args.out, args.data, args.envs, args.reports, args.resume)
    doc = read(args.out)
    if args.verify_source:
        with fi.materialize(args.data, args.reports) as (_, _, signature):
            if signature != doc["signature"]:
                raise ValueError("Different snapshots")
    print("Checked", len(doc["calls"]), "planned observations")


if __name__ == "__main__":
    main()
