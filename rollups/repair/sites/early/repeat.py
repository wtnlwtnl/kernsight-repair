"""Repeat only the two changed decisions and the other uncertain decision at 0.2%."""

import argparse
import os
from pathlib import Path

from measure_keys import run
from rerun import stamp

from records import ROOT, check

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for item in (
        "lab",
        "parent_builds",
        "parent_archives",
        "fuse_builds",
        "fuse_archives",
        "both",
        "output",
    ):
        p.add_argument(item, type=Path)
    a = p.parse_args()
    paths = [x.resolve() for x in vars(a).values()]
    check(
        len(paths) == len(set(paths)) and all(not d.is_relative_to(ROOT) for d in paths),
        "separate work areas",
    )
    check(len(os.sched_getaffinity(0)) == 1, "choose one processor")
    for k, order in ((201, "FIPR"), (596, "IRFP"), (603, "PFRI")):
        for role in order:
            label = dict(P="parent", F="fuse", R="fuse", I="inline")[role]
            build, archive = {
                "P": (a.parent_builds, a.parent_archives),
                "F": (a.fuse_builds, a.fuse_archives),
            }.get(role, (a.both / "builds", a.both / "packs"))
            dest = a.output / ("rebuilt" if role == "R" else "original")
            print(stamp(), k, role, flush=True)
            run(a.lab, build, archive, dest, [label], False, {k}, extend=(k == 596 or role != "P"))
            check((dest / f"{label}-{k}.json").is_file(), "missing measurement")
    print(stamp(), "repeat complete", flush=True)
