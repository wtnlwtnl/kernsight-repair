"""Identify exactly which installed files differ on the matched removal panel."""

from __future__ import annotations

import hashlib
import json

from records import ROOT, check
from transfer_inputs import BASE, REMOVALS, selected
from transfer_results import hex64, read

HERE = ROOT / "repair/components"
DROP = ROOT / "repair/removals"
FUSE = ROOT / "repair/fusion"
INSTALL = read(HERE / "installed.json") | {"whole": read(FUSE / "whole-files.json")}
PR = {"b": "164217", "c": "165569"}
IDS = {"w": "whole", "b": "drop-b", "c": "drop-c"}
PAIRS = ("wb", "bw", "cw", "wc")
PREFLIGHT = b"pub fn verify(x: Vec<u8>) -> usize { x.len() }\n"
(DRIVER,) = [k for k in INSTALL["whole"] if k.startswith("lib/librustc_driver")]


def fingerprint(files):
    return hashlib.sha256(
        json.dumps(files, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def target(files):
    return {k: v for k, v in files.items() if k.startswith("lib/rustlib/")}


def described(files):
    check(
        set(files) == set(INSTALL["whole"])
        and len(files) == 56
        and len(target(files)) == 53
        and all(map(hex64, files.values())),
        "compiler file set",
    )
    return dict(
        driver=files[DRIVER],
        rustc=files["bin/rustc"],
        rustdoc=files["bin/rustdoc"],
        sysroot=fingerprint(files),
    )


def hybrid(label):
    check(label in PAIRS, "hybrid label")
    tools, lib = (INSTALL[IDS[k]] for k in label)
    return tools | target(lib)


def loads():
    result = {}
    for k in PR:
        group = {c for c, t in selected().items() if PR[k] in t["matches"].split()}
        check(len(group) == (9 if k == "b" else 1), "selected matches")
        result[k] = sorted(group)
    check(set(result["b"]).isdisjoint(result["c"]), "overlap")
    return result


def inventory(include_fuse=True):
    for name in (
        "parent",
        "whole",
        *REMOVALS,
        "replacement",
        "both",
        "joint",
        *(["fuse"] if include_fuse else []),
    ):
        loc = FUSE if name == "fuse" else DROP if name in REMOVALS else BASE
        build = read(loc / "builds" / (name + ".json"))
        check(build["label"] == name, "unexpected label")
        other = build["binaries"]
        program = {
            DRIVER: other["driver"],
            "bin/rustc": other["rustc"],
            "bin/rustdoc": other["rustdoc"],
        }
        base = "drop-b" if name == "chosen" else name if name in INSTALL else "whole"
        files = INSTALL[base] | program
        check(described(files) == other, "reconstructed sysroot " + name)
        if name in INSTALL:
            check(files == INSTALL[name], "recorded build " + name)
        diff = [k for k, v in files.items() if INSTALL["whole"][k] != v]
        yield dict(
            label=name,
            library=base,
            files=len(files),
            different=len(diff),
            rustc=int("bin/rustc" in diff),
            rustdoc=int("bin/rustdoc" in diff),
            driver=int(DRIVER in diff),
            targets=len(set(diff) & target(files).keys()),
            target_hash=fingerprint(target(files)),
            sysroot=other["sysroot"],
        )
