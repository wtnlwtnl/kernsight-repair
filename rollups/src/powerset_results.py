"""Offline analysis of every subset of a four-member rollup including held-out forecasts."""

from __future__ import annotations

import argparse
import json
import random
from fractions import Fraction
from pathlib import Path

from binary_batch import subsets as binary_audit
from decisions import DROPS, LETTERS, Menu, cost, decisions, error_summary
from envelope import analyze as envelope_audit
from prefix_search import analyze as prefix_audit
from quartets import STUDY
from records import check, rows
from removal_ranks import study as rank_audit
from score import write
from search import summaries
from stability import analyze as sensitivity
from stability import checks as placebos
from transport import command

HERE = STUDY.series
META = {int(r["cell"]): r for r in rows(HERE / "menu.csv")}
CORE = tuple(k for k, v in META.items() if v["group"] == "core")
ALERTS = tuple(k for k, v in META.items() if v["group"] != "protect")
PROTECTED = tuple(k for k, v in META.items() if v["group"] == "protect")
PRIMARY = tuple(k for k in ALERTS if META[k]["category"] == "primary")
STATES = {s: "".join("0" if c in s else "1" for c in LETTERS) for s in DROPS}
ADDITIONS = {c: STATES[LETTERS.replace(c, "")] for c in LETTERS}
SCOPES = {str(k): (k,) for k in ALERTS}
if STUDY.main:
    SCOPES["core"] = CORE
if PRIMARY:
    SCOPES["primary"] = PRIMARY
SCOPES["all"] = ALERTS
check(set(ALERTS) == set(STUDY.keys), "wrong input menu")
CAPS = {k: Fraction(int(r["max_unflagged_delta"]), int(r["parent"])) for k, r in META.items()}
TREES = json.loads((HERE / "trees.json").read_bytes())["variants"]
INPUTS = json.loads((HERE / "inputs.json").read_bytes())


def check_build(label, record):
    src = record["source"]
    key = "1111" if label == "rebuild" else label
    check(
        src["label"] == label
        and src["tree"] == TREES[key]["compiled"]
        and src["content"] == TREES[key]["content"],
        "wrong files",
    )
    required = {"rustc", "rustdoc"} if STUDY.main else {"rustc"}
    check(
        set(record["tools"]) == required
        and set(record["binaries"]) == required | {"driver", "sysroot"},
        "unexpected compiler inventory",
    )
    w = record["witness"]
    if not STUDY.main:
        check(w is None, "unexpected functional claim")
        return dict(state=label, tree=src["tree"], driver=record["binaries"]["driver"])
    ok = w["entries"] == ["Type"] and w["links"] == ["struct.Type.html"] and len(w["summaries"]) == 1
    passed = ok and w["summaries"] == ["foo bar baz"]
    check(w["preserved"] == passed and w["structure"] == ok, "rendered documentation mismatch")
    return dict(
        state=label,
        tree=src["tree"],
        driver=record["binaries"]["driver"],
        structure=int(ok),
        fragments=" | ".join(w["summaries"]),
        preserved=int(passed),
    )


def get(folder, key):
    return json.loads((folder / (key + ".json")).read_bytes())


def read(build_dir, observations):
    builds = []
    readings = []
    tools = set()
    argv = {}
    data = {}
    for label in (*STATES.values(), "rebuild"):
        b = get(build_dir, label)
        builds.append(check_build(label, b))
        data[label] = {}
        for k, row in META.items():
            tag = f"{label}-{k}"
            r = get(observations, tag)
            check(
                r["cell"] == k
                and r["label"] == label
                and r["input"] == INPUTS[row["benchmark"]]
                and r["binaries"] == b["binaries"],
                "wrong input or build",
            )
            h = command(r, row, True)
            check(argv.setdefault(k, h) == h, "command changed for " + tag)
            tools.add((r["cargo"], r["valgrind"], b["tools"]["rustc"], b["tools"].get("rustdoc")))
            order = [1, 2, 3]
            random.Random(f"{STUDY.event}:repeats:" + tag).shuffle(order)
            check(order == [x["repeat"] for x in r["runs"]], "run order")
            point = cost(r["runs"])
            data[label][k] = point
            readings.append(
                dict(
                    state=label,
                    cell=k,
                    cpu=r["cpu"][0],
                    command=h,
                    first=r["runs"][0]["instructions"],
                    **point._asdict(),
                    spread_bp=10000 * (point.high - point.low) / point.mid,
                )
            )
    check(len(tools) == 1, "tool versions changed")
    repeat = data.pop("rebuild")
    return Menu(data, "0000", STATES, ADDITIONS), repeat, builds, readings


