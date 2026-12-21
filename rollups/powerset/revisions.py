"""Hash-check, construct and audit each complete Rust four-change lattice."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory

from assets import TARGET, fetch, sha256
from trees import digest, fingerprint, inputs_tree, scope

from quartets import STUDY
from records import ROOT, check

HERE = STUDY.series
RESOURCES = json.loads((HERE / "resources.json").read_bytes())
W, P, SUITE, MEMBERS = STUDY.bundle, STUDY.parent, STUDY.suite, STUDY.members
MARKER = f"Disposable workspace for the Rust #{STUDY.event} subset study"
ORDER = STUDY.order
REPEAT = "rebuild"
TEST = "tests/rustdoc-html/reexport/"


def mark(lab):
    check(
        not lab.is_symlink() and (lab / ".study").read_text() == MARKER, "use a dedicated workspace"
    )
    check(
        not (lab / "source").is_symlink() and not (lab / "source/.git").exists(),
        "unexpected checkout",
    )


def acquire(lab, existing=None):
    lab.mkdir(parents=True, exist_ok=True)
    if not list(lab.iterdir()):
        (lab / ".study").write_text(MARKER)
    mark(lab)
    for name, rec in RESOURCES.items():
        dest = lab / name
        if not dest.is_file():
            if existing and (existing / name).is_file():
                shutil.copy2(existing / name, dest)
            else:
                fetch(dest, rec["url"])
        check(sha256(dest) == rec["sha256"], "resource mismatch " + name)


def patches(lab):
    files = []
    for c in "ABCD":
        p = lab / (c + ".diff")
        check(sha256(p) == RESOURCES[p.name]["sha256"], "patch bytes")
        for a, b in re.findall(r"^diff --git a/(\S+) b/(\S+)", p.read_text(), re.M):
            check(
                a == b
                and (
                    scope(a)
                    or a.startswith(
                        (TEST, "tests/mir-opt/", "tests/crashes/", "src/tools/clippy/clippy_utils/")
                    )
                )
                and ".." not in Path(a).parts,
                "path",
            )
            files.append(a)
    check(len(files) == len(set(files)) == STUDY.files, "overlap")
    return sorted(files)


def archive(path, delta, prefix=""):
    contents = {}
    data = {}
    with tarfile.open(path, mode="r|gz") as tar:
        for item in tar:
            if item.isdir():
                continue
            name = prefix + item.name.split("/", 1)[1]
            check(
                not name.startswith("/") and ".." not in Path(name).parts and name not in contents,
                "invalid entry",
            )
            if item.isfile():
                blob = tar.extractfile(item).read()
                contents[name] = digest(blob)
                if name in delta:
                    data[name] = blob
            else:
                check(item.issym() or item.islnk(), "unsupported archive entry")
                contents[name] = "link " + item.linkname
    return contents, data


def write_files(folder, files):
    for rel, data in files.items():
        path = folder / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def assemble(lab, delta, old, bits):
    check(bits in ORDER, "unknown subset")
    with TemporaryDirectory(dir=lab) as temp:
        dest = Path(temp)
        write_files(dest, old)
        for c, b in zip("ABCD", bits, strict=True):
            if b == "1":
                subprocess.run(
                    ["git", "apply", "--whitespace=nowarn", str(lab / (c + ".diff"))],
                    cwd=dest,
                    check=True,
                )
        out = {p.relative_to(dest).as_posix(): p.read_bytes() for p in dest.rglob("*") if p.is_file()}
        check(set(out) <= set(delta), "unmanaged file")
        return out


def edited(base, delta, files):
    return {k: v for k, v in base.items() if k not in delta} | {
        k: digest(v) for k, v in files.items()
    }


def audit(lab):
    mark(lab)
    delta = patches(lab)
    start, old = archive(lab / "base.tgz", delta)
    end, combined = archive(lab / "src.tgz", delta)
    changed = {k for k in start.keys() | end.keys() if start.get(k) != end.get(k)}
    check(changed == set(delta), str(sorted(changed.symmetric_difference(delta))[:10]))
    back, _ = archive(lab / "backtrace.tgz", [], prefix="library/backtrace/")
    build_inputs = {k: v for k, v in start.items() if scope(k)} | back
    write_files(lab / "parent", old)
    write_files(lab / "whole", combined)
    internal = {"files": delta, "compiled": build_inputs}
    check(len(ORDER) == len(set(ORDER)) == 16, "incomplete design")
    result = dict(
        parent=P,
        bundle=W,
        suite=SUITE,
        changed=delta,
        start_files=len(start),
        end_files=len(end),
        whole_digest=fingerprint(end),
        parent_digest=fingerprint(start),
        variants={},
    )
    for bits in ORDER:
        data = assemble(lab, delta, old, bits)
        full = edited(start, delta, data)
        if bits == "1111":
            check(full == end and data == combined, "did not recover merged tree")
        if bits == "0000":
            check(full == start, "wrong parent")
        subset = {k: v for k, v in data.items() if scope(k)}
        result["variants"][bits] = dict(
            content=fingerprint(full),
            compiled=fingerprint(edited(build_inputs, delta, subset)),
            changed={k: digest(v) for k, v in data.items()},
        )
    check(len({r["compiled"] for r in result["variants"].values()}) == 16, "identical compiler trees")
    (lab / "reference.json").write_text(json.dumps(internal, sort_keys=True))
    return result


def select(lab, label):
    mark(lab)
    bits = "1111" if label == REPEAT else label
    known = json.loads((HERE / "trees.json").read_bytes())["variants"][bits]
    ref = json.loads((lab / "reference.json").read_bytes())
    delta = patches(lab)
    check(delta == ref["files"], "bad filenames")
    old = {p: (lab / "parent" / p).read_bytes() for p in delta if (lab / "parent" / p).is_file()}
    data = assemble(lab, delta, old, bits)
    check(known["changed"] == {k: digest(v) for k, v in data.items()}, "member changes")
    expected = edited(ref["compiled"], delta, {k: v for k, v in data.items() if scope(k)})
    check(fingerprint(expected) == known["compiled"], "variant digest")
    root = lab / "source"
    actual = inputs_tree(root)
    diff = {k for k in set(expected) | set(actual) if expected.get(k) != actual.get(k)}
    check(diff <= set(delta), "unexpected source alteration")
    touched = []
    for n in delta:
        p = root / n
        check(p.resolve().is_relative_to(root) and not p.is_symlink(), "nonlocal edit")
        if n not in data:
            if p.exists():
                check(
                    n.startswith(("tests/", "src/tools/clippy/"))
                    and sha256(p) == sha256(lab / "whole" / n),
                    "unmanaged test content",
                )
                p.unlink()
                touched.append(n)
        elif not p.is_file() or sha256(p) != digest(data[n]):
            p.parent.mkdir(exist_ok=True, parents=True)
            p.write_bytes(data[n])
            touched.append(n)
    check(inputs_tree(root) == expected, "source synchronization failed")
    return dict(label=label, tree=known["compiled"], content=known["content"], touched=touched)


def setup(lab):
    mark(lab)
    if not (lab / "prepared").is_file():
        for item, directory, strip, suffix in [
            ("src.tgz", "source", 1, []),
            ("backtrace.tgz", "source/library/backtrace", 1, []),
            ("llvm.tar.xz", "llvm", 2, ["rust-dev-nightly-" + TARGET + "/rust-dev"]),
        ]:
            dest = lab / directory
            dest.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                ["tar", "-xf", lab / item, "--strip-components=" + str(strip), "-C", dest, *suffix],
                check=True,
            )
        ld = lab / "llvm/bin/ld.lld"
        if not ld.exists():
            ld.symlink_to("lld")
        version = RESOURCES["rustc.tar.xz"]["url"].split("/")[-2]
        check(re.fullmatch(r"2026-\d\d-\d\d", version), "invalid bootstrap date")
        cache = lab / "source/build/cache" / version
        cache.mkdir(exist_ok=True, parents=True)
        for tool in ("cargo", "rustc", "rust-std"):
            f = cache / (tool + "-beta-" + TARGET + ".tar.xz")
            if not f.exists():
                f.symlink_to(lab / (tool + ".tar.xz"))
        subprocess.run(["dpkg-deb", "-x", lab / "valgrind.deb", lab / "vg"], check=True)
        (lab / "prepared").write_text(MARKER)
    template = (ROOT / "factorial/boot.toml.in").read_text().replace("@LAB@", str(lab))
    config = lab / "source/bootstrap.toml"
    if not config.exists():
        config.write_text(template)
    check(config.read_text() == template, "modified compiler options")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("lab", type=Path)
    p.add_argument("--archives", type=Path)
    p.add_argument("--record", action="store_true")
    p.add_argument("--extract", action="store_true")
    args = p.parse_args()
    lab = args.lab.resolve()
    acquire(lab, args.archives)
    state = audit(lab)
    lock = HERE / "trees.json"
    if args.record and not lock.exists():
        lock.write_text(json.dumps(state, sort_keys=True, indent=2) + "\n")
    check(state == json.loads(lock.read_bytes()), "tree lock differs")
    print(
        "verified",
        state["start_files"],
        state["end_files"],
        len(state["changed"]),
        len(state["variants"]),
    )
    if args.extract:
        setup(lab)
        for state in ORDER + [REPEAT]:
            print(select(lab, state)["tree"])
