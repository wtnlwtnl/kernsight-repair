"""Additional behavior and transfer checks, shared by all six forward-edit builds."""

from __future__ import annotations

import random
import shutil
import subprocess
from pathlib import Path

from assets import CRATES, sha256, unpack
from measure import details, sample, workspace
from recheck import compatible
from rerun import profile, stamp
from rerun_abi import ARCHES, windows
from trees import digest

from records import check


def ast(lab, root, rustc, env, item):
    src = lab / "source/tests/ui" / item["name"]
    check(sha256(src) == item["sha256"], "syntax source mismatch")
    with workspace(root / "syntax") as out:
        args = [
            "--error-format=json",
            "-Zthreads=1",
            "--edition=2021",
            "--crate-name=probe",
            "-Zunpretty=ast-tree",
            "--out-dir",
            out,
            src.name,
        ]
        p = subprocess.run(
            [rustc, *args],
            env=env,
            cwd=src.parent,
            capture_output=True,
            timeout=90,
            stdin=subprocess.DEVNULL,
        )
        crash = p.returncode not in (0, 1) or b"internal compiler error" in p.stderr

        def clean(raw):
            return digest(raw.replace(str(lab).encode(), b"$LAB"))

        return dict(
            name=item["name"],
            status=p.returncode,
            crash=int(crash),
            stdout=clean(p.stdout),
            stderr=clean(p.stderr),
            out_bytes=len(p.stdout),
            err_bytes=len(p.stderr),
        )


def extra(lab, root, env, frozen, result, spec):
    label = result["label"]
    rustc = frozen / "bin/rustc"
    valgrind = lab / "vg/usr/bin/valgrind"
    print(stamp(), label, "begin syntax and link checks", flush=True)
    out = {"started": stamp()}
    out["fixtures"] = compatible(lab / "abi", root / "portable")
    out["abi"] = [windows(rustc, root, env, root / "portable", t) for t in ARCHES]
    out["syntax"] = [ast(lab, root, rustc, env, x) for x in spec["syntax"]["files"]]
    print(stamp(), label, len(out["syntax"]), "syntax checks", flush=True)

    order = [(k, j) for j in (1, 2, 3) for k in ("hello_debug", "hello_opt")]
    random.Random("additional:" + label).shuffle(order)
    links = []
    for pos, (name, rep) in enumerate(order, 1):
        with workspace(root / "links") as cwd:
            path = cwd / "helloworld.rs"
            shutil.copy2(lab / path.name, path)
            check(sha256(path) == spec["inputs"]["helloworld"]["sha256"], "changed hello input")
            start = stamp()
            status, ir = sample(name, lab, rustc.parent, env, cwd, link=True)
            links.append(
                dict(
                    input=name,
                    position=pos,
                    repeat=rep,
                    started=start,
                    ended=stamp(),
                    status=status,
                    instructions=ir,
                )
            )
            print(stamp(), label, "link", pos, status, ir, flush=True)
    out["link"] = links
    with workspace(root / "crates") as cwd:
        for name in CRATES:
            src = lab / "metadata-crates" / (name + ".crate")
            check(sha256(src) == spec["libraries"][name]["sha256"], "library checksum")
            unpack(src, cwd / name, lambda parts: Path(*parts[1:]))
        out["metadata"] = []
        for r in profile(label, rustc, valgrind, cwd, env, root):
            out["metadata"].append(r)
            print(
                stamp(),
                label,
                "metadata",
                r["position"],
                r["crate"],
                r["status"],
                r["instructions"],
                flush=True,
            )
    check(details(frozen) == result["binaries"], "compiler changed while measuring")
    out["ended"] = stamp()
    return out
