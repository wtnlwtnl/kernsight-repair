"""Fresh Linux executions for one preselected contrast per positive rollup."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import shlex
import shutil
import subprocess
import tomllib
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from assets import TARGET, fetch, sha256, unpack
from rerun import stamp

from records import ROOT, check, rows

HERE = ROOT / "replication"
SUITE = "bdea34a4519f5e23bdcd651966219c3281ac534a"
BUNDLE = "https://codeload.github.com/rust-lang/rustc-perf/tar.gz/" + SUITE
SUITE_DIGEST = "1ae69d78dc7a9c2a9944a875dc83596538700fc72937472b5b3a91fb9be8ec6c"
REV = json.loads((ROOT / "factorial/resources.json").read_bytes())
SEED = 165151


def resource(path, url, h):
    if not path.is_file():
        fetch(path, url)
    check(sha256(path) == h, "wrong digest for " + path.name)
    return path


@contextmanager
def fresh(path):
    # Refuse to touch an existing directory. Keep absolute paths constant.
    with TemporaryDirectory(dir=path.parent) as work:
        path.mkdir()
        try:
            yield path
        finally:
            path.rename(Path(work) / "previous")


def digest(folder):
    h = hashlib.sha256()
    for f in sorted(folder.rglob("*")):
        if f.is_file():
            h.update((f.relative_to(folder).as_posix() + " " + sha256(f) + "\n").encode())
    return h.hexdigest()


def setup(lab, *, names=None):
    lab.mkdir(parents=True, exist_ok=True)
    if not list(lab.iterdir()):
        (lab / ".probe").write_text(SUITE_DIGEST)
    check((lab / ".probe").read_text() == SUITE_DIGEST, "dedicated scratch directory required")
    archive = resource(lab / "bench.tgz", BUNDLE, SUITE_DIGEST)
    for name in ("valgrind.deb", "cargo.tar.xz"):
        meta = REV[name]
        resource(lab / name, meta["url"], meta["sha256"])
    if not (lab / "cargo-bin/bin/cargo").is_file():
        unpack(
            lab / "cargo.tar.xz",
            lab / "cargo-bin",
            lambda p: "bin/cargo" if p[-2:] == ("bin", "cargo") else None,
        )
        (lab / "cargo-bin/bin/cargo").chmod(0o700)
    if not (lab / "vg/usr/bin/valgrind").is_file():
        subprocess.run(["dpkg-deb", "-x", lab / "valgrind.deb", lab / "vg"], check=True)
    if names is None:
        names = {i["benchmark"] for i in rows(HERE / "cases.csv")}

    def keep(p):
        if len(p) > 4 and p[1:3] == ("collector", "compile-benchmarks") and p[3] in names:
            return Path(*p[3:])

    if not (lab / "benchmarks").exists():
        unpack(archive, lab / "benchmarks", keep)
    for stub in ["rustc", "rustdoc"]:
        shutil.copyfile(HERE / "capture.py", lab / stub)
        (lab / stub).chmod(0o700)
    for part in ["cargo", "home", "tmp"]:
        (lab / part).mkdir(exist_ok=True)
    return {x: digest(lab / "benchmarks" / x) for x in sorted(names)}


def toolchain(folder, sha, known):
    check(re.fullmatch("[a-f0-9]{40}", sha), "CI SHA")
    sysroot = folder / "sysroot"

    def want(parts):
        path = "/".join(parts[2:])
        if path in ("bin/rustc", "bin/rustdoc") or re.fullmatch(
            r"lib/(?:libLLVM|librustc_driver-)[^/]+", path
        ):
            return path
        if path.startswith(f"lib/rustlib/{TARGET}/lib/"):
            return path
        if path in (f"lib/rustlib/{TARGET}/bin/rust-lld", f"lib/rustlib/{TARGET}/bin/gcc-ld/ld.lld"):
            return path

    archives = {}
    for part in ("rustc", "rust-std"):
        url = f"https://ci-artifacts.rust-lang.org/rustc-builds/{sha}/{part}-nightly-{TARGET}.tar.xz"
        dest = folder / (part + ".xz")
        fetch(dest, url)
        h = sha256(dest)
        if known:
            check(known[part]["sha256"] == h, "CI archive changed")
        archives[part] = dict(url=url, sha256=h, bytes=dest.stat().st_size)
        unpack(dest, sysroot, want)
        dest.unlink()
    for f in sysroot.rglob("*"):
        if f.is_file() and "bin" in f.relative_to(sysroot).parts:
            f.chmod(0o700)
    return archives


def env_for(lab, root):
    return dict(
        PATH="/usr/bin:/bin",
        HOME=str(lab / "home"),
        TMPDIR=str(lab / "tmp"),
        TZ="UTC",
        LC_ALL="C",
        CARGO_HOME=str(lab / "cargo"),
        CARGO_INCREMENTAL="0",
        CARGO_BUILD_JOBS="1",
        CARGO_HTTP_MULTIPLEXING="false",
        CARGO_HTTP_TIMEOUT="60",
        CARGO_NET_RETRY="3",
        RUSTC_BOOTSTRAP="1",
        RUSTC=str(lab / "rustc"),
        RUSTDOC=str(lab / "rustdoc"),
        KS_CAPTURE=str(root / "leaf.json"),
        KS_REAL=str(root / "sysroot/bin"),
        VALGRIND_LIB=str(lab / "vg/usr/libexec/valgrind"),
    )


def call(args, cwd, env, limit=900):
    r = subprocess.run(
        args,
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        timeout=limit,
        stdin=subprocess.DEVNULL,
    )
    if r.returncode:
        raise ValueError(f"{args[0]} failed ({r.returncode}) {r.stderr[-2300:]}")
    return r


def capture(lab, root, r, env, *, versioned=False, use_cargo_options=False):
    profile = r["profile"]
    project = root / "project"
    shutil.copytree(lab / "benchmarks" / r["benchmark"], project)
    cfg = json.loads((project / "perf-config.json").read_bytes())
    package = tomllib.loads((project / "Cargo.toml").read_text())["package"]
    # Disambiguate a leaf that also occurs as another version in Cargo.lock.
    name = package["name"]
    if versioned:
        name += "@" + package["version"]
    args = ["rustdoc" if profile.startswith("doc") else "rustc", "--locked", "-p", name]
    if use_cargo_options:
        options = shlex.split(cfg.get("cargo_opts", ""))
        check(not options or options == ["--bin", "token-stream-stress-bin"], "Cargo target")
        args.extend(options)
    if profile == "check":
        args += ["--profile", "check"]
    if profile == "opt":
        args += ["--release"]
    args += ["--", "--record-ks-invocation"]
    if profile == "doc-json":
        args += [
            "-Zunstable-options",
            "--output-format=json",
            "--document-private-items",
            "--document-hidden-items",
        ]
    args.extend(shlex.split(cfg["cargo_rustc_opts"]))
    cargo = lab / "cargo-bin/bin/cargo"
    call([cargo, *args], project, env)
    leaf = json.loads((root / "leaf.json").read_bytes())
    check(leaf["cwd"] == str(project) and leaf["tool"] == args[0], "unexpected Cargo leaf")
    argv = leaf["args"]
    dest = "--out-dir" if "--out-dir" in argv else "-o"
    check(dest in argv and not any("incremental=" in v for v in argv), "cargo output arguments")
    scratch = root / "measurement"
    argv[argv.index(dest) + 1] = str(scratch / "out")
    if r["scenario"] != "full":
        argv.extend(["-C", "incremental=" + str(scratch / "incremental-state")])
    return args, leaf


def measure(lab, root, r, leaf, rep, *, accumulated=False, timeout=1800, inspect_final=None):
    start = stamp()
    env = leaf["env"]
    tool = root / "sysroot/bin" / leaf["tool"]
    argv = [tool, *leaf["args"]]
    project = root / "project"
    incremental = r["scenario"].startswith("incr-")
    warm = incremental and r["scenario"] != "incr-full"
    patch = r["scenario"].startswith("incr-patched")
    with fresh(root / "measurement") as work:
        (work / "out").mkdir()
        if warm:
            call(argv, project, env)
            check((work / "incremental-state").is_dir(), "setup state not created")
        if patch:
            choices = {"incr-patched: println": ["0-println.patch"]}
            if accumulated:
                check(warm, "expected an incremental state")
                # Reproduce the preceding unchanged step and earlier patches.
                call(argv, project, env)
                choices["incr-patched: add fn"] = ["0-add-fn.patch"]
                choices["incr-patched: dummy fn"] = ["0-dummy-fn.patch"]
                choices["incr-patched: add static arr item"] = [
                    "0-println.patch",
                    "1-add-static-arr-item.patch",
                ]
            selected = choices[r["scenario"]]
            for pos, name in enumerate(selected):
                call(["patch", "-p1", "--batch", "--fuzz=0", "-i", name], project, env)
                if pos + 1 < len(selected):
                    call(argv, project, env)
        if inspect_final is not None:
            # An untimed compiler assertion must see the same warm-up and
            # patches as the profile. Never count this compiler's instructions.
            try:
                return inspect_final(argv, project, env, work)
            finally:
                if patch:
                    for name in reversed(selected):
                        call(["patch", "-R", "-p1", "--batch", "--fuzz=0", "-i", name], project, env)
        log = work / "log"
        count = work / "record"
        vg = [
            lab / "vg/usr/bin/valgrind",
            "--tool=cachegrind",
            "--cache-sim=no",
            "--branch-sim=no",
            "--cachegrind-out-file=" + str(count),
            "--log-file=" + str(log),
        ]
        mid = stamp()
        call([*vg, *argv], project, env, timeout)
        end = stamp()
        if patch:
            for name in reversed(selected):
                call(["patch", "-R", "-p1", "--batch", "--fuzz=0", "-i", name], project, env)
        counts = [
            int(line.split()[1])
            for line in count.read_text().splitlines()
            if line.startswith("summary: ")
        ]
        match = re.search(r"I refs:\s+([\d,]+)", log.read_text())
        check(match and counts == [int(match[1].replace(",", ""))], "counter disagreement")
        if r["profile"] == "doc-json":
            check(any((work / "out").glob("*.json")), "missing JSON doc")
        if r["profile"] == "doc":
            check(any((work / "out").glob("*/index.html")), "missing HTML documentation")
        if incremental:
            check((work / "incremental-state").is_dir(), "incremental state")
        return dict(
            repeat=rep,
            started=start,
            prepared=mid,
            finished=end,
            warm=int(warm),
            patched=int(patch),
            instructions=counts[0],
        )


VERSION_CONTROLS = dict(
    RUSTC_FORCE_INCR_COMP_ARTIFACT_HEADER="rustc-perf",
    RUSTC_FORCE_RUSTC_VERSION="rustc-perf",
)


def pending(output, tag, sha, r, inputs, stabilize, expected):
    dest = output / (tag + ".json")
    if dest.is_file():
        data = json.loads(dest.read_bytes())
        check(
            data["sha"] == sha
            and len(data["runs"]) == 3
            and data["source"] == inputs[r["benchmark"]]
            and data["cell"] == int(r["cell"])
            and data.get("controls", {}) == (VERSION_CONTROLS if stabilize else {})
            and (expected is None or data["archives"] == expected),
            "cannot resume with a different configuration",
        )
        return data["archives"]
    return None


def run_one(
    lab,
    output,
    r,
    role,
    position,
    inputs,
    record,
    controlled=None,
    *,
    archive_dir=HERE / "observations",
):
    tag = r["event"] + "-" + role
    sha = r["sha_" + role]
    expected = (
        None if record else json.loads((archive_dir / (tag + ".json")).read_bytes())["archives"]
    )
    tasks = []
    for directory, stabilize in [(output, False), (controlled, True)]:
        if directory is None:
            continue
        existing = pending(directory, tag, sha, r, inputs, stabilize, expected)
        if existing is not None:
            expected = existing
        else:
            tasks.append((directory / (tag + ".json"), stabilize))
    if not tasks:
        return
    print(stamp(), tag, "staging", sha, flush=True)
    with fresh(lab / "task") as root:
        archives = toolchain(root, sha, expected)
        env = env_for(lab, root)
        if expected is not None:
            check(archives == expected, "CI metadata changed")
        compiler = call([root / "sysroot/bin/rustc", "-vV"], root, env).stdout
        check("commit-hash: " + sha in compiler and TARGET in compiler, "CI identity")
        cargo = call([lab / "cargo-bin/bin/cargo", "--version"], root, env).stdout.strip()
        cg = call([lab / "vg/usr/bin/valgrind", "--version"], root, env).stdout.strip()
        for dest, stabilize in tasks:
            # Keep sysroot bytes and paths fixed. No target directory, Cargo
            # output, incrementals or dependency builds cross the boundary.
            env = env_for(lab, root)
            if stabilize:
                env.update(VERSION_CONTROLS)
            args, leaf = capture(lab, root, r, env)
            check(
                digest(lab / "benchmarks" / r["benchmark"]) == inputs[r["benchmark"]],
                "source changed",
            )
            # Keep compiler arguments for review. Do not release process environments.
            rec = dict(
                event=int(r["event"]),
                role=role,
                position=position,
                sha=sha,
                archives=archives,
                compiler=compiler,
                input=r["benchmark"],
                source=inputs[r["benchmark"]],
                cell=int(r["cell"]),
                cargo=cargo,
                valgrind=cg,
                cargo_args=args,
                tool=leaf["tool"],
                argv=[v.replace(str(lab), "$LAB") for v in leaf["args"]],
                cpu=sorted(os.sched_getaffinity(0)),
                runs=[],
            )
            if stabilize:
                rec["controls"] = VERSION_CONTROLS
            for i in [1, 2, 3]:
                x = measure(lab, root, r, leaf, i)
                rec["runs"].append(x)
                print(
                    stamp(),
                    tag,
                    "controlled" if stabilize else "original",
                    i,
                    x["instructions"],
                    flush=True,
                )
            tmp = dest.with_suffix(".part")
            tmp.write_text(json.dumps(rec, sort_keys=True, indent=2) + "\n")
            tmp.replace(dest)
            with TemporaryDirectory(dir=root) as expired:
                for entry in ("project", "leaf.json"):
                    (root / entry).rename(Path(expired) / entry)


def main(lab, output, events, record, strict, controlled=None):
    if controlled:
        check(controlled != output, "use distinct output directories")
        controlled.mkdir(parents=True, exist_ok=True)
    hashes = setup(lab)
    lock = HERE / "inputs.json"
    if record and not lock.exists():
        lock.write_text(json.dumps(hashes, sort_keys=True, indent=2) + "\n")
    check(hashes == json.loads(lock.read_bytes()), "benchmark snapshot")
    output.mkdir(exist_ok=True, parents=True)
    cases = sorted(rows(HERE / "cases.csv"), key=lambda r: (-int(r["budget"]), int(r["event"])))
    failed = []
    for r in cases:
        if events and r["event"] not in events:
            continue
        order = list("pwab")
        random.Random(f"{SEED}-{r['event']}").shuffle(order)
        for pos, role in enumerate(order, 1):
            try:
                run_one(lab, output, r, role, pos, hashes, record, controlled)
            except Exception as exc:
                failed.append((r["event"], role))
                print("failure", r["event"], role, type(exc).__name__, str(exc)[:2500], flush=True)
                if strict:
                    raise
                break
    check(not failed, f"unresolved cases: {failed}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("lab", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--only", nargs="+")
    p.add_argument(
        "--controlled",
        type=Path,
        help="additional output directory for repetitions with both version controls",
    )
    p.add_argument("--record", action="store_true")
    p.add_argument("--strict", action="store_true")
    args = p.parse_args()
    main(
        args.lab.resolve(),
        args.output.resolve(),
        args.only,
        args.record,
        args.strict,
        args.controlled and args.controlled.resolve(),
    )
