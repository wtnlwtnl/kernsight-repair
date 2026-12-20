"""Render IEEE conference draft from the archived results. Re-run in a project environment."""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
WORK = HERE / "build"
DEPS = {
    "IEEEtran.cls": (
        "IEEEtran.cls",
        "da751920a317ed318b7b5cd7fa585a6cc7d28502d457856382e9be24b10a3bd7",
    ),
    "IEEEtran.bst": (
        "bibtex/IEEEtran.bst",
        "314f0ece704568faf827011bac498650691b2b5ee06320720830e782416d5a5f",
    ),
}
MIRRORS = ("https://mirrors.mit.edu/CTAN/", "https://ctan.math.illinois.edu/")


def install(offline):
    WORK.mkdir(exist_ok=True)
    for name, (relative, digest) in DEPS.items():
        file = WORK / name
        if file.exists():
            if hashlib.sha256(file.read_bytes()).hexdigest() != digest:
                raise ValueError(f"Unexpected template bytes: {file}")
            continue
        for host in () if offline else MIRRORS:
            try:
                r = requests.get(host + "macros/latex/contrib/IEEEtran/" + relative, timeout=40)
                r.raise_for_status()
                if hashlib.sha256(r.content).hexdigest() == digest:
                    file.write_bytes(r.content)
                    break
            except requests.RequestException:
                continue
        if not file.exists():
            raise RuntimeError(f"Missing the pinned CTAN file {relative}")
    shutil.copyfile(HERE / "refs.bib", WORK / "refs.bib")


def cmd(parts, env):
    r = subprocess.run(
        parts, cwd=WORK, env=env, text=True, errors="replace", capture_output=True, check=False
    )
    if r.returncode:
        raise RuntimeError((r.stdout + r.stderr)[-2100:])
    return r.stdout


def setup(sources, offline):
    WORK.mkdir(exist_ok=True)
    if "main" in sources:
        install(offline)
    for name in sources:
        shutil.copyfile(HERE / (name + ".tex"), WORK / (name + ".tex"))


def macros(sources, plots):
    if "main" in sources and plots:
        import outcomes
        import policies
        import rollbacks

        for source in (rollbacks, policies, outcomes):
            source.make(WORK)
    from rows import make

    make(WORK)
    if "supplement" in sources:
        import corroboration
        import transfer

        corroboration.make(WORK, plots=plots)
        transfer.make(WORK, plots=plots)


def typeset(name, env):
    tex = [
        "pdflatex",
        "-interaction=nonstopmode",
        "-halt-on-error",
        "-no-shell-escape",
        name + ".tex",
    ]
    cmd(tex, env)
    if name == "main":
        cmd(["bibtex", name], env)
    cmd(tex, env)
    cmd(tex, env)


def check_toc(content, sections, pages):
    entries = [
        (int(n), int(page))
        for n, page in re.findall(
            r"\\contentsline\s*\{section\}\{\\numberline\s*\{S(\d+)\}.*?"
            r"\}\{(\d+)\}\{section\.\d+\}",
            content,
        )
    ]
    expected = [(i, i + 2) for i in range(1, sections + 1)]
    if not entries or entries != expected or pages != sections + 2:
        return [
            f"Expected guide, index and {sections} self-contained sections, got {pages} pages, {entries}"
        ]
    return []


def quality(name, env):
    log = (WORK / (name + ".log")).read_text(errors="replace")
    warnings = [
        s
        for s in log.splitlines()
        if "Overfull " in s
        or "undefined" in s.lower()
        or "LaTeX Warning:" in s
        or "pdfTeX warning" in s
        or "Package hyperref Warning:" in s
    ]
    pdf = name + ".pdf"
    info = cmd(["pdfinfo", pdf], env)
    pages = int(re.search(r"Pages:\s+(\d+)", info).group(1))
    text = cmd(["pdftotext", "-layout", pdf, "-"], env)
    bodies = text.split("\f")[:pages]
    print(name, pages, "pages, words per page", [len(x.split()) for x in bodies])
    if not re.search(r"Page size:\s+612 x 792 pts \(letter\)", info):
        warnings.append("Expected US Letter paper")
    if len(bodies) != pages or any(not x.strip() for x in bodies):
        warnings.append("Missing or blank pages")
    stats = cmd(["pdffonts", pdf], env).splitlines()[2:]
    if not stats or any("Type 3" in s or s.split()[-5] != "yes" for s in stats):
        warnings.append("Expected embedded outline fonts")
    if name == "main":
        warnings.extend(
            s for s in (WORK / "main.blg").read_text().splitlines() if s.startswith("Warning--")
        )
        aux = (WORK / "main.aux").read_text()
        last = re.search(r"\\newlabel\{end:body\}\{\{[^}]*\}\{(\d+)\}", aux)
        body_page = int(last.group(1)) if last else None
        print("Body ends on", body_page)
        if body_page is None or body_page > 10 or pages > 12:
            warnings.append("Check conference page limits")
        if any(
            re.search(r"\b(?:Fig\. \d+\.|TABLE [IVX]+\b|Appendix [A-Z]\b)", page)
            for page in bodies[10:]
        ):
            warnings.append("Check for floats on reference-only pages")
    else:
        content = (WORK / "supplement.tex").read_text()
        sections = len(re.findall(r"^\\pg\{", content, flags=re.MULTILINE))
        warnings.extend(check_toc((WORK / "supplement.toc").read_text(), sections, pages))
    return warnings


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--skip-figures", action="store_true")
    cli.add_argument("--only", choices=["main", "supplement"], help="Default renders both")
    cli.add_argument("--offline", action="store_true", help="Never download the IEEE template")
    cli.add_argument(
        "--proof",
        action="store_true",
        help="Keep drafts in build/ and print any warnings without publishing",
    )
    args = cli.parse_args()
    sources = [args.only] if args.only else ["main", "supplement"]
    setup(sources, args.offline)
    os.environ.update(SOURCE_DATE_EPOCH="1797638400", FORCE_SOURCE_DATE="1", TZ="UTC")
    env = os.environ.copy()
    macros(sources, not args.skip_figures)
    warnings = []
    for name in sources:
        typeset(name, env)
        warnings.extend(quality(name, env))
    if warnings:
        print("\n".join(warnings))
    if args.proof:
        return
    if warnings:
        raise RuntimeError("Resolve typesetting warnings before publication")
    for name in sources:
        shutil.copyfile(WORK / (name + ".pdf"), HERE / (name + ".pdf"))


if __name__ == "__main__":
    main()
