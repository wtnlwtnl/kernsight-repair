"""Read a frozen list of historical distributions, test trees and wheel sets.

No setup.py, packaging hooks, sdist build or test runs here.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import tarfile
from importlib.metadata import distributions
from pathlib import Path, PurePosixPath

import fedora_select as select
from package_data import obtain

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "manifests/fedora.json"
SUPPORT = MANIFEST.with_suffix("")
TREES = SUPPORT / "trees.json"
ADDITIONAL = SUPPORT / "additional.json"
BUNDLES = ("core", "numeric", "extra", "legacy", "compat", "console")


def load():
    data = json.loads(MANIFEST.read_text())
    schedule = select.report(select.BASE)["pairs"]
    keys = [
        r[group]["package"].removeprefix("python-") for r in schedule for group in ("high", "near")
    ]
    if list(data) != keys:
        raise ValueError("Package names differ from the public selection")
    for key, row in data.items():
        if not row["version"] or not row["distribution"] or not row["paths"]:
            raise ValueError(f"Missing identity or paths for {key}")
        for s in row["paths"]:
            if not relative(s) or s.startswith("-"):
                raise ValueError("Use relative test paths")
    return data


def relative(s):
    return bool(s) and not PurePosixPath(s).is_absolute() and ".." not in PurePosixPath(s).parts


def assets():
    return [MANIFEST, TREES, ADDITIONAL, *(SUPPORT / (name + ".lock") for name in BUNDLES)]


def extract(archive, spec, target):
    if target.exists():
        raise FileExistsError("Use a separate, fresh extraction directory")
    target.mkdir(parents=True)
    top = spec["root"]
    total = 0
    with tarfile.open(archive, "r:gz") as t:
        for i, m in enumerate(t):
            name = PurePosixPath(m.name)
            total += m.size
            if (
                i > 60000
                or total > 320 * 1024**2
                or not relative(m.name)
                or not name.parts
                or name.parts[0] != top
            ):
                raise ValueError(f"Unexpected tree {archive.name}")
            into = target.joinpath(*name.parts[1:])
            if m.isdir():
                into.mkdir(parents=True, exist_ok=True)
            elif m.isfile():
                into.parent.mkdir(parents=True, exist_ok=True)
                src = t.extractfile(m)
                with into.open("xb") as f:
                    b = src.read()
                    if len(b) != m.size:
                        raise ValueError("Truncated source archive")
                    f.write(b)
                into.chmod(0o755 if m.mode & 0o111 else 0o644)
            else:
                raise ValueError(f"Link or special entry in {archive.name} at {m.name}")
    for p in spec.get("paths", ()):
        if not (target / p).exists():
            raise ValueError(f"Missing test path {p} in {archive.name}")


def tree_hash(folder):
    entries = []
    for f in sorted(folder.rglob("*")):
        if f.is_symlink():
            raise ValueError("Unexpected source link")
        if f.is_file():
            entries.append(
                [
                    f.relative_to(folder).as_posix(),
                    int(os.access(f, os.X_OK)),
                    hashlib.sha256(f.read_bytes()).hexdigest(),
                ]
            )
    if not entries:
        raise ValueError("Missing source files")
    return hashlib.sha256(json.dumps(entries).encode()).hexdigest()


def clean_name(name):
    return re.sub("[-_.]+", "-", name).lower()


def installed(root):
    tables = {}
    for bundle in BUNDLES:
        expected = {}
        for line in (SUPPORT / (bundle + ".lock")).read_text().splitlines():
            if line and not line.startswith(" "):
                name, version = line.split()[0].split("==")
                expected[clean_name(name)] = version
        found = {}
        for dist in distributions(path=[str(root / bundle)]):
            key = clean_name(dist.metadata["Name"])
            if key in found:
                raise ValueError(f"Duplicate distribution {key}")
            found[key] = dist.version
        if expected != found:
            raise ValueError(
                f"Install locked binary dependencies for {bundle}: "
                f"{set(expected.items()) ^ set(found.items())}"
            )
        tables[bundle] = found
    return tables


def recover(root, fetch=False, *, verify=False):
    records = load()
    other = json.loads(ADDITIONAL.read_text())
    inventory = {}
    for key, spec in (records | other).items():
        f = obtain(root / "sources" / spec["file"], spec["url"], spec["sha256"], fetch)
        out = root / "trees" / key
        if not verify and not out.exists():
            extract(f, spec, out)
        inventory[key] = tree_hash(out)
    if inventory != json.loads(TREES.read_text()):
        raise ValueError("Source inputs differ from the frozen archives")
    return inventory


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("data/fedora"))
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    if args.fetch and args.verify:
        cli.error("Choose recovery or verification")
    inventory = recover(args.root, args.fetch, verify=args.verify)
    if args.verify:
        print({b: len(v) for b, v in installed(args.root).items()})
    print("Source trees", len(inventory))


if __name__ == "__main__":
    main()
