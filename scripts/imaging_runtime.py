"""Download data with checksums and isolate two native versions of six CPU kernels."""

from __future__ import annotations

import argparse
import ctypes as ct
import gzip
import hashlib
import io
import json
import platform
import subprocess
import sysconfig
import tarfile
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "experiments/imaging/runner.c"
MANIFEST = ROOT / "manifests/imaging.json"
VERSIONS = ("16bba2d6", "6eacce97")
TARGETS = ("AlphaComposite", "ColorLUT", "Filter", "BoxBlur", "Resample", "Reduce")
DEPS = ("Storage", "Copy", "Palette", "Geometry")
FLAGS = (
    "-O3",
    "-msse4.2",
    "-fno-strict-aliasing",
    "-fvisibility=hidden",
    "-ffunction-sections",
    "-fdata-sections",
    "-shared",
    "-fPIC",
    "-Wl,--gc-sections",
)
EDGES = (-4, -3, -2, -1)


def manifest():
    return json.loads(MANIFEST.read_text())


def sha(value):
    return hashlib.sha256(value).hexdigest()


def content(base, version, fetch=False):
    info = manifest()["inputs"][version]
    path = base / info["name"]
    if path.exists():
        data = path.read_bytes()
    elif fetch:
        response = requests.get(info["url"], timeout=120)
        response.raise_for_status()
        data = response.content
    else:
        raise FileNotFoundError(path)
    # The Berkeley server can mark gzip as a content encoding.
    if version == "bsds" and data.startswith(b"\x1f\x8b"):
        data = gzip.decompress(data)
    if sha(data) != info["sha256"]:
        raise ValueError(f"Wrong data for {version}")
    if not path.exists():
        base.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as f:
            f.write(data)
    return data


def check_cpu():
    if (
        platform.system() != "Linux"
        or platform.machine() != "x86_64"
        or ("sse4_2" not in Path("/proc/cpuinfo").read_text().split())
    ):
        raise ValueError("Native replay requires Linux x86-64 and SSE4.2")


def library(base, v):
    return base / (v + ".so")


def build(base, fetch):
    check_cpu()
    inputs = manifest()["inputs"]
    content(base, "bsds", fetch)
    for v in VERSIONS:
        spec = inputs[v]
        folder = base / v / "src/libImaging"
        folder.mkdir(exist_ok=True, parents=True)
        source = io.BytesIO(content(base, v, fetch))
        with tarfile.open(fileobj=source, mode="r:gz") as archive:
            for name, digest in spec["files"].items():
                member = archive.getmember(f"pillow-simd-{spec['revision']}/src/libImaging/{name}")
                if not member.isfile() or Path(name).name != name:
                    raise ValueError("Expected an individual source file")
                data = archive.extractfile(member).read()
                if sha(data) != digest:
                    raise ValueError(f"Different file {name}")
                path = folder / name
                if not path.exists():
                    path.write_bytes(data)
                if sha(path.read_bytes()) != digest:
                    raise ValueError("Different extracted sources")
        dest = library(base, v)
        if dest.exists():
            raise FileExistsError(dest)
        subprocess.run(
            [
                "gcc",
                *FLAGS,
                "-I" + sysconfig.get_path("include"),
                "-I" + str(folder),
                SOURCE,
                *(folder / (s + ".c") for s in (*DEPS, *TARGETS)),
                "-lm",
                "-o",
                dest,
            ],
            check=True,
        )
    return environment(base)


def environment(base):
    from PIL import __version__, features

    check_cpu()
    return {
        "libraries": {v: sha(library(base, v).read_bytes()) for v in VERSIONS},
        "gcc": subprocess.check_output(["gcc", "-dumpfullversion"], text=True).strip(),
        "flags": list(FLAGS),
        "pillow": __version__,
        "jpeg": features.version_codec("jpg"),
        "turbo": features.version_feature("libjpeg_turbo")
        if features.check_feature("libjpeg_turbo")
        else None,
        "python": platform.python_version(),
    }


