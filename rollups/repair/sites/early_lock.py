"""Apply the same inline-storage recipe to #165760 and verify both patch directions."""

import argparse
import difflib
import json
import tempfile
from pathlib import Path

from assets import sha256
from compose import apply, files, inventory, lineage, write
from site_edit import FILES, HERE, edit, identity, read, sha
from trees import LOCK, fingerprint, index_archive

from records import check

EARLY = HERE / "early"
MANIFEST = EARLY / "inputs.json"


def delta(before, after):
    check(set(before) == set(after), "paths changed")
    return "".join(
        line
        for name in sorted(before)
        for line in difflib.unified_diff(
            before[name].decode().splitlines(True),
            after[name].decode().splitlines(True),
            "a/" + name,
            "b/" + name,
        )
    ).encode()


def regenerate(folder):
    for key in ("src.tgz", "backtrace.tgz"):
        check(sha256(folder / key) == LOCK[key]["sha256"], key)
    patch, ids = inventory()
    names = set(FILES) | ids.keys()
    data, whole = index_archive(folder / "src.tgz", collect=names)
    back, _ = index_archive(folder / "backtrace.tgz", prefix="library/backtrace/")
    data.update(back)
    parent = lineage()
    check(fingerprint(data) == parent["whole"] and set(whole) == names, "wrong checkout")
    with tempfile.TemporaryDirectory() as scratch:
        work = Path(scratch)
        write(work, whole)
        apply(work, patch)
        fuse = files(work)
        check(names == set(fuse), "Fuse file set")
        check(fingerprint(data | identity(fuse)) == parent["fuse"], "Fuse source")
        modified = edit({name: fuse[name] for name in FILES}, "inline")
        after = fuse | modified
        start = {name: fuse[name] for name in FILES}
        steps = {"from-fuse.patch": delta(fuse, after), "from-165760.patch": delta(whole, after)}
        for src, change in zip((fuse, whole), steps.values(), strict=True):
            write(work, src)
            apply(work, change)
            check(files(work) == after, "unexpected output")
            apply(work, change, reverse=True)
            check(files(work) == src, "patch reversal")
    record = dict(
        label="inline",
        base=parent["whole"],
        before="fuse",
        previous_tree=parent["fuse"],
        tree=fingerprint(data | identity(after)),
        files=len(data),
        original=identity(whole),
        fuse=identity(fuse),
        result=identity(after),
        inputs=identity(start),
        edited=identity(modified),
        patches={name: sha(body) for name, body in steps.items()},
        predecessor=sha(patch),
    )
    return record, steps


def verify(folder):
    record, patches = regenerate(folder)
    check(record == read(MANIFEST), "early site record changed")
    for path, raw in patches.items():
        check((EARLY / path).read_bytes() == raw, "patch mismatch")
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives", type=Path)
    parser.add_argument("--create", action="store_true", help="first publication only")
    args = parser.parse_args()
    if args.create:
        rec, changes = regenerate(args.archives)
        EARLY.mkdir(exist_ok=True)
        for file, raw in changes.items():
            with (EARLY / file).open("xb") as fp:
                fp.write(raw)
        with MANIFEST.open("x") as fp:
            fp.write(json.dumps(rec, sort_keys=True, indent=2) + "\n")
    else:
        rec = verify(args.archives)
    print(rec["files"], "files, final source", rec["tree"])
