"""Hold every plan-pilot call fixed and restrict only the eligible action set."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path

import plan_study as prior

from kernsight import stage_pilot as sp

base, pp = prior.base, prior.pp


def score(c, table, old):
    if (
        old["index"] != c.spec["index"]
        or old["rank"] != list(c.rank)
        or old["eligible"] != c.active
    ):
        raise ValueError("Different opportunities")
    result = {k: v for k, v in old.items() if k in ("series", "index", "eligible", "rank")}
    methods = {}
    labels = [
        k for k in old["methods"] if k[:2] in ("p4", "p5") or k.startswith(("job/p4", "job/p5"))
    ]
    if not c.active:
        result["methods"] = {k: {"cost": 0} for k in labels}
        return result
    cache = {}
    for k, width in old["width"].items():
        rank = tuple(c.rank[:width])
        columns = prior.represent(c, table, rank)
        depth = 3 if width == 3 else int(k[-1])
        s = pp.design(rank, columns["plan"], depth)
        observed = prior.pilots(c.rows[:3], s)
        pred = pp.forecast(observed, s)
        for job in (False, True):
            key = ("job/" if job else "") + k
            before = old["methods"][key]
            full = sp._nominate(observed, c.target, rank, pred, job)
            if (full.rule.rule.default if full else None) != before.get("target"):
                raise ValueError("Different full proposal")
            limited = sp._nominate(observed, c.target, rank[:3], pred, job)
            if limited:
                p = limited.rule
                tag = p.rule, p.cost, job
                if tag not in cache:
                    cache[tag] = base.outcome(p, c, False)
                after = cache[tag]
            else:
                after = {"cost": sum(len(v.order) for v in observed)}
            top = sum(1 << i for i in rank[:3])
            if not before.get("target", 0) & ~top and before != after:
                raise ValueError("Removing lower candidates changed a top-three nomination")
            if before.get("target") == after.get("target") and before != after:
                raise ValueError("Different confirmation or deadline rule")
            methods[key] = after
    if set(methods) != set(labels):
        raise ValueError("Missing pilots")
    result["methods"] = methods
    return result


def summarize(rows):
    output = {}
    for key in rows[0][1]["methods"]:
        totals = Counter()
        diffs = defaultdict(lambda: {"gain": [], "loss": []})
        for full, limited in rows:
            common = "job/plan" if key.startswith("job/") else "plan"
            a = base.indicators(full, key)
            b = base.indicators(limited, key)
            c = base.indicators(full, common)
            changed = full["methods"][key].get("target") != limited["methods"][key].get("target")
            totals.update(b)
            totals.update(changed_target=changed, changed_to_success=changed and b["supported"])
            for name, l, r in (("full_vs_limited", a, b), ("limited_vs_three", b, c)):
                d = diffs[name]
                if l["supported"] != r["supported"]:
                    d["gain" if l["supported"] else "loss"].append(full["index"])
        output[key] = {"restricted": dict(totals), "pairs": dict(diffs)}
    return output


def run(root, out, verify):
    table = prior.vocabulary(prior.shapes.read(root, root / "plan-pilot")[0])
    with gzip.open(root / "plan-pilot/cases.jsonl.gz", "rt") as f:
        known = {(v["series"], v["index"]): v for v in map(json.loads, f)}
    grouped = defaultdict(list)
    for name, c in base.database_cases(root):
        full = known.pop((name, c.spec["index"]))
        limited = score(c, table[name], full)
        grouped[name].append((full, limited))
    if known or {k: len(v) for k, v in grouped.items()} != {k: base.SIZES[k] for k in base.WIDE}:
        raise ValueError("Missing jobs")
    result = {k: summarize(v) for k, v in grouped.items()}
    detail = b"".join(
        (json.dumps(r, separators=(",", ":"), sort_keys=True) + "\n").encode()
        for v in grouped.values()
        for _, r in v
    )
    report = out / "study.json"
    cases = out / "cases.jsonl.gz"
    if verify:
        if (
            json.loads(report.read_text()) != result
            or gzip.decompress(cases.read_bytes()) != detail
        ):
            raise ValueError("Changed restricted replay")
    else:
        out.mkdir(exist_ok=True, parents=True)
        with report.open("x") as f:
            json.dump(result, f, indent=2, sort_keys=True)
            f.write("\n")
        with cases.open("xb") as f:
            f.write(gzip.compress(detail, mtime=0))
    print("Checked", sum(len(v) for v in grouped.values()), "fixed pilot comparisons")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("results"))
    cli.add_argument("--out", type=Path, default=Path("runs/plan-choices"))
    cli.add_argument("--verify", action="store_true")
    arg = cli.parse_args()
    run(arg.root, arg.out, arg.verify)
