"""Finite grammar and macro products specified in repair/SYNTAX.md."""

from __future__ import annotations

from itertools import product

BUILD = ("whole", "removed", "inline", "ordered", "peek", "both")
POSITIONS = {
    "expr": "fn f(){let _ = %s;}",
    "ty": "type T = %s;",
    "import": "use %s;",
    "pat": "fn f(){let %s = ();}",
    "bound": "fn f<T: %s>(){}",
    "tokens": "macro_rules! m {($x:path)=>{}} m!(%s);",
}
START = ("a", "::a", "a::<B>")
TAIL = (
    "c",
    "*",
    "{a,b}",
    "<T>",
    "(T)",
    "<'a>",
    "<>",
    "<T>>::d",
    "<<T as U>::V>",
    "",
    "<-1>",
    "<T,a>",
)
FLAGS = ["-Zthreads=1", "--error-format=json", "--edition=2021", "--crate-name=probe"]
MODES = {
    "parse": [*FLAGS, "-Zunpretty=ast-tree", "probe.rs"],
    "macro": [*FLAGS, "--emit=metadata", "probe.rs"],
}


def macro(mask, reverse, mismatch):
    # The mask chooses literal definition tokens (0) vs. metavariables (1).
    tokens = ["a", "::", "b", "::", "c"]
    indices = [n for n in range(5) if mask & (1 << n)]
    if reverse:
        indices.reverse()
    pattern = ", ".join("$t%d:tt" % n for n in indices)
    args = ", ".join(tokens[n] for n in indices)
    body = " ".join("$t%d" % n if n in indices else t for n, t in enumerate(tokens))
    ty = "()" if mismatch else "usize"
    return (
        "#![allow(non_upper_case_globals)]\n"
        "mod a { pub mod b { pub const c: usize = 1; } }\n"
        f"macro_rules! p {{ ({pattern}) => {{ {body} }} }}\n"
        f"fn main() {{ let _: {ty} = p!({args}); }}\n"
    )


def inputs():
    for (kind, wrapper), prefix, n, tail in product(POSITIONS.items(), START, range(1, 5), TAIL):
        name = f"{kind}-{START.index(prefix)}-{n}-{TAIL.index(tail)}"
        yield "parse", name, (wrapper % (prefix + ":" * n + tail)) + "\n"
    for mask, reverse, mismatch in product(range(32), range(2), range(2)):
        name = f"macro-{mask:05b}-{reverse}-{mismatch}"
        yield "macro", name, macro(mask, reverse, mismatch)
