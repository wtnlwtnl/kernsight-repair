"""Inventory all fragments hidden by the two demangled names in the growth comparison."""

import argparse
import json
import tempfile
from pathlib import Path

from assets import sha256
from decoder import body, output, read_driver

from blob_results import normalize
from loop_cost import HERE, RESIZE, STRING, locate
from merge_blob import CI
from records import ROOT, check


def labels(driver):
    # Keep the native table order and pair mangled and demangled names.
    def listing(demangle):
        flags = ["--demangle=rust"] if demangle else []
        for line in output("nm", "-p", "-S", "--defined-only", *flags, driver).splitlines():
            v = line.split(maxsplit=3)
            if len(v) == 4 and v[2] in ("T", "t"):
                yield v[:3], v[3]

    for (a, name), (b, label) in zip(listing(False), listing(True), strict=True):
        check(a == b, "symbol order")
        yield int(a[0], 16), int(a[1], 16), name, normalize(label)


def objects(driver, fn):
    for addr, size, symbol, label in labels(driver):
        if label.removesuffix(".cold") == fn:
            yield dict(
                symbol=symbol,
                cold=symbol.endswith(".cold"),
                name=fn,
                bytes=size,
                code=body(driver, addr, size),
            )


def record(n, k, a, driver):
    previous = json.loads((HERE / "loops" / f"{n}-ci-{k}.json").read_bytes())
    digest = sha256(driver)
    check(digest == previous["driver"], "different compiler")
    label = RESIZE if n == 163111 else STRING
    fragments = list(objects(driver, label))
    result = dict(
        event=n,
        role=k,
        driver=digest,
        label=label,
        fragments=fragments,
        nm=output("nm", "--version").splitlines()[0],
        objdump=output("objdump", "--version").splitlines()[0],
    )
    f = a.out / f"{n}-{k}.json"
    raw = json.dumps(result, separators=(",", ":")) + "\n"
    if f.is_file():
        check(f.read_text() == raw, "different record")
    else:
        with f.open("x") as dest:
            dest.write(raw)
    print(n, k, len(fragments), "fragments", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("--scratch", type=Path)
    p.add_argument("--bridge", type=Path, default=CI)
    p.add_argument("--first-driver", type=Path)
    a = p.parse_args()
    check(not a.out.resolve().is_relative_to(ROOT), "external output")
    a.out.mkdir(exist_ok=True, parents=True)
    for n, keys in ((163111, ("p", "w", "m163108")), (166613, ("p", "w"))):
        for k in keys:
            spec = locate(n, "ci", k, a.bridge)
            if (n, k) == (163111, "p") and a.first_driver:
                record(n, k, a, a.first_driver)
            else:
                with tempfile.TemporaryDirectory(dir=a.scratch) as d:
                    record(n, k, a, read_driver(spec, None, Path(d)))
