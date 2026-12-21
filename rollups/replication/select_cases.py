"""Deterministic selection for new measurements. Only the original archive is read."""

from __future__ import annotations

import argparse
from pathlib import Path

from bounds import union_masks
from records import ARCHIVE, DIMS, PILOTS, ROOT, Reader, check
from score import write


def select(e):
    keys = e.flags()
    hits, unknown = e.bits(keys)
    if not keys or any(unknown):
        return
    best = max(range(len(hits)), key=lambda j: hits[j].bit_count())
    extra = union_masks(hits) & ~hits[best]
    if not extra:
        return
    loc = min(
        (i for i in range(len(keys)) if extra >> i & 1), key=lambda j: (e.whole[keys[j]].a, keys[j])
    )
    other = next(j for j, h in enumerate(hits) if h >> loc & 1)
    key = keys[loc]
    a = e.observed(best, key)
    b = e.observed(other, key)
    w = e.whole[key]
    check(w.hit() and b.hit() and not a.hit(), "selection")
    return dict(
        event=e.pr,
        extra=extra.bit_count(),
        cell=key,
        **{c: e.cells[key][c] for c in DIMS},
        best=e.meta[best].number,
        other=e.meta[other].number,
        p=w.a,
        w=w.b,
        a=a.b,
        b=b.b,
        budget=int(w.a <= 3000000000),
        motivated=int(e.pr in (PILOTS | {165151, 165760})),
    )


def inventory(archive):
    r = Reader(archive)
    for e in r.cohort():
        line = select(e)
        if line is None:
            continue
        yield dict(
            **line,
            sha_p=e.row["base"],
            sha_w=e.row["version"],
            sha_a=r.members[e.pr][line["best"]]["version"],
            sha_b=r.members[e.pr][line["other"]]["version"],
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive", type=Path, default=ARCHIVE)
    p.add_argument("--output", type=Path, default=ROOT / "replication/cases.csv")
    args = p.parse_args()
    rows = list(inventory(args.archive))
    print(len(rows), sum(r["budget"] for r in rows))
    write(args.output, rows)
