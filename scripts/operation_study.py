"""Exact evaluation of complete rollback rules on the public SQLite timing events."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from functools import lru_cache
from itertools import pairwise
from pathlib import Path

import operation_data as data

from kernsight import workload_rules as wr

DESCRIPTORS = ("anchor", "some_rule", "one_or_fixed", "fixed")


@lru_cache(maxsize=4096)
def compute(cells):
    pop = wr.Population(len(data.OPS), cells)
    outcome = pop.calculate()
    return list(pop.available()), outcome


def audit(events, d, profile):
    name = profile + str(d)
    rows = []
    w = data.N
    cap = wr.longest(d)
    pilot = w**3
    conditional = w**cap
    denominator = pilot * conditional
    totals = Counter()
    eligibility = Counter()
    peaks = {}
    for index, row in zip(events["draws" + str(d)], events[name], strict=True):
        cells = tuple(tuple(map(int, arr)) for arr in row)
        possible, counts = compute(cells)
        if any(a < b for a, b in pairwise(possible)):
            raise ValueError("Broken nesting of eligible policies")
        eligibility.update(dict(zip(DESCRIPTORS, possible, strict=True)))
        if counts.get("proposal", 0) > pilot:
            raise ValueError("Invalid selection probability")
        totals.update(counts)
        for key in ("anchor", *wr.METHODS):
            actual = counts.get(key + "_true", 0)
            issued = counts.get(key + "_issued", 0)
            allowed = {"fixed": 3, "switch": 2, "boundary": 1, "anchor": 0}[key]
            if actual and not possible[allowed]:
                raise ValueError("Supported assignment lacks population eligibility")
            if not 0 <= actual <= issued <= denominator or 20 * (issued - actual) > denominator:
                raise ValueError("Impossible probabilities")
            for tag, num in [
                ("overall", issued - actual),
                ("conditional", counts.get(key + "_maximum", 0)),
            ]:
                if key == "anchor" and tag == "conditional":
                    continue
                label = key + "_" + tag
                if label not in peaks or num > peaks[label][0]:
                    peaks[label] = [num, int(index)]
        rows.append([int(index), possible, counts])
    records = {
        "proposals": totals["proposal"] / pilot,
        "different": totals["changed"] / pilot,
        "answers": {
            key: {
                "issued": totals[key + "_issued"] / denominator,
                "true": totals[key + "_true"] / denominator,
                "false": (totals[key + "_issued"] - totals[key + "_true"]) / denominator,
            }
            for key in ("anchor", *wr.METHODS)
        },
        "paired": {
            key: totals[key] / denominator
            for key in ("gain", "loss", "pilot_gain", "pilot_loss", "one_gate", "other_rule")
        },
        "peaks": {
            k: {"p": v[0] / (denominator if k.endswith("overall") else conditional), "index": v[1]}
            for k, v in peaks.items()
        },
    }
    return {
        "n": len(rows),
        "eligible": dict(eligibility),
        "weights": {"pilot": pilot, "conditional": conditional, "joint": denominator},
        "expectation": records,
    }, rows


def analyze(root):
    _, events = data.read(root)
    doc = {}
    rows = {}
    for d in data.DIMS:
        for profile in data.PROFILES:
            key = profile + str(d)
            summary, records = audit(events, d, profile)
            doc[key] = summary
            rows[key] = records
            print(
                key,
                summary["n"],
                summary["eligible"],
                summary["expectation"]["answers"],
                flush=True,
            )
    return doc, rows


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("runs/operations"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    doc, rows = analyze(args.out)
    meta = args.out / "study.json"
    cases = args.out / "counts.json.gz"
    if args.verify:
        with gzip.open(cases, "rt") as f:
            if json.loads(meta.read_text()) != doc or json.load(f) != rows:
                raise ValueError("Changed exact probabilities")
    else:
        with cases.open("xb") as f:
            f.write(
                gzip.compress(
                    json.dumps(rows, separators=(",", ":"), allow_nan=False).encode(), mtime=0
                )
            )
        with meta.open("x") as f:
            json.dump(doc, f, indent=2, allow_nan=False)
            f.write("\n")


if __name__ == "__main__":
    main()
