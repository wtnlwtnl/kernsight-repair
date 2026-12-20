"""Package a flat, editable TeX project and compile it in isolation before delivery."""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
WORK = HERE / "build"
NAMES = ("main", "supplement")
DOCUMENTS = ("main.tex", "supplement.tex", "refs.bib")


def required(body):
    """Only accept the simple local names used in the two TeX sources."""
    plots = set(re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{([A-Za-z0-9_-]+\.pdf)\}", body))
    plots.update(tag + ".pdf" for tag in re.findall(r"\\panel\{([A-Za-z0-9_-]+)\}", body))
    rows = set(re.findall(r"\\readrows\s+([A-Za-z0-9_-]+\.tex)\b", body))
    return plots | rows


def sources(here, work):
    files = {k: here / k for k in DOCUMENTS}
    files["README.md"] = here / "editable.md"
    for k in DOCUMENTS:
        if (work / k).read_bytes() != (here / k).read_bytes():
            raise ValueError(f"Rebuild after changing {k}")
        if k.endswith(".tex"):
            for name in required((here / k).read_text()):
                if name in DOCUMENTS:
                    raise ValueError("Unexpected name collision")
                files[name] = work / name
    if any(p.is_symlink() or not p.is_file() for p in files.values()):
        raise ValueError("Missing regular typesetting input")
    return files


def write(file, inputs):
    with ZipFile(file, "x") as z:
        sums = []
        for name in sorted(inputs):
            data = inputs[name].read_bytes()
            sums.append(f"{hashlib.sha256(data).hexdigest()}  {name}\n")
            z.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED, compresslevel=9)
        z.writestr(ZipInfo("SHA256SUMS"), "".join(sums).encode())


def launch(command, where, env):
    p = subprocess.run(
        command,
        cwd=where,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=240,
        check=False,
    )
    if p.returncode:
        raise RuntimeError(p.stdout[-2200:].decode("utf8", "replace"))


def test_pages(candidate, reference, tmp, env, visual):
    def content(pdf):
        return subprocess.check_output(["pdftotext", "-layout", pdf, "-"], env=env)

    observed = content(candidate)
    if not observed or observed != content(reference):
        raise ValueError(f"Compiled pages differ from {reference.name}")
    pages = observed.count(b"\f")
    if visual:
        for side, doc in (("zip", candidate), ("original", reference)):
            launch(["pdftoppm", "-r", "96", "-png", doc, tmp / side], tmp, env)
        images = sorted(tmp.glob("zip-*.png"))
        if len(images) != pages:
            raise ValueError("Incomplete page rendering")
        for p in images:
            q = p.with_name(p.name.replace("zip-", "original-"))
            if p.read_bytes() != q.read_bytes():
                raise ValueError(f"Visual difference in {candidate.name}, {p.name}")
    print(
        reference.name,
        "verified",
        pages,
        "pages, matching text" + (" and renderings" if visual else ""),
    )


def check(file, inputs, tmp, visual):
    project = tmp / "project"
    project.mkdir()
    with ZipFile(file) as z:
        expected = [*sorted(inputs), "SHA256SUMS"]
        if z.namelist() != expected:
            raise ValueError("Unexpected or missing ZIP entries")
        sums = []
        for name in sorted(inputs):
            data = inputs[name].read_bytes()
            if data != z.read(name):
                raise ValueError(f"Stale input {name}")
            sums.append(f"{hashlib.sha256(data).hexdigest()}  {name}\n")
        if z.read("SHA256SUMS") != "".join(sums).encode():
            raise ValueError("Stale file digests")
        z.extractall(project)

    # Copy only the two unmodified publisher dependencies into a
    # separate TeX search path. Never look up figures in the old build.
    styles = tmp / "tex"
    styles.mkdir()
    for k in ("IEEEtran.cls", "IEEEtran.bst"):
        shutil.copyfile(WORK / k, styles / k)
    env = os.environ.copy()
    env.update(
        SOURCE_DATE_EPOCH="1797638400",
        FORCE_SOURCE_DATE="1",
        TZ="UTC",
        TEXINPUTS=f".:{styles}:",
        BSTINPUTS=f".:{styles}:",
        BIBINPUTS=".:",
    )
    for name in NAMES:
        launch(
            [
                "latexmk",
                "-norc",
                "-pdf",
                "-no-shell-escape",
                "-interaction=nonstopmode",
                "-halt-on-error",
                name + ".tex",
            ],
            project,
            env,
        )
        render = tmp / name
        render.mkdir()
        test_pages(project / (name + ".pdf"), HERE / (name + ".pdf"), render, env, visual)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "editable.zip")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument(
        "--visual", action="store_true", help="Compare the render of every page as well as text"
    )
    args = parser.parse_args()
    inputs = sources(HERE, WORK)
    with tempfile.TemporaryDirectory(dir=WORK) as folder:
        tmp = Path(folder)
        dest = args.out if args.verify else tmp / "editable.zip"
        if not args.verify:
            write(dest, inputs)
        check(dest, inputs, tmp, args.visual)
        if not args.verify:
            if args.out.exists() and args.out != HERE / "editable.zip":
                raise FileExistsError(args.out)
            shutil.copyfile(dest, args.out)
    print("Checked", len(inputs), "source files", args.out.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
