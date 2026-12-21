"""Pack the two complete cohorts for a local walk through the summary stopping rule."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from display import summaries
from records import DIMS, ROOT, Reader, check, rows


def panel(e, keys, table, cost, window, gain):
    entries = []
    hidden = {}
    for i in e.orders()["path"]:
        pr = e.meta[i].number
        header, info = table[pr]
        entries.append(
            {
                "pr": pr,
                "counts": header,
                "source": pr if info["site"] == "member" else e.pr,
                "comment": info["comment"],
                "version": info["version"],
            }
        )
        hidden[pr] = [k for k in keys if e.observed(i, k).hit()]
    target = []
    for k in keys:
        row = e.cells[k]
        check(row["category"] in ("primary", "secondary"), "category")
        target.append([k, int(row["category"] == "secondary"), *(row[d] for d in DIMS)])
    known = set().union(*hidden.values())
    check(
        len(keys) == int(cost["flags"])
        and len(known) == int(cost["attainable"])
        and len(table) == len(entries) == int(cost["rows"])
        and window == cost["window"],
        "certificate join",
    )
    return dict(
        pr=e.pr,
        date=e.row["merged"][:10],
        window=window,
        base=e.row["base"],
        version=e.row["version"],
        rows=entries,
        keys=target,
        answers=dict(
            hits=hidden,
            sign_min=int(gain["sign_min"]),
            exact_min=int(gain["exact_min"]),
            **{k: int(cost[k]) for k in ("minimum", "one_untrusted", "shown", "capacity")},
        ),
    )


def dataset(root=ROOT):
    costs = {int(r["event"]): r for r in rows(root / "results/certificate_costs.csv")}
    bounds = {int(r["event"]): r for r in rows(root / "results/gain_panels.csv")}
    output = []
    for window, folder in (("main", root), ("later", root / "later")):
        reader = Reader(folder / "archive")
        table = summaries(reader, window, root / "context")
        for e in reader.cohort():
            keys = e.flags()
            if keys and len(e.common(keys)) == len(keys):
                output.append(panel(e, keys, table[e.pr], costs.pop(e.pr), window, bounds.pop(e.pr)))
    check(
        not bounds and not costs and len(output) == 79 and sum(len(x["rows"]) for x in output) == 881,
        "coverage",
    )
    return output


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=ROOT / "attention.html")
    path = p.parse_args().output
    raw = Path(__file__).with_name("attention.html.in").read_text(encoding="utf8")
    check(raw.count("__DATA__") == 1, "template slot")
    data = json.dumps(dataset(), separators=(",", ":"), ensure_ascii=True).replace("<", r"\u003c")
    path.write_text(raw.replace("__DATA__", data), encoding="utf8", newline="\n")
    print(path.name, path.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
