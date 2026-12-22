"""Pair the journal plots with bilingual reading notes and the exact rendering inputs.

The normal verification path uses only the Python standard library. Publication
also renders fresh figures and requires the PDFs to match the distributed ones.
"""

from __future__ import annotations

import argparse
import ast
import base64
import csv
import hashlib
import io
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from records import ROOT, check

SRC = ROOT / "src"
NOTES = SRC / "figure_notes.json"
TEMPLATE = SRC / "figure-reader.html.in"
OPEN = '<script type="application/json" id="frames">'
EXTRA = {
    "histories": ["history/timeline.csv", "history/trace.csv.gz"],
    "reuse_figure": [
        "archive/events.csv",
        "archive/members.csv",
        "archive/comparisons.csv",
        "archive/cells.csv",
        "archive/instructions.csv.gz",
        "context/reuse-example.json",
    ],
    "partitioning": ["archive/instructions.csv.gz"],
    "parser_edits": ["src/syntax_inputs.py"],
}


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def order():
    """Follow the journal's figure numbers, including renumbered appendices."""
    seq = {}
    tree = ast.parse((SRC / "figures.py").read_text(encoding="utf8"))
    for fn in tree.body:
        if isinstance(fn, ast.FunctionDef):
            for node in ast.walk(fn):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id == "save"
                ):
                    n = ast.literal_eval(node.args[1])
                    check(n not in seq, "repeated figure number")
                    seq[n] = (fn.name, fn.lineno)
    check(sorted(seq) == list(range(1, len(seq) + 1)) and seq, "missing journal plot")
    notes = json.loads(NOTES.read_text(encoding="utf8"))
    check(set(notes) == {key for key, _ in seq.values()}, "stale reading notes")
    for n in sorted(seq):
        key, line = seq[n]
        q, *text = notes[key]
        check(
            q in range(6) and len(text) == 6 and all(text),
            "note must include title, reading and limit in both languages",
        )
        yield n, key, line, q, text


def build():
    import figures

    def track(name, folder="results", **kw):
        paths.add((Path(folder) / (name + ".csv")).as_posix())
        return read(name, folder, **kw)

    def pair(fig, n):
        save(fig, n)
        check(n == number, "journal number")
        pdf = f"Fig{n}.pdf"
        check(
            sha(work / pdf) == sha(ROOT / "manuscript" / pdf),
            f"{pdf} did not render byte-identically",
        )
        b = io.BytesIO()
        fig.savefig(b, format="svg", metadata={"Date": None, "Creator": "Matplotlib"})
        # Keep the checked-in preview and embedded copies identical. The SVG
        # path writer emits spaces before line breaks even in a clean export.
        clean = b"\n".join(line.rstrip(b" \t") for line in b.getvalue().split(b"\n"))
        svg[n] = base64.b64encode(clean).decode("ascii")

    read, save = figures.read, figures.save
    svg = {}
    result = []
    with TemporaryDirectory() as scratch:
        work = Path(scratch)
        with (
            patch.object(figures, "PAPER", work),
            patch.object(figures, "read", track),
            patch.object(figures, "save", pair),
            figures.mpl.rc_context({"svg.hashsalt": "rust-rollups", "svg.fonttype": "path"}),
        ):
            for number, key, _, _, _ in order():
                paths = set(EXTRA.get(key, []))
                getattr(figures, key)()
                check(paths and number in svg, "no plot or data")
                result.append((sorted(paths), svg[number]))
    return result


def packed(source):
    items = []
    table = io.StringIO()
    out = csv.writer(table, lineterminator="\n")
    out.writerow(
        [
            "figure",
            "topic",
            "renderer",
            "line",
            "plot",
            "plot_sha256",
            "svg_sha256",
            "input",
            "input_sha256",
            "bytes",
        ]
    )
    for spec, entry in zip(order(), source, strict=True):
        n, key, line, q, words = spec
        paths, image = entry
        pdf = f"manuscript/Fig{n}.pdf"
        pdf_hash = sha(ROOT / pdf)
        raw = base64.b64decode(image, validate=True)
        check(b"<svg " in raw and raw.rstrip().endswith(b"</svg>"), "invalid embedded figure")
        check(b"<script" not in raw and b"<image" not in raw, "vector artwork required")
        svg_hash = hashlib.sha256(raw).hexdigest()
        check(paths == sorted(set(paths)) and paths, "invalid source list")
        files = []
        for name in paths:
            check(
                re.fullmatch(r"[A-Za-z0-9._/-]+", name)
                and not name.startswith("/")
                and ".." not in Path(name).parts
                and (ROOT / name).resolve().is_relative_to(ROOT),
                "data path",
            )
            target = ROOT / name
            size = target.stat().st_size
            digest = sha(target)
            files.append([name, size, digest])
            out.writerow([n, q, key, line, pdf, pdf_hash, svg_hash, name, digest, size])
        items.append(
            dict(
                n=n,
                fn=key,
                line=line,
                q=q,
                words=words,
                pdf=pdf,
                pdfHash=pdf_hash,
                files=files,
                img=image,
                svgHash=svg_hash,
            )
        )
    template = TEMPLATE.read_text(encoding="utf8")
    check(template.count(OPEN + "@DATA@") == 1, "template")
    data = json.dumps(items, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    return template.replace("@DATA@", data).encode(), table.getvalue().encode()


def main(folder, write):
    page = folder / "figures.html"
    index = folder / "figure-index.csv"
    if write:
        doc, csv_data = packed(build())
        folder.mkdir(exist_ok=True, parents=True)
        page.write_bytes(doc)
        index.write_bytes(csv_data)
    doc = page.read_bytes()
    data = json.loads(doc.decode().split(OPEN, 1)[1].split("</script>", 1)[0])
    recalculated, links = packed([([r[0] for r in t["files"]], t["img"]) for t in data])
    check(
        doc == recalculated and index.read_bytes() == links, "figure, data, notes or template changed"
    )
    preview = folder / "overview.svg"
    check(data[0]["fn"] == "design" and data[0]["n"] == 1, "repository figure")
    first = base64.b64decode(data[0]["img"], validate=True)
    if write:
        preview.write_bytes(first)
    check(preview.read_bytes() == first, "repository overview differs from the first figure")
    print(
        "Verified",
        len(data),
        "figures,",
        len(links.splitlines()) - 1,
        "file links,",
        len(doc),
        "bytes",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=ROOT)
    p.add_argument(
        "--write", action="store_true", help="render and publish on the original toolchain"
    )
    a = p.parse_args()
    main(a.output, a.write)
