"""Build only the compression libraries at pinned public tags. See docs/brotli.md."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
import tarfile
import tempfile
from pathlib import Path, PurePosixPath

import requests

SPEC = Path(__file__).resolve().parents[1] / "manifests/brotli.json"
INDEX = json.loads(SPEC.read_text())
RELEASES = tuple(INDEX["release_tags"])
DATA = Path("data/brotli")
BUILD = Path("runs/brotli-build")
TRAIN = ("alice29.txt", "asyoulik.txt", "lcet10.txt", "plrabn12.txt", "mapsdatazrh", "bb.binast")
EDGES = ("empty", "zeros", "backward65536", "random_org_10k.bin")
CORPUS = "1.0.7"
PINNED = INDEX["archive"]["revision"]
# Older tags predate the C API. The wrapper calls the public one-shot C++ encoder.
WRAPPER = """
#include "enc/encode.h"
extern "C" int KsEncode(int quality, int window, size_t length,
                        const uint8_t* input, size_t* bytes, uint8_t* output) {
    brotli::BrotliParams p;
    p.quality = quality;
    p.lgwin = window;
    return brotli::BrotliCompressBuffer(p, length, input, bytes, output);
}
"""


def digest(path):
    state = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            state.update(chunk)
    return state.hexdigest()


def verify(data, name, *, fetch=False):
    if name in RELEASES:
        meta = INDEX["release_tags"][name]
        dest = data / (name + ".tar.gz")
        url = "https://codeload.github.com/google/brotli/tar.gz/" + meta["commit"]
    else:
        meta = INDEX["archive"]["tables"][name]
        dest = data / name
        url = (
            "https://raw.githubusercontent.com/ChristianKaltenecker/PerformanceEvolution_Website/"
            + PINNED
            + "/PerformanceEvolution_Data/brotli/"
            + name
        )
    if not dest.exists() and fetch:
        data.mkdir(exist_ok=True, parents=True)
        with requests.get(url, timeout=(12, 120)) as reply:
            reply.raise_for_status()
            if hashlib.sha256(reply.content).hexdigest() != meta["sha256"]:
                raise ValueError(f"Wrong bytes for {name}")
            with dest.open("xb") as src:
                src.write(reply.content)
    if not dest.is_file() or dest.stat().st_size != meta["bytes"] or digest(dest) != meta["sha256"]:
        raise ValueError(f"Expected the pinned archive for {name}")
    return dest


def extract(data, release, root, *, corpus=False):
    prefix = "brotli-" + INDEX["release_tags"][release]["commit"]
    seen = set()
    with tarfile.open(verify(data, release), "r:gz") as archive:
        for member in archive:
            if not member.isfile():
                continue
            path = PurePosixPath(member.name)
            if (
                not path.parts
                or path.parts[0] != prefix
                or ".." in path.parts
                or "\\" in member.name
            ):
                raise ValueError("Unexpected archive structure")
            source = path.relative_to(prefix)
            if corpus:
                if source.parent.as_posix() != "tests/testdata" or source.name not in TRAIN + EDGES:
                    continue
                dest = root / source.name
            else:
                sub = source.parts[1:] if source.parts[0] == "c" else source.parts
                if (
                    not sub
                    or sub[0] not in ("enc", "dec", "include", "common")
                    or source.suffix not in (".cc", ".h", ".c", ".inc")
                ):
                    continue
                dest = root.joinpath(*sub)
            if dest in seen or member.size > 32 * 1024 * 1024:
                raise ValueError("Unexpected archive member")
            seen.add(dest)
            dest.parent.mkdir(exist_ok=True, parents=True)
            with dest.open("xb") as f:
                f.write(archive.extractfile(member).read())
    if not seen or (corpus and seen != {root / x for x in TRAIN + EDGES}):
        raise ValueError("Missing encoder or corpus")
    return seen


def compile_one(data, release, dest):
    legacy = release in RELEASES[:2]
    with tempfile.TemporaryDirectory(dir=dest.parent) as name:
        root = Path(name)
        extract(data, release, root)
        if legacy:
            (root / "adapter.cc").write_text(WRAPPER)
            files = [
                "adapter.cc",
                *sorted(str(x.relative_to(root)) for x in (root / "enc").glob("*.cc")),
            ]
            compiler = ["g++", "-std=c++11"]
        else:
            areas = ("common", "enc", "dec") if release == RELEASES[-1] else ("common", "enc")
            files = sorted(str(x.relative_to(root)) for d in areas for x in (root / d).glob("*.c"))
            compiler = ["gcc", "-std=c99"]
        flags = [
            "-shared",
            "-fPIC",
            "-O2",
            "-DNDEBUG",
            "-Iinclude",
            "-Wl,-Bsymbolic",
            "-Wl,-z,defs",
        ]
        command = [*compiler, *flags, *files, "-lm", "-o", "codec.so"]
        subprocess.run(command, cwd=root, timeout=300, check=True)
        if dest.exists():
            raise FileExistsError(dest)
        (root / "codec.so").replace(dest)
        return {"command": command, "library": digest(dest)}


def identifier():
    return digest(SPEC) + ":" + digest(Path(__file__))


def validate(directory):
    plan = json.loads((directory / "build.json").read_text())
    if (
        plan["version"] != identifier()
        or tuple(plan["tags"]) != RELEASES
        or set(plan["corpus"]) != set(TRAIN + EDGES)
    ):
        raise ValueError("Changed build recipe")
    for version, details in plan["tags"].items():
        if digest(directory / (version + ".so")) != details["library"]:
            raise ValueError("Unrecognized local library")
    for name, check in plan["corpus"].items():
        if digest(directory / "corpus" / name) != check:
            raise ValueError("Unexpected corpus bytes")
    return plan


def build(data, folder):
    if platform.system() != "Linux":
        raise RuntimeError("The isolated native build is tested on Linux")
    folder.mkdir(exist_ok=False, parents=True)
    files = extract(data, CORPUS, folder / "corpus", corpus=True)
    result = {
        "version": identifier(),
        "corpus": {f.name: digest(f) for f in sorted(files)},
        "compilers": {
            p: subprocess.check_output([p, "--version"], text=True).splitlines()[0]
            for p in ("gcc", "g++")
        },
        "tags": {},
    }
    for tag in RELEASES:
        print("Compiling", tag, flush=True)
        result["tags"][tag] = compile_one(data, tag, folder / (tag + ".so"))
    (folder / "build.json").write_text(json.dumps(result, indent=2) + "\n")
    validate(folder)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=DATA)
    p.add_argument("--out", type=Path, default=BUILD)
    p.add_argument("--fetch", action="store_true")
    p.add_argument(
        "--build", action="store_true", help="Compile the reviewed, pinned upstream sources locally"
    )
    opt = p.parse_args()
    for source in (*INDEX["archive"]["tables"], *RELEASES):
        verify(opt.data, source, fetch=opt.fetch)
    if opt.build:
        build(opt.data, opt.out)
    print("Verified", len(RELEASES), "source releases and both historical tables.")


if __name__ == "__main__":
    main()
