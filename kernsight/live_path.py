"""Pure patch generator for the 614f539 historical installation.

On Linux with a fixed project root, V validates the whole suffix below
that root. Fallback lookup is still provided by the installed release.
"""

from __future__ import annotations

import hashlib

from . import refresh

LOOP = refresh.SEARCH + "            if conftestpath.is_file():\n"
PLAN = """
        @lru_cache(maxsize=256)
        def candidates(directory, cutoff):
            result = []
            for parent in reversed((directory, *directory.parents)):
                if cutoff and parent in cutoff.parents:
                    continue
                filename = parent / "conftest.py"
                result.append((filename, str(filename)))
            return tuple(result)

        self._candidate_names = candidates
"""
PROBE = """        for conftestpath, native in self._candidate_names(directory, self._confcutdir):
            try:
                regular = stat.S_ISREG(os.stat(native).st_mode)
            except (FileNotFoundError, NotADirectoryError):
                continue
            except (OSError, ValueError):
                regular = conftestpath.is_file()
            if regular:
"""
PREFIXES = """
        @lru_cache(maxsize=256)
        def prefix_names(filename, root):
            if (os.name != "posix" or root.anchor != "/"
                    or ".." in filename.parts or not filename.is_absolute()
                    or root == filename or root not in filename.parents):
                return ()
            try:
                if root.resolve() != root:
                    return ()
            except (RuntimeError, OSError, ValueError):
                return ()
            path = root
            names = []
            for item in filename.relative_to(root).parts:
                path = path / item
                names.append(str(path))
            return tuple(names)

        self._prefix_names = prefix_names
"""
VALIDATE = """        # No directory below the fixed canonical root is assumed stable.
        names = self._prefix_names(conftestpath, rootpath)
        ordinary = bool(names)
        for native in names:
            try:
                if stat.S_ISLNK(os.lstat(native).st_mode):
                    ordinary = False
                    break
            except (OSError, ValueError):
                ordinary = False
                break
        key = conftestpath if ordinary else conftestpath.resolve()

        loaded = self._conftestpath2mod.get(key)
        if loaded is not None:
            return loaded
"""
IMPORTS = (
    refresh.RESOLVE
    + """
        with contextlib.suppress(KeyError):
            return self._conftestpath2mod[key]
"""
)


def propose(data: bytes, edits: str) -> bytes:
    """Apply neither unrelated edits nor patches to unrecognized sources."""
    if edits not in ("P", "V", "PV"):
        raise ValueError("Expected P, V or PV")
    if hashlib.sha256(data).hexdigest() != refresh.PIN:
        raise ValueError("Unknown pytest revision")
    text = data.decode("utf8")
    checked = ("import os\n", refresh.INIT, LOOP, IMPORTS)
    if any(text.count(fragment) != 1 for fragment in checked):
        raise ValueError("Expected a unique installation anchor")
    text = text.replace("import os\n", "import os\nimport stat\n", 1)
    init = refresh.INIT
    if "P" in edits:
        init += PLAN
        text = text.replace(LOOP, PROBE)
    if "V" in edits:
        init += PREFIXES
        text = text.replace(IMPORTS, VALIDATE)
    text = text.replace(refresh.INIT, init)
    compile(text, "_pytest/config/__init__.py", "exec", dont_inherit=True)
    return text.encode("utf8")
