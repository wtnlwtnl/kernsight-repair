"""Build the article from the flat journal sources with an authenticated template."""

from __future__ import annotations

import argparse
import hashlib
import io
import os
import re
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
URL = (
    "https://media.springer.com/full/springer-instructions-for-authors-assets/"
    "zip/468198_LaTeX_DL_468198_01072021.zip"
)
DIGEST = "2e5bbfde3deae204cf6f2926ba2d9088d02bec969a442f01db1fc5b373074453"
KIT = ("svjour3.cls", "svglov3.clo", "spbasic.bst")
DAY = (2026, 12, 22)
EPOCH = "1797897600"


def template(path, dest):
    if path:
        contents = path.read_bytes()
    else:
        with urllib.request.urlopen(URL, timeout=90) as stream:
            contents = stream.read(2_000_000)
    if hashlib.sha256(contents).hexdigest() != DIGEST:
        raise ValueError("Unexpected package. Use --kit with the original EMSE macro archive.")
    with zipfile.ZipFile(io.BytesIO(contents)) as z:
        for name in KIT:
            (dest / name).write_bytes(z.read("LaTeX_DL_468198_240419/" + name))


def sources():
    text = (ROOT / "main.tex").read_text(encoding="utf8")
    parts = ["main.tex"] + [s + ".tex" for s in re.findall(r"\\input\{([A-Za-z0-9_-]+)\}", text)]
    if len(parts) != len(set(parts)):
        raise ValueError("Duplicated section input")
    text = "\n".join((ROOT / n).read_text(encoding="utf8") for n in parts)
    records = re.findall(r"\\recordvalue\{([a-zA-Z0-9.-]+)\}", text)
    references = set(re.findall(r"\\rv\{([a-zA-Z0-9.-]+)\}", text))
    if len(records) != len(set(records)) or set(records) != references:
        raise ValueError(f"Article values out of sync: {set(records) ^ references}")
    figures = re.findall(r"\\graphic\{(Fig[0-9]+)\}", text)
    if not figures or figures != ["Fig" + str(i + 1) for i in range(len(figures))]:
        raise ValueError("Check figure order and numbering")
    return [*parts, "rollups.bib", *(n + ".pdf" for n in figures)]


