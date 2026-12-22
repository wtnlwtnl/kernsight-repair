"""Verify the #165760 comparison or repeat it on another Linux x86-64 host."""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / n) for n in ("src", "case", "replication")]

from comparator import contrast, selected  # noqa: E402
from records import check  # noqa: E402
from score import write  # noqa: E402
from transport import HERE, order, verified  # noqa: E402

REFERENCE = HERE / "controlled"
EVENT = 165760


def read(path):
    return json.loads(path.read_bytes())


def menu(more):
    data = sorted(
        (k for k in selected() if int(k["p"]) <= 200_000_000), key=lambda k: int(k["event"])
    )
    check(len(data) == 5 and all(k["profile"] == "check" for k in data), "small check tasks")
    result = data if more else [k for k in data if int(k["event"]) == EVENT]
    check(any(int(k["event"]) == EVENT and k["cell"] == "283" for k in result), "focal example")
    return result


def roles(item):
    return [*order(int(item["event"])), "c"]


def name(item, role):
    return f"{item['event']}-{role}.json"


def run(folder, items, scratch, cpu):
    from runner import run_one, setup

    check(platform.system() == "Linux" and platform.machine() == "x86_64", "requires x86-64 Linux")
    allowed = os.sched_getaffinity(0)
    selected_cpu = cpu if cpu is not None else min(allowed)
    check(selected_cpu in allowed, "select an available logical CPU")
    for binary in ("dpkg-deb", "python3"):
        check(shutil.which(binary), "missing " + binary)
    check(
        not folder.is_relative_to(ROOT.parent) and not scratch.is_relative_to(ROOT.parent),
        "use external directories for measurements and scratch files",
    )
    check(scratch.is_dir(), "use an existing temporary volume")
    check(
        not folder.exists() or (folder.is_dir() and not any(folder.iterdir())),
        "use a fresh output directory for each run",
    )
    folder.mkdir(parents=True, exist_ok=True)
    os.sched_setaffinity(0, {selected_cpu})
    # No machine name, username or Cargo environment is written to the summary.
    host = dict(
        system=platform.system(),
        machine=platform.machine(),
        kernel=platform.release(),
        cpu=selected_cpu,
        libc=platform.libc_ver(),
        python=platform.python_version(),
    )
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.is_file():
        for line in cpuinfo.read_text().splitlines():
            if line.startswith("model name"):
                host["model"] = line.partition(":")[2].strip()
                break
    (folder / "system.json").write_text(json.dumps(host, indent=2, sort_keys=True) + "\n")
    with tempfile.TemporaryDirectory(dir=scratch) as temp:
        lab = Path(temp)
        names = {r["benchmark"] for r in items}
        sources = setup(lab, names=names)
        known = read(HERE / "inputs.json")
        check(sources == {n: known[n] for n in names}, "changed benchmark source")
        for item in items:
            for pos, role in enumerate(roles(item), 1):
                run_one(lab, None, item, role, pos, sources, False, folder)


def compare(items, observed):
    inputs = read(HERE / "inputs.json")
    for item in items:
        summary = {}
        commands = set()
        for tag, path in (("recorded", REFERENCE), ("comparison", observed)):
            costs = {}
            for i, role in enumerate(roles(item), 1):
                filename = name(item, role)
                ref = read(REFERENCE / filename)
                r = read(path / filename)
                check(
                    all(r[k] == ref[k] for k in ("archives", "compiler", "cargo", "valgrind")),
                    "tool mismatch",
                )
                costs[role], sig = verified(r, item, role, i, inputs, True)
                commands.add(sig)
            summary[tag] = costs
        check(len(commands) == 1, "invocation changed across versions or study hosts")
        for condition, costs in summary.items():
            for measure in ("median", "range"):
                result = contrast(costs, 20, measure == "range")
                yield dict(
                    event=int(item["event"]),
                    cell=int(item["cell"]),
                    benchmark=item["benchmark"],
                    condition=condition,
                    measure=measure,
                    margin_bp=20,
                    command=next(iter(commands)),
                    **{k: v.mid for k, v in costs.items()},
                    **result,
                )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    action = p.add_mutually_exclusive_group()
    action.add_argument(
        "--measure", type=Path, help="new output folder outside the repository, requires downloads"
    )
    action.add_argument("--read", type=Path, help="verify previous measurements offline")
    p.add_argument(
        "--five",
        action="store_true",
        help="include all five items at or below 200M parent instructions",
    )
    p.add_argument(
        "--scratch", type=Path, help="existing external executable volume, defaults to system temp"
    )
    p.add_argument("--cpu", type=int, help="one allowed logical CPU, defaults to the first")
    a = p.parse_args()
    items = menu(a.five)
    names = {name(item, role) for item in items for role in roles(item)}
    size = sum(t["bytes"] for f in names for t in read(REFERENCE / f)["archives"].values())
    print(
        f"{len(items)} task(s), {len(names)} compilers, {size / 2**20:.0f} MiB of CI archives in a fresh run"
    )
    if a.measure:
        path = a.measure.resolve()
        scratch = (a.scratch or Path(tempfile.gettempdir())).resolve()
        run(path, items, scratch, a.cpu)
    elif a.read:
        path = a.read.resolve()
    else:
        print("Offline verification of the published counts. No new measurements.")
        path = REFERENCE
    rows = list(compare(items, path))
    print("Changes in basis points. Pass requires at least 20 bp (0.2%) before rounding.")
    for row in rows:
        if not a.measure and not a.read and row["condition"] == "comparison":
            continue
        print(
            f"#{row['event']} {row['condition']} {row['measure']}  "
            f"B/A {row['ba_bp']:+.4f}  B/P {row['bp_bp']:+.4f}  W/P {row['wp_bp']:+.4f}  "
            f"B/C {row['bc_bp']:+.4f}  first three pass {bool(row['three'])}  "
            f"all four pass {bool(row['b_strict'])}"
        )
    if a.measure:
        write(path / "contrasts.csv", rows)


if __name__ == "__main__":
    main()