def load_data(base):
    """Read pixels as inputs to the performance workload, never storing transformed images."""
    from PIL import Image

    photos = {}
    code = hashlib.sha256()
    with tarfile.open(fileobj=io.BytesIO(content(base, "bsds")), mode="r:") as archive:
        for part, n in (("train", 200), ("test", 100)):
            entries = sorted(
                (
                    m
                    for m in archive
                    if m.isfile()
                    and m.name.startswith(f"BSDS300/images/{part}/")
                    and m.name.endswith(".jpg")
                ),
                key=lambda m: m.name,
            )
            if len(entries) != n or len({m.name for m in entries}) != n:
                raise ValueError("Changed BSDS300 split")
            for entry in entries:
                with Image.open(io.BytesIO(archive.extractfile(entry).read())) as img:
                    if img.mode != "RGB" or img.size not in ((481, 321), (321, 481)):
                        raise ValueError("Unexpected format")
                    data = img.convert("RGBA").tobytes()
                    photos[len(photos)] = (*img.size, data)
                    code.update(data)
    return photos, code.hexdigest()


def edge(token):
    if token not in EDGES:
        raise ValueError("Unknown boundary case")
    w, h = ((32, 40), (37, 29), (48, 31), (33, 40))[token + 4]
    pixels = []
    for y in range(h):
        for x in range(w):
            k = (17 * x + 5 * y) % 256
            pixels.extend(
                ((0, 0, 0), (255, 255, 255), (k, 255 - k, x % 2 * 255), (x * 7, y * 6, k))[
                    token + 4
                ]
            )
            pixels.append(255)
    return w, h, bytes(pixels)


def load(path):
    handle = ct.PyDLL(str(path.resolve()))

    def bind(name, output, *args):
        f = getattr(handle, name)
        f.argtypes = args
        f.restype = output

    value = ct.c_void_p
    bind("prepare", ct.c_size_t)
    bind("input_rgba", value, ct.c_int, ct.c_int, ct.c_char_p, ct.c_size_t)
    bind("operation", value, ct.c_int, value, value, ct.POINTER(ct.c_uint64))
    bind("dispose", None, value)
    bind("difference", ct.c_int, value, value)
    return handle


class Engine:
    def __init__(self, base):
        self.builds = tuple(load(library(base, v)) for v in VERSIONS)
        if len({f.prepare() for f in self.builds}) != 1:
            raise ValueError("Different ABI")
        self.inputs, self.pixel_sha = load_data(base)

    def block(self, spec, linked, ticket, masks, installed, timed):
        """Input, intermediate outputs and comparisons never enter the timed kernel."""
        if (
            len(masks) != len(set(masks))
            or 0 not in masks
            or len(spec) != 3
            or tuple(sorted(set(spec))) != tuple(spec)
            or not 0 <= installed < 8
            or any(not 0 <= k < 8 for k in masks)
            or not all(v in range(6) for v in spec)
        ):
            raise ValueError("Invalid deployment or version order")
        w, h, pixels = self.inputs[ticket] if ticket >= 0 else edge(ticket)
        ref = self.builds[0]
        allocated = []

        def keep(handle, ptr):
            if not ptr:
                raise ValueError("Native kernel or allocation failed")
            allocated.append((handle, ptr))
            return ptr

        try:
            source = keep(ref, ref.input_rgba(w, h, pixels, len(pixels)))
            overlay = keep(ref, ref.input_rgba(w, h, None, len(pixels))) if spec[0] == 0 else None
            observations = []
            elapsed = ct.c_uint64()
            outputs = {}
            for m in masks:
                entry = []
                result = []
                current = source
                for j, op in enumerate(spec):
                    handle = self.builds[((installed ^ m) >> j) & 1]
                    output = keep(handle, handle.operation(op, current, overlay, ct.byref(elapsed)))
                    result.append(output)
                    entry.append(elapsed.value if timed else 0)
                    if linked:
                        current = output
                observations.append(entry)
                outputs[m] = result
            changes = [
                [ref.difference(a, b) for a, b in zip(outputs[0], outputs[m], strict=True)]
                for m in masks
            ]
            if any(not 0 <= d <= 255 for ds in changes for d in ds):
                raise ValueError("Incompatible output geometry")
            return [ticket, list(masks), observations, changes]
        finally:
            for handle, ptr in reversed(allocated):
                handle.dispose(ptr)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=Path("runs/imaging-env"))
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    print(json.dumps(build(args.base, args.fetch), indent=2))
