"""Inspect compiler instruction mix without publishing compiler binaries or operand values."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import tarfile
import tempfile
from pathlib import Path

from assets import fetch, sha256

from loop_cost import BITS, locate, pairs, select
from merge_blob import CI, SOURCE
from records import ROOT, check


def output(*cmd):
    env = dict(os.environ, LC_ALL="C")
    return subprocess.check_output(cmd, env=env, text=True, errors="replace")


def decode(lines, addr):
    for line in lines:
        match = re.match(r"^\s*([0-9a-f]+):\s+([a-z][a-z0-9.]*)\s*(.*)$", line)
        if not match:
            check(not re.match(r"^\s*[0-9a-f]+:", line), "unknown instruction encoding")
            continue
        pc = int(match[1], 16) - addr
        op = match[2]
        args = match[3].split("#")[0].strip()
        branch = re.match(r"^([0-9a-f]+)\b", args) if op.startswith("j") else None
        # Record direct targets relative to this function. No absolute addresses.
        to = int(branch[1], 16) - addr if branch else None
        increment = re.fullmatch(r"([a-z0-9]+),0x([0-9a-f]+)", args)
        offset = re.fullmatch(r"([a-z0-9]+),\[\1\+0x([0-9a-f]+)\]", args)
        step = 0
        if increment and op in ("add", "sub"):
            step = int(increment[2], 16) * (1 if op == "add" else -1)
        elif op == "lea" and offset:
            step = int(offset[2], 16)
        # Ignore large immediates unrelated to local loop strides.
        if abs(step) > 1024:
            step = 0
        reads = int(",QWORD PTR [" in args)
        yield dict(pc=pc, op=op, to=to, step=step, reads=reads)


def body(driver, addr, size):
    asm = output(
        "objdump",
        "--no-show-raw-insn",
        "-d",
        "-M",
        "intel",
        f"--start-address={addr}",
        f"--stop-address={addr + size}",
        driver,
    )
    code = list(decode(asm.splitlines(), addr))
    return code


def find(driver):
    for dynamic in (True, False):
        flags = ["-D"] if dynamic else []
        listing = output("nm", *flags, "-S", "--defined-only", driver)
        functions = []
        for line in listing.splitlines():
            if "ByteSymbol" not in line or "intern" not in line:
                continue
            match = re.fullmatch(r"([a-f0-9]+) ([a-f0-9]+) [Tt] (\S+)", line)
            if not match:
                continue
            addr, size, name = int(match[1], 16), int(match[2], 16), match[3]
            code = body(driver, addr, size)
            functions.append(dict(dynamic=dynamic, name=name, bytes=size, code=code))
        if functions:
            return functions
    return []


def read_driver(spec, path, temp):
    if spec["url"]:
        path = temp / "ci.tar.xz"
        fetch(path, spec["url"])
    check(path.stat().st_size == spec["size"] and sha256(path) == spec["artifact"], "build archive")
    dest = temp / "driver.so"
    if spec["url"]:
        with tarfile.open(path, mode="r|xz") as archive:
            for item in archive:
                if re.fullmatch(r"[^/]+/rustc/lib/librustc_driver-[a-z0-9]+\.so", item.name):
                    check(item.isfile() and not dest.exists(), "driver path")
                    with dest.open("xb") as f:
                        import shutil

                        shutil.copyfileobj(archive.extractfile(item), f)
    else:
        with dest.open("xb") as f:
            subprocess.run(
                ["tar", "--zstd", "-xOf", path, "--wildcards", "lib/librustc_driver-*.so"],
                stdout=f,
                check=True,
            )
        check(sha256(dest) == spec["driver"], "source build")
    check(dest.is_file(), "missing compiler driver")
    return dest


def sample(n, m, k, a):
    spec = locate(n, m, k, a.bridge, a.source)
    result = a.out / f"{n}-{m}-{k}.json"
    if result.is_file():
        record = json.loads(result.read_bytes())
        check(record["source"] == spec, "version")
    else:
        with tempfile.TemporaryDirectory(dir=a.scratch) as tmp:
            print(n, m, k, "read driver", flush=True)
            driver = read_driver(spec, a.packs / (BITS.get(k, "") + ".tar.zst"), Path(tmp))
            record = dict(
                event=n,
                method=m,
                role=k,
                source=spec,
                driver=sha256(driver),
                nm=output("nm", "--version").splitlines()[0],
                objdump=output("objdump", "--version").splitlines()[0],
                functions=find(driver),
            )
        select(record)
        tmp = result.with_suffix(".partial")
        tmp.write_text(json.dumps(record, separators=(",", ":")) + "\n")
        tmp.replace(result)
    bodies, chosen = select(record)
    print(
        n,
        m,
        k,
        "symbols",
        len(record["functions"]),
        "branches",
        len(bodies),
        "body",
        chosen,
        flush=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packs", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--bridge", type=Path, default=CI)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--scratch", type=Path)
    args = parser.parse_args()
    check(not args.out.resolve().is_relative_to(ROOT), "use an external directory")
    args.out.mkdir(exist_ok=True, parents=True)
    for key in sorted(pairs(), key=lambda x: x[1]):
        sample(*key, args)
