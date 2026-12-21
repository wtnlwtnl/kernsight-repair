"""Reconstruct a variant from its immutable source archive, never by editing the project checkout."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory

from assets import fetch, sha256
from design import BASE, BUNDLE, HERE, MARK, TARGET, state
from fixtures import obtain

from records import check

LOCK = json.loads((HERE / "resources.json").read_bytes())
SCOPE = ("compiler/", "library/", "src/librustdoc/", "src/tools/rustdoc/")
PINNED = {"Cargo.lock", "Cargo.toml", "src/stage0", "src/version"}


def digest(bytes_):
    return hashlib.sha256(bytes_).hexdigest()


def fingerprint(index):
    return digest(json.dumps(index, sort_keys=True, separators=(",", ":")).encode())


def verify_lab(lab):
    check((lab / ".lab").read_text() == MARK, "not the disposable build directory")
    check(
        not (lab / "source").is_symlink() and not (lab / "source/.git").exists(),
        "expected an extracted archive in a dedicated directory",
    )


def fetch_inputs(lab):
    verify_lab(lab)
    for item, rec in LOCK.items():
        path = lab / item
        if not path.is_file():
            fetch(path, rec["url"])
        check(sha256(path) == rec["sha256"], "resource mismatch: " + item)
    obtain(lab / "abi")


def setup(lab):
    if not lab.exists():
        lab.mkdir(mode=0o700, parents=True)
    if not any(lab.iterdir()):
        (lab / ".lab").write_text(MARK)
    fetch_inputs(lab)

    def extract(archive, rel, strip, member=None):
        dest = lab / rel
        dest.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                "tar",
                "-xf",
                lab / archive,
                "--strip-components=" + str(strip),
                "-C",
                dest,
                *([] if member is None else [member]),
            ],
            check=True,
        )

    if not (lab / "prepared").exists():
        extract("src.tgz", "source", 1)
        extract("backtrace.tgz", "source/library/backtrace", 1)
        extract("llvm.tar.xz", "llvm", 2, "rust-dev-nightly-" + TARGET + "/rust-dev")
        linker = lab / "llvm/bin/ld.lld"
        if not linker.exists():
            linker.symlink_to("lld")
        cache = lab / "source/build/cache/2026-09-29"
        cache.mkdir(exist_ok=True, parents=True)
        for component in ("rustc", "cargo", "rust-std"):
            f = cache / (component + "-beta-" + TARGET + ".tar.xz")
            if not f.exists():
                f.symlink_to(lab / (component + ".tar.xz"))
        subprocess.run(["dpkg-deb", "-x", lab / "valgrind.deb", lab / "vg"], check=True)
        (lab / "prepared").write_text(MARK)
    verify_lab(lab)
    template = (HERE / "boot.toml.in").read_text().replace("@LAB@", str(lab))
    toml = lab / "source/bootstrap.toml"
    if not toml.is_file():
        toml.write_text(template)
    check(toml.read_text() == template, "use an unmodified compiler configuration")


def scope(name):
    return name in PINNED or name.startswith(SCOPE)


def index_archive(path, *, prefix="", collect=()):
    index = {}
    data = {}
    with tarfile.open(path, "r|gz") as archive:
        for item in archive:
            if not item.isfile():
                continue
            n = prefix + item.name.split("/", 1)[1]
            if scope(n):
                check(not n.startswith("/") and ".." not in Path(n).parts, "unexpected path")
                payload = archive.extractfile(item).read()
                index[n] = digest(payload)
                if n in collect:
                    data[n] = payload
    return index, data


def prepare_reference(lab):
    verify_lab(lab)
    back, _ = index_archive(lab / "backtrace.tgz", prefix="library/backtrace/")
    indexes = {}
    for ref, filename in [(BUNDLE, "src.tgz"), (BASE, "base.tgz")]:
        index, _ = index_archive(lab / filename)
        indexes[ref] = index | back
    a, b = indexes.values()
    diff = sorted(f for f in set(a) | set(b) if a.get(f) != b.get(f))
    check(
        len(diff) == 94 and all(n.startswith(("compiler/", "library/")) for n in diff),
        "the reference trees have unexpected differences",
    )
    for ref, filename in [(BUNDLE, "src.tgz"), (BASE, "base.tgz")]:
        _, data = index_archive(lab / filename, collect=set(diff))
        for name, blob in data.items():
            f = lab / ref / name
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(blob)
    anchor = lab / "reference.json"
    tmp = anchor.with_suffix(".part")
    tmp.write_text(json.dumps({"delta": diff, "trees": indexes}, sort_keys=True))
    tmp.replace(anchor)
    return {ref: fingerprint(idx) for ref, idx in indexes.items()}


def inputs_tree(src):
    out = {}
    for folder in SCOPE:
        for f in (src / folder).rglob("*"):
            if f.is_file():
                out[f.relative_to(src).as_posix()] = sha256(f)
    out.update({n: sha256(src / n) for n in PINNED})
    return out


def patch(tmp, lab, letter, reverse):
    patch = (lab / (letter + ".diff")).read_bytes()
    check(digest(patch) == LOCK[letter + ".diff"]["sha256"], "diff changed")
    if letter == "R":
        # Only the context of a return type changed before #165881 landed.
        needle = b"     ) -> Value<'ll> {\n"
        check(patch.count(needle) == 1, "unexpected context")
        adapted = patch.replace(needle, b"     ) -> &'ll Value {\n")
        check(
            [x for x in adapted.splitlines() if x.startswith((b"+", b"-"))]
            == [x for x in patch.splitlines() if x.startswith((b"+", b"-"))],
            "patch edits changed",
        )
        patch = adapted
    cmd = ["git", "apply", "--include=compiler/**", "--include=library/**"]
    subprocess.run(cmd + (["--reverse"] if reverse else []), cwd=tmp, input=patch, check=True)


def desired(lab, label, ref):
    version, present = state(label)
    base = ref["trees"][version]
    expected = base.copy()
    chosen = {}
    with TemporaryDirectory(dir=lab) as temp:
        target = Path(temp)
        for name in ref["delta"]:
            if name in base:
                blob = (lab / version / name).read_bytes()
                check(digest(blob) == base[name], "reference copy changed")
                f = target / name
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_bytes(blob)
        if version == BUNDLE:
            for c in "ABCD":
                if c not in present:
                    patch(target, lab, c, True)
            if "R" in present:
                patch(target, lab, "R", False)
        else:
            for c in present:
                patch(target, lab, c, False)
        for f in target.rglob("*"):
            if f.is_file():
                n = f.relative_to(target).as_posix()
                check(n in ref["delta"], "unexpected patched filename")
                chosen[n] = f.read_bytes()
        for n in ref["delta"]:
            if n in chosen:
                expected[n] = digest(chosen[n])
            else:
                expected.pop(n, None)
    return expected, chosen


def select(lab, label):
    verify_lab(lab)
    ref = json.loads((lab / "reference.json").read_bytes())
    expected, data = desired(lab, label, ref)
    source = lab / "source"
    actual = inputs_tree(source)
    diff = sorted(n for n in set(actual) | set(expected) if actual.get(n) != expected.get(n))
    check(set(diff) <= set(ref["delta"]), f"unexpected build tree drift: {diff[:6]}")
    for n in diff:
        f = source / n
        check(f.resolve().is_relative_to(source) and not f.is_symlink(), "nonlocal path")
        if n in data:
            f.parent.mkdir(exist_ok=True, parents=True)
            tmp = f.with_suffix(f.suffix + ".tmp")
            tmp.write_bytes(data[n])
            tmp.replace(f)
        else:
            # Only generated copies of inputs in the private build tree are removable.
            check(n in ref["trees"][BUNDLE] or n in ref["trees"][BASE], "unmanaged path")
            f.unlink()
    check(inputs_tree(source) == expected, "source synchronization failed")
    return dict(
        tree=fingerprint(expected),
        revision=state(label)[0],
        present=state(label)[1],
        rebuilt_files=diff,
    )


def build(lab, jobs, *, with_rustdoc=True):
    env = {
        k: os.environ[k]
        for k in (
            "PATH",
            "LANG",
            "LC_ALL",
            "TZ",
            "SSL_CERT_FILE",
            "REQUESTS_CA_BUNDLE",
            "HTTP_PROXY",
            "HTTPS_PROXY",
            "NO_PROXY",
        )
        if k in os.environ
    }
    for part, var in [
        ("cargo", "CARGO_HOME"),
        ("rustup", "RUSTUP_HOME"),
        ("tmp", "TMPDIR"),
        ("home", "HOME"),
    ]:
        (lab / part).mkdir(exist_ok=True)
        env[var] = str(lab / part)
    env.update(
        LD_LIBRARY_PATH=str(lab / "llvm/lib"),
        PATH=str(lab / "llvm/bin") + ":" + env["PATH"],
        CARGO_PROFILE_DEV_DEBUG="0",
        CARGO_HTTP_MULTIPLEXING="false",
        CARGO_NET_RETRY="3",
        CARGO_HTTP_TIMEOUT="60",
    )
    subprocess.run(
        [
            "python3",
            "x.py",
            "build",
            "--stage",
            "1",
            "--jobs",
            str(jobs),
            "library",
            *(["src/tools/rustdoc"] if with_rustdoc else []),
        ],
        cwd=lab / "source",
        env=env,
        check=True,
    )
