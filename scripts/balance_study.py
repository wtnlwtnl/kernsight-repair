"""Check which confirmed two-edit rules have a genuine conjunctive trigger."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path

import question_study as questions

from kernsight import balance
from kernsight import deadlines as dd


def inspect(source, c):
    base = questions.audit(source, c)
    record = {"prior": base}
    if not base["complete"]:
        return base | record
    fixed = dd.plan(c.rows[:3], c.target, c.rank)
    n, k = fixed.design.n, fixed.design.k
    rows = [x.restrict(fixed.arms) for x in c.fresh(n)]
    assessment = c.held
    target = len(assessment) // 2 + 1
    panel = dd.Panel(fixed, rows, c.guard)
    held = dd.Panel(fixed, assessment, c.guard)
    level = panel.level(k)
    if level <= 0 or held.complete(target) != base["supported"] or 3 * k <= 2 * n:
        raise ValueError("Prior rule or denominator changed")
    r = fixed.rule
    pairs = balance.crossing_pairs(r)
    if (
        len(r.cases) > 2
        or bool(pairs) != (len(r.cases) == 2)
        or any(a == b for _, _, a, b in pairs)
    ):
        raise ArithmeticError("Violation of the two-thirds theorem")
    if pairs and base["confirm"]["loss"] < 1:
        raise ArithmeticError("A switch represented a conjunctive trigger")
    record.update(pairs=list(map(list, pairs)), radius=level - 1)
    if pairs:
        record["panels"] = {}

        def copy(blocks):
            return [
                {
                    "id": v.token,
                    "order": [z for z in v.order if z in fixed.arms],
                    "times": {a: list(v.elapsed[a]) for a in fixed.arms},
                    "valid": {a: v.valid[a] for a in fixed.arms},
                }
                for v in blocks
            ]

        record["data"] = {
            "series": source,
            "index": base["index"],
            "choices": base["choices"],
            "endpoint": level - 1,
            "k": k,
            "limits": list(fixed.limits),
            "guard": {a: c.guard[a] for a in fixed.arms if a},
            "confirm": copy(rows),
            "assess": copy(assessment),
        }
        for radius in sorted({0, level - 1, *([500] if level > 500 else [])}):
            if not panel.complete(k, radius):
                raise ValueError("Endpoint check failed")
            item = {"decision": balance.witnesses(fixed, rows, k, radius)}
            if held.complete(target, radius):
                item["held"] = balance.witnesses(fixed, assessment, target, radius)
            record["panels"][str(radius)] = item
    return base | record


def summarize(cases):
    issued = [r for r in cases if r["prior"]["complete"]]
    out = {
        "n": len(cases),
        "issued": len(issued),
        "supported": sum(r["prior"]["supported"] for r in issued),
    }
    for name, func in (
        ("cross", lambda r: bool(r["pairs"])),
        ("one_max_multi", lambda r: not r["pairs"] and r["prior"]["depth"] > 1),
    ):
        subset = [r for r in issued if func(r)]
        supported = [r for r in subset if r["prior"]["supported"]]
        out[name] = {
            "confirmed": len(subset),
            "unsupported": len(subset) - len(supported),
            "supported": len(supported),
            "best_switch_loss": sum(r["prior"]["joint"]["loss"] for r in supported),
        }
    if out["cross"]["supported"] + out["one_max_multi"]["supported"] != sum(
        r["prior"]["depth"] > 1 and r["prior"]["supported"] for r in issued
    ):
        raise ValueError("Lost a multi-stage decision")
    totals = {}
    for where in ("0", "500", "endpoint"):
        by = {}
        for side in ("decision", "held"):
            counts = Counter()
            for rec in issued:
                if not rec["pairs"]:
                    continue
                key = str(rec["radius"]) if where == "endpoint" else where
                item = rec["panels"].get(key, {}).get(side)
                if item is None:
                    continue
                v = item["counts"]
                counts["rules"] += 1
                counts["rows"] += item["n"]
                counts["with_five"] += int(v["five"] > 0)
                counts["with_four"] += int(v["four"] > 0)
                counts.update(v)
                counts["loss"] += rec["prior"]["confirm"]["loss"]
                for method, tests in item["substitutions"].items():
                    for mode, kept in tests.items():
                        counts[f"{method}_{mode}"] += kept
                        counts[f"below_{method}_{mode}"] += int(kept < 2 * item["k"] - item["n"])
            by[side] = dict(counts)
        totals[where] = by
    out["counts"] = totals
    return out


def run(root, out, verify):
    cases = []
    crossings = []
    grouped = defaultdict(list)
    with gzip.open(root / "questions/cases.jsonl.gz", "rt") as f:
        for old, row in zip(map(json.loads, f), questions.roster(root, inspect), strict=True):
            if old != row["prior"]:
                raise ValueError("A verdict from the switch test changed")
            item = {k: v for k, v in row.items() if k not in old}
            if "data" in item:
                crossings.append(item.pop("data"))
            grouped[old["series"]].append(item)
            cases.append(item)
    summary = {s: summarize(rows) for s, rows in grouped.items()}
    for s, v in summary.items():
        print(
            s,
            v["n"],
            v["issued"],
            v["supported"],
            [v[a]["supported"] for a in ("cross", "one_max_multi")],
            [v["counts"][k]["held"].get("rules", 0) for k in ("500", "endpoint")],
            flush=True,
        )
    path = out / "study.json"
    details = out / "cases.jsonl.gz"
    supplement = out / "crossings.jsonl.gz"
    records = "".join(
        json.dumps(x, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
        for x in crossings
    ).encode()
    raw = "".join(
        json.dumps(r, sort_keys=True, separators=(",", ":")) + "\n" for r in cases
    ).encode()
    if verify:
        if (
            json.loads(path.read_text()) != summary
            or gzip.decompress(details.read_bytes()) != raw
            or gzip.decompress(supplement.read_bytes()) != records
        ):
            raise ValueError("Changed crossing evidence")
    else:
        out.mkdir(parents=True, exist_ok=True)
        with path.open("x") as f:
            json.dump(summary, f, indent=2, allow_nan=False)
            f.write("\n")
        with details.open("xb") as f:
            f.write(gzip.compress(raw, mtime=0))
        with supplement.open("xb") as f:
            f.write(gzip.compress(records, mtime=0))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("results"))
    cli.add_argument("--out", type=Path, default=Path("results/balance"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    run(args.root, args.out, args.verify)
