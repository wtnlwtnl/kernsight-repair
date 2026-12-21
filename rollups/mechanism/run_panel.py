"""One rollup, two controlled contrasts. Stage only one toolchain at a time.

Set PYTHONPATH=case:src as described in REPRODUCE.md. This script uses only
the version identifiers. No archived performance records inform the inputs.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from assets import TARGET, compiler, fetch, sha256, unpack
from inputs import DEPTHS, VALUE_BYTES, fingerprints, sources
from rerun import BASE, execute, stamp

from records import ARCHIVE, ROOT, check, rows

EVENT = 165760
LABELS = ("base", "bundle")
HERE = Path(__file__).resolve().parent
PINNED = ROOT / "case" / "assets.json"


def versions(archive):
    (e,) = [r for r in rows(archive / "events.csv") if int(r["event"]) == EVENT]
    m = [r for r in rows(archive / "members.csv") if int(r["event"]) == EVENT]
    items = [("base", e["base"]), ("bundle", e["version"])]
    items.extend((r["member"], r["version"]) for r in m)
    check(len(m) == 24 and len(set(dict(items).values())) == 26, "rollup size or duplicate versions")
    check(all(re.fullmatch("[0-9a-f]{40}", sha) for _, sha in items), "version ID")
    check(
        all(r["verified_parent_and_title"] == "1" and r["member"].isdigit() for r in m), "member ID"
    )
    random.Random(EVENT).shuffle(items)
    return items


def resource(path, meta):
    if not path.exists():
        fetch(path, meta["url"])
    h = sha256(path)
    check(h == meta["sha256"], "mismatched supporting artifact")
    return path


def validate_data(rustc, env, cwd):
    records = []
    for depth in DEPTHS:
        src = f"path{depth}.rs"
        obj = f"d{depth}.o"
        res = execute(
            [
                rustc,
                "--crate-type=lib",
                "--crate-name",
                "probe",
                "-Zthreads=1",
                "--edition=2021",
                "--emit=obj",
                "-o",
                obj,
                src,
            ],
            cwd,
            env,
        )
        if res.returncode:
            raise RuntimeError(res.stderr[:300])
        name = f"data{depth}.bin"
        dump = execute(
            ["/usr/bin/objcopy", "--dump-section", f".rodata.VALUES={name}", obj], cwd, env
        )
        dump.check_returncode()
        data = (cwd / name).read_bytes()
        check(data == VALUE_BYTES, "object data differ")
        records.append(
            {"depth": depth, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        )
    return records


def profile(rustc, env, cwd, vg, label):
    order = [(kind, rep) for kind in [*sources(), "itoa"] for rep in (1, 2, 3)]
    random.Random(f"{EVENT}-{label}").shuffle(order)
    for pos, (kind, rep) in enumerate(order, 1):
        file = f"run{pos}.out"
        cmd = [
            vg,
            "--tool=cachegrind",
            "--cache-sim=no",
            "--branch-sim=no",
            "--cachegrind-out-file=" + file,
            rustc,
            *BASE,
            "--crate-type=lib",
        ]
        if kind == "itoa":
            cmd.extend(["--crate-name", "itoa", "--edition=2018", "itoa/src/lib.rs"])
        else:
            (cwd / "probe.rs").write_bytes((cwd / f"{kind}.rs").read_bytes())
            cmd.extend(["--crate-name", "probe", "--edition=2021"])
            if kind.startswith("path"):
                cmd.append("-Zparse-crate-root-only")
            cmd.append("probe.rs")
        t0 = stamp()
        res = execute(cmd, cwd, env)
        refs = None
        if res.returncode == 0:
            with (cwd / file).open() as f:
                counts = [int(line.split()[1]) for line in f if line.startswith("summary: ")]
            m = re.search(r"I refs:\s+([\d,]+)", res.stderr)
            check(m and counts == [int(m[1].replace(",", ""))], "counter mismatch")
            refs = counts[0]
        else:
            print(label, kind, res.stderr[-250:], flush=True)
        yield dict(
            input=kind,
            position=pos,
            repeat=rep,
            started=t0,
            ended=stamp(),
            status=res.returncode,
            instructions=refs,
        )


def run(cache, out, archive, *, record, only):
    cache.mkdir(exist_ok=True, parents=True)
    out.mkdir(exist_ok=True, parents=True)
    known = (
        {}
        if record
        else {p.stem: json.loads(p.read_bytes()) for p in (HERE / "observations").glob("*.json")}
    )
    pinned = json.loads(PINNED.read_bytes())
    itoa = resource(cache / "itoa.crate", pinned["itoa.crate"])
    vg = resource(cache / "valgrind.deb", pinned["valgrind.deb"])
    jobs = versions(archive)
    if only:
        check(set(only) <= {label for label, _ in jobs}, "unknown variant")
    for label, sha in jobs:
        if only and label not in only:
            continue
        target = out / (label + ".json")
        if target.exists():
            old = json.loads(target.read_bytes())
            check(
                old["sha"] == sha
                and old["inputs"] == fingerprints()
                and len(old["observations"]) == 18,
                "cannot resume with unrelated output",
            )
            continue
        print(label, "staging", sha, flush=True)
        if not record:
            check(
                known[label]["sha"] == sha and known[label]["inputs"] == fingerprints(),
                "panel changed",
            )
        with TemporaryDirectory(dir=cache) as d:
            base = Path(d)
            files = {}
            for part in ("rustc", "rust-std"):
                name = f"{label}-{part}.xz"
                path = base / name
                url = f"https://ci-artifacts.rust-lang.org/rustc-builds/{sha}/{part}-nightly-{TARGET}.tar.xz"
                fetch(path, url)
                files[part] = dict(url=url, bytes=path.stat().st_size, sha256=sha256(path))
                if not record:
                    check(files[part] == known[label]["archives"][part], "toolchain hash mismatch")
            rustc = compiler(base, base / "sysroot", label)
            subprocess.run(["dpkg-deb", "-x", vg, base / "vg"], check=True)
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
            unpack(itoa, cwd / "itoa", lambda parts: Path(*parts[1:]))
            for kind, content in sources().items():
                (cwd / f"{kind}.rs").write_bytes(content)
            version = execute([rustc, "-vV"], cwd, env)
            version.check_returncode()
            check("commit-hash: " + sha in version.stdout and TARGET in version.stdout, "compiler ID")
            meta = dict(
                label=label,
                sha=sha,
                archives=files,
                compiler=version.stdout,
                host=os.uname().machine,
                inputs=fingerprints(),
                valgrind=execute([valgrind, "--version"], cwd, env).stdout.strip(),
                binutils=execute(["objcopy", "--version"], cwd, env).stdout.splitlines()[0],
                emitted=validate_data(rustc, env, cwd),
                observations=[],
            )
            for r in profile(rustc, env, cwd, valgrind, label):
                meta["observations"].append(r)
                print(label, r["position"], r["input"], r["instructions"], flush=True)
            tmp = target.with_suffix(".partial")
            tmp.write_text(json.dumps(meta, ensure_ascii=True, sort_keys=True, indent=2) + "\n")
            tmp.replace(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--archive", type=Path, default=ARCHIVE)
    parser.add_argument("--record", action="store_true", help="collect a new inventory")
    parser.add_argument("--only", nargs="+")
    args = parser.parse_args()
    run(args.cache.resolve(), args.output.resolve(), args.archive, record=args.record, only=args.only)
