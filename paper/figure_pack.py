"""Regenerate a stand-alone figures archive and compare it with the editable manuscript."""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import gallery
from redraw import CHARTS, NROWS

PRINT = [name + ".pdf" for name in CHARTS] + ["policy_rows.tex", "rule_rows.tex"]
ALL = sorted(PRINT + [name + ".svg" for name in CHARTS] + [name + ".csv" for name in NROWS])
REQ = b"numpy==2.3.5\npandas==2.2.3\nmatplotlib==3.10.8\n"


def materialize(where):
    inputs = (HERE / "chart_inputs.txt").read_text().splitlines()
    if inputs != sorted(set(inputs)):
        raise ValueError("Check the file list, including duplicates")
    for name in inputs:
        path = ROOT / name
        if (
            not path.is_file()
            or path.is_symlink()
            or path.resolve() != path
            or not path.is_relative_to(ROOT)
            or path.suffix not in (".py", ".html", ".json", ".gz", ".jsonl")
        ):
            raise ValueError(f"Unexpected figure input {name}")
        (where / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, where / name)
    shutil.copyfile(HERE / "figures.md", where / "README.md")
    (where / "requirements.txt").write_bytes(REQ)
    return inputs + ["README.md", "requirements.txt"]


def render(where):
    env = dict(os.environ)
    for key in tuple(env):
        if key.startswith(("PYTHON", "MPL")):
            del env[key]
    env.update(OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MPLCONFIGDIR=str(where / "mpl"))
    subprocess.run(
        [sys.executable, "-I", "-B", "paper/redraw.py", "charts"],
        cwd=where,
        env=env,
        check=True,
        timeout=360,
    )
    outputs = where / "charts"
    if sorted(x.name for x in outputs.iterdir()) != ALL:
        raise ValueError("Unexpected chart output")
    with ZipFile(HERE / "editable.zip") as edited:
        for name in PRINT:
            if edited.read(name) != (outputs / name).read_bytes():
                raise ValueError(f"Figure or table {name} differs from the editable manuscript")
    (where / "index.html").write_bytes(gallery.make(outputs))
    return ["index.html"] + ["charts/" + name for name in ALL]


def prepare(where, verify, output):
    names = sorted(materialize(where) + render(where))
    digests = [
        hashlib.sha256((where / k).read_bytes()).hexdigest() + "  " + k + "\n" for k in names
    ]
    (where / "SHA256SUMS").write_bytes("".join(digests).encode())
    names.append("SHA256SUMS")
    if verify:
        with ZipFile(output) as z:
            if sorted(z.namelist()) != sorted(names):
                raise ValueError("Figure package manifest mismatch")
            for name in names:
                if (where / name).read_bytes() != z.read(name):
                    raise ValueError(f"Mismatched file {name}")
    else:
        with ZipFile(output, "x") as z:
            for name in names:
                z.writestr(
                    ZipInfo(name),
                    (where / name).read_bytes(),
                    compress_type=ZIP_DEFLATED,
                    compresslevel=9,
                )
    print(f"{output.name} has {len(names)} files. All {len(PRINT)} printed inputs match editable.zip.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "figures.zip")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        prepare(Path(tmp), args.verify, args.out)
