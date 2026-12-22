"""Collect official CI triplicates with the corresponding subset-study workload suite."""

import argparse
import os
import shutil
import subprocess
from pathlib import Path

from bench import run_role
from revisions import MARKER, RESOURCES, mark
from runner import resource
from workloads import prefetch, prepare

from bridge_results import HERE, design
from records import check


def run(a):
    check(len(os.sched_getaffinity(0)) == 1, "pin to one CPU")
    group, order = design()
    lab = a.lab.resolve()
    out = a.output.resolve()
    check(out != (HERE / "observations").resolve(), "use a new output directory")
    lab.mkdir(parents=True, exist_ok=True)
    if not list(lab.iterdir()):
        (lab / ".study").write_text(MARKER)
        (lab / ".bridge").write_text(MARKER)
    mark(lab)
    check((lab / ".bridge").read_text() == MARKER, "use a separate CI workspace")
    for name in ("valgrind.deb", "cargo.tar.xz", "suite.tgz"):
        if a.archives and not (lab / name).exists():
            shutil.copyfile(a.archives / name, lab / name)
        spec = RESOURCES[name]
        resource(lab / name, spec["url"], spec["sha256"])
    if not (lab / "vg/usr/bin/valgrind").exists():
        subprocess.run(["dpkg-deb", "-x", lab / "valgrind.deb", lab / "vg"], check=True)
    inputs = prepare(lab)
    if a.prefetch:
        prefetch(lab, a.prefetch.resolve())
    if a.prepare_only:
        return
    out.mkdir(parents=True, exist_ok=True)
    for pos, role in enumerate(order, 1):
        run_role(lab, out, group, inputs, role, pos, a.record, archive_dir=HERE / "observations")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("lab", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--archives", type=Path)
    p.add_argument("--prefetch", type=Path, help="rustc for locked dependency acquisition only")
    p.add_argument("--prepare-only", action="store_true")
    p.add_argument("--record", action="store_true", help="first acquisition without archive hashes")
    run(p.parse_args())
