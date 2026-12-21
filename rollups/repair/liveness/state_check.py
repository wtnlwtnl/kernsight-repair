"""Build and check the actual two scan methods with the pinned compiler libraries."""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from assets import sha256
from design import TARGET
from measure import system
from spot import HERE, LOCK, SOURCE, alter, read
from trees import digest, verify_lab

from records import check


def between(source, start, end):
    check(source.count(start) == 1, start)
    return source[source.index(start) : source.index(end, source.index(start))]


def generate(lab):
    original = (lab / "source" / SOURCE).read_bytes()
    spec = read(LOCK)
    check(digest(original) == spec["before"], "expected original source")
    _, edited = alter(lab, "split")
    check(digest(edited[SOURCE]) == spec["builds"]["split"]["files"][SOURCE], "wrong patch")
    driver = (HERE / "state.rs").read_text()
    original = original.decode()

    def body(text):
        return between(
            text, "    fn should_skip_scanning_id(", "\n    fn get_trivial_field_reads_attr("
        )

    def decl(name):
        part = original[original.index(name) :]
        return part[: part.index("\n}") + 2]

    declarations = (
        "#[derive(Debug, Copy, Clone, Eq, PartialEq, Hash)]\n"
        + decl("enum ComesFromAllowExpect {")
        + "\n#[derive(Eq, Hash, PartialEq, Debug)]\n"
        + decl("struct ScannedItem {")
    )
    before, after = body(original), body(edited[SOURCE].decode())
    for name, code in (
        ("DEFINITIONS", declarations),
        ("ORIGINAL", before),
        ("CANDIDATE", after),
        (
            "SUPPRESS",
            after.replace("should_skip_scanning_id", "suppress").replace(
                "if self.scanned_live.contains(id) {",
                "if self.scanned_live.contains(id) || self.scanned_allowed.contains(id) {",
            ),
        ),
        (
            "MERGE",
            after.replace("should_skip_scanning_id", "merge").replace(
                "if trivial_usage_site.is_none() {",
                "if true {",
            ),
        ),
    ):
        token = "// __" + name + "__"
        check(driver.count(token) == 1, token)
        driver = driver.replace(token, code)
    return driver.encode(), digest(before.encode()), digest(after.encode())


def test(lab):
    verify_lab(lab)
    code, old, new = generate(lab)
    build = lab / "source/build" / TARGET
    home = build / "stage1-rustc"
    artifacts = [d for d in sorted(home.rglob("out")) if d.is_dir()]
    compiler = build / "stage0/bin/rustc"
    cmd = [compiler, "--edition=2024", "state.rs"]
    hashes = {}
    for name in ("rustc_span", "rustc_index", "rustc_data_structures"):
        (lib,) = (home / TARGET).rglob("lib" + name + "-*.rlib")
        for file in (lib, lib.with_suffix(".rmeta")):
            hashes[name + file.suffix] = sha256(file)
            cmd.extend(["--extern", name + "=" + str(file)])
    cmd.extend("-Ldependency=" + str(d) for d in artifacts)
    cmd.extend("-Lnative=" + str(d) for d in artifacts if list(d.glob("*.a")))
    env = system(lab)
    env["RUSTC_BOOTSTRAP"] = "1"
    env["LD_LIBRARY_PATH"] = str(build / "stage0/lib") + ":" + env["LD_LIBRARY_PATH"]
    with TemporaryDirectory(dir=lab) as tmp:
        (Path(tmp) / "state.rs").write_bytes(code)
        subprocess.run(cmd, cwd=tmp, env=env, timeout=120, check=True)
        result = subprocess.run(
            ["./state"], cwd=tmp, env=env, timeout=120, capture_output=True, text=True
        )
        print(result.stdout, end="")
        if result.returncode:
            print(result.stderr[-400:])
        result.check_returncode()
    return dict(
        status=result.returncode,
        compiler=sha256(compiler),
        libraries=hashes,
        driver=sha256(HERE / "state.rs"),
        assembled=digest(code),
        original_method=old,
        edited_method=new,
        output={k: list(map(int, v)) for k, *v in map(str.split, result.stdout.splitlines())},
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("lab", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    report = test(args.lab.resolve())
    args.output.write_text(json.dumps(report, sort_keys=True, indent=2) + "\n")
