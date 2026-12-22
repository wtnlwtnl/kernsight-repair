"""Check or reconstruct the measured Fuse edit directly on Rust #165760.

--check needs just the artifact and Python. --tree needs Git and reads
the touched files from a checkout. --archives uses the pinned Rust release
archives and the original study harness. All edits run in a temporary tree.
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PATCH = "from-165760.patch"
RECORD = "from-165760.json"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def get(name):
    return json.loads((ROOT / name).read_bytes())


def lineage():
    grid = get("factorial/tree_hashes.json")
    return {
        "whole": grid["A-111"],
        "without_A": grid["Z-111"],
        "replacement": grid["R-111"],
        "both": get("repair/manifest.json")["builds"]["both"]["tree"],
        "joint": get("repair/liveness/inputs.json")["builds"]["joint"]["tree"],
        "fuse": get("repair/fusion/inputs.json")["builds"]["fuse"]["tree"],
    }


def apply(folder, patch, reverse=False):
    subprocess.run(
        ["git", "apply", "--whitespace=error", *(["-R"] if reverse else [])],
        cwd=folder,
        input=patch,
        check=True,
    )


def files(folder):
    return {
        p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()
    }


def write(folder, parts):
    for name, raw in parts.items():
        dest = folder / name
        dest.parent.mkdir(exist_ok=True, parents=True)
        dest.write_bytes(raw)


def inventory():
    patch = (HERE / PATCH).read_bytes()
    doc = json.loads((HERE / RECORD).read_bytes())
    ids = doc["files"]
    check(len(ids) > 0 and digest(patch) == doc["patch"], "patch digest")
    check(doc["trees"] == lineage(), "source lineage")
    check(doc["trees"]["fuse"] == get("repair/fusion/builds/fuse.json")["tree"], "measured build")
    check(
        doc["revision"] == get("factorial/resources.json")["src.tgz"]["url"].split("/")[-1],
        "Rust revision",
    )
    for path, hashes in ids.items():
        check(re.fullmatch(r"compiler/(?:[a-z_0-9]+/)+[a-z_0-9]+\.rs", path), "unexpected target")
        check(set(hashes) == {"whole", "fuse"} and len(set(hashes.values())) == 2, "file digests")
        check(all(re.fullmatch("[0-9a-f]{64}", n) for n in hashes.values()), "digest format")
    for side in (r"^--- a/", r"^\+\+\+ b/"):
        check(re.findall(side + r"(.+)$", patch.decode(), re.M) == sorted(ids), "patch paths")
    print(f"{len(ids)} changed compiler files, Rust {doc['revision']}, Fuse {doc['trees']['fuse']}")
    return patch, ids


def trial(original, patch, ids):
    for name, record in ids.items():
        check(digest(original[name]) == record["whole"], "unexpected input " + name)
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        write(folder, original)
        apply(folder, patch)
        after = files(folder)
        check(after.keys() == original.keys(), "file set changed")
        for name, before in original.items():
            expected = ids[name]["fuse"] if name in ids else digest(before)
            check(digest(after[name]) == expected, "unexpected output " + name)
        apply(folder, patch, reverse=True)
        check(files(folder) == original, "patch does not reverse cleanly")
        print("Verified edited files and exact reversal in a temporary directory")


def checkout(root):
    patch, ids = inventory()
    source = {}
    for path in ids:
        p = root / path
        check(p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(root.resolve()), path)
        source[path] = p.read_bytes()
    trial(source, patch, ids)


def archives(folder, output, fetch_missing):
    sys.path[:0] = [str(ROOT / d) for d in ("src", "case", "abi", "mechanism", "factorial")]
    from trees import BUNDLE, LOCK, fetch, fingerprint, index_archive, patch, sha256

    for name in ("A.diff", "R.diff", "src.tgz", "backtrace.tgz"):
        path = folder / name
        item = LOCK[name]
        if fetch_missing and not path.exists():
            folder.mkdir(exist_ok=True, parents=True)
            fetch(path, item["url"])
        check(path.is_file() and sha256(path) == item["sha256"], "missing or changed " + name)
    names = set()
    edits = dict(
        both=HERE.parent / "peek.patch",
        joint=HERE.parent / "liveness/split.patch",
        fuse=HERE / "fuse.patch",
    )
    for src in [folder / "A.diff", folder / "R.diff", *edits.values()]:
        names.update(re.findall(r"^(?:--- a|\+\+\+ b)/(compiler/\S+)", src.read_text(), re.M))
    index, original = index_archive(folder / "src.tgz", collect=names)
    back, _ = index_archive(folder / "backtrace.tgz", prefix="library/backtrace/")
    index.update(back)
    ref = lineage()
    check(names == set(original) and fingerprint(index) == ref["whole"], "original source")
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        write(root, original)
        for stage in list(ref)[1:]:
            if stage in edits:
                apply(root, edits[stage].read_bytes())
            elif stage == "without_A":
                patch(root, folder, "A", True)
            else:
                check(stage == "replacement", "stage")
                patch(root, folder, "R", False)
            result = files(root)
            check(set(result) == names, "unexpected file at " + stage)
            index.update({p: digest(data) for p, data in result.items()})
            check(fingerprint(index) == ref[stage], "measured source differs at " + stage)
            print(stage, len(index), "files", ref[stage])
    delta = {}
    lines = []
    for name in sorted(names):
        before, after = original[name], result[name]
        if before == after:
            continue
        delta[name] = {"whole": digest(before), "fuse": digest(after)}
        lines.extend(
            difflib.unified_diff(
                before.decode().splitlines(True),
                after.decode().splitlines(True),
                "a/" + name,
                "b/" + name,
            )
        )
    combined = "".join("\n" if v == " \n" else v for v in lines).encode()
    trial(original, combined, delta)
    manifest = {"revision": BUNDLE, "files": delta, "trees": ref, "patch": digest(combined)}
    if output:
        output.mkdir(exist_ok=False, parents=True)
        (output / PATCH).write_bytes(combined)
        (output / RECORD).write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf8"
        )
    else:
        released, hashes = inventory()
        check(released == combined and hashes == delta, "different composition")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--tree", type=Path)
    mode.add_argument("--archives", type=Path)
    parser.add_argument(
        "--fetch-missing",
        action="store_true",
        help="download absent inputs into the archive directory",
    )
    parser.add_argument(
        "--output", type=Path, help="write candidate files to a new directory instead of comparing"
    )
    args = parser.parse_args()
    if args.archives:
        archives(args.archives, args.output, args.fetch_missing)
    elif args.output or args.fetch_missing:
        parser.error("--output and --fetch-missing require --archives")
    elif args.tree:
        checkout(args.tree)
    else:
        inventory()