def movements(menu, repeat):
    y = menu.values
    for k, r in META.items():
        a = y[menu.parent][k]
        b = y[menu.whole][k]
        c = repeat[k]
        p = int(r["parent"])
        w = int(r["bundle"])

        def pct(x, start=a.mid):
            return 10000 * (x - start) / start

        row = dict(
            cell=k,
            group=r["group"],
            benchmark=r["benchmark"],
            profile=r["profile"],
            scenario=r["scenario"],
            signs=r["signs"],
            service_bp=pct(w, p),
            cutoff_bp=10000 * float(CAPS[k]),
            bundle_bp=pct(b.mid),
            low_bp=pct(b.low, a.high),
            high_bp=pct(b.high, a.low),
            crossed=int(Fraction(b.mid - a.mid, a.mid) > CAPS[k]),
            rebuild_bp=pct(c.mid),
            drift_bp=pct(c.mid, b.mid),
            separated=int(b.high < c.low or c.high < b.low),
        )
        for member in LETTERS:
            row[member + "_archive_bp"] = pct(int(r[member]), p)
            row[member + "_add_bp"] = pct(y[ADDITIONS[member]][k].mid)
            # Presence contrast in the bundle measured as a fraction of P.
            row[member + "_keep_bp"] = 10000 * (b.mid - y[STATES[member]][k].mid) / a.mid
        yield row


def effects(menu):
    for c in LETTERS:
        for s in DROPS:
            if c in s:
                continue
            a = STATES["".join(sorted(s + c))]
            b = STATES[s]
            for k in META:
                x = menu.values[a][k]
                y = menu.values[b][k]
                p = menu.values[menu.parent][k].mid
                yield dict(
                    add=c,
                    removed=s,
                    start=a,
                    end=b,
                    cell=k,
                    delta=y.mid - x.mid,
                    parent_bp=10000 * (y.mid - x.mid) / p,
                    relative_bp=10000 * (y.mid - x.mid) / x.mid,
                    separated_up=int(y.low > x.high),
                    separated_down=int(y.high < x.low),
                )


def leaders(keys):
    support = {c: sum(META[k]["signs"][i] == "+" for k in keys) for i, c in enumerate(LETTERS)}
    return max(LETTERS, key=support.get)


def searches(choices):
    for r in choices:
        if r["method"] not in ("observed", "range"):
            continue
        leader = leaders(SCOPES[r["scope"]])
        passes = set(r["feasible"].split())
        for summary in summaries(STATES, passes, leader):
            check(
                summary["min_edits"] == r["min_edits"] and summary["ties"] == r["ties"],
                "exhaustive search mismatch",
            )
            yield dict(
                scope=r["scope"],
                condition=r["condition"],
                tolerance=r["tolerance"],
                method=r["method"],
                **summary,
            )


def analyze(menu, repeat, builds, readings):
    allowed = {b["state"] for b in builds if b.get("preserved")}
    conditions = [
        ("cost", set(menu.values), (), False),
        ("docs", allowed, (), False),
        ("docs_gains", allowed, PROTECTED, False),
    ]
    if not STUDY.main:
        conditions = conditions[:1]
    else:
        check((menu.whole in allowed) == ("rebuild" in allowed), "changed W eligibility")
    names = {k: v["benchmark"] for k, v in META.items()}
    choices, critical = decisions(menu, SCOPES, conditions, transferred=CAPS)
    errors = list(menu.point_errors(META))
    prediction = []
    for label, keys in [
        ("all", ALERTS),
        ("core", CORE),
        ("primary", PRIMARY),
        ("tradeoffs", PROTECTED),
    ]:
        if not keys or (not STUDY.main and label == "core"):
            continue
        subset = [row for row in errors if row["input"] in keys]
        for result in error_summary(subset):
            prediction.append(dict(scope=label, **result))
    return dict(
        builds=builds,
        counts=readings,
        movements=list(movements(menu, repeat)),
        pairs=list(effects(menu)),
        decisions=choices,
        critical=critical,
        errors=errors,
        prediction=prediction,
        search=list(searches(choices)),
        stability=list(
            sensitivity(menu, ALERTS, conditions, names, transferred=CAPS, rebuild=repeat)
        ),
        variability=list(placebos(readings)),
        **binary_audit(menu, ALERTS, CAPS),
        **rank_audit(menu, ALERTS, META, repeat),
        **envelope_audit(menu, ALERTS, CAPS),
        **prefix_audit(menu, ALERTS, CAPS, readings),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--builds", type=Path, default=HERE / "builds")
    p.add_argument("--measured", type=Path, default=HERE / "observations")
    p.add_argument("--output", type=Path, default=HERE / "results")
    args = p.parse_args()
    results = analyze(*read(args.builds, args.measured))
    for name, data in results.items():
        write(args.output / (name + ".csv"), data)
    print(len(results["builds"]), "builds", len(results["counts"]) * 3, "counts")
    for r in results["decisions"]:
        if r["method"] == "observed" and r["scope"] == "all":
            print(r["condition"], r["tolerance"], r["min_edits"], r["ties"])
