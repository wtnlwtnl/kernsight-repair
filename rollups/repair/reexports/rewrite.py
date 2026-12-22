"""Minimal source transformations on the content of Rust #162859."""

from __future__ import annotations

import difflib
from pathlib import Path

from records import check

HERE = Path(__file__).resolve().parent
MOD = "compiler/rustc_resolve/src/lib.rs"
GRAPH = "compiler/rustc_resolve/src/build_reduced_graph.rs"
FILES = (MOD, GRAPH)
MODES = ("together", "borrow", "tail")


def one(s, before, after):
    check(s.count(before) == 1, "different Rust source in " + before[:50])
    return s.replace(before, after)


def change(original, mode):
    check(mode in MODES, "unknown edit")
    lib = original[MOD].decode()
    graph = original[GRAPH].decode()
    if mode in ("together", "borrow"):
        lib = one(lib, "pub struct Resolver<'ra, 'tcx> {", "pub struct Resolver<'ra, 'tcx: 'ra> {")
        # Generic functions whose only handle is an AsRef/AsMut bound
        # cannot obtain Resolver's outlives requirement by implication.
        for name in ("for_each_child", "for_each_child_mut", "with_owner", "with_owner_tables"):
            prefix = "'ra, " if name.startswith("with_owner") else ""
            head = f"fn {name}<{prefix}'tcx"
            lib = one(lib, head + ", R:", head + ": 'ra, R:")
        graph = one(
            graph,
            """                child,
                module,
                i,
""",
            """                child,
                &child.reexport_chain,
                module,
                i,
""",
        )
        graph = one(
            graph,
            """            self.build_reduced_graph_for_external_crate_res(
                &child.main,
                module,
""",
            """            // Unlike module_children, the iterator produces temporary entries.
            let chain: &[Reexport] = if child.main.reexport_chain.is_empty() {
                &[]
            } else {
                self.arenas.dropless.alloc_slice(&child.main.reexport_chain)
            };
            self.build_reduced_graph_for_external_crate_res(
                &child.main,
                chain,
                module,
""",
        )
        graph = one(
            graph,
            """        child: &ModChild,
        parent: ExternModule<'ra>,
""",
            """        child: &ModChild,
        chain: &'ra [Reexport],
        parent: ExternModule<'ra>,
""",
        )
        graph = one(
            graph,
            """            let reexport_chain: &[Reexport] = if !reexport_chain.is_empty() {
                self.arenas.dropless.alloc_slice(reexport_chain)
            } else {
                &[]
            };
            let decl = self.arenas.alloc_decl(DeclData {
                kind: DeclKind::Def(res, reexport_chain),
""",
            """            let decl = self.arenas.alloc_decl(DeclData {
                kind: DeclKind::Def(res, chain),
""",
        )
    if mode in ("together", "tail"):
        lib = one(
            lib,
            """                    full_reexport_chain.extend(reexport_chain.iter().copied());
""",
            """                    if !reexport_chain.is_empty() {
                        full_reexport_chain.extend_from_slice(reexport_chain);
                    }
""",
        )
    return {MOD: lib.encode(), GRAPH: graph.encode()}


def patch(original, mode):
    new = change(original, mode)
    return "".join(
        line
        for name in FILES
        for line in difflib.unified_diff(
            original[name].decode().splitlines(True),
            new[name].decode().splitlines(True),
            fromfile="a/" + name,
            tofile="b/" + name,
            n=1 if name == MOD and mode == "borrow" else 3,
        )
    ).encode()
