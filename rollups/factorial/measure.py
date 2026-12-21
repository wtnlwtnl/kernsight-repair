"""Measurements of source-built compilers, kept separate from historical service flags."""

from __future__ import annotations

import json
import os
import random
import re
import shutil
import subprocess
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from assets import sha256
from design import BENCH, HERE, NEGATIVE, TARGET, UI, X
from inputs import sources
from recheck import compatible
from rerun import execute, stamp
from rerun_abi import ARCHES, windows
from run_panel import validate_data
from trees import fingerprint

from records import check


@contextmanager
def workspace(path):
    """Use the very same path, starting empty, with no reuse of build outputs."""
    with TemporaryDirectory(dir=path.parent) as temp:
        path.mkdir()
        try:
            yield path
        finally:
            path.rename(Path(temp) / "done")


def arguments(kind):
    base = ["-Zthreads=1", "--error-format=json"]
    opts = base + ["-Znext-solver=coherence"]
    if kind.startswith("hello"):
        opt = ["-Cdebuginfo=2"] if kind == "hello_debug" else ["-Copt-level=3"]
        return [
            "rustc",
            *opts,
            "--edition=2015",
            "--emit=obj",
            "-Ccodegen-units=1",
            *opt,
            "helloworld.rs",
        ]
    if kind == "unused":
        return [
            "rustc",
            *opts,
            "--edition=2015",
            "--crate-name",
            "issue_43572_unused_uses",
            "--emit=metadata",
            "unused-warnings.rs",
        ]
    if kind == "derive_doc":
        return [
            "rustdoc",
            *opts,
            "--edition=2018",
            "--crate-type=lib",
            "-Zunstable-options",
            "--output-format=json",
            "-o",
            "doc",
            "derive.rs",
        ]
    check(kind in ("path8", "path1"), "unknown input")
    return [
        "rustc",
        *base,
        "--emit=metadata",
        "--edition=2021",
        "--crate-name",
        "probe",
        "--crate-type=lib",
        "-Zparse-crate-root-only",
        kind + ".rs",
    ]


def diagnostic(rustc, lab, env, cwd, label):
    src = lab / "source/tests/ui" / UI[label]
    dest = src.name
    shutil.copyfile(src, cwd / dest)
    r = execute([rustc, "--emit=metadata", "-Zthreads=1", "--error-format=json", dest], cwd, env)

    def record(d):
        return dict(
            level=d["level"],
            message=d["message"],
            positions=[
                [s["line_start"], s["column_start"], s["line_end"], s["column_end"]]
                for s in d.get("spans", [])
                if s["file_name"] == dest and s["is_primary"]
            ],
        )

    reports = []
    for line in r.stderr.splitlines():
        d = json.loads(line)
        if d.get("$message_type") == "diagnostic" and d.get("level") in ("error", "note", "warning"):
            reports.append(
                dict(**record(d), children=[record(c) for c in d["children"] if c["level"] == "note"])
            )
    return dict(file=UI[label], sha256=sha256(src), status=r.returncode, reports=reports)


def sample(kind, lab, bins, env, cwd, *, link=False):
    cmd, *args = arguments(kind)
    if link:
        check(kind in ("hello_debug", "hello_opt"), "link experiment input")
        args[args.index("--emit=obj")] = "--emit=link"
    cmd = [
        lab / "vg/usr/bin/valgrind",
        "--tool=cachegrind",
        "--cache-sim=no",
        "--branch-sim=no",
        "--cachegrind-out-file=counter",
        bins / cmd,
        *args,
    ]
    r = subprocess.run(
        cmd, env=env, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, timeout=900, text=True
    )
    if r.returncode:
        print("unsupported", kind, r.returncode, r.stderr[-600:], flush=True)
        return r.returncode, None
    counts = [
        int(line.split()[1])
        for line in (cwd / "counter").read_text().splitlines()
        if line.startswith("summary: ")
    ]
    match = re.search(r"I refs:\s+([\d,]+)", r.stderr)
    check(match and counts == [int(match[1].replace(",", ""))], "counter mismatch")
    if kind == "derive_doc":
        check((cwd / "doc/derive.json").is_file(), "no JSON documentation artifact")
    if kind.startswith("hello"):
        check((cwd / ("helloworld" if link else "helloworld.o")).stat().st_size > 0, "no output file")
    return r.returncode, counts[0]


