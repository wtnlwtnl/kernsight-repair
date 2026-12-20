"""Two narrowly scoped lookup edits for the historical pytest 9478 study.

The patch generator is pure. It returns source bytes and never changes an
installed package. K assumes unchanging directory topology on POSIX.
"""

from __future__ import annotations

import hashlib

PIN = "3b39bc2365a06a102e0ce27c5d8774b7004b131ac13e8232673518832c5e7afc"
INIT = "        self._noconftest = False\n"
SEARCH = """        for parent in reversed((directory, *directory.parents)):
            if self._confcutdir and parent in self._confcutdir.parents:
                continue
            conftestpath = parent / "conftest.py"
"""
LOOP = """        for conftestpath in self._candidate_paths(directory, self._confcutdir):
"""
LEXICAL = """
        @lru_cache(maxsize=256)
        def candidate_paths(directory, cutoff):
            return tuple(
                parent / "conftest.py"
                for parent in reversed((directory, *directory.parents))
                if not cutoff or parent not in cutoff.parents
            )

        self._candidate_paths = candidate_paths
"""
KEYS = """
        # Only cache ordinary files under fixed directory topology.
        @lru_cache(maxsize=256)
        def ordinary_key(item: Path) -> Path:
            return item.resolve()

        self._ordinary_key = ordinary_key
"""
RESOLVE = "        key = conftestpath.resolve()\n"
GUARDED = """        if conftestpath.is_absolute() and not conftestpath.is_symlink():
            key = self._ordinary_key(conftestpath)
        else:
            key = conftestpath.resolve()
"""


def propose(data: bytes, edits: str) -> bytes:
    """Build L, K or LK on the known installed version. Refuse unmatched sources."""
    if edits not in ("L", "K", "LK"):
        raise ValueError("Expected L, K or LK")
    if hashlib.sha256(data).hexdigest() != PIN:
        raise ValueError("Unrecognized compatibility target for pytest 9478")
    text = data.decode("utf8")
    if not all(text.count(k) == 1 for k in (INIT, SEARCH, RESOLVE)):
        raise ValueError("Expected a single occurrence of each edit site")
    inserts = INIT
    if "L" in edits:
        inserts += LEXICAL
        text = text.replace(SEARCH, LOOP)
    if "K" in edits:
        inserts += KEYS
        text = text.replace(RESOLVE, GUARDED)
    source = text.replace(INIT, inserts)
    compile(source, "_pytest/config/__init__.py", "exec", dont_inherit=True)
    return source.encode("utf8")
