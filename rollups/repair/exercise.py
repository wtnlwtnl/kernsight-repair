"""Run differential diagnostic probes and count instructions on fixed sources."""

from __future__ import annotations

import json
import os
import random
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from assets import sha256
from design import TARGET, UI
from measure import arguments, details, diagnostic, system, workspace
from peek import extra
from rerun import execute, stamp
from run_panel import validate_data
from suite import EDIT
from trees import digest

from records import check


def direct_check(lab):
    """Link to the stage-0-built rustc_span artifacts used to build this very compiler."""
    build = lab / "source/build" / TARGET
    home = build / "stage1-rustc"
    deps = [d for d in sorted(home.rglob("out")) if d.is_dir()]
    # The active crate artifact is the one made in the most recent rebuild.
    rlibs = sorted((home / TARGET).rglob("librustc_span-*.rlib"))
    check(len(rlibs) == 1, "ambiguous active rustc_span library")
    library = rlibs[0]
    meta = library.with_suffix(".rmeta")
    compiler = build / "stage0/bin/rustc"
    cmd = [
        compiler,
        "--edition=2024",
        "probe.rs",
        "--extern",
        "rustc_span=" + str(library),
        "--extern",
        "rustc_span=" + str(meta),
    ]
    cmd += ["-Ldependency=" + str(d) for d in deps]
    cmd += ["-Lnative=" + str(d) for d in deps if list(d.glob("*.a"))]
    env = system(lab)
    env["RUSTC_BOOTSTRAP"] = "1"
    env["LD_LIBRARY_PATH"] = str(build / "stage0/lib") + ":" + env["LD_LIBRARY_PATH"]
    with TemporaryDirectory(dir=lab) as tmp:
        work = Path(tmp)
        src = EDIT / "differential.rs"
        (work / "probe.rs").write_bytes(src.read_bytes())
        check("a.to_path_component(b)" in src.read_text(), "wrong differential check")
        subprocess.run(cmd, cwd=tmp, env=env, check=True)
        p = subprocess.run(["./probe"], cwd=tmp, env=env, capture_output=True, text=True, timeout=90)
        counts = {line.split()[0]: int(line.split()[1]) for line in p.stdout.splitlines()}
        return dict(
            driver=sha256(src),
            library=sha256(library),
            metadata=sha256(meta),
            bootstrap=sha256(compiler),
            status=p.returncode,
            counts=counts,
            error=p.stderr[:200],
        )


def diagnostic_record(lab, root, env, rustc, item):
    src = lab / "source/tests/ui" / item["name"]
    check(sha256(src) == item["sha256"], "changed test source")
    with workspace(root / "diagnostics") as out:
        argv = [
            "--emit=metadata",
            "-Zthreads=1",
            "--error-format=json",
            "--edition=2021",
            "--crate-name",
            "probe",
            "--out-dir",
            out,
            src.name,
        ]
        p = subprocess.run(
            [rustc, *argv],
            env=env,
            cwd=src.parent,
            capture_output=True,
            timeout=90,
            stdin=subprocess.DEVNULL,
        )

        # Do not normalize positions, messages or notes. Strip only the private lab root.
        def fingerprint(data):
            return digest(data.replace(str(lab).encode(), b"$LAB"))

        crash = p.returncode not in (0, 1) or b"internal compiler error" in p.stderr
        return dict(
            **item,
            status=p.returncode,
            crash=int(crash),
            stdout=fingerprint(p.stdout),
            stderr=fingerprint(p.stderr),
            stderr_bytes=len(p.stderr),
        )


def workload(key, spec):
    if key in ("hello_debug", "hello_opt", "unused", "derive_doc"):
        name = dict(
            hello_debug="helloworld",
            hello_opt="helloworld",
            unused="unused-warnings",
            derive_doc="derive",
        )[key]
        return name, arguments(key)
    if key in ("path1", "path4", "path8"):
        return key, [*arguments("path8")[:-1], key + ".rs"]
    check(spec["inputs"][key]["kind"] == "file", "unknown parser input")
    return key, [*arguments("path1")[:-1], "module.rs"]


