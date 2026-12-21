"""Pinned Rust CI builds, official UI witnesses and independent crates."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import tarfile
import time
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
TARGET = "x86_64-unknown-linux-gnu"
COMMITS = {
    "base": "b505807a88bdb0dca9c968155f2167a927dddb34",
    "bundle": "0b1760a65ab20bb78ca29be1fd951cd6b52ca3dd",
    "isolated": "43460ced405c3a8056c3325a93ebdfdca7a36c9f",
    "before_revert": "a36d05efab632d1ddf902b6a5c33b6d5d3b64131",
    "revert": "315ecf4a939def16631c2b25c3782ad67fc22160",
    "before_restore": "c4a68fcc7ee8a8672cf3417e4b061422e440f733",
    "restore": "0d885462f476c44cfe99dc52f7f32d10210c6d97",
}
CRATES = {
    "itoa": "1.0.15",
    "ryu": "1.0.20",
    "arrayvec": "0.7.6",
    "smallvec": "1.15.1",
    "memchr": "2.7.6",
    "unicode-ident": "1.0.19",
}
UI = (
    "alias_outlives",
    "canonical-type-ops-body-bound",
    "canonical-type-ops-outlives-pass",
    "normalizing_implied_bounds",
)
VALGRIND = "https://deb.debian.org/debian/pool/main/v/valgrind/valgrind_3.24.0-3_amd64.deb"


def sources():
    yield "valgrind.deb", VALGRIND
    for name in UI:
        yield (
            f"{name}.rs",
            (
                "https://raw.githubusercontent.com/rust-lang/rust/"
                f"{COMMITS['restore']}/tests/ui/assumptions_on_binders/{name}.rs"
            ),
        )
    for name, v in CRATES.items():
        yield f"{name}.crate", f"https://static.crates.io/crates/{name}/{name}-{v}.crate"
    for label, sha in COMMITS.items():
        for part in ("rustc", "rust-std"):
            yield (
                f"{label}-{part}.xz",
                "https://ci-artifacts.rust-lang.org/rustc-builds/"
                f"{sha}/{part}-nightly-{TARGET}.tar.xz",
            )


def sha256(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def fetch(path, url):
    for delay in [1, 3, 8]:
        try:
            time.sleep(delay)
            tmp = path.with_suffix(path.suffix + ".partial")
            with requests.get(url, stream=True, timeout=(20, 100), allow_redirects=False) as r:
                r.raise_for_status()
                if r.status_code != 200:
                    raise ValueError(url)
                with tmp.open("wb") as w:
                    for b in r.iter_content(1 << 20):
                        w.write(b)
                        if w.tell() > 250 * (1 << 20):
                            raise ValueError("unexpected size")
            tmp.replace(path)
            return
        except requests.RequestException:
            if delay == 8:
                raise


def inventory(cache, *, download=False, record=False):
    cache.mkdir(parents=True, exist_ok=True)
    index = {}
    for name, url in sources():
        path = cache / name
        if not path.is_file() and download:
            print("Fetching", name, flush=True)
            fetch(path, url)
        h = sha256(path)
        index[name] = dict(sha256=h, bytes=path.stat().st_size, url=url)
        if record and name.endswith(".crate"):
            crate = path.stem
            lead = f"{crate[:2]}/{crate[2:4]}" if len(crate) > 3 else "3/" + crate[0]
            res = requests.get(f"https://index.crates.io/{lead}/{crate}", timeout=30)
            res.raise_for_status()
            version = next(
                q for q in map(json.loads, res.text.splitlines()) if q["vers"] == CRATES[crate]
            )
            if h != version["cksum"]:
                raise ValueError(f"crates.io check failed for {name}")
    if record:
        (cache / "observed.json").write_text(json.dumps(index, indent=2, sort_keys=True) + "\n")
    else:
        original = json.loads((HERE / "assets.json").read_text())
        if index != original:
            raise ValueError("source inventory mismatch")
    return index


def unpack(file, dest, keep):
    """Copy regular files only, ignoring links, metadata and install scripts."""
    with tarfile.open(file, mode="r|*") as src:
        for entry in src:
            parts = Path(entry.name).parts
            if not entry.isfile():
                continue
            if any(p in {".", "..", "/"} for p in parts) or Path(entry.name).is_absolute():
                raise ValueError("unsafe archive member")
            rel = keep(parts)
            if rel is None:
                continue
            out = dest / rel
            if not out.resolve().is_relative_to(dest.resolve()):
                raise ValueError("unsafe destination")
            out.parent.mkdir(exist_ok=True, parents=True)
            with src.extractfile(entry) as f, out.open("xb") as d:
                shutil.copyfileobj(f, d)


def compiler(cache, dest, label):
    def wanted(parts):
        if len(parts) < 3:
            return None
        name = "/".join(parts[2:])
        if name == "bin/rustc" or re.fullmatch(r"lib/(?:libLLVM|librustc_driver-)[^/]+", name):
            return name
        if name.startswith(f"lib/rustlib/{TARGET}/lib/"):
            return name
        return None

    for part in ("rustc", "rust-std"):
        unpack(cache / f"{label}-{part}.xz", dest, wanted)
    binary = dest / "bin" / "rustc"
    binary.chmod(0o700)
    return binary


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache", type=Path)
    p.add_argument(
        "--record", action="store_true", help="write a new inventory in the cache, for audit only"
    )
    opt = p.parse_args()
    inventory(opt.cache, download=True, record=opt.record)
