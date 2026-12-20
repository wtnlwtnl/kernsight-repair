"""Run AMTrace stages 2–3 in a fresh directory and compare to archived outputs."""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.metadata
import json
import os
import platform
import resource
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "runtime"
MODELS = RUNTIME / "models"
PHASES = ("second-base-val", "second-base-test", "second-rerank", "third")
SOURCES = (
    "SecondModule/pyrca_rca/scripts/run_pyrca_amtrace.py",
    "SecondModule/pyrca_rca/scripts/rerank_pyrca_outputs.py",
    "ThirdModule/aerca_rca/scripts/run_aerca_from_second_module.py",
    "kernsight_rca/windows.py",
    "kernsight_rca/run_kernsight_rca.py",
)
VOLATILE = ("environment", "created_at", "runtime_seconds")
DEFAULT = Path("runs/legacy-speed")


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def describe(path):
    return {"bytes": path.stat().st_size, "sha256": sha(path)}


def commands():
    sys.path.insert(0, str(MODELS))
    from kernsight_rca.run_kernsight_rca import amtrace_commands

    return dict(amtrace_commands())


def option(cmd, key):
    return cmd[cmd.index(key) + 1]


def stable(item, paths):
    if isinstance(item, dict):
        return {k: stable(v, paths) for k, v in item.items() if k not in VOLATILE}
    if isinstance(item, list):
        return [stable(v, paths) for v in item]
    if isinstance(item, str):
        for text, label in paths:
            item = item.replace(text, label)
    return item


def stream_fingerprint(paths):
    if not paths:
        raise ValueError("Empty metrics list")
    hasher = hashlib.sha256()
    size = 0
    for path in paths:
        with path.open("rb") as f:
            for block in iter(lambda: f.read(1 << 20), b""):
                hasher.update(block)
                size += len(block)
    return {"sha256": hasher.hexdigest(), "bytes": size}


def compare_layouts(a, b):
    """Resolve a split versus joined AMTrace stream only after hashing in order."""
    prefix = "amtrace_kernel_metrics_1min_audited.csv.gz"
    base = (RUNTIME / "OS-dataset" / "AMTrace-v2 Complex" / "output").resolve()
    layouts = {}
    for label, doc in [("reference", a), ("current", b)]:
        paths = [(RUNTIME / p).resolve() for p in doc["inputs"]["metrics_parts"]]
        if any(p.parent != base or not p.name.startswith(prefix) for p in paths):
            raise ValueError("Unexpected metrics input")
        identity = stream_fingerprint(paths)
        doc["inputs"]["metrics_parts"] = identity
        layouts[label] = {"parts": [p.name for p in paths], **identity}
    if a["inputs"]["metrics_parts"] != b["inputs"]["metrics_parts"]:
        raise ValueError("Different AMTrace metrics streams")
    return layouts


def compare(base, folder, paths):
    def inventory(path):
        return sorted(p.name for p in path.iterdir() if p.is_file())

    names = inventory(base)
    if not names or inventory(folder) != names:
        raise ValueError(f"Output file list changed for {base.name}")
    csvs, summaries, layout = {}, {}, {}
    for name in names:
        old, new = base / name, folder / name
        if new.suffix == ".csv":
            before, after = describe(old), describe(new)
            if before != after:
                raise ValueError(f"Bytes changed in {new}")
            with new.open(encoding="utf-8", newline="") as f:
                rows = sum(1 for _ in csv.reader(f)) - 1
            csvs[name] = {"reference": before, "current": after, "rows": rows}
        elif new.suffix == ".json":
            a, b = [stable(json.loads(p.read_text()), paths) for p in (old, new)]
            if name == "metadata.json" and "metrics_parts" in a.get("inputs", {}):
                layout = compare_layouts(a, b)
            if a != b:
                diff = [k for k in sorted(a.keys() | b.keys()) if a.get(k) != b.get(k)]
                raise ValueError(f"Summary mismatch in {new} fields {diff}")
            summaries[name] = hashlib.sha256(
                json.dumps(a, sort_keys=True, allow_nan=False).encode()
            ).hexdigest()
        else:
            raise ValueError(f"Unrecognized output {new}")
    if not csvs or not summaries:
        raise ValueError(f"Empty output {folder}")
    return {"csv": csvs, "stable_json": summaries, "metrics": layout}


def inventory(plan):
    from kernsight_rca.dataset_registry import get_dataset_spec

    data = get_dataset_spec("amtrace-v2-complex").data_output_dir
    unified = RUNTIME / option(plan[PHASES[0]], "--input-file")
    source = [
        unified,
        data / "amtrace_kernel_events_audited.csv",
        data / "amtrace_metric_graph_edges_audited.csv",
        *sorted(data.glob("amtrace_kernel_metrics_1min_audited.csv.gz*")),
    ]
    return {p.name: describe(p) for p in source}


