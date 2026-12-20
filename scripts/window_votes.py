"""Consecutive assessment windows and exact clustering checks within fixed panels."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from fractions import Fraction
from pathlib import Path

import redraw_study as prior

from kernsight import vote_order as order

METHODS = ("uniform", "sequential", "circular")


def records(root, source):
    path = root / "redraw" / (source + ".jsonl.gz")
    subject = source == "physical"
    fn, tag = (prior.image_tables, "complete") if subject else (prior.schedule_tables, "statement")
    with gzip.open(path, "rt") as f:
        for raw, (index, mask, panels) in zip(f, fn(root), strict=True):
            recorded = json.loads(raw)
            if (index, mask) != (recorded["index"], recorded["arm"]):
                raise ValueError("Mismatched proposal")
            if not mask:
                continue
            n, k = recorded["n"], recorded["k"]
            for name, b in panels[tag].items():
                if subject and name != "rule":
                    continue
                prev = recorded[tag]["subset"]
                sel = prev["marginal"][name]
                grouped = b.ways(n, k)
                if (
                    sel["supported"] != b.supported
                    or sel["minimum"] != b.minimum
                    or sel["vetoes"] != b.veto.bit_count()
                    or grouped != (sel["passing"], prev["total"])
                ):
                    raise ValueError("Panel or sampled denominator changed")
                j, r, p = order.few_runs(b)
                yield {
                    "source": source,
                    "index": index,
                    "period": name,
                    "mask": mask,
                    "size": b.size,
                    "n": n,
                    "k": k,
                    "fewest": b.minimum,
                    "column": j,
                    "vetoes": b.veto.bit_count(),
                    "majority": b.majority,
                    "supported": b.supported,
                    "runs": r,
                    "p": [p.numerator, p.denominator],
                    "uniform": list(grouped),
                    "sequential": list(order.windows(b, n, k)),
                    "circular": list(order.windows(b, n, k, circular=True)),
                }


def summarize(rows):
    outcome = {}
    for mode in METHODS:
        total = Counter()
        for row in rows:
            chance = Fraction(*row[mode])
            supported = row["supported"]
            timing = row["majority"]
            total.update(
                passing=chance,
                supported=chance * supported,
                failed_timing=chance * (not timing),
                missed_veto=chance * (not supported and timing),
                above=int(not timing and chance > Fraction(1, 20)),
            )
        outcome[mode] = prior.rounded(total)
    return {
        "panels": len(rows),
        "variable": sum(0 < r["fewest"] < r["size"] for r in rows),
        "rejected": sum(r["reject"] for r in rows),
        "no_majority": sum(not r["majority"] for r in rows),
        "unsupported": sum(not r["supported"] for r in rows),
        **outcome,
    }


def study(root):
    rows = [*records(root, "physical"), *records(root, "schedule")]
    if len(rows) != 4697 or len({(r["source"], r["period"], r["index"]) for r in rows}) != 4697:
        raise ValueError("Wrong number or identities of test panels")
    corrected = order.holm([Fraction(*r["p"]) for r in rows])
    for r, q in zip(rows, corrected, strict=True):
        r.update(adjusted=[q.numerator, q.denominator], reject=q <= Fraction(1, 20))
    images = [r for r in rows if r["source"] == "physical"]
    database = [r for r in rows if r["source"] == "schedule"]
    for group, per_case in ((images, 1), (database, 8)):
        if set(Counter(r["index"] for r in group).values()) != {per_case}:
            raise ValueError("Missing member of prescribed family")
    summary = {
        "images": summarize(images),
        "example": next(r for r in images if r["index"] == 27),
        "database": summarize(database),
        "database_positions": len({r["index"] for r in database if r["reject"]}),
        "periods": {
            p: summarize([r for r in database if r["period"] == p])
            for p in prior.schedule_trial.PERIODS
        },
    }
    if summary["images"]["uniform"]["above"] or summary["database"]["uniform"]["above"]:
        raise ArithmeticError("Impossible finite-sample majority result")
    return summary, rows


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("results"))
    cli.add_argument("--out", type=Path, default=Path("runs/window-votes"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    doc, rows = study(args.root)
    path, detail = args.out / "study.json", args.out / "counts.jsonl.gz"
    if args.verify:
        with gzip.open(detail, "rt") as f:
            if doc != json.loads(path.read_text()) or rows != [json.loads(line) for line in f]:
                raise ValueError("Different ordering diagnostic")
    else:
        args.out.mkdir(parents=True, exist_ok=True)
        text = "".join(json.dumps(r, allow_nan=False) + "\n" for r in rows)
        with detail.open("xb") as handle:
            handle.write(gzip.compress(text.encode(), mtime=0))
        with path.open("x") as f:
            json.dump(doc, f, allow_nan=False, indent=2)
            f.write("\n")
    for key in ("images", "database"):
        item = doc[key]
        print(key, item["panels"], item["variable"], item["rejected"])
        for method in METHODS:
            print(method, item[method])


if __name__ == "__main__":
    main()
