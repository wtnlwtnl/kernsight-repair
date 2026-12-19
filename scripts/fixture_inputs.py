"""Reconstruct the five early snapshots and the complete later cube. No imports from pytest."""

from __future__ import annotations

import argparse
import gzip
import json
import os
import shutil
import subprocess
import tarfile
import tempfile
from contextlib import contextmanager
from pathlib import Path, PurePosixPath

import report_data as rd
from package_data import obtain

from kernsight.fixture_names import propose

HERE = Path(__file__).resolve().parent
PLANS = HERE.parent / "manifests"
LATER = json.loads((PLANS / "fixtures.json").read_text())
EARLY = next(c for c in rd.config()["cases"] if c["name"] == "classes")
CASES = {"early": ("installed", "previous", "focus", "rest", "local"), "later": tuple(range(8))}
PANELS = {
    "early": ("testing/python/collect.py", "testing/python/fixture.py", "testing/test_unittest.py"),
    "later": (
        "testing/test_unittest.py",
        "testing/python/collect.py",
        "testing/python/fixtures.py",
        "testing/test_nodes.py",
    ),
    "updated": ("testing/python/fixtures.py", "testing/test_nodes.py"),
}
TAG = {"early": "4.2.0", "later": "6.1.1"}
REL = "_pytest/unittest.py"
NAME_FILE = "_pytest/python.py"
LOOKUP = ("_pytest/fixtures.py", "_pytest/nodes.py")


def origins():
    for key in rd.SIDE:
        yield key, EARLY[key], EARLY[key + "_sha256"]
    for key, v in LATER.items():
        yield key, v["commit"], v["sha256"]


def fetch(data, enabled=False):
    for _, ref, sha in origins():
        obtain(
            data / (ref + ".tar.gz"),
            "https://codeload.github.com/pytest-dev/pytest/tar.gz/" + ref,
            sha,
            enabled,
        )


def interpreters(envs):
    result = {}
    for group, label in [("early", "old"), ("later", "fixtures")]:
        path = rd.env(envs, label).absolute()
        lock = PLANS / ("report-env/old.txt" if group == "early" else "fixtures-env.txt")
        deps = dict(line.split("==") for line in lock.read_text().splitlines() if line)
        code = """import importlib.metadata as md,json,platform
print(json.dumps([platform.python_version(),{d.metadata['Name'].lower():d.version for d in md.distributions()}]))"""
        version, pkg = json.loads(
            subprocess.check_output([path, "-I", "-B", "-c", code], text=True)
        )
        if version != "3.9.25" or any(pkg.get(k) != v for k, v in deps.items()) or "pytest" in pkg:
            raise ValueError("Unexpected environment " + label)
        result[group] = path
    return result


def snapshot(path, ref, dest):
    """Only test and src trees of the checked commits, regular files under a fresh root."""
    with tarfile.open(path, "r|gz") as tar:
        for entry in tar:
            if not entry.isfile():
                continue
            paths = PurePosixPath(entry.name).parts
            if paths[0] != "pytest-" + ref or ".." in paths or "\\" in entry.name:
                raise ValueError("Unexpected archive path")
            rel = paths[1:]
            if not rel or rel[0] not in ("testing", "src"):
                continue
            if rel[0] == "src" and rel[1] not in ("pytest.py", "pytest", "_pytest"):
                continue
            if entry.size > 16 << 20:
                raise ValueError("Oversized member")
            out = dest.joinpath(*rel)
            out.parent.mkdir(parents=True, exist_ok=True)
            with out.open("xb") as f:
                shutil.copyfileobj(tar.extractfile(entry), f)


def place(path, data):
    """Always replace an overlay's directory entry. The source may have other hard links."""
    tmp = path.with_name(path.name + ".candidate")
    with tmp.open("xb") as f:
        f.write(data)
    tmp.replace(path)