def run_tool(temp, tool, stem):
    if tool == "tex":
        cmd = [
            "pdflatex",
            "-interaction=nonstopmode",
            "-halt-on-error",
            "-file-line-error",
            "-no-shell-escape",
            stem + ".tex",
        ]
    else:
        cmd = ["bibtex", stem]
    env = dict(os.environ, SOURCE_DATE_EPOCH=EPOCH, FORCE_SOURCE_DATE="1", TZ="UTC")
    p = subprocess.run(cmd, cwd=temp, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if p.returncode:
        raise RuntimeError(p.stdout.decode(errors="replace")[-3000:])


def verify_typesetting(temp, stem):
    log = (temp / (stem + ".log")).read_text(errors="replace")
    bib = (temp / (stem + ".blg")).read_text(errors="replace")
    problems = [
        s
        for s in (log + "\n" + bib).splitlines()
        if re.match(
            r"(?:Overfull|Warning--|LaTeX Warning:|Package natbib Warning:|Package hyperref Warning:|Package xr.* Warning:)",
            s,
        )
    ]
    if problems:
        raise ValueError(stem + "\n" + "\n".join(problems))
    print(next(line for line in log.splitlines() if line.startswith("Output written on")))
    print("Bibliography entries", (temp / (stem + ".bbl")).read_text().count("\\bibitem"))


def compile_paper(temp, path):
    template(path, temp)
    files = sources()
    for name in files:
        shutil.copyfile(ROOT / name, temp / name)
    for mode in ("tex", "bib", "tex", "tex", "tex"):
        run_tool(temp, mode, "main")
    verify_typesetting(temp, "main")
    return files


SOURCE_URL = "https://raw.githubusercontent.com/wtnlwtnl/kernsight-repair/research/rust-rollups/rollups/manuscript/"
PARTS = ("article", "supplement")


def definitions(temp, stem):
    text = (temp / (stem + ".aux")).read_text(errors="replace")
    labels = re.findall(r"^\\newlabel\{([^}]+)\}\{\{([^}]*)\}", text, re.MULTILINE)
    citations = re.findall(r"^\\bibcite\{([^}]+)\}", text, re.MULTILINE)
    if not labels or len(dict(labels)) != len(labels) or not citations:
        raise ValueError(stem + " has duplicate targets, missing labels or an empty bibliography")
    return dict(labels), set(citations)


def verify_parts(temp):
    """Numbered in-text references and all citations must survive the split."""
    whole, references = definitions(temp, "main")
    first, refs1 = definitions(temp, "article")
    last, refs2 = definitions(temp, "supplement")
    if first.keys() & last.keys() or first | last != whole:
        changed = [key for key, num in whole.items() if (first | last).get(key) != num]
        raise ValueError(f"Numbering changed in split edition {changed}")
    if refs1 | refs2 != references:
        raise ValueError(f"Bibliography changed in split edition {(refs1 | refs2) ^ references}")


def separate(temp):
    """Reflow the article and online appendices with native cross-document references."""
    master = (temp / "main.tex").read_text()
    left, right = master.split(r"\input{appendix}")
    extra, tail = right.split(r"\bibliographystyle")
    tail = r"\bibliographystyle" + tail
    front, body = left.split(r"\maketitle")
    front = front.replace(r"\usepackage[unicode", "\\usepackage{xr-hyper}\n\\usepackage[unicode")
    marker = r"\begin{document}"

    def header(other):
        # The project files have no pre-defined arbitrary external labels.
        xref = r"\externaldocument[][nocite]{" + other + "}[" + SOURCE_URL + other + ".pdf]"
        return front.replace(marker, xref + "\n" + marker)

    link = r"\href{" + SOURCE_URL + "supplement.pdf}{Online Resource 1}"
    note = (
        "\n"
        + r"\paragraph{Supplementary material.}"
        + "\n"
        + link
        + " contains the appendices cited in this article, including proofs, "
        + "sensitivity analyses, additional measurements and test procedures. "
        + "Figure, table and equation numbers continue from the article.\n"
        + r"\typeout{SPLIT:\arabic{figure}/\arabic{table}/\arabic{equation}/\arabic{footnote}}"
        + "\n"
    )
    article = header("supplement") + r"\maketitle" + body + note + tail
    (temp / "article.tex").write_text(article)

    run_tool(temp, "tex", "article")
    log = (temp / "article.log").read_text(errors="replace")
    counters = re.search(r"SPLIT:(\d+)/(\d+)/(\d+)/(\d+)", log)
    if not counters:
        raise ValueError("Missing continuation counters")
    init = "\n".join(
        "\\setcounter{" + key + "}{" + value + "}"
        for key, value in zip(
            ("figure", "table", "equation", "footnote"), counters.groups(), strict=True
        )
    )
    appendix = (temp / "appendix.tex").read_text().replace(r"\clearpage", "", 1)
    guide = (
        r"""\smallskip
\noindent\textbf{Online Resource 1}\enspace
Supplementary analyses for the \href{"""
        + SOURCE_URL
        + r"""article.pdf}{research article}.
Section letters identify the appendices. Figure, table and equation numbers continue from the article.
\par\medskip
"""
    )
    supplement = (
        header("article").replace("pdftitle={", "pdftitle={Online Resource 1. ", 1)
        + "\\maketitle\n"
        + init
        + "\n"
        + guide
        + appendix
        + extra
        + tail
    )
    (temp / "supplement.tex").write_text(supplement)
    run_tool(temp, "tex", "supplement")
    for stem in PARTS:
        run_tool(temp, "bib", stem)
    for _ in range(3):
        for stem in PARTS:
            run_tool(temp, "tex", stem)
    for stem in PARTS:
        verify_typesetting(temp, stem)
    verify_parts(temp)
    return [n + ".pdf" for n in PARTS]


def package(dest, contents):
    with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as bundle:
        for name, data in sorted(contents.items()):
            item = zipfile.ZipInfo(name, (*DAY, 0, 0, 0))
            item.external_attr = 0o100644 << 16
            bundle.writestr(item, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


def cross_references(folder, other):
    """Freeze only the section number, page and target of each external label."""
    body = (folder / (other + ".aux")).read_text(encoding="utf8")
    labels = [r"% External numbers. Rebuild from main.tex if a numbered item changes."]
    rx = re.compile(r"^\\newlabel\{([^{}]+)\}\{\{([^{}]+)\}\{([0-9]+)\}\{.*\}\{([^{}]+)\}\{\}\}$")
    for line in body.splitlines():
        if not line.startswith(r"\newlabel{"):
            continue
        match = rx.fullmatch(line)
        if not match:
            raise ValueError("Unrecognized external label: " + line[:80])
        key, num, page, dest = match.groups()
        fields = (num, page, "", dest, SOURCE_URL + other + ".pdf")
        labels.append("\\newlabel{" + key + "}{" + "".join("{" + x + "}" for x in fields) + "}")
    if len(labels) < 2:
        raise ValueError("No external labels")
    return ("\n".join(labels) + "\n").encode("utf8")


def export_source(folder, stem, other):
    """Make one independently compilable root, then rebuild it in isolation."""
    doc = (folder / (stem + ".tex")).read_text(encoding="utf8")
    extern = r"\externaldocument[][nocite]{" + other + "}[" + SOURCE_URL + other + ".pdf]"
    if doc.count(extern) != 1:
        raise ValueError("Check external document name")
    doc = doc.replace(extern, r"\input{external}")
    doc = doc.replace("\\usepackage{xr-hyper}\n", "")
    items = {
        "main.tex": doc.encode("utf8"),
        "external.tex": cross_references(folder, other),
        "rollups.bib": (folder / "rollups.bib").read_bytes(),
        "main.bbl": (folder / (stem + ".bbl")).read_bytes(),
    }
    for part in re.findall(r"\\input\{([A-Za-z0-9_-]+)\}", doc):
        if part != "external":
            items[part + ".tex"] = (folder / (part + ".tex")).read_bytes()
    article = "\n".join(raw.decode("utf8") for key, raw in items.items() if key.endswith(".tex"))
    for n in re.findall(r"\\graphic\{(Fig[0-9]+)\}", article):
        items[n + ".pdf"] = (folder / (n + ".pdf")).read_bytes()
    sandbox = folder / (stem + "-check")
    sandbox.mkdir()
    for name in KIT:
        shutil.copyfile(folder / name, sandbox / name)
    for name, content in items.items():
        if name != "main.bbl":
            (sandbox / name).write_bytes(content)
    for action in ("tex", "bib", "tex", "tex", "tex"):
        run_tool(sandbox, action, "main")
    verify_typesetting(sandbox, "main")
    if (
        definitions(folder, stem) != definitions(sandbox, "main")
        or (sandbox / "main.bbl").read_bytes() != items["main.bbl"]
    ):
        raise ValueError("Definitions or bibliography changed during separate export")
    name = stem + "-source.zip"
    package(folder / name, items)
    return name


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--kit", type=Path, help="pre-downloaded original Springer LaTeX zip")
    p.add_argument("--output", type=Path, default=ROOT, help="folder for main.pdf and main.bbl")
    p.add_argument("--editable", action="store_true", help="also make a flat editable.zip")
    p.add_argument(
        "--parts", action="store_true", help="also build the article and appendices as a linked pair"
    )
    p.add_argument(
        "--part-sources",
        action="store_true",
        help="also export and test two source ZIPs with fixed external references (implies --parts)",
    )
    args = p.parse_args()
    with tempfile.TemporaryDirectory(prefix="rollups-tex-") as folder:
        t = Path(folder)
        files = compile_paper(t, args.kit)
        separate_pdfs = separate(t) if args.parts or args.part_sources else []
        if args.part_sources:
            for stem, other in (PARTS, PARTS[::-1]):
                separate_pdfs.append(export_source(t, stem, other))
        if args.editable:
            contents = {n: (t / n).read_bytes() for n in [*files, "main.bbl"]}
            contents.update({n: (ROOT / n).read_bytes() for n in ["README.md", "build.py"]})
            package(t / "editable.zip", contents)
        args.output.mkdir(exist_ok=True, parents=True)
        for name in ["main.pdf", "main.bbl", *separate_pdfs] + (
            ["editable.zip"] if args.editable else []
        ):
            shutil.copyfile(t / name, args.output / name)
            print(hashlib.sha256((t / name).read_bytes()).hexdigest(), name)


if __name__ == "__main__":
    main()
