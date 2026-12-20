"""Unmodified mutation checks followed by a second, isolated sequence."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import refresh_child


def alias_test():
    from _pytest.config import PytestPluginManager

    root = Path.cwd() / "second"
    root.mkdir()
    m = PytestPluginManager()
    m._confcutdir = root

    def add(folder, marker):
        folder.mkdir(exist_ok=True, parents=True)
        name = folder / "conftest.py"
        name.write_text(f"marker = {marker}\n")
        return name

    def call(path):
        return m._getconftestmodules(path, "prepend", root)

    def marks(path):
        return [module.marker for module in call(path)]

    add(root, 0)
    left = root / "left"
    right = root / "right"
    src = add(left, 1)
    right.mkdir()
    os.link(src, right / "conftest.py")
    first = call(left)[-1]
    second = call(right)[-1]
    alias = root / "alias"
    alias.symlink_to(left, target_is_directory=True)

    def identity(path):
        mod = call(path)[-1]
        return 1 if mod is first else 2 if mod is second else -1

    observed = {"distinct": first is not second, "left": identity(alias)}
    alias.unlink()
    alias.symlink_to(right, target_is_directory=True)
    observed["right"] = identity(alias)
    observed["relative"] = identity(alias.relative_to(Path.cwd()))

    # A lexical parent after a link must not be normalized prematurely.
    branch = root / "branch"
    add(branch, 5)
    (branch / "sub").mkdir()
    jump = root / "jump"
    jump.symlink_to(branch / "sub", target_is_directory=True)
    observed["traversal"] = marks(jump / "..")
    variable = root / "object"
    variable.touch()
    observed["file"] = marks(variable)
    variable.unlink()
    config = add(variable, 9)
    observed["directory"] = marks(variable)
    config.unlink()
    variable.rmdir()
    variable.touch()
    observed["file_again"] = marks(variable)

    extra = root / "extra"
    extra.mkdir()
    leaf = extra / "conftest.py"
    target = root / "helpers" / "conftest.py"
    leaf.symlink_to(target)
    observed["broken"] = marks(extra)
    add(target.parent, 7)
    observed["recovered"] = marks(extra)
    m._confcutdir = extra
    observed["cut"] = marks(extra)
    m._confcutdir = root
    observed["full"] = marks(extra)
    return observed


if __name__ == "__main__":
    import _pytest

    if Path(sys.argv[1]).resolve() not in Path(_pytest.__file__).resolve().parents:
        raise ValueError("Wrong pytest overlay")
    result = refresh_child.probe()
    result["extra"] = alias_test()
    Path(os.environ["LOOKUP_REPORT"]).write_text(json.dumps(result) + "\n")
