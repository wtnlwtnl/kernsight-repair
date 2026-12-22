"""Check the source text of each measured entry point against the public Rust revision."""

from __future__ import annotations

import argparse
import tomllib
from pathlib import Path

from assets import fetch

from blob_inputs import digest
from loop_cost import locate, pairs
from merge_blob import CI
from records import ROOT, check
from score import write

FUNCTIONS = dict(
    intern=b"    pub fn intern(byte_str: &[u8])",
    bytes=b"    fn intern_byte_str(",
    text=b"    fn intern_str(",
    inner=b"    fn intern_inner(",
)


def function(data, signature):
    """Use exact bytes from the signature line through its four-space closing brace."""
    lines = data.splitlines(keepends=True)
    indices = [i for i, line in enumerate(lines) if line.startswith(signature)]
    check(len(indices) == 1, "signature changed")
    start = indices[0]
    end = next(i for i in range(start + 1, len(lines)) if lines[i].rstrip() == b"    }")
    check(
        all(not line.strip() or line.startswith(b"        ") for line in lines[start + 1 : end]),
        "body boundary",
    )
    return start + 1, end + 1, digest(b"".join(lines[start : end + 1]))


def metadata(n, role, bridge, cache):
    url = locate(n, "ci", role, bridge)["url"]
    revision = url.split("/")[-2]
    directory = cache / revision
    directory.mkdir(exist_ok=True, parents=True)

    def get(name):
        path = directory / Path(name).name
        if not path.is_file():
            fetch(path, "https://raw.githubusercontent.com/rust-lang/rust/" + revision + "/" + name)
        return path.read_bytes()

    data = get("compiler/rustc_span/src/symbol.rs")
    check(b"impl ByteSymbol {" in data, "module")
    lock = get("Cargo.lock")
    deps = tomllib.loads(lock.decode())["package"]
    packages = sorted(
        (p["version"], p["checksum"]) for p in deps if p["name"] == "rustc-hash" and p.get("checksum")
    )
    check(packages, "rustc-hash lockfile entries")
    result = dict(
        event=n,
        role=role,
        revision=revision,
        source=digest(data),
        lock=digest(lock),
        packages=" ".join(ver + "@" + token for ver, token in packages),
    )
    for key, sig in FUNCTIONS.items():
        first, last, tag = function(data, sig)
        result[key + "_first"] = first
        result[key + "_last"] = last
        result[key] = tag
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache", type=Path)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--bridge", type=Path, default=CI)
    a = p.parse_args()
    check(not a.cache.resolve().is_relative_to(ROOT), "external cache")
    result = []
    for n, m, k in pairs():
        if m != "ci":
            continue
        row = metadata(n, k, a.bridge, a.cache)
        print(n, k, row["source"][:10], *[row[t][:10] for t in FUNCTIONS], flush=True)
        result.append(row)
    write(a.output, result)
