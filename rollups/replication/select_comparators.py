"""Choose unflagged alternatives for the 31 prespecified task contrasts."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from select_cases import select

from records import ARCHIVE, ROOT, Reader, check
from score import write


def choose(members, excluded, b, neutral):
    candidates = [i for i in neutral if i not in excluded]
    if not candidates:
        return None
    return min(
        candidates,
        key=lambda i: (
            members[i].tier != members[b].tier,
            abs(members[i].churn - members[b].churn),
            i,
        ),
    )


def inventory(archive):
    reader = Reader(archive)
    for e in reader.cohort():
        line = select(e)
        if line is None:
            continue
        ids = [m.number for m in e.meta]
        a, b = ids.index(line["best"]), ids.index(line["other"])
        k = line["cell"]
        neutral = [i for i in range(len(ids)) if not e.observed(i, k).relevant and i not in (a, b)]
        by_tier = [i for i in neutral if e.meta[i].tier == e.meta[b].tier]
        c = choose(e.meta, {a, b}, b, neutral)
        m = e.meta[b]
        out = dict(
            event=e.pr,
            cell=k,
            best=ids[a],
            other=ids[b],
            tier_b=m.tier,
            churn_b=m.churn,
            diffstat_b=int(m.same_diffstat),
            candidates=len(neutral),
            same_tier_candidates=len(by_tier),
            reason="no_unflagged_alternative" if c is None else "selected",
            comparator="",
            tier_c="",
            churn_c="",
            diffstat_c="",
            roster_c="",
            same_tier="",
            c="",
            sha_c="",
        )
        if c is not None:
            obs = e.observed(c, k)
            check(c not in (a, b) and not obs.relevant and obs.a == line["p"], "selection")
            other = e.meta[c]
            sha = reader.variants[e.pr, other.number]["version"]
            out.update(
                comparator=other.number,
                tier_c=other.tier,
                churn_c=other.churn,
                diffstat_c=int(other.same_diffstat),
                roster_c=c + 1,
                same_tier=int(other.tier == m.tier),
                c=obs.b,
                sha_c=sha,
            )
        yield out


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive", type=Path, default=ARCHIVE)
    p.add_argument("--output", type=Path, default=ROOT / "replication/comparators.csv")
    args = p.parse_args()
    data = list(inventory(args.archive))
    print(Counter((r["reason"], r["same_tier"]) for r in data))
    write(args.output, data)
