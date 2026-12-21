"""Version and treatment identifiers for the Rust #165760 source experiment."""

from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BUNDLE = "6f1c7ee0ec0ea64802f4b7a184b63b7efb645b3b"
BASE = "b6c79e88af6825838aed7c6a159e7e0b00259443"
TRACE = "d902726a1dcdc1e1c66f73d1162181b5423c645b"
SUITE = "bdea34a4519f5e23bdcd651966219c3281ac534a"
TARGET = "x86_64-unknown-linux-gnu"
NUMBERS = dict(A=165458, B=164217, C=165569, D=165047, R=165881)
SHA = dict(
    A="ceb2a180e363ac2effac67b53cc18e35bd9935f0",
    B="b076b102716c2faf55d3d88e74b01bb431def7eb",
    C="98ea6740c5e0b398dfca2cb0deb5995886291c1c",
    D="6842318cddf906241ca2f42dac8e806ac7d6a8ec",
    R="c69841becc93c6ca137be13141b0a39a5bf30765",
)
UI = dict(
    B="lint/dead-code/trivial-field-reads/grouped-diagnostic.rs",
    C="feature-gates/feature-gate-move-trait.rs",
    D="attributes/show_spans_macros.rs",
)
BENCH = {"helloworld": "main.rs", "derive": "lib.rs", "unused-warnings": "main.rs"}
X = ("hello_debug", "hello_opt", "unused", "derive_doc", "path8")
NEGATIVE = "path1"
LEVELS = (10, 20, 50, 100)  # basis points
EXPECTED = {"hello_debug": "A", "hello_opt": "A", "unused": "B", "derive_doc": "C", "path8": "D"}
MARK = "Rust #165760 disposable source tree v1"


def variants():
    """Z denotes neither A nor R. Indices after the dash are BCD presence bits."""
    for pos, bits in enumerate(("111", "110", "100", "101", "001", "000", "010", "011")):
        for a in "AZR" if pos % 2 == 0 else "RZA":
            yield a + "-" + bits
    yield "repeat"
    for suffix in ("A", "0", "D", "C", "B"):
        yield "parent-" + suffix


def state(label):
    if label not in variants():
        raise ValueError(f"unknown source variant {label}")
    if label.startswith("parent-"):
        return BASE, label[-1].replace("0", "")
    if label == "repeat":
        return BUNDLE, "ABCD"
    return BUNDLE, label[0].replace("Z", "") + "".join(
        ch for ch, on in zip("BCD", label[2:], strict=True) if on == "1"
    )