def system(lab):
    return dict(
        PATH="/usr/bin:/bin",
        LC_ALL="C",
        TZ="UTC",
        HOME=str(lab / "home"),
        TMPDIR=str(lab / "tmp"),
        LD_LIBRARY_PATH=str(lab / "llvm/lib"),
        VALGRIND_LIB=str(lab / "vg/usr/libexec/valgrind"),
    )


def install(source, dest, *, with_rustdoc=True):
    """Make an isolated copy. Never run the next build against files used for a measurement."""
    for leaf in ("rustc", "rustdoc") if with_rustdoc else ("rustc",):
        (dest / "bin").mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / "bin" / leaf, dest / "bin" / leaf)
    lib = Path("lib/rustlib") / TARGET / "lib"
    shutil.copytree(source / lib, dest / lib)
    files = [p for p in (source / "lib").glob("librustc_driver*.so")]
    check(len(files) == 1, "unexpected compiler driver")
    shutil.copy2(files[0], dest / "lib" / files[0].name)


def details(dest, *, with_rustdoc=True):
    d = {f.relative_to(dest).as_posix(): sha256(f) for f in dest.rglob("*") if f.is_file()}
    check(with_rustdoc or "bin/rustdoc" not in d, "unexpected rustdoc binary")
    return dict(
        sysroot=fingerprint(d),
        rustc=d["bin/rustc"],
        **({"rustdoc": d["bin/rustdoc"]} if with_rustdoc else {}),
        driver=next(v for k, v in d.items() if k.startswith("lib/librustc_driver")),
    )


def profile(lab, label, build, output, core):
    if core is not None:
        os.sched_setaffinity(0, {core})
    env = system(lab)
    installed = lab / "frozen"
    bins = installed / "bin"
    rustc = bins / "rustc"
    tools = details(installed)
    with workspace(lab / "probe") as cwd:
        compiler = execute([rustc, "-vV"], cwd, env)
        if compiler.returncode:
            raise ValueError(compiler.stderr[:300])
        check(TARGET in compiler.stdout, "unexpected host")
        doc = execute([bins / "rustdoc", "-vV"], cwd, env)
        doc.check_returncode()
        meta = dict(
            label=label,
            source=build,
            compiler=compiler.stdout,
            rustdoc=doc.stdout,
            binaries=tools,
            bootstrap=sha256(HERE / "boot.toml.in"),
            core=core,
            valgrind=execute([lab / "vg/usr/bin/valgrind", "--version"], cwd, env).stdout.strip(),
            binutils=execute(["objcopy", "--version"], cwd, env).stdout.splitlines()[0],
            started=stamp(),
            observations=[],
        )
        meta["fixtures"] = compatible(lab / "abi", cwd / "portable")
        meta["abi"] = [windows(rustc, cwd, env, cwd / "portable", t) for t in ARCHES]
        meta["ui"] = {k: diagnostic(rustc, lab, env, cwd, k) for k in UI}
        for kind, data in sources().items():
            if kind.startswith("path"):
                (cwd / (kind + ".rs")).write_bytes(data)
        meta["emitted"] = validate_data(rustc, env, cwd)
        input_files = [lab / (name + ".rs") for name in BENCH] + [
            cwd / (name + ".rs") for name in ("path1", "path8")
        ]
        meta["inputs"] = {p.name: sha256(p) for p in input_files}
        order = [(k, i) for i in (1, 2, 3) for k in (*X, NEGATIVE)]
        random.Random("165760:" + label).shuffle(order)
        for pos, (kind, rep) in enumerate(order, 1):
            with workspace(cwd / "measurement") as work:
                for src in input_files:
                    shutil.copyfile(src, work / src.name)
                t0 = stamp()
                status, refs = sample(kind, lab, bins, env, work)
                meta["observations"].append(
                    dict(
                        position=pos,
                        input=kind,
                        repeat=rep,
                        started=t0,
                        ended=stamp(),
                        status=status,
                        instructions=refs,
                    )
                )
                print(label, pos, kind, refs, flush=True)
        check(tools == details(installed), "compiler changed during measurement")
        meta["ended"] = stamp()
    target = output / (label + ".json")
    partial = target.with_suffix(".partial")
    partial.write_text(json.dumps(meta, sort_keys=True, indent=2) + "\n")
    partial.replace(target)
    return meta
