"""Single-process Linux costs for old, standard-library and ZIP commands."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import math
import os
import platform
import random
import shutil
import subprocess
import sys
import tempfile
import time
from itertools import permutations
from pathlib import Path
from statistics import median
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
BASE = "f119b64b6419379fc712c621c0280279477ba2b9"
VARIANTS = ("research", "standard", "zip")
TASKS = ("explain", "ordered", "live")
SEED = 426701
OPTIONS = {
    "research": ("-B", "-m", "kernsight"),
    "standard": ("-B", "-S", "-m", "kernsight"),
    "zip": ("-I", "-S", "-B", "kernsight-lab.zip"),
}
CALLS = {
    "explain": ("receipt", "examples/lab/receipt.json", "--protect", "all", "--explain"),
    "ordered": ("receipt", "examples/lab/ordered.json", "--protect", "returns"),
    "live": ("lab", "--prune", "--protect", "returns", "--save"),
}


def schedule():
    jobs = [(task, order) for task in TASKS for order in permutations(VARIANTS) for _ in range(2)]
    random.Random(SEED).shuffle(jobs)
    return jobs


def prepare(tmp):
    prior = subprocess.check_output(
        ["git", "archive", "--format=zip", BASE, "kernsight", "examples/lab"], cwd=ROOT
    )
    with ZipFile(io.BytesIO(prior)) as z:
        z.extractall(tmp / "research")
    shutil.copytree(
        ROOT / "kernsight",
        tmp / "standard" / "kernsight",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    shutil.copyfile(ROOT / "examples/kernsight-lab.zip", (tmp / "kernsight-lab.zip"))
    for variant in ("standard", "zip"):
        dest = tmp / variant
        shutil.copytree(ROOT / "examples/lab", dest / "examples/lab")
        if variant == "zip":
            shutil.copyfile(tmp / "kernsight-lab.zip", dest / "kernsight-lab.zip")
        for name in ("receipt.json", "ordered.json"):
            a = (tmp / "research" / "examples/lab" / name).read_bytes()
            b = (dest / "examples/lab" / name).read_bytes()
            if a != b:
                raise ValueError("Example changed across revisions")
    if list(tmp.rglob("*.pyc")):
        raise ValueError("Expected a source-only tree")


def measure(command, where):
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
    env.update(
        OPENBLAS_NUM_THREADS="1",
        OMP_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
        NUMEXPR_NUM_THREADS="1",
        PYTHONDONTWRITEBYTECODE="1",
    )
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        start = time.perf_counter_ns()
        with subprocess.Popen(
            [sys.executable, *command],
            cwd=where,
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=err,
            env=env,
        ) as proc:
            _, status, usage = os.wait4(proc.pid, 0)
            end = time.perf_counter_ns()
            proc.returncode = os.waitstatus_to_exitcode(status)
        record = {
            "exit": proc.returncode,
            "elapsed_ns": end - start,
            "user_s": usage.ru_utime,
            "system_s": usage.ru_stime,
            "maxrss_kib": usage.ru_maxrss,
        }
        out.seek(0)
        err.seek(0)
        text = out.read()
        warning = err.read()
        if warning:
            record["diagnostic"] = warning.decode("utf8", "replace")[-1200:]
        if proc.returncode == 0:
            try:
                record["answer"] = json.loads(text)
            except (ValueError, UnicodeDecodeError):
                record["output_sha256"] = hashlib.sha256(text).hexdigest()
        return record


def collect(out):
    if platform.system() != "Linux" or len(os.sched_getaffinity(0)) != 1:
        raise ValueError("Run on Linux with taskset -c N and one allowed CPU")
    out.mkdir(parents=True, exist_ok=False)
    machine = {
        "system": platform.system(),
        "arch": platform.machine(),
        "python": platform.python_version(),
        "affinity": sorted(os.sched_getaffinity(0)),
        "old": BASE,
        "seed": SEED,
        "standalone": hashlib.sha256(
            (ROOT / "examples/kernsight-lab.zip").read_bytes()
        ).hexdigest(),
        "options": OPTIONS,
        "commands": CALLS,
    }
    (out / "machine.json").write_text(json.dumps(machine, indent=2) + "\n")
    with (
        tempfile.TemporaryDirectory() as raw,
        gzip.GzipFile(str(out / "runs.jsonl.gz"), "xb", mtime=0) as records,
    ):
        tmp = Path(raw)
        prepare(tmp)
        for block, (task, order) in enumerate(schedule()):
            for variant in order:
                dest = tmp / variant
                args = (*OPTIONS[variant], *CALLS[task])
                path = dest / f"visit-{block}.json"
                if task == "live":
                    args = (*args, path.name)
                row = measure(args, dest)
                if path.exists():
                    row["receipt"] = json.loads(path.read_text())
                records.write(
                    (
                        json.dumps({"block": block, "kind": task, "variant": variant, **row}) + "\n"
                    ).encode()
                )
                records.flush()
            print(block + 1, task, *order, flush=True)
        for task, args in [
            ("recount", ("-I", "-S", "-B", "scripts/recount.py")),
            ("figures", ("-I", "-B", "paper/redraw.py", str(tmp / "drawn"))),
        ]:
            row = measure(args, ROOT)
            if task == "figures" and row["exit"] == 0:
                row["files"] = len(list((tmp / "drawn").iterdir()))
            records.write((json.dumps({"kind": task, **row}) + "\n").encode())


def stats(rows):
    def summarize(numbers):
        return [round(v, 5) for v in (min(numbers), median(numbers), max(numbers))]

    return {
        "n": len(rows),
        "failures": sum(r["exit"] != 0 for r in rows),
        "elapsed_ms": summarize([r["elapsed_ns"] / 1e6 for r in rows]),
        "cpu_ms": summarize([(r["user_s"] + r["system_s"]) * 1e3 for r in rows]),
        "rss_mib": summarize([r["maxrss_kib"] / 1024 for r in rows]),
    }


def verdicts(out):
    from kernsight import experiment

    machine = json.loads((out / "machine.json").read_text())
    if machine["seed"] != SEED or machine["old"] != BASE or len(machine["affinity"]) != 1:
        raise ValueError("Unknown baseline or schedule")
    if machine["options"] != {k: list(v) for k, v in OPTIONS.items()} or machine["commands"] != {
        k: list(v) for k, v in CALLS.items()
    }:
        raise ValueError("Unknown options")
    with gzip.open(out / "runs.jsonl.gz", "rt") as f:
        data = list(map(json.loads, f))
    if len(data) != 110:
        raise ValueError("Expected 108 launches and two separate isolated commands")
    for row in data:
        if not all(
            math.isfinite(row[k]) and row[k] >= 0
            for k in ("user_s", "system_s", "maxrss_kib", "elapsed_ns")
        ):
            raise ValueError("Invalid resource measurement")
    ans = {}
    for task, r in zip(("recount", "figures"), data[-2:], strict=True):
        if r["kind"] != task or (task == "figures" and r["exit"] == 0 and r.get("files") != 33):
            raise ValueError("Census mismatch")
        ans[task] = stats([r])
    changed = {t: 0 for t in TASKS}
    complete = {t: 0 for t in TASKS}
    for i, (task, order) in enumerate(schedule()):
        chunk = data[3 * i : 3 * i + 3]
        outcomes = []
        for v, r in zip(order, chunk, strict=True):
            if (r["block"], r["kind"], r["variant"]) != (i, task, v):
                raise ValueError("Missing or reordered result")
            if r["exit"]:
                continue
            a = r["answer"]
            if task != "live":
                if not a["replayed"] or a["executed"]:
                    raise ValueError("Unexpected action on replay")
                outcomes.append(a)
                continue
            rec = r["receipt"]
            valid = experiment.replay(rec)
            chosen = list(experiment.recommend(valid, ["returns"]) or ())
            if (
                a["suggested_edits"] != chosen
                or a["status"] != valid["status"]
                or a["decision_executions"] != valid["observed"]
                or a["scope"] != valid["scope"]
                or not a["binding_restored"]
            ):
                raise ValueError("A live execution does not match its own replay")
            outcomes.append([a["status"], chosen])
        if len(outcomes) == 3:
            complete[task] += 1
            changed[task] += int(any(x != outcomes[0] for x in outcomes[1:]))
    for task in TASKS:
        result = {"complete_blocks": complete[task], "disagreements": changed[task]}
        for variant in VARIANTS:
            rows = [r for r in data[:-2] if r["kind"] == task and r["variant"] == variant]
            summary = stats(rows)
            if task == "live":
                ok = [r["answer"] for r in rows if not r["exit"]]
                summary.update(
                    issued=sum(bool(a["suggested_edits"]) for a in ok),
                    checked=sum(a["disposable_check"] == "validated" for a in ok),
                    executions=[a["decision_executions"] for a in ok],
                )
                totals = []
                for r in rows:
                    if r["exit"]:
                        continue
                    trial = r["receipt"]
                    ns = sum(map(sum, trial["history_ns"]))
                    ns += sum(
                        sum(stages) for _, group in trial["requests"] for _, stages, _ in group
                    )
                    totals.append(ns / 1e6)
                if totals:
                    summary["median_recorded_sql_ms"] = round(median(totals), 5)
            result[variant] = summary
        ans[task] = result
    return ans


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=Path("runs/lab-cost"))
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    sys.path.insert(0, str(ROOT))
    if not args.verify:
        collect(args.out)
    results = verdicts(args.out)
    path = args.out / "study.json"
    if args.verify:
        if results != json.loads(path.read_text()):
            raise ValueError("Changed lab costs or replay outcomes")
    else:
        path.write_text(json.dumps(results, indent=2) + "\n")
    print({name: results[name]["disagreements"] for name in TASKS})
