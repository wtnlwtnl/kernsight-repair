"""Small dependency chains and ambiguity cases, generated without Cargo."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from records import ROOT, check

HERE = ROOT / "repair/reexports"
BASE = ROOT / "powerset"
PRIMARY = "together"
EDITS = (PRIMARY, "borrow", "tail")
ORIGINAL = ("1111", "1011")
VERSIONS = (*ORIGINAL, *EDITS)
AUX = (14, 63, 70, 184, 185, 295)
MOD = "compiler/rustc_resolve/src/lib.rs"
GRAPH = "compiler/rustc_resolve/src/build_reduced_graph.rs"
TARGETS = (MOD, GRAPH)


def digest(data):
    return hashlib.sha256(data).hexdigest()


@dataclass(frozen=True)
class Case:
    name: str
    sources: tuple[str, ...]
    summary: str
    symbol: str

    def commands(self):
        for i, text in enumerate(self.sources):
            last = i + 1 == len(self.sources)
            tool = "rustdoc" if last and self.summary else "rustc"
            opts = ["--edition=2021", "-Zthreads=1", "-L", "."]
            if tool == "rustc":
                opts.append("--crate-type=rlib")
                if last:
                    opts.extend(["--emit=metadata", "--error-format=short"])
            yield tool, [*opts, f"layer{i}.rs"], text.encode()

    def inputs(self):
        return [dict(tool=tool, argv=args, sha256=digest(raw)) for tool, args, raw in self.commands()]


def chain(depth, alias):
    check(depth >= 0, "negative hops")
    sources = ["pub struct Type;\n"]
    sources[0] = "/// origin\n" + sources[0]
    prev = "Type"
    fragments = ["origin"]
    for i in range(1, depth + 2):
        target = "Renamed" + str(i) if alias else "Type"
        extra = " as " + target if alias else ""
        fragment = f"step{i}"
        sources.append(
            f"extern crate layer{i - 1};\n/// {fragment}\npub use layer{i - 1}::{prev}{extra};\n"
        )
        fragments.insert(0, fragment)
        prev = target
    return Case(
        ("alias" if alias else "plain") + str(depth), tuple(sources), " ".join(fragments), prev
    )


def ambiguity(explicit, reverse):
    # Compile the library exposing competing glob imports and its consumer separately.
    globs = ["pub use left::*;", "pub use right::*;"]
    if reverse:
        globs.reverse()
    declaration = "pub use left::Item;" if explicit else ""
    provider = "\n".join(
        [
            "#![allow(ambiguous_glob_reexports,unused_imports)]",
            "pub mod left { pub struct Item; }",
            "pub mod right { pub struct Item; }",
            *globs,
            declaration,
            "",
        ]
    )
    client = "extern crate layer0;\nuse layer0::Item;\npub fn accept(_: Item) {}\n"
    name = ("explicit" if explicit else "glob") + ("-rl" if reverse else "-lr")
    return Case(name, (provider, client), "", "")


def cases():
    for alias in (False, True):
        for depth in (0, 1, 2, 3, 6):
            yield chain(depth, alias)
    for explicit in (False, True):
        for reverse in (False, True):
            yield ambiguity(explicit, reverse)


def document(case, row):
    """One struct, one link to the named item and all fragments, in source-chain order."""
    check(case.summary, "not a documentation check")
    return (
        row["entries"] == [case.symbol]
        and row["links"] == [f"struct.{case.symbol}.html"]
        and row["summaries"] == [case.summary]
    )
