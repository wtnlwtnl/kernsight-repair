"""Additional link-mode checks using the frozen stage-1 compiler in the source exercise."""

from __future__ import annotations

import argparse
import json
import os
import random
import shutil
from pathlib import Path

from assets import sha256
from design import variants
from measure import details, sample, system, workspace
from rerun import stamp

from records import check


def linked(lab, label, output, snapshot=None):
    if label == "A-111":
        return
    check(label in set(variants()), "unregistered source")
    installed = snapshot or lab / "frozen"
    tools = details(installed)
    output.mkdir(parents=True, exist_ok=True)
    target = output / (label + ".json")
    if target.exists():
        existing = json.loads(target.read_bytes())
        check(existing["binaries"] == tools and len(existing["runs"]) == 6, "linked run mismatch")
        return
    print(stamp(), label, "start", flush=True)
    meta = dict(
        label=label,
        binaries=tools,
        source=sha256(lab / "helloworld.rs"),
        cpus=sorted(os.sched_getaffinity(0)),
        runs=[],
    )
    env = system(lab)
    order = [(kind, i) for i in (1, 2, 3) for kind in ("hello_debug", "hello_opt")]
    random.Random("link-165760:" + label).shuffle(order)
    for pos, (kind, rep) in enumerate(order, 1):
        with workspace(lab / "link") as cwd:
            shutil.copy2(lab / "helloworld.rs", cwd / "helloworld.rs")
            start = stamp()
            rc, refs = sample(kind, lab, installed / "bin", env, cwd, link=True)
            print(label, kind, pos, refs, flush=True)
            meta["runs"].append(
                dict(
                    input=kind,
                    repeat=rep,
                    position=pos,
                    started=start,
                    ended=stamp(),
                    status=rc,
                    instructions=refs,
                )
            )
    check(details(installed) == tools, "snapshot changed during measurement")
    tmp = target.with_suffix(".partial")
    tmp.write_text(json.dumps(meta, sort_keys=True, indent=2) + "\n")
    tmp.replace(target)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("lab", type=Path)
    p.add_argument("label", choices=list(variants()))
    p.add_argument("out", type=Path)
    p.add_argument("--snapshot", type=Path)
    a = p.parse_args()
    linked(a.lab.resolve(), a.label, a.out.resolve(), a.snapshot)
