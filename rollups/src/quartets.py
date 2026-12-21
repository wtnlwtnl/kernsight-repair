"""Closed list of matched four-member source experiments and build orders."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from independent import first_increase
from records import ROOT, X86, check, rows


def gray(fastest):
    """All-present first. The first named member flips most often."""
    check(sorted(fastest) == list("ABCD"), "bad priority order")
    return [
        "".join("0" if (i ^ (i >> 1)) & (1 << fastest.index(c)) else "1" for c in "ABCD")
        for i in range(16)
    ]


@dataclass(frozen=True)
class Study:
    event: int
    series: Path
    members: tuple[int, ...]
    parent: str
    bundle: str
    suite: str
    keys: tuple[int, ...]
    order: list[str]
    files: int

    @property
    def main(self):
        return self.event == 162859


CASES = {
    162859: Study(
        162859,
        ROOT / "powerset",
        (162450, 162543, 162712, 162747),
        "923c95cdf5ba65cea505aa2ea829f578e1506ed8",
        "c999cef531ea9059e189e82fe0e82c5daf249bc9",
        "abbaa50fbaeb412a570119cdf56ca7f4d3463382",
        (14, 185, 295, 347, 525, 63, 70, 184, 345, 352, 524, 529, 533, 583),
        "1111 0111 0011 0001 0000 0010 0110 0100 0101 1101 1100 1000 1001 1011 1010 1110".split(),
        17,
    ),
    164224: Study(
        164224,
        ROOT / "controls/164224",
        (163425, 164074, 164089, 164150),
        "d64de46d0aab619b69efe68a99d43d11434b6924",
        "e9bbadf6824e65b3583c2dda3a0926ec76df9143",
        "a2e39e706a070740555a91ce795ae94e99cc927d",
        (59, 60, 321, 325),
        gray("BCAD"),
        11,
    ),
    166613: Study(
        166613,
        ROOT / "controls/166613",
        (165489, 166248, 166264, 166492),
        "b3d5b3ffa10b2a162f2a2b001378d46e32ec3980",
        "063219d04d8b3428506da3d8585c0221c07ca15b",
        "e32072d6fba69046f740046dff555827d4d5cdb3",
        (243, 244, 247, 248),
        gray("CADB"),
        26,
    ),
}

STUDY = CASES[int(os.getenv("KSR_ROLLUP", "162859"))]


def verify_menu(e, study):
    """Recreate each menu entry from the release without the build harness."""
    menu = list(rows(study.series / "menu.csv"))
    chosen = {int(r["cell"]): r for r in menu}
    check(len(chosen) == len(menu), "duplicate benchmark")
    up = set(e.flags())

    def order(k):
        return e.whole[k].a, k

    def signs(k):
        return "".join(
            "+" if x.hit() else "-" if x.hit(sign=-1) else "."
            for x in [e.observed(i, k) for i in range(4)]
        )

    # The first member per sign class in order of cost is the core.
    core = {}
    for k in sorted(up, key=order):
        core.setdefault(signs(k), k)
    protected = set()
    if study.main:
        candidates = sorted(
            (
                k
                for k, v in e.whole.items()
                if v.hit(sign=-1)
                and e.cells[k]["target"] == X86
                and e.cells[k]["frontend_threads"] == "1"
            ),
            key=order,
        )
        for i in range(4):
            protected.add(
                next(k for k in candidates if e.observed(i, k) and e.observed(i, k).hit(sign=-1))
            )
    check(chosen.keys() == up | protected, "wrong support")
    for k, r in chosen.items():
        expected = (
            "protect"
            if k in protected
            else "core"
            if not study.main or k in core.values()
            else "extended"
        )
        obs = e.whole[k]
        check(
            r["group"] == expected and all(r[key] == v for key, v in e.cells[k].items()), "menu scope"
        )
        check(
            (int(r["parent"]), int(r["bundle"]), r["signs"]) == (obs.a, obs.b, signs(k)),
            "source comparison",
        )
        check(
            int(r["max_unflagged_delta"]) == first_increase(obs.a, obs.barrier) - 1,
            "service threshold",
        )
        check(
            [int(r[j]) for j in "ABCD"] == [e.observed(i, k).b for i in range(4)], "member comparison"
        )


def verify_selection(reader):
    panels = []
    for e in reader.cohort():
        if len(e.meta) != 4 or not e.flags() or len(e.common(e.flags())) != len(e.flags()):
            continue
        panels.append(
            dict(
                event=e.pr,
                compiler_members=sum(m.tier == 0 for m in e.meta),
                d=len(e.flags()),
                included=int(all(m.tier == 0 for m in e.meta)),
            )
        )
        if panels[-1]["included"]:
            case = CASES[e.pr]
            verify_menu(e, case)
            check(
                set(case.keys) == set(e.flags())
                and case.members == tuple(v.number for v in e.meta)
                and (case.parent, case.bundle) == (e.row["base"], e.row["version"]),
                "wrong roster",
            )
    check(set(CASES) == {r["event"] for r in panels if r["included"]}, "selection")
    return panels


if __name__ == "__main__":
    from records import Reader

    for line in verify_selection(Reader()):
        print(line)
