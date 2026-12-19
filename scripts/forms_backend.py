"""Trusted Django checkouts, constructor for candidate edits and subprocess drivers."""

from __future__ import annotations

import ast
import hashlib
import json
import os
import shutil
import subprocess
import tarfile
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

import django_backend as db
import django_data as d

from kernsight import choiceguard as cg
from kernsight.source_edits import resolve, stage

HERE = Path(__file__).resolve().parent
WORKER = HERE / "forms_worker.py"
GUARDS = HERE.parent / "manifests/forms.json"
REVIEW = json.loads(GUARDS.read_text())
TARGET = 85099
CONTROL = 78380
ROLES = ("new", "old", *cg.ROLES)
METHOD = "form_benchmarks.select_date_widget.benchmark.DateWidget.time_selectdatewidget"


def tests(folder, destination, sha, *, current):
    """The complete current test tree and the historical sources for method comparison."""
    if sha not in d.MANIFEST["django"]:
        raise ValueError("Unregistered checkout")
    entries = {}
    with tarfile.open(folder / (sha + ".tar.gz"), "r|gz") as f:
        for item in f:
            parts = PurePosixPath(item.name).parts
            if not item.isfile() or parts[:2] != ("django-" + sha, "tests"):
                continue
            selected = (
                len(parts) > 3
                and parts[2] in {"forms_tests", "model_fields"}
                and parts[-1].endswith(".py")
            )
            if not current and not selected:
                continue
            if ".." in parts:
                raise ValueError("Invalid test member")
            name = "/".join(parts[2:])
            data = f.extractfile(item).read()
            if selected:
                entries[name] = data
            if current:
                dst = destination / name
                if not dst.resolve().is_relative_to(destination.resolve()):
                    raise ValueError("Unrecognized archive member")
                dst.parent.mkdir(parents=True, exist_ok=True)
                with dst.open("xb") as stream:
                    stream.write(data)
    if not entries:
        raise ValueError("No Django test modules found")
    return entries


def methods(sources):
    def visit(body, scope):
        for node in body:
            if isinstance(node, ast.ClassDef):
                visit(node.body, scope + node.name + ".")
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith(
                "test"
            ):
                entries[scope + node.name] = ast.dump(node, include_attributes=False)

    entries = {}
    for path, raw in sources.items():
        visit(ast.parse(raw).body, path + "::")
    return entries


def patch(root, label):
    name = cg.WIDGET if label == "legacy" else cg.MODULE
    path = resolve(root, name)
    return cg.propose(path.read_bytes(), name, label, REVIEW["files"][name])


@contextmanager
def work(folder, hi):
    pair = d.PAIRS[hi]
    with db.workspace(folder, pair) as (roots, detail):
        tmp = roots["new"].parent
        suite = tmp / "tests"
        x = methods(tests(folder, suite, pair[0], current=False))
        y = methods(tests(folder, suite, pair[1], current=True))
        changed = sorted(k for k in y if x.get(k) != y[k])
        metadata = {"versions": detail, "changed": changed, "edits": {}}
        if hi == TARGET:
            if pair[1] != REVIEW["revision"]:
                raise ValueError("Changed review origin")
            for name in cg.ROLES:
                edit = patch(roots["new"], name)
                roots[name] = tmp / name
                shutil.copytree(roots["new"], roots[name], copy_function=os.link)
                stage(edit, roots[name])
                metadata["edits"][name] = {
                    "path": edit.path,
                    "restored": hashlib.sha256(edit.restored).hexdigest(),
                    "diff": hashlib.sha256(edit.preview.encode()).hexdigest(),
                    "lines": sum(
                        line.startswith(("+", "-")) for line in edit.preview.splitlines()[2:]
                    ),
                }
        yield suite, roots, metadata


def client(mode, exe, root, folder, seed):
    # Use the same pinned interpreter setup as the first Django run.
    c = db.Backend(exe, root, folder, seed=seed)
    c.cmd[-3:] = [str(WORKER), mode, str(root), str(folder)]
    return c


def call(mode, exe, root, folder, seed, *, verbose=False):
    c = client(mode, exe, root, folder, seed)
    with TemporaryDirectory() as temp:
        c.env.update({"TMPDIR": temp, "HOME": temp})
        try:
            r = subprocess.run(
                c.cmd,
                env=c.env,
                cwd=temp,
                capture_output=True,
                errors="replace",
                text=True,
                timeout=300,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return {"failure": "timeout"}
    messages = [k for k in r.stdout.splitlines() if k.startswith("RECORD ")]
    if verbose:
        print(r.stderr[-1050:], flush=True)
    if r.returncode or len(messages) != 1:
        if not verbose:
            print(r.stderr[-300:], flush=True)
        reason = r.stderr.strip().splitlines()
        code = reason[-1].split(":", 1)[0] if reason else ""
        return {"failure": code if code.isidentifier() else f"exit:{r.returncode}"}
    return json.loads(messages[0][7:])


def preflight(folder, exe):
    with TemporaryDirectory() as dest:
        bench = Path(dest)
        d.unpack(folder, bench)
        for hi in (CONTROL, TARGET):
            with work(folder, hi) as (suite, roots, meta):
                print("Interval", hi, "edits", meta["edits"])
                # Verify the harness on the reference code, before scoring any candidates.
                record = call("tests", exe, roots["new"], suite, 4100, verbose=True)
                if "failure" in record:
                    raise ValueError("Reference environment failed to execute the suite")
                print(hi, len(record["seen"]), len(meta["changed"]), flush=True)
                if hi == TARGET:
                    record = call("shapes", exe, roots["new"], bench, 4100, verbose=True)
                    if "failure" in record:
                        raise ValueError("Shape checks unavailable")
                    print("Shape checks", len(record))
                    for name, root in roots.items():
                        with client("dates", exe, root, bench, 4100) as worker:
                            if worker.ask("load", METHOD) != METHOD:
                                raise ValueError(f"Cannot create benchmark on {name}")
                            print("Ready", name, worker.info, flush=True)
