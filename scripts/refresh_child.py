"""Exercise live path lookups in an isolated, disposable historical checkout."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path


def probe():
    from _pytest.config import PytestPluginManager

    root = Path.cwd()
    mgr = PytestPluginManager()
    mgr._confcutdir = root

    def add(folder, marker):
        folder.mkdir(exist_ok=True, parents=True)
        file = folder / "conftest.py"
        with file.open("x") as f:
            f.write(f"sample = {marker}\n")
        return file

    def read(path):
        return [
            getattr(mod, "sample", None) for mod in mgr._getconftestmodules(path, "prepend", root)
        ]

    add(root, 1)
    middle = root / "middle"
    inner = middle / "inner"
    inner.mkdir(parents=True)
    file = inner / "test_leaf.py"
    file.touch()
    observed = {"empty_branch": read(file)}
    ancestor = add(middle, 2)
    observed["add_ancestor"] = read(file)
    leaf = add(inner, 3)
    observed["add_leaf"] = read(file)
    observed["inner_dir"] = read(inner)
    mgr._confcutdir = inner
    observed["cut"] = read(file)
    mgr._noconftest = True
    observed["disabled"] = read(file)
    mgr._noconftest = False
    mgr._confcutdir = root
    observed["restored"] = read(file)
    ancestor.unlink()
    observed["remove_ancestor"] = read(file)
    leaf.unlink()
    observed["remove_leaf"] = read(file)

    # Register the canonical targets separately before aliasing either one.
    left, right = add(root / "left", 10), add(root / "right", 20)
    observed["left"] = read(left.parent)
    observed["right"] = read(right.parent)
    leaf.symlink_to(left)
    observed["link_left"] = read(file)
    leaf.unlink()
    leaf.symlink_to(right)
    observed["link_right"] = read(file)
    leaf.unlink()
    observed["gone"] = read(file)
    add(inner, 3)
    observed["back"] = read(file)
    observed["relative"] = read(file.relative_to(root))

    # Retargeting a directory is outside the domain promised for K.
    d = root / "directory_link"
    d.symlink_to(left.parent, target_is_directory=True)
    outside = [read(d)]
    d.unlink()
    d.symlink_to(right.parent, target_is_directory=True)
    outside.append(read(d))

    capacity = []
    for number in range(260):
        folder = root / "wide" / f"sub{number:03}"
        add(folder, number + 100)
        capacity.append(read(folder))
    capacity.append(read(root / "wide" / "sub000"))
    observed["after_eviction"] = read(file)
    return {"live": observed, "capacity": capacity, "retarget_directory": outside}


if __name__ == "__main__":
    import _pytest

    if Path(sys.argv[1]).resolve() not in Path(_pytest.__file__).resolve().parents:
        raise ValueError("Wrong pytest overlay")
    Path(os.environ["LOOKUP_REPORT"]).write_text(json.dumps(probe()) + "\n")
