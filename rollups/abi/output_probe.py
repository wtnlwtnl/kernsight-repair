"""Profile object emission, serialization before linking, and a full link on the ABI inputs."""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import subprocess
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from assets import TARGET, compiler, fetch, sha256
from fixtures import HERE
from queries import queries
from rerun import execute, stamp
from rerun_abi import BUILDS, native_options, programs

from records import ROOT, check

EMIT = {"obj": ["--emit=obj"], "stop": ["--emit=link", "-Zno-link"], "link": ["--emit=link"]}


def sample(root, env, rustc, counter, name, mode, repeat, position, expected):
    with TemporaryDirectory(dir=root) as folder:
        cwd = Path(folder)
        source = cwd / (name + ".rs")
        source.write_text(programs()[name])
        check(sha256(source) == expected, "ABI input")
        args = [*native_options(name), *EMIT[mode]]
        command = [rustc, *args]
        if repeat:
            command = [
                counter,
                "--tool=cachegrind",
                "--cache-sim=no",
                "--branch-sim=no",
                "--cachegrind-out-file=profile",
                *command,
            ]
        else:
            command += ["-Zself-profile=counts", "-Zself-profile-events=query-provider"]
        start = stamp()
        p = execute(command, cwd, env)
        end = stamp()
        output = {
            "obj": name + ".o",
            "stop": name + ".rlink",
            "link": "hello" if name == "hello" else "libexports.so",
        }[mode]
        if p.returncode or not (cwd / output).is_file():
            print("error", name, mode, sorted(v.name for v in cwd.iterdir()), p.stderr[:250])
            raise RuntimeError("compiler failed or produced no requested output")
        size = (cwd / output).stat().st_size
        check(size > 0, "empty output")
        result = dict(
            input=name,
            mode=mode,
            repeat=repeat,
            position=position,
            args=args,
            started=start,
            ended=end,
            status=p.returncode,
            output=output,
            bytes=size,
        )
        if repeat:
            with (cwd / "profile").open() as f:
                totals = [int(v.split()[1]) for v in f if v.startswith("summary: ")]
            m = re.search(r"I refs:\s+([\d,]+)", p.stderr)
            check(m and totals == [int(m[1].replace(",", ""))], "instruction counter mismatch")
            result["instructions"] = totals[0]
        else:
            (profile,) = (cwd / "counts").glob("*.mm_profdata")
            raw = profile.read_bytes()
            measured = queries(raw)
            result["counts"] = dict(measured)
            result["events"] = sum(measured.values())
        return result


def measure(cache, out):
    out.mkdir(exist_ok=True, parents=True)
    cache.mkdir(exist_ok=True, parents=True)
    vg = cache / "valgrind.deb"
    lock = json.loads((ROOT / "case/assets.json").read_bytes())["valgrind.deb"]
    if not vg.is_file():
        fetch(vg, lock["url"])
    check(sha256(vg) == lock["sha256"], "wrong Cachegrind package")
    order = list(BUILDS)
    random.Random(165881).shuffle(order)
    for label in order:
        sha = BUILDS[label]
        ref = json.loads((HERE / "observations" / (label + ".json")).read_bytes())
        check(ref["label"] == label and ref["sha"] == sha, "original compiler mismatch")
        target = out / (label + ".json")
        if target.is_file():
            old = json.loads(target.read_bytes())
            check(old["sha"] == sha and len(old["runs"]) == 24, "resume mismatch")
            continue
        print(stamp(), label, "staging", flush=True)
        with TemporaryDirectory(dir=cache) as folder:
            tmp = Path(folder)
            for part in ("rustc", "rust-std"):
                obj = ref["archives"][part]
                path = tmp / f"{label}-{part}.xz"
                url = f"https://ci-artifacts.rust-lang.org/rustc-builds/{sha}/{part}-nightly-{TARGET}.tar.xz"
                check(obj["url"] == url, "unexpected Rust archive")
                fetch(path, url)
                check(sha256(path) == obj["sha256"], "toolchain mismatch")
            rustc = compiler(tmp, tmp / "root", label)
            subprocess.run(["dpkg-deb", "-x", vg, tmp / "vg"], check=True)
            counter = tmp / "vg/usr/bin/valgrind"
            env = dict(
                PATH="/usr/bin:/bin",
                HOME=folder,
                TMPDIR=folder,
                TZ="UTC",
                LC_ALL="C",
                VALGRIND_LIB=str(tmp / "vg/usr/libexec/valgrind"),
            )
            version = execute([rustc, "-vV"], tmp, env)
            version.check_returncode()
            check(version.stdout == ref["compiler"], "compiler drift")
            result = dict(
                label=label,
                sha=sha,
                inputs=ref["inputs"],
                archives=ref["archives"],
                compiler=version.stdout,
                cores=sorted(os.sched_getaffinity(0)),
                runs=[],
                valgrind=execute([counter, "--version"], tmp, env).stdout.strip(),
            )
            tasks = list(product(programs(), EMIT, range(4)))
            random.Random("output:" + label).shuffle(tasks)
            for pos, (name, mode, rep) in enumerate(tasks, 1):
                errors = []
                while True:
                    try:
                        r = sample(
                            tmp, env, rustc, counter, name, mode, rep, pos, ref["inputs"][name]
                        )
                        break
                    except ValueError as exc:
                        # A truncated trace is unusable. Never retry a timing or
                        # any profile on the basis of an observed query value.
                        if (
                            rep
                            or len(errors) >= 2
                            or str(exc) not in ("missing stream", "short frame", "bad frame")
                        ):
                            raise
                        print(
                            stamp(),
                            label,
                            name,
                            mode,
                            "incomplete self-profile",
                            str(exc),
                            flush=True,
                        )
                        errors.append(str(exc))
                if not rep:
                    r["unreadable"] = errors
                result["runs"].append(r)
                print(
                    stamp(),
                    label,
                    pos,
                    name,
                    mode,
                    rep,
                    r.get("instructions", r.get("events")),
                    flush=True,
                )
            pending = target.with_suffix(".part")
            pending.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")
            pending.replace(target)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    measure(a.cache.resolve(), a.out.resolve())
