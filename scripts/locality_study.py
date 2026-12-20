"""Audit every necessary stage against measured hard job hits and easy local misses."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter, defaultdict
from dataclasses import asdict
from fractions import Fraction
from pathlib import Path

import question_study as questions
from deadline_reference import Reference

from kernsight import balance, deadlines, locality


def rowmask(row, arm, limits, signed):
    """Use rational cross-products only. A negative mask is a job failure."""
    values = row.elapsed[arm]

    def inside(t, ceiling):
        num, den = ceiling.as_integer_ratio()
        return 15000 * den * t <= (15000 - signed) * num

    if (
        not row.valid[arm]
        or sum(values) * 10000 >= (8000 - signed) * sum(row.elapsed[0])
        or not inside(sum(values), sum(limits))
    ):
        return -1
    return sum(1 << j for j, x in enumerate(values) if inside(x, limits[j]))


def inspect_panel(plan, rows, guard, k, bp, *, expected):
    panel = deadlines.Panel(plan, rows, guard)
    ref = Reference(plan, rows, guard)
    if ref.check(k, bp) != expected or panel.complete(k, bp) != expected:
        raise ValueError("Disagreement at a requested bound")
    bound = locality.screen(panel, k, k, bp)
    data = {}
    pair = plan.rule.default
    for single in bound.singles:
        arm = single.arm
        fields = [
            (rowmask(r, arm, plan.limits, bp), rowmask(r, arm, plan.limits, -bp)) for r in rows
        ]
        data[arm] = fields
        counts = tuple(
            sum(a >= 0 and not b & (1 << j) for a, b in fields) for j in range(ref.width)
        )
        if counts != single.late or sum(a >= 0 for a, b in fields) != single.job_hits:
            raise ArithmeticError("Different local or overall timing votes")
    active = sum(x.active for x in bound.singles)
    simple = all(x.possible.bit_count() <= 1 for x in bound.singles)
    enough = bound.threshold
    hard, cap = balance.corners(bp)
    baseline = Fraction(sum(plan.limits)) * 2 / 3
    numerical = fixed = joint = 0
    for j, row in enumerate(rows):
        a, b = data
        i, x, y, w = (sum(row.elapsed[z]) for z in (0, a, b, pair))
        H = 2 * max(x, y) - i
        numerical += H * (1 - hard) < baseline * cap * (1 - 2 * hard)
        fixed += H < (1 - 2 * hard) * i and H <= 2 * cap * baseline - i
        joint += all(data[z][j][0] >= 0 for z in (a, b))
        if H != w + (x + y - i - w) + abs(x - y):
            raise ArithmeticError("Bad residual")
    if not joint <= fixed <= numerical or (active == 2 and joint < enough):
        raise ArithmeticError("Disagreement on simultaneous job hits")
    if expected and bound.misplaced:
        raise ArithmeticError("Approved rule lost a required local witness")
    events = []
    if expected:
        # Check every neighboring pair of choices and all recommendations after
        # setting the irrelevant bits to protected. Work from the direct masks.
        need = 0
        for j in ref.masks:
            lifted = j | (ref.maximum ^ bound.possible)
            a = ref.choices[j]
            b = ref.choices[lifted]
            if (a == pair) != (b == pair) or not ref.clean[b] or min(ref.facts(b, j, bp)) < k:
                raise ArithmeticError("Reduced rule is invalid")
            if active <= 1 and a != b:
                raise ArithmeticError("Reduction changed a forced action")
            if a == pair:
                continue
            for i in range(ref.width):
                bit = 1 << i
                if bit & j or ref.choices[j | bit] != pair:
                    continue
                need |= bit
                together = sum(x >= 0 and x & j == j and y & bit == 0 for x, y in data[a])
                if together < enough:
                    raise ArithmeticError("Insufficient joint evidence on a boundary edge")
                events.append(together)
        if need != bound.required or bound.excluded:
            raise ArithmeticError("Wrong set of relevant statuses")
        if numerical < enough and simple and need.bit_count() > 1:
            raise ArithmeticError("One-switch theorem violated")
    return {
        "n": len(rows),
        "k": k,
        "screen": asdict(bound),
        "numerical": numerical,
        "fixed": fixed,
        "joint": joint,
        "active": active,
        "local": simple,
        "edges": len(events),
        "minimum": min(events, default=None),
    }


def inspect(source, case):
    old = questions.audit(source, case)
    record = {"previous": old}
    if case.active:
        p = deadlines.plan(case.rows[:3], case.target, case.rank)
        if p is not None and p.rule.default.bit_count() == 2:
            n, k = p.design.n, p.design.k
            rows = [row.restrict(p.arms) for row in case.fresh(n)]
            k2 = len(case.held) // 2 + 1
            panel = deadlines.Panel(p, rows, case.guard)
            level = panel.level(k)
            if (level > 0) != old["complete"]:
                raise ValueError("Changed initial decision")
            record.update(pair=p.rule.default, radius=level - 1, anchor=panel.anchor(k), audit={})
            for bp in sorted({0, level - 1, 500}):
                if bp < 0 or (bp and bp >= level):
                    continue
                item = {"decision": inspect_panel(p, rows, case.guard, k, bp, expected=level > 0)}
                if level > 0:
                    held = Reference(p, case.held, case.guard).check(k2, bp)
                    if (bp == 0 and held != old["supported"]) or item["decision"]["screen"][
                        "required"
                    ] != old["mask"]:
                        raise ValueError("Changed needs or later support")
                    if held:
                        item["held"] = inspect_panel(
                            p, case.held, case.guard, k2, bp, expected=True
                        )
                record["audit"][str(bp)] = item
    return {**old, "record": record}


def stats(items):
    measures = Counter()
    for x in items:
        t = x["screen"]
        q = t["threshold"]
        need = t["required"].bit_count()
        upper = t["possible"].bit_count()
        measures.update(
            panels=1,
            constant=int(not need),
            switch=int(need == 1),
            multiple=int(need > 1),
            none_active=int(not x["active"]),
            one_active=int(x["active"] == 1),
            both_active=int(x["active"] == 2),
            local=int(x["local"]),
            weak_exclusion=int(x["numerical"] < q),
            fixed_exclusion=int(x["fixed"] < q),
            combined=int(x["numerical"] < q and x["local"]),
            direct=int(upper <= 1),
            exact=int(t["required"] == t["possible"]),
            too_few=int(bool(t["excluded"])),
            wrong_arm=int(bool(t["misplaced"])),
            edges=x["edges"],
            tight=int(x["minimum"] == q),
        )
    return dict(measures)


def summarize(cases):
    issued = [x for x in cases if x["previous"]["complete"]]
    pairs = [x for x in cases if "pair" in x]
    info = {
        "settings": len(cases),
        "issued": len(issued),
        "supported": sum(x["previous"]["supported"] for x in cases),
        "proposals": len(pairs),
    }
    bad = [x for x in pairs if not x["previous"]["complete"]]
    for name, sub in (("failed", bad), ("failed_after_anchor", [x for x in bad if x["anchor"]])):
        info[name] = stats([x["audit"]["0"]["decision"] for x in sub])
    for scope in ("nominal", "five", "endpoint"):
        decisions = []
        held = []
        confirmed = []
        for x in pairs:
            if x["radius"] < 0:
                continue
            key = {"nominal": "0", "five": "500", "endpoint": str(x["radius"])}[scope]
            if key not in x["audit"]:
                continue
            r = x["audit"][key]
            decisions.append(r["decision"])
            if "held" in r:
                confirmed.append(r["decision"])
                held.append(r["held"])
        info[scope] = {
            k: stats(v)
            for k, v in (("issued", decisions), ("supported", confirmed), ("held", held))
        }
    return info


def run(root, out, verify):
    cases = []
    groups = defaultdict(list)
    with gzip.open(root / "questions/cases.jsonl.gz", "rt") as f:
        for old, r in zip(map(json.loads, f), questions.roster(root, inspect), strict=True):
            item = r["record"]
            if old != item["previous"]:
                raise ValueError("Different question archive")
            groups[old["series"]].append(item)
            cases.append(item)
    summary = {
        "overall": summarize(cases),
        "series": {g: summarize(items) for g, items in groups.items()},
    }
    print(json.dumps(summary["overall"]["nominal"]["issued"]), flush=True)
    dest = out / "study.json"
    target = out / "cases.jsonl.gz"
    raw = "".join(
        json.dumps(x, separators=(",", ":"), sort_keys=True) + "\n" for x in cases
    ).encode()
    if verify:
        if json.loads(dest.read_bytes()) != summary or gzip.decompress(target.read_bytes()) != raw:
            raise ValueError("Different locality diagnostics")
    else:
        out.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(summary, sort_keys=True, indent=2) + "\n")
        target.write_bytes(gzip.compress(raw, mtime=0))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("results"))
    parser.add_argument("--out", type=Path, default=Path("runs/locality"))
    parser.add_argument("--verify", action="store_true")
    options = parser.parse_args()
    run(options.root, options.out, options.verify)
