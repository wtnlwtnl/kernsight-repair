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
DAY = (2026, 12, 21)
EPOCH = "1797811200"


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


def compile_paper(temp, path):
    template(path, temp)
    files = sources()
    for name in files:
        shutil.copyfile(ROOT / name, temp / name)
    env = dict(os.environ, SOURCE_DATE_EPOCH=EPOCH, FORCE_SOURCE_DATE="1", TZ="UTC")
    tex = [
        "pdflatex",
        "-interaction=nonstopmode",
        "-halt-on-error",
        "-file-line-error",
        "-no-shell-escape",
        "main.tex",
    ]
    for cmd in (tex, ["bibtex", "main"], tex, tex, tex):
        p = subprocess.run(cmd, cwd=temp, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if p.returncode:
            raise RuntimeError(p.stdout.decode(errors="replace")[-3000:])
    log = (temp / "main.log").read_text(errors="replace")
    bib = (temp / "main.blg").read_text(errors="replace")
    problems = [
        s
        for s in (log + "\n" + bib).splitlines()
        if re.match(
            r"(?:Overfull|Warning--|LaTeX Warning:|Package natbib Warning:|Package hyperref Warning:)",
            s,
        )
    ]
    if problems:
        raise ValueError("\n".join(problems))
    print(next(line for line in log.splitlines() if line.startswith("Output written on")))
    print("Bibliography entries", (temp / "main.bbl").read_text().count("\\bibitem"))
    return files


def package(dest, contents):
    with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as bundle:
        for name, data in sorted(contents.items()):
            item = zipfile.ZipInfo(name, (*DAY, 0, 0, 0))
            item.external_attr = 0o100644 << 16
            bundle.writestr(item, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--kit", type=Path, help="pre-downloaded original Springer LaTeX zip")
    p.add_argument("--output", type=Path, default=ROOT, help="folder for main.pdf and main.bbl")
    p.add_argument("--editable", action="store_true", help="also make a flat editable.zip")
    args = p.parse_args()
    with tempfile.TemporaryDirectory(prefix="rollups-tex-") as folder:
        t = Path(folder)
        files = compile_paper(t, args.kit)
        if args.editable:
            contents = {n: (t / n).read_bytes() for n in [*files, "main.bbl"]}
            contents.update({n: (ROOT / n).read_bytes() for n in ["README.md", "build.py"]})
            package(t / "editable.zip", contents)
        args.output.mkdir(exist_ok=True, parents=True)
        for name in ["main.pdf", "main.bbl"] + (["editable.zip"] if args.editable else []):
            shutil.copyfile(t / name, args.output / name)
            print(hashlib.sha256((t / name).read_bytes()).hexdigest(), name)


if __name__ == "__main__":
    main()
