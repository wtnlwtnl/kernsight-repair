"""Cross-compile pinned Rust ABI tests and profile separate Linux workloads."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from assets import TARGET, compiler, fetch, sha256, unpack
from fixtures import HERE, REV, obtain
from queries import queries
from rerun import execute, stamp

from local import OVERALIGNED
from records import ROOT, check

SEED = 165458
BUILDS = {
    "base": "b6c79e88af6825838aed7c6a159e7e0b00259443",
    "bundle": "6f1c7ee0ec0ea64802f4b7a184b63b7efb645b3b",
    "original": "ceb2a180e363ac2effac67b53cc18e35bd9935f0",
    "before_revert": "b4fe65c19d1bb6e720c843086b785493c453028d",
    "revert": "29a5d066d98b58d948d285ba22390a5f849f5938",
    "trial": "ff44e1dec9bdd86148fbb44c7a420e4a7c759411",
    "later_base": "4de190d26178bb0c22ed4c005679bb621f7e9c18",
    "later_member": "c69841becc93c6ca137be13141b0a39a5bf30765",
    "later_bundle": REV,
}
ARCHES = ["i686-pc-windows-msvc", "i686-pc-windows-gnu"]
LTO = {"___rust_lto_preserve_plain", "_rust_lto_preserve_stdcall@8", "_RUST_LTO_PRESERVE_DATA"}
DECORATED = {"@fast_big@32", "_std_big@32", "vec_big@@32", "vec_u64@@8", "?special", "special"}


def symbols(cwd, env, file):
    result = execute(["nm", "-g", "--defined-only", file], cwd, env)
    result.check_returncode()
    return sorted({x.split()[-1] for x in result.stdout.splitlines() if len(x.split()) == 3})


def observed(expected, values):
    return dict(
        checks=len(expected),
        matches=len(set(expected) & set(values)),
        missing=sorted(set(expected) - set(values)),
        observed=sorted(set(values)),
    )


def windows(rustc, work, env, fixtures, target):
    cwd = work / target
    cwd.mkdir()
    for f in fixtures.glob("*.rs"):
        shutil.copyfile(f, cwd / f.name)
    args = [rustc, "--target", target, "--edition=2021", "-Zthreads=1"]
    prep = execute(
        [
            *args,
            "--crate-name=minicore",
            "--crate-type=rlib",
            "-o",
            "libminicore.rlib",
            "minicore.rs",
        ],
        cwd,
        env,
    )
    result = dict(target=target, minicore=prep.returncode)
    if prep.returncode != 0:
        return result
    args.extend(["--extern", "minicore=libminicore.rlib"])
    asm = execute([*args, "-Zmerge-functions=disabled", "--emit=asm", "assembly.rs"], cwd, env)
    result["assembly_status"] = asm.returncode
    if asm.returncode == 0:
        expected = re.findall(r"^// CHECK-LABEL: (.+):$", (cwd / "assembly.rs").read_text(), re.M)
        check(len(set(expected)) == 49, "assembly test changed")
        prefix = target.removeprefix("i686-pc-")
        custom = set(
            re.findall(rf"^// {prefix}-LABEL: (.+):$", (cwd / "assembly.rs").read_text(), re.M)
        )
        check(custom == OVERALIGNED, "target-specific labels changed")
        # Keep common labels and all actual labels. The separate target
        # contrast is recomputed offline from observed, including early runs.
        labels = re.findall(r"^([^\s:.]+):(?:\s*#.*)?$", (cwd / "assembly.s").read_text(), re.M)
        result["assembly"] = observed(expected, labels)
    ir = execute([*args, "-Zmerge-functions=disabled", "--emit=llvm-ir,obj", "codegen.rs"], cwd, env)
    result["codegen_status"] = ir.returncode
    if ir.returncode == 0:
        text = (cwd / "codegen.ll").read_text()
        expected = re.findall(r"^// CHECK-DAG: (.+)$", (cwd / "codegen.rs").read_text(), re.M)
        check(len(expected) == 6, "IR test changed")
        defs = re.findall(r'^define [^\n]*?(@(?:"[^"]+"|[a-zA-Z0-9_]+))\(', text, re.M)
        result["llvm_ir"] = observed(expected, defs)
        result["coff"] = observed(DECORATED, symbols(cwd, env, "codegen.o"))
    if target.endswith("msvc"):
        lto = execute(
            [
                *args,
                "--crate-type=staticlib",
                "-Clto=thin",
                "-Ccodegen-units=16",
                "-Cpanic=abort",
                "-O",
                "-o",
                "preserve.lib",
                "lto.rs",
            ],
            cwd,
            env,
        )
        result["lto_status"] = lto.returncode
        if lto.returncode == 0:
            result["lto"] = observed(LTO, symbols(cwd, env, "preserve.lib"))
    return result


def programs():
    return dict(
        hello='fn main() { println!("Hello, world!"); }\n',
        exports="".join(
            f'#[no_mangle]\npub extern "C" fn f{i}(x: u32) -> u32 {{ x.wrapping_add({i}) }}\n'
            for i in range(64)
        ),
    )


def native_options(kind):
    options = [
        "-Zthreads=1",
        "-Zunstable-options",
        "-Ccodegen-units=1",
        "-Copt-level=3",
        "-Clinker-features=-lld",
        "--crate-name",
        kind,
    ]
    if kind == "itoa":
        return [*options, "--edition=2018", "--crate-type=rlib", "itoa/src/lib.rs"]
    return [
        *options,
        "--edition=2021",
        "--crate-type=" + ("bin" if kind == "hello" else "cdylib"),
        kind + ".rs",
    ]


def query_profile(rustc, cwd, env, kind):
    name = "events_" + kind
    res = execute(
        [
            rustc,
            *native_options(kind),
            "-Zself-profile=" + name,
            "-Zself-profile-events=query-provider",
        ],
        cwd,
        env,
    )
    if res.returncode:
        print("profile", kind, res.stderr[:180], flush=True)
        return dict(status=res.returncode)
    (data,) = (cwd / name).glob("*.mm_profdata")
    counts = queries(data.read_bytes())
    check(any("fn_abi_of_instance" in label for label in counts), "query family not instrumented")
    return dict(status=0, counts=dict(counts), events=sum(counts.values()))


def native(rustc, cwd, env, valgrind, label):
    order = [(kind, rep) for kind in ["hello", "itoa", "exports"] for rep in (1, 2, 3)]
    random.Random(f"{SEED}-{label}").shuffle(order)
    for pos, (kind, rep) in enumerate(order, 1):
        config = native_options(kind)
        outfile = f"cg-{pos}.out"
        t = stamp()
        proc = execute(
            [
                valgrind,
                "--tool=cachegrind",
                "--cache-sim=no",
                "--branch-sim=no",
                "--cachegrind-out-file=" + outfile,
                rustc,
                *config,
            ],
            cwd,
            env,
        )
        refs = None
        if proc.returncode == 0:
            with (cwd / outfile).open() as f:
                counts = [int(line.split()[1]) for line in f if line.startswith("summary: ")]
            found = re.search(r"I refs:\s+([\d,]+)", proc.stderr)
            check(found and counts == [int(found[1].replace(",", ""))], "counter check")
            refs = counts[0]
        else:
            print("failed", kind, proc.stderr[-200:], flush=True)
        yield dict(
            input=kind,
            position=pos,
            repeat=rep,
            status=proc.returncode,
            instructions=refs,
            started=t,
            ended=stamp(),
        )


def run(cache, fixtures, out, record, only):
    cache.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    obtain(fixtures)
    inputs = {k: hashlib.sha256(v.encode()).hexdigest() for k, v in programs().items()}
    pinned = json.loads((ROOT / "case/assets.json").read_bytes())
    for name in ("itoa.crate", "valgrind.deb"):
        if not (cache / name).is_file():
            fetch(cache / name, pinned[name]["url"])
        check(sha256(cache / name) == pinned[name]["sha256"], "supporting file")
    items = list(BUILDS.items())
    random.Random(SEED).shuffle(items)
    for label, sha in items:
        if only and label not in only:
            continue
        dest = out / f"{label}.json"
        if dest.exists():
            old = json.loads(dest.read_bytes())
            check(
                old["sha"] == sha and old["inputs"] == inputs and len(old["runs"]) == 9,
                "resume would change data",
            )
            continue
        known = {} if record else json.loads((HERE / "observations" / dest.name).read_bytes())
        print("stage", label, sha, flush=True)
        with TemporaryDirectory(dir=cache) as folder:
            base = Path(folder)
            archives = {}
            for part in ("rustc", "rust-std"):
                path = base / f"{label}-{part}.xz"
                url = f"https://ci-artifacts.rust-lang.org/rustc-builds/{sha}/{part}-nightly-{TARGET}.tar.xz"
                fetch(path, url)
                archives[part] = dict(url=url, bytes=path.stat().st_size, sha256=sha256(path))
                if not record:
                    check(known["archives"][part] == archives[part], "toolchain mismatch")
            rustc = compiler(base, base / "sysroot", label)
            subprocess.run(["dpkg-deb", "-x", cache / "valgrind.deb", base / "vg"], check=True)
            valgrind = base / "vg/usr/bin/valgrind"
            cwd = base / "work"
            cwd.mkdir()
            env = {
                "PATH": "/usr/bin:/bin",
                "HOME": str(base),
                "LC_ALL": "C",
                "TZ": "UTC",
                "TMPDIR": str(cwd),
                "VALGRIND_LIB": str(base / "vg/usr/libexec/valgrind"),
            }
            unpack(cache / "itoa.crate", cwd / "itoa", lambda parts: Path(*parts[1:]))
            for k, src in programs().items():
                (cwd / (k + ".rs")).write_text(src)
            version = execute([rustc, "-vV"], cwd, env)
            version.check_returncode()
            check(
                "commit-hash: " + sha in version.stdout and TARGET in version.stdout, "wrong version"
            )
            recordset = dict(
                label=label,
                sha=sha,
                compiler=version.stdout,
                seed=SEED,
                host=os.uname().machine,
                valgrind=execute([valgrind, "--version"], cwd, env).stdout.strip(),
                binutils=execute(["nm", "--version"], cwd, env).stdout.splitlines()[0],
                linker=execute(["ld.bfd", "--version"], cwd, env).stdout.splitlines()[0],
                inputs=inputs,
                archives=archives,
                runs=[],
            )
            recordset["abi"] = [windows(rustc, cwd, env, fixtures, target) for target in ARCHES]
            recordset["profiles"] = {
                k: query_profile(rustc, cwd, env, k) for k in ("hello", "itoa", "exports")
            }
            for r in recordset["abi"]:
                print(
                    label,
                    r["target"],
                    [r.get(k, {}).get("matches") for k in ("assembly", "llvm_ir", "coff", "lto")],
                    flush=True,
                )
            for name, r in recordset["profiles"].items():
                print(
                    label,
                    "query",
                    name,
                    r.get("counts", {}).get("fn_abi_of_instance_raw"),
                    flush=True,
                )
            for row in native(rustc, cwd, env, valgrind, label):
                print(label, row["position"], row["input"], row["instructions"], flush=True)
                recordset["runs"].append(row)
            tmp = dest.with_suffix(".partial")
            tmp.write_text(json.dumps(recordset, sort_keys=True, indent=2) + "\n")
            tmp.replace(dest)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache", type=Path)
    p.add_argument("fixtures", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--record", action="store_true")
    p.add_argument("--only", nargs="+", choices=list(BUILDS))
    opt = p.parse_args()
    run(opt.cache.resolve(), opt.fixtures.resolve(), opt.output.resolve(), opt.record, opt.only)
