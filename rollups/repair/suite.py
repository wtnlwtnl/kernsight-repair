"""Hash-locked compiler trees, transfer sources and diagnostic probes."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import tarfile
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from assets import sha256
from design import BENCH, BUNDLE, HERE, UI
from inputs import sources
from runner import SUITE, SUITE_DIGEST
from trees import desired, digest, fingerprint, verify_lab

from records import ROOT, check

EDIT = ROOT / "repair"
LOCK = EDIT / "manifest.json"
SPAN = "compiler/rustc_span/src/lib.rs"
PATH = "compiler/rustc_parse/src/parser/path.rs"
ORDER = ("whole", "removed", "inline", "ordered")
BASES = {label: "A-110" if label == "removed" else "A-111" for label in ORDER}


def priority(s):
    return (hashlib.sha256(s.encode()).digest(), s)


def pick_files(tar):
    check(sha256(tar) == SUITE_DIGEST, "suite archive")
    choices = defaultdict(list)
    seen = set()
    with tarfile.open(tar, "r|gz") as t:
        for f in t:
            bits = f.name.split("/")
            if len(bits) < 4 or bits[1:3] != ["collector", "compile-benchmarks"]:
                continue
            key = bits[3]
            if not re.search(r"-\d+\.\d+\.\d+$", key):
                continue
            seen.add(key)
            if not (
                f.isfile()
                and 16384 <= f.size <= 102400
                and len(bits) > 5
                and bits[4] == "src"
                and f.name.endswith(".rs")
            ):
                continue
            path = "/".join(bits[4:])
            choices[key].append((path, t.extractfile(f).read()))
    corpus = {}
    for k in sorted(seen):
        if choices[k]:
            n, blob = min(choices[k], key=lambda pair: priority(pair[0]))
            corpus[k] = (n, blob, len(choices[k]))
    return corpus, sorted(seen - set(corpus))


def ui(lab):
    root = lab / "source/tests/ui"
    main = UI["D"]
    eligible = sorted(
        (
            name
            for src in root.rglob("*.rs")
            if src.is_file()
            and not src.is_symlink()
            and (name := src.relative_to(root).as_posix()) != main
            and re.search("path|macro|span", name, re.I)
        ),
        key=priority,
    )
    return [(n, sha256(root / n)) for n in [main, *eligible[:100]]], len(eligible)


def patched(lab, label, reference):
    index, blobs = desired(lab, BASES[label], reference)
    if label in ("whole", "removed"):
        return index, {}
    check(label in ("ordered", "inline"), "unknown edit")
    change = (EDIT / (label + ".patch")).read_bytes()
    created = {}
    with TemporaryDirectory(dir=lab) as tmp:
        cwd = Path(tmp)
        for name in (SPAN, PATH):
            raw = blobs[name] if name in blobs else (lab / "source" / name).read_bytes()
            check(digest(raw) == index[name], "unmodified bundle input required")
            dest = cwd / name
            dest.parent.mkdir(exist_ok=True, parents=True)
            dest.write_bytes(raw)
        subprocess.run(["git", "apply", "--whitespace=error"], cwd=cwd, input=change, check=True)
        for f in cwd.rglob("*"):
            if not f.is_file():
                continue
            name = f.relative_to(cwd).as_posix()
            check(name in {SPAN, PATH}, "unexpected edited input")
            if sha256(f) != index[name]:
                index[name] = sha256(f)
                created[name] = f.read_bytes()
    check(set(created) == ({SPAN} if label == "inline" else {SPAN, PATH}), "edit targets")
    return index, created


def material(lab, archive):
    verify_lab(lab)
    lookup = json.loads((lab / "reference.json").read_bytes())
    base = json.loads((HERE / "tree_hashes.json").read_bytes())
    reference, _ = desired(lab, BASES["whole"], lookup)
    builds = {}
    for label in ORDER:
        idx, delta = patched(lab, label, lookup)
        h = fingerprint(idx)
        if not delta:
            check(h == base[BASES[label]], "reference differs")
        builds[label] = dict(
            tree=h,
            files={name: idx[name] for name in sorted(delta)},
            patch=sha256(EDIT / (label + ".patch")) if delta else None,
        )
    checks, n = ui(lab)
    corpus, empty = pick_files(archive)
    inputs = {}
    raw = {}
    for key in BENCH:
        name = key + ".rs"
        raw[key] = (lab / name).read_bytes()
        inputs[key] = dict(path=name, kind="suite", sha256=digest(raw[key]))
    for key, blob in sources().items():
        if key.startswith("path"):
            raw[key] = blob
            inputs[key] = dict(path=key + ".rs", kind="generated", sha256=digest(blob))
    for key, (name, blob, total) in corpus.items():
        raw[key] = blob
        inputs[key] = dict(
            path=name,
            kind="file",
            sha256=digest(blob),
            bytes=len(blob),
            separators=blob.count(b"::"),
            eligible=total,
        )
    return dict(
        revision=BUNDLE,
        suite=SUITE,
        suite_sha256=SUITE_DIGEST,
        builds=builds,
        inputs=inputs,
        extra_files_without_candidate=empty,
        ui_candidates=n,
        ui=[dict(name=k, sha256=h) for k, h in checks],
        driver=sha256(EDIT / "differential.rs"),
        guard=sha256(EDIT / "guard.smt2"),
        original={k: reference[k] for k in (SPAN, SPAN.replace("lib.rs", "span_encoding.rs"), PATH)},
        bootstrap=sha256(HERE / "boot.toml.in"),
    ), raw


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("lab", type=Path)
    p.add_argument("archive", type=Path)
    p.add_argument("--output", type=Path, default=LOCK)
    args = p.parse_args()
    manifest, _ = material(args.lab.resolve(), args.archive.resolve())
    args.output.write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n")
    print(len(manifest["inputs"]), len(manifest["ui"]), manifest["extra_files_without_candidate"])