def cpu_seconds():
    r = resource.getrusage(resource.RUSAGE_CHILDREN)
    return r.ru_utime + r.ru_stime


def paths_for(directory, plan):
    paths = {str(RUNTIME) + "/": "", str(directory) + "/": "./"}
    for name in PHASES:
        old = option(plan[name], "--output-dir")
        new = directory / name
        for entry in (RUNTIME / old, new):
            for text in (str(entry), os.path.relpath(entry, RUNTIME)):
                paths[text] = "@" + name
    return sorted(paths.items(), key=lambda p: len(p[0]), reverse=True)


def measure(out):
    plan = commands()
    mappings = paths_for(out, plan)
    meta = {
        "reference": "be1a95e",
        "python": platform.python_version(),
        "versions": {
            p: importlib.metadata.version(p)
            for p in ("numpy", "pandas", "scipy", "scikit-learn", "sfr-pyrca")
        },
        "env": {
            k: os.environ.get(k)
            for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")
        },
        "sources": {name: sha(MODELS / name) for name in SOURCES},
        "inputs": inventory(plan),
        "omitted": list(VOLATILE),
        "phases": {},
    }
    out.mkdir(parents=True, exist_ok=False)
    changes = {}
    for name in PHASES:
        cmd = plan[name].copy()
        previous = option(cmd, "--output-dir")
        folder = out / name
        changes[previous] = os.path.relpath(folder, RUNTIME)
        for i, arg in enumerate(cmd):
            for old, new in changes.items():
                if arg == old or arg.startswith(old + "/"):
                    cmd[i] = arg.replace(old, new, 1)
                    break
        with (out / (name + ".log")).open("x") as f:
            started = time.perf_counter()
            cpu = cpu_seconds()
            subprocess.run(cmd, cwd=RUNTIME, stdout=f, stderr=subprocess.STDOUT, check=True)
            elapsed = time.perf_counter() - started
            used = cpu_seconds() - cpu
        records = compare(RUNTIME / previous, folder, mappings)
        meta["phases"][name] = {
            "command": stable(cmd[1:], mappings),
            "wall_s": elapsed,
            "cpu_s": used,
            **records,
        }
        print(
            name,
            round(elapsed, 3),
            round(used, 3),
            {k: v["rows"] for k, v in records["csv"].items()},
            flush=True,
        )
    with (out / "comparison.json").open("x") as f:
        json.dump(meta, f, indent=2, allow_nan=False)
        f.write("\n")


def check_report(out):
    import re
    from math import isfinite

    result = json.loads((out / "comparison.json").read_bytes())
    if result["sources"] != {name: sha(MODELS / name) for name in SOURCES}:
        raise ValueError("Production source digest changed")
    if result["omitted"] != list(VOLATILE) or tuple(result["phases"]) != PHASES:
        raise ValueError("Stage or metadata selection changed")
    for file in result["inputs"].values():
        if file["bytes"] <= 0 or not re.fullmatch("[a-f0-9]{64}", file["sha256"]):
            raise ValueError("Incorrect input inventory")
    outputs = []
    for part in result["phases"].values():
        if not all(isfinite(part[k]) and part[k] > 0 for k in ("cpu_s", "wall_s")):
            raise ValueError("Missing stage timing")
        for k in part["stable_json"].values():
            if not re.fullmatch("[a-f0-9]{64}", k):
                raise ValueError("Missing JSON digest")
        for blob in part["metrics"].values():
            if (
                not blob["parts"]
                or sum(result["inputs"][name]["bytes"] for name in blob["parts"]) != blob["bytes"]
                or blob["sha256"] != result["phases"]["third"]["metrics"]["reference"]["sha256"]
            ):
                raise ValueError("Different concatenated metrics streams")
        for file in part["csv"].values():
            if (
                file["current"] != file["reference"]
                or file["rows"] <= 0
                or file["reference"]["bytes"] <= 0
                or not re.fullmatch("[a-f0-9]{64}", file["reference"]["sha256"])
            ):
                raise ValueError("Mismatched CSV digests")
            outputs.append(file["rows"])
    val, test, grid, last = [r["csv"] for r in result["phases"].values()]
    if (
        len(outputs) != 8
        or val["pyrca_root_metric_topk.csv"]["rows"]
        != grid["val_pyrca_root_metric_topk.csv"]["rows"]
        or test["pyrca_root_metric_topk.csv"]["rows"] != grid["pyrca_root_metric_topk.csv"]["rows"]
        or grid["pyrca_root_metric_topk.csv"]["rows"] != last["root_metric_topk_final.csv"]["rows"]
        or last["aerca_root_time_steps.csv"]["rows"] != last["aerca_root_scores.csv"]["rows"]
        or grid["val_tuning_results.csv"]["rows"] != 1001
    ):
        raise ValueError("Inconsistent row counts")
    print(len(outputs), "matching CSV digests across", sum(outputs), "rows")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if not args.verify:
        measure(args.out.resolve())
    check_report(args.out.resolve())