def tree_map(path):
    return {
        p.relative_to(path).as_posix(): rd.digest(p.read_bytes())
        for p in sorted(path.rglob("*"))
        if p.is_file()
    }


def changed(a, b):
    return sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))


def join(roots, saved):
    with gzip.open(saved / "classes.json.gz", "rt") as f:
        doc = json.load(f)
    original = {k: roots[k] / "src" for k in rd.SIDE}
    early = {**original, **{k: roots["installed"].parent / k for k in ("focus", "rest", "local")}}
    info = rd.inventory(early, EARLY)
    if doc["sources"] != info:
        raise ValueError("Original release changed")
    profiles = {
        row["request"][0]: row["answer"] for row in doc["calls"] if row["request"][1] == "profile"
    }
    hit = rd.locate(info, profiles)
    if (
        not hit
        or hit["symbol"] != "UnitTestCase.collect"
        or rd.split(early, info, hit) != doc["pair"]
    ):
        raise ValueError("Different local intervention")
    shutil.copytree(original["installed"], early["local"], copy_function=os.link)
    place(early["local"] / REL, propose((original["installed"] / REL).read_bytes()))
    src = {k: roots[k] / "src" for k in LATER}
    before = tree_map(src["base"])
    a = tree_map(src["names"])
    both = tree_map(src["both"])
    if changed(before, a) != [NAME_FILE] or changed(a, both) != sorted(LOOKUP):
        raise ValueError("Unexpected production changes")
    tests = {k: tree_map(roots[k] / "testing") for k in LATER}
    if tests["base"] != tests["names"] or changed(tests["base"], tests["both"]) != [
        "python/fixtures.py",
        "test_nodes.py",
    ]:
        raise ValueError("Unexpected changed tests")
    later = {}
    for m in range(8):
        dest = src["base"].parent.parent / f"overlay-{m}"
        shutil.copytree(src["base"], dest, copy_function=os.link)
        if m & 1:
            place(dest / NAME_FILE, (src["names"] / NAME_FILE).read_bytes())
        if m & 2:
            for name in LOOKUP:
                place(dest / name, (src["both"] / name).read_bytes())
        if m & 4:
            place(dest / REL, propose((src["base"] / REL).read_bytes()))
        later[m] = dest
    if tree_map(later[1]) != a or tree_map(later[3]) != both:
        raise ValueError("Cannot reconstruct the reviewed PR head")
    if len({tuple(tree_map(p).values()) for p in later.values()}) != 8:
        raise ValueError("Identical candidate bindings")
    builds = {"early": early, "later": later}
    signature = {}
    for era, binaries in builds.items():
        signature[era] = {}
        for key, path in binaries.items():
            stamp = path / "_pytest/_version.py"
            with stamp.open("x") as f:
                f.write(f"version = __version__ = '{TAG[era]}'\n")
            signature[era][str(key)] = rd.digest(
                json.dumps(tree_map(path), sort_keys=True).encode()
            )
    panels = {"early": roots["installed"], "later": roots["base"], "updated": roots["both"]}
    return builds, panels, signature


@contextmanager
def materialize(data, saved):
    fetch(data)
    with tempfile.TemporaryDirectory() as folder:
        roots = {}
        for label, ref, _ in origins():
            dest = Path(folder) / label
            snapshot(data / (ref + ".tar.gz"), ref, dest)
            roots[label] = dest
        yield join(roots, saved)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data", type=Path, default=Path("data/reports"))
    cli.add_argument("--envs", type=Path, default=Path("runs/report-env"))
    cli.add_argument("--reports", type=Path, default=Path("results/reports"))
    cli.add_argument("--fetch", action="store_true")
    args = cli.parse_args()
    fetch(args.data, args.fetch)
    print(interpreters(args.envs))
    with materialize(args.data, args.reports) as (_, _, snapshot_id):
        print(json.dumps(snapshot_id, indent=2))


if __name__ == "__main__":
    main()
