"""Data shared between the size-of-site-list experiment and its offline verifier."""

import hashlib
import re

from records import ROOT, check

HERE = ROOT / "repair/sites"
LABELS = ("collect", "store", "inline")
LINE = re.compile(rb"^KSR_CHECK_SITES (\d+) (\d+) (\d+)\n?$")
FLAGS = (
    "--edition=2021",
    "--emit=metadata",
    "-Zthreads=1",
    "--color=never",
    "--crate-name",
    "sites",
    "check.rs",
)


def sha(d):
    return hashlib.sha256(d).hexdigest()


def fixtures():
    """Vary number of fields independently of the number of derive sites."""
    files = {}
    for n in (8, 64, 614):
        for tag, derives in (("none", ""), ("one", "Clone"), ("two", "Clone, Debug")):
            attr = f"#[derive({derives})]\n" if derives else ""
            files[f"{tag}-{n}"] = (
                attr
                + "struct Block("
                + ("u8," * n)
                + ");\n"
                + "fn main() { let _ = Block("
                + ("1," * n)
                + "); }\n"
            ).encode()
    for visits in (1, 4, 12):
        for ordinary in (False, True):
            readers = "".join(
                f"#[rustc_trivial_field_reads]\nfn read{i}(x: &Fields) -> u8 {{ x.first ^ x.second ^ x.first }}\n"
                for i in range(visits)
            )
            invoke = "".join(f"    let _ = read{i}(&x);\n" for i in range(visits))
            live = "    let _ = x.first;\n" if ordinary else ""
            files[f"repeat-{visits}-{int(ordinary)}"] = (
                "#![feature(rustc_attrs)]\n#![allow(internal_features)]\n"
                "struct Fields { first: u8, second: u8 }\n"
                + readers
                + "fn main() {\n    let x = Fields { first: 7, second: 3 };\n"
                + invoke
                + live
                + "}\n"
            ).encode()
    return files


def validated(entries):
    """Count entries at snapshot boundaries, not distinct definitions across snapshots."""
    singles = multiple = sites = empty = 0
    for row in entries:
        check(len(row) == 3 and all(type(x) is int and x >= 0 for x in row), "snapshot counts")
        n, s, pairs = row
        check(s <= n and pairs >= 2 * n - s and (s < n or pairs == s), "infeasible site lists")
        singles += s
        multiple += n - s
        sites += pairs
        empty += int(n == 0)
    return dict(snapshots=len(entries), empty=empty, single=singles, multiple=multiple, pairs=sites)


def split_output(stderr):
    records = []
    rest = []
    for line in stderr.splitlines(keepends=True):
        found = LINE.fullmatch(line)
        if found:
            records.append(list(map(int, found.groups())))
        else:
            check(b"KSR_CHECK_SITES" not in line, "malformed audit")
            rest.append(line)
    validated(records)
    return records, b"".join(rest)
