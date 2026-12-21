"""Overlap compilation and profiling of immutable compiler snapshots on disjoint CPU sets."""

from __future__ import annotations

import argparse
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from queue import Empty, SimpleQueue

from assets import TARGET
from build_all import pack, prepare_lab
from measure_all import GROUPS, KEYS, ORDERED
from measure_all import run as measure
from rerun import stamp
from workloads import prefetch

from quartets import STUDY
from records import check


def consumer_choices(labels, processed):
    for group in GROUPS:
        if not any(row["group"] == group for row in KEYS.values()):
            continue
        for label in labels:
            if (label, group) not in processed:
                return label, group
    return None


def pipeline(lab, builds, bins, output, archives, compile_cores, profile_cores):
    check(len({lab, builds, bins, output}) == 4, "use separate directories")
    available = os.sched_getaffinity(0)
    joined = compile_cores + profile_cores
    check(
        set(joined) <= available
        and len(joined) == len(set(joined))
        and compile_cores
        and profile_cores,
        "use disjoint, available CPU sets",
    )
    check(
        not any(lab in d.parents for d in (builds, bins, output)), "keep results outside build tree"
    )
    for folder in (builds, bins, output):
        folder.mkdir(parents=True, exist_ok=True)
    ready = SimpleQueue()

    def build_each():
        os.sched_setaffinity(0, compile_cores)
        try:
            prepare_lab(lab, archives)
            for pos, label in enumerate(ORDERED):
                pack(lab, label, builds, bins, len(compile_cores))
                if not pos:
                    prefetch(lab, lab / "source/build" / TARGET / "stage0/bin/rustc")
                ready.put(label)
        finally:
            ready.put(None)

    done = set()
    labels = []
    failed = []
    with ThreadPoolExecutor(max_workers=1) as pool:
        builds_running = pool.submit(build_each)
        while True:
            # Work on available snapshots until all builds are ready.
            job = consumer_choices(labels, done)
            try:
                label = ready.get(block=job is None)
            except Empty:
                name, group = job
                print(stamp(), "batch", STUDY.event, name, group, flush=True)
                try:
                    measure(lab, builds, bins, output, profile_cores, [name], [group], None)
                except Exception as error:
                    # A slow or unavailable input must not prevent building other variants.
                    failed.append((name, group))
                    print(stamp(), "deferred", name, group, str(error)[-1200:], flush=True)
                done.add(job)
            else:
                if label is None:
                    builds_running.result()
                    break
                labels.append(label)
    check(labels == ORDERED, "unexpected build order")
    # Re-verify earlier data, retry any failed batches and finish outstanding runs.
    print(stamp(), "finish", STUDY.event, "on", joined, "retry", failed, flush=True)
    measure(lab, builds, bins, output, joined, None, None, None)
    print(stamp(), "complete", STUDY.event, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for folder in ("lab", "builds", "bins", "output"):
        p.add_argument(folder, type=Path)
    p.add_argument("--archives", type=Path)
    p.add_argument("--build-cores", nargs="+", type=int, required=True)
    p.add_argument("--profile-cores", nargs="+", type=int, required=True)
    args = p.parse_args()
    pipeline(
        args.lab.resolve(),
        args.builds.resolve(),
        args.bins.resolve(),
        args.output.resolve(),
        args.archives and args.archives.resolve(),
        args.build_cores,
        args.profile_cores,
    )
