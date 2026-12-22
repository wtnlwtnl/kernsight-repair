"""Build a portable offline inspector of the complete x86-64 panels.

All service hits are computed from the archived counts. The template then
applies optional magnitude floors using exact, safe integer arithmetic.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

import cycles
from earlier import archive
from records import ARM, DIMS, ROOT, Reader, check, rows


def pack_obs(v, z):
    return [v.b, int(v.relevant), z.b if z else None, int(z.hit()) if z else None]


def dataset(root=ROOT):
    reader = Reader(root / "archive")
    meta, cyc = cycles.load(root / "cycles")
    _, sources, previous = archive(reader, root / "tries")
    notes = defaultdict(list)
    modes = {
        int(r["comment"]): r["directive"]
        for r in rows(root / "context/chronology.csv")
        if r["window"] == "main"
    }
    for r in rows(root / "tries/reports.csv"):
        cid = int(r["comment"])
        notes[int(r["event"]), int(r["member"])].append(
            dict(comment=cid, created=r["created"], heading=r["overall"], mode=modes[cid])
        )
    for items in notes.values():
        items.sort(key=lambda r: (r["created"], r["comment"]))
    data = []
    seen = set()
    checks = Counter()

    def reviewed(n, m, keys):
        source = sources.get((n, m))
        if not source:
            return None
        values = previous[n, m]
        check(set(values) <= set(keys), "review event support")
        check(all(0 < v.a < 2**53 and 0 < v.b < 2**53 for v in values.values()), "prior magnitude")
        return dict(
            comment=int(source["comment"]),
            heading=source["overall"],
            mode=modes[int(source["comment"])],
            base=source["reference"],
            sha=source["version"],
            values={k: [v.a, v.b, int(v.relevant)] for k, v in sorted(values.items())},
        )

    for e in reader.cohort():
        checks["all"] += 1
        keys = sorted(e.flags())
        if not keys:
            continue
        checks["flag"] += 1
        if e.common(keys) != tuple(keys):
            continue
        ids = [e.pr, *(v.number for v in e.meta)]
        for m in ids:
            record = reader.variants[e.pr, m]
            seen.add((e.pr, m))
            check(
                all(meta[e.pr, m][k] == record[k] for k in ("base", "version")),
                "counter versions",
            )
        members = [
            dict(
                id=m.number,
                prior=reviewed(e.pr, m.number, keys),
                reports=notes[e.pr, m.number],
                tier=m.tier,
                churn=m.churn,
                sha=reader.variants[e.pr, m.number]["version"],
            )
            for m in e.meta
        ]

        # Only a whole alert with common, observed counts in that target can enter.
        def signature(k, cells=e.cells):
            return tuple(cells[k][d] for d in DIMS if d != "target")

        other = e.common(e.flags(ARM))
        arm_alerts = {signature(h): h for h in other}
        check(len(arm_alerts) == len(other), "ambiguous other target")
        cells = []
        for key in keys:
            arm = None
            alt = arm_alerts.get(signature(key))
            if alt is not None:
                comps = [e.observed(j, alt) for j in range(len(e.meta))]
                check(all(0 < v.b < 2**53 for v in comps), "unrepresentable ARM count")
                arm = dict(id=alt, values=[[v.b, int(v.hit())] for v in comps])
            cell = e.cells[key]
            whole = e.whole[key]
            c_rows = [cyc[e.pr, m].get(key) for m in ids]
            live = all(x is not None and x.a == c_rows[0].a for x in c_rows)
            if not live:
                c_rows = [None] * len(ids)
            values = [whole, *(e.observed(i, key) for i in range(len(e.meta)))]
            # In JS both the signed difference and the comparison products
            # must be exact. The page uses BigInt for the products.
            check(
                all(0 < v.a < 2**53 and 0 < v.b < 2**53 for v in [*values, *c_rows] if v),
                "unrepresentable count",
            )
            cells.append(
                dict(
                    id=key,
                    **{k: cell[k] for k in DIMS},
                    category=cell["category"],
                    arm=arm,
                    p=whole.a,
                    z=c_rows[0].a if live else None,
                    v=[pack_obs(v, z) for v, z in zip(values, c_rows, strict=True)],
                )
            )
        data.append(
            dict(
                id=e.pr,
                merged=e.row["merged"][:10],
                base=e.row["base"],
                sha=e.row["version"],
                comment=e.row["comment"],
                members=members,
                cells=cells,
            )
        )
        checks["complete"] += 1
        checks["configs"] += len(cells)
    check(set(meta) == seen, "cycles panels")
    check(
        {int(r["event"]) for r in rows(root / "results/signals.csv") if r["domain"] == "exact"}
        == {e["id"] for e in data},
        "panel membership",
    )
    return dict(data=data, checks=dict(checks))


def make(target):
    template = Path(__file__).with_name("explorer.html.in").read_text(encoding="utf8")
    check(template.count("__DATA__") == 1, "missing template slot")
    block = json.dumps(dataset(), separators=(",", ":"), ensure_ascii=True).replace("<", r"\u003c")
    target.write_text(template.replace("__DATA__", block), encoding="utf8", newline="\n")
    print(target.name, target.stat().st_size, "bytes")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=ROOT / "explorer.html")
    make(p.parse_args().output)