def counts(path):
    # Self references in an out-of-line function exclude inlined instructions.
    # Use them to locate calls, never as a replacement for total program Ir.
    focus = "<rustc_span::span_encoding::Span>::"
    stats = {"to": 0, "to_non_inline": 0, "to_path_component": 0}
    seen = 0
    total = None
    current = ""
    for line in path.read_text(errors="replace").splitlines():
        if line.startswith("fn="):
            current = line[3:].removeprefix(focus) if line[3:].startswith(focus) else ""
        elif line.startswith("summary: "):
            total = int(line.split()[1])
        elif re.fullmatch(r"\d+ +\d+", line):
            ir = int(line.split()[1])
            seen += ir
            if current in stats:
                stats[current] += ir
    check(total and seen == total, "Cachegrind summary mismatch")
    return total, stats


def measure(lab, root, env, bins, spec, raw, key):
    name, cmd = workload(key, spec)
    tool, *args = cmd
    record = dict(input=key, tool=tool, argv=args, sha256=digest(raw[name]))
    check(record["sha256"] == spec["inputs"][name]["sha256"], "wrong workload")
    with workspace(root / "measurement") as cwd:
        (cwd / args[-1]).write_bytes(raw[name])
        argv = [
            lab / "vg/usr/bin/valgrind",
            "--tool=cachegrind",
            "--cache-sim=no",
            "--branch-sim=no",
            "--cachegrind-out-file=counter",
            "--log-file=log",
            bins / tool,
            *args,
        ]
        p = subprocess.run(
            argv, env=env, cwd=cwd, capture_output=True, timeout=900, stdin=subprocess.DEVNULL
        )
        log = (cwd / "log").read_text(errors="replace")
        count, functions = counts(cwd / "counter")
        match = re.search(r"I refs:\s+([\d,]+)", log)
        check(match and count == int(match[1].replace(",", "")), "inconsistent instruction count")
        if p.returncode == 0 and key == "derive_doc":
            check((cwd / "doc/derive.json").exists(), "no rustdoc output")
        if p.returncode == 0 and key.startswith("hello"):
            check((cwd / "helloworld.o").stat().st_size > 0, "no object")
        return dict(
            **record,
            status=p.returncode,
            functions=functions,
            instructions=count,
            error=digest(p.stderr) if p.returncode else None,
        )


def run(lab, output, spec, raw, label, build_info, core):
    os.sched_setaffinity(0, {core})
    print(stamp(), "start profile", label, flush=True)
    dest = output / (label + ".json")
    env = system(lab)
    frozen = lab / "repair-frozen"
    bins = frozen / "bin"
    rustc = bins / "rustc"
    (driver,) = list((frozen / "lib").glob("librustc_driver*.so"))
    with workspace(lab / "repair-probe") as root:
        compiler = execute([rustc, "-vV"], root, env)
        compiler.check_returncode()
        result = dict(
            label=label,
            build=build_info,
            started=stamp(),
            core=core,
            compiler=compiler.stdout,
            binaries=details(frozen),
            size=driver.stat().st_size,
            valgrind=execute([lab / "vg/usr/bin/valgrind", "--version"], root, env).stdout.strip(),
            ui={k: diagnostic(rustc, lab, env, root, k) for k in UI},
            diagnostics=[],
            runs=[],
        )
        for row in spec["ui"]:
            result["diagnostics"].append(diagnostic_record(lab, root, env, rustc, row))
        for key in ("path1", "path4", "path8"):
            (root / (key + ".rs")).write_bytes(raw[key])
        result["emitted"] = validate_data(rustc, env, root)
        items = ["hello_debug", "hello_opt", "unused", "derive_doc", "path1", "path4", "path8"]
        items += sorted(k for k, v in spec["inputs"].items() if v["kind"] == "file")
        order = [(k, i) for i in (1, 2, 3) for k in items]
        random.Random("165047:" + label).shuffle(order)
        for pos, (key, rep) in enumerate(order, 1):
            start = stamp()
            rec = measure(lab, root, env, bins, spec, raw, key)
            result["runs"].append(dict(**rec, position=pos, repeat=rep, started=start, ended=stamp()))
            print(stamp(), label, pos, key, rec["status"], rec["instructions"], flush=True)
        result["additional"] = extra(lab, root, env, frozen, result, spec)
        result["ended"] = stamp()
    tmp = dest.with_suffix(".part")
    tmp.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    tmp.replace(dest)
    return result
