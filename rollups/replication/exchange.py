"""Exchange the target libraries for tests-only pairs. Never change a downloaded installation."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from pathlib import Path

from assets import TARGET, sha256
from runner import VERSION_CONTROLS, call, capture, env_for, fresh, measure, setup, stamp, toolchain
from sections import record as section_record

from exchange_results import BLOBS, OUT, blob_digests, identity, order, originals, selected
from records import check

LIB = Path("lib/rustlib") / TARGET / "lib"


def part(rel):
    if rel.is_relative_to(LIB):
        return "lib"
    if rel.parts[0] == "bin":
        return "bin"
    if rel.parent == Path("lib"):
        if rel.name.startswith("libLLVM"):
            return "llvm"
        if rel.name.startswith("librustc_driver-"):
            return "driver"
    check(rel.is_relative_to(LIB.parent / "bin"), "unclassified component")
    return "tools"


def contents(root):
    result = {k: [] for k in ("bin", "llvm", "driver", "lib", "tools")}
    for f in sorted(root.rglob("*")):
        if not f.is_file():
            continue
        check(not f.is_symlink(), "unexpected link")
        rel = f.relative_to(root)
        result[part(rel)].append((rel, sha256(f)))
    check(all(result.values()), "missing component")
    return result


def hashes(files):
    result = {}
    for name, entries in files.items():
        h = hashlib.sha256()
        for rel, digest in entries:
            h.update((rel.as_posix() + " " + digest + "\n").encode())
        result[name] = h.hexdigest()
    return result


def install(src, files, tag, dest):
    for component in files["p"]:
        version = tag[1] if component == "lib" else tag[0]
        for rel, _ in files[version][component]:
            path = dest / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            os.link(src[version] / rel, path)
    actual = hashes(contents(dest))
    check(
        actual == hashes({k: files[tag[int(k == "lib")]][k] for k in files["p"]}),
        "mixed installation",
    )
    return actual


def write(dest, data):
    tmp = dest.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, sort_keys=True, indent=2) + "\n")
    tmp.replace(dest)


def probe(lab, root, src, files, case, tag, source, progress):
    event = case["event"]
    placement = install(src, files, tag, root / "sysroot")
    original = source[tag[0]]
    env = env_for(lab, root)
    cc = root / "sysroot/bin/rustc"
    compiler = call([cc, "-vV"], root, env).stdout
    check(compiler == original["compiler"], "compiler commit")
    rec = dict(
        event=int(event),
        cell=int(case["cell"]),
        label=tag,
        position=order(event).index(tag) + 1,
        cpu=sorted(os.sched_getaffinity(0)),
        controls=VERSION_CONTROLS,
        input=original["input"],
        source=original["source"],
        compiler=compiler,
        cargo=call([lab / "cargo-bin/bin/cargo", "--version"], root, env).stdout.strip(),
        valgrind=call([lab / "vg/usr/bin/valgrind", "--version"], root, env).stdout.strip(),
        versions=[source[k]["sha"] for k in tag],
        packages={k: source[k]["archives"] for k in sorted(set(tag))},
        components={k: hashes(v) for k, v in files.items()},
        install=placement,
    )
    env.update(VERSION_CONTROLS, CARGO_NET_OFFLINE="true")
    stage = "cargo"
    try:
        args, leaf = capture(lab, root, case, env)
        stage = "compiler"
        with fresh(root / "measurement") as work:
            (work / "out").mkdir()
            call([cc, *leaf["args"]], root / "project", leaf["env"])
    except ValueError as ex:
        diagnostic = str(ex)
        codes = sorted(set(re.findall(r"\bE\d{4}\b", diagnostic)))
        if tag[0] == tag[1] or not codes:
            raise
        return rec | dict(
            status="incompatible",
            stage=stage,
            codes=codes,
            diagnostic=hashlib.sha256(diagnostic.encode()).hexdigest(),
            runs=[],
        )
    check(all(leaf["env"][k] == v for k, v in VERSION_CONTROLS.items()), "controls")
    blobs = {}
    if case["benchmark"] == "include-blob":
        blob_dir = Path(leaf["env"]["OUT_DIR"])
        check(blob_dir.is_relative_to(root / "project"), "generated directory")
        blobs = {name: sha256(blob_dir / name) for name in BLOBS}
        check(blobs == blob_digests(), "blob generation changed")
    rec.update(
        status="accepted",
        native_ok=True,
        blobs=blobs,
        cargo_args=args,
        tool=leaf["tool"],
        argv=[x.replace(str(lab), "$LAB") for x in leaf["args"]],
    )
    check(
        rec["argv"] == original["argv"] and args == original["cargo_args"],
        "nonidentical build command",
    )
    prior = []
    if progress.is_file():
        old = json.loads(progress.read_bytes())
        prior = old.pop("runs")
        check(
            old == rec and [v["repeat"] for v in prior] == list(range(1, 1 + len(prior))),
            "cannot resume a different probe",
        )
    rec["runs"] = prior
    for rep in range(1 + len(prior), 4):
        run = measure(lab, root, case, leaf, rep)
        rec["runs"].append(run)
        write(progress, rec)
        print(stamp(), event, tag, rep, run["instructions"], flush=True)
    check(hashes(contents(root / "sysroot")) == placement, "toolchain changed")
    return rec


def main(lab, out, events, sections):
    check(len(os.sched_getaffinity(0)) == 1, "pin to a single core")
    check(out.resolve() != OUT.resolve() and not out.is_relative_to(lab), "separate output")
    check(
        sections != OUT.parent / "components"
        and not sections.is_relative_to(lab)
        and sections != out,
        "separate section output",
    )
    sections.mkdir(parents=True, exist_ok=True)
    inputs = setup(lab)
    out.mkdir(parents=True, exist_ok=True)
    items = selected()
    check(not events or set(events) <= {r["event"] for r in items}, "unknown event")
    for case in items:
        event = case["event"]
        if events and event not in events:
            continue
        source = originals(case)
        check(inputs[case["benchmark"]] == source["p"]["source"], "workload")
        todo = []
        for tag in order(event):
            dest = out / f"{event}-{tag}.json"
            if dest.exists():
                identity(json.loads(dest.read_bytes()), case, tag, source)
            else:
                todo.append((tag, dest))
        elf = sections / (event + ".json")
        if not todo and elf.is_file():
            continue
        src, files = {}, {}
        with fresh(lab / "swap") as active:
            for k, ref in source.items():
                package = active / k
                package.mkdir()
                print(stamp(), event, "verify", k, flush=True)
                check(
                    toolchain(package, ref["sha"], ref["archives"]) == ref["archives"],
                    "package mismatch",
                )
                src[k] = package / "sysroot"
                files[k] = contents(src[k])
            snapshot = dict(
                event=int(event),
                components={k: hashes(v) for k, v in files.items()},
                sections=section_record(src),
            )
            if elf.exists():
                check(snapshot == json.loads(elf.read_bytes()), "components changed on resume")
            else:
                write(elf, snapshot)
            for tag, dest in todo:
                print(stamp(), event, "stage", tag, flush=True)
                progress = dest.with_suffix(".progress")
                with fresh(lab / "task") as root:
                    record = probe(lab, root, src, files, case, tag, source, progress)
                    identity(record, case, tag, source)
                print(stamp(), event, tag, record["status"], record.get("codes", []), flush=True)
                write(dest, record)
                if progress.is_file():
                    progress.unlink()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("lab", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--events", nargs="+")
    p.add_argument("--sections", type=Path, required=True)
    a = p.parse_args()
    main(a.lab.resolve(), a.out.resolve(), a.events, a.sections.resolve())
