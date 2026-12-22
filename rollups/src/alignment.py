"""Follow the four designated revisions on a fixed input rather than reselecting a winner."""

from __future__ import annotations

from collections import defaultdict
from fractions import Fraction
from itertools import product

import cycles
from records import ARM, DIMS, ROOT, X86, Reader, check, rows
from score import write
from transport import HERE, MARGINS

RESULTS = HERE / "results"
SETTINGS = ("original", "controlled")
STATS = ("median", "range")
TESTS = ("ba", "bp", "wp")


def index(path, *fields):
    out = {}
    for row in rows(path):
        key = tuple(row[f] for f in fields)
        check(key not in out, f"repeated entry in {path}: {key}")
        out[key] = row
    return out


def trial(point):
    return (point, point, point)


def contrast(values, stat="median", tests=TESTS):
    if not values:
        return None
    lower, upper = (0, 2) if stat == "range" else (1, 1)
    return min(Fraction(values[x][lower], values[y][upper]) - 1 for x, y in tests)


def clears(gap, bp):
    return None if gap is None else int(gap > 0 and 10000 * gap >= bp)


def read_counter(w, a, b):
    if any(obs is None for obs in (w, a, b)):
        return None, None
    check(w.a == a.a == b.a, "different parent count")
    data = dict(zip("pwab", map(trial, (w.a, w.b, a.b, b.b)), strict=True))
    return data, int(w.hit() and b.hit() and not a.hit())


def target_on_arm(e, cell):
    def key(k):
        return tuple(e.cells[k][d] for d in DIMS if d != "target")

    matches = [k for k in e.whole if e.cells[k]["target"] == ARM and key(k) == key(cell)]
    check(len(matches) <= 1, "ambiguous AArch64 target")
    return matches[0] if matches else None


def archive(e, choice, metadata, counts):
    k = int(choice["cell"])
    check(
        e.cells[k]["target"] == X86 and all(e.cells[k][d] == choice[d] for d in DIMS),
        "repetition input differs",
    )
    ids = [e.pr, int(choice["best"]), int(choice["other"])]
    roster = [m.number for m in e.meta]
    a, b = [roster.index(v) for v in ids[1:]]
    for role, ident in zip("wab", ids, strict=True):
        obs = metadata[e.pr, ident]
        check(
            obs["base"] == e.row["base"] == choice["sha_p"]
            and obs["version"] == choice["sha_" + role],
            "inconsistent counter identifiers",
        )
    x, selected = read_counter(e.whole[k], e.observed(a, k), e.observed(b, k))
    check(selected and all(x[v] == trial(int(choice[v])) for v in "pwab"), "different selection")
    h = target_on_arm(e, k)
    arm, hit = read_counter(e.whole.get(h), e.observed(a, h), e.observed(b, h))
    cyc, flagged = read_counter(*(counts[e.pr, ident].get(k) for ident in ids))
    return {"archive": x, "cycles": cyc, "arm": arm}, dict(
        arm_cell=h, arm_flag=hit, cycles_flag=flagged
    )


def local(choice, comp, tasks, setting):
    stages = {}
    for v in "pwabc" if comp["comparator"] else "pwab":
        r = tasks[choice["event"], setting, v]
        source = comp if v == "c" else choice
        check(r["sha"] == source["sha_" + v] and r["cell"] == choice["cell"], "different local task")
        stages[v] = tuple(int(r[x]) for x in ("low", "mid", "high"))
        check(0 < stages[v][0] <= stages[v][1] <= stages[v][2], "invalid interval")
    return stages


def observations():
    events = index(HERE / "cases.csv", "event")
    comps = index(HERE / "comparators.csv", "event")
    check(events.keys() == comps.keys(), "missing comparison decisions")
    tasks = index(RESULTS / "tasks.csv", "event", "condition", "role")
    extra = index(RESULTS / "comparator_tasks.csv", "event", "condition", "role")
    check(tasks.keys().isdisjoint(extra), "overlapping role assignments")
    tasks.update(extra)
    fields = ("event", "condition", "statistic", "margin_bp")
    pairs = index(RESULTS / "paired.csv", *fields)
    original = index(RESULTS / "comparisons.csv", *fields)
    meta, counters = cycles.load(ROOT / "cycles")
    for e in Reader().cohort():
        event = str(e.pr)
        if (event,) not in events:
            continue
        case = events.pop((event,))
        comp = comps[event,]
        check(all(comp[k] == case[k] for k in ("cell", "best", "other")), "selected pair changed")
        service, annotations = archive(e, case, meta, counters)
        data = {s: local(case, comp, tasks, s) for s in SETTINGS}
        for stat in STATS:
            gaps = {k: contrast(v) for k, v in service.items()}
            gaps.update({k: contrast(v, stat) for k, v in data.items()})
            gaps["bc"] = contrast(data["controlled"], stat, ("bc",)) if comp["comparator"] else None
            for bp in MARGINS:
                success = {name: clears(g, bp) for name, g in gaps.items()}
                for s in ("archive", *SETTINGS):
                    key = (event, s, "median" if s == "archive" else stat, str(bp))
                    prev = original[key]
                    check(
                        prev["cell"] == case["cell"] and int(prev["three"]) == success[s],
                        "inconsistent decision",
                    )
                    if s == "controlled" and comp["comparator"]:
                        check(int(pairs[key]["bc"]) == success["bc"], "comparator decision")
                yield dict(
                    **{k: case[k] for k in ("event", "cell", "benchmark", "best", "other")},
                    comparator=comp["comparator"],
                    statistic=stat,
                    margin_bp=bp,
                    **annotations,
                    **success,
                    repeat=success["archive"] * success["controlled"],
                    **{
                        k + "_bp": float(g * 10000) if g is not None else None
                        for k, g in gaps.items()
                    },
                )
    check(not events, "selection outside the archive")


def paired(obs, first, second):
    pairs = [r for r in obs if r[first] is not None and r[second] is not None]
    counts = {
        f"p{i}{j}": sum((r[first], r[second]) == (i, j) for r in pairs)
        for i, j in product((0, 1), repeat=2)
    }
    check(sum(counts.values()) == len(pairs), "non-binary comparison")
    both = [r for r in pairs if r[first] and r[second]]
    return dict(
        first=first,
        second=second,
        events=len(obs),
        paired=len(pairs),
        missing=len(obs) - len(pairs),
        **counts,
        names_both=len({r["benchmark"] for r in both}),
        intersection=" ".join(str(r["event"]) for r in both),
    )


def summaries(observations):
    groups = defaultdict(list)
    for r in observations:
        groups[r["statistic"], r["margin_bp"]].append(r)
    for (stat, bp), obs in groups.items():
        for left, others in (
            ("archive", SETTINGS),
            ("repeat", ("original", "bc", "arm", "arm_flag", "cycles", "cycles_flag")),
        ):
            for right in others:
                yield dict(statistic=stat, margin_bp=bp, **paired(obs, left, right))


def main():
    out = list(observations())
    write(RESULTS / "aligned.csv", out)
    write(RESULTS / "intersections.csv", list(summaries(out)))


if __name__ == "__main__":
    main()
