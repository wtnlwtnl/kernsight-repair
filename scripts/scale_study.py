"""Cross detection and recovery targets without retuning on the held requests."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from itertools import product
from pathlib import Path

import alarm_rules
import dbregress_study as db
import grade_study
import language_study as language
import otava_study
import otava_trial
import pilot_study as ps
import repeat_mixed

from kernsight.component_rules import Row
from kernsight.monitor import Stream
from kernsight.scales import Scale

PRIMARY = "25/25"
PANELS = ("routines", "stress", "dbregress", "language")
NAMES = ("anchor", "rule", "fixed")
GRID = {
    f"{100 // alert}/{100 // target}": (Scale(alert), Scale(target))
    for alert, target in product((4, 20), repeat=2)
}


PARTS = {
    f"{100 // ceiling}/{100 // saving}": (Scale(4), Scale(ceiling, saving))
    for ceiling, saving in product((4, 20), repeat=2)
}


def signal(stream, alarm, change):
    if stream is None:
        return {"at": None, "status": "ineligible"}
    at = alarm.first(stream)
    return {"at": at, "status": "silent" if at is None else ("early" if at < change else "timely")}


def decide(first, scale, stream, rank, width, screen, confirmation, assessment, guard):
    """Nominate once. Only then access fresh observations and, last, assessment."""
    row = {**first, "rank": list(rank)}
    if first["status"] != "timely" or not rank or screen is None:
        return row
    p = scale.propose(screen, stream.expected[0], rank, width=width)
    if p is None:
        row.update(
            choice=0, cost=3 * (1 + sum(1 <= a.bit_count() <= width for a in range(1 << len(rank))))
        )
        return row
    row.update(
        choice=p.policy.default,
        cases=list(map(list, p.policy.labels)),
        cost=p.cost,
        policy=[p.policy.choose(i) for i in range(1 << p.policy.width)],
    )
    check = confirmation(p.horizon.n)
    if check is None:
        return row
    row["issued"] = p.confirm(check, guard)
    held = assessment()
    if held is not None:
        row["held"] = p.assess(held, guard, used={x.request for x in check})
    return row


def blocks(rows):
    return [
        Row(r.token, {k: tuple(t) if r.valid[k] else None for k, t in r.elapsed.items()})
        for r in rows
    ]


def compare_legacy(record, original):
    now = record["grid"][PRIMARY]
    expected = original["algorithms"]["time"]
    for key in ("index", "group", "switch"):
        if record[key] != original[key]:
            raise ValueError("Different case order")
    fields = ("at", "rank", "choice", "cases", "cost", "issued", "held")
    if set(expected) != set(now).intersection(fields):
        raise ValueError("Original and primary have different stages")
    for k, v in expected.items():
        if k in ("issued", "held"):
            v = {name: v["boundary" if name == "rule" else name] for name in NAMES}
        if now[k] != v:
            raise ValueError(
                f"Changed primary {record['source']}/{record['index']} {k}: {v!r} to {now[k]!r}"
            )


def routines(root, grid=GRID):
    for source in ("discovery", "original", "one"):
        population = otava_trial.inputs(root, source)
        with gzip.open(root / "alarm-rules" / f"{source}.jsonl.gz", "rt") as f:
            for (spec, st, (_, rows, held)), old in zip(
                population, map(json.loads, f), strict=True
            ):
                yield routine_case(source, spec, st, rows, held, old, grid)


def routine_case(source, spec, st, rows, held, old, grid):
    group = "standard" if spec["kind"] in otava_study.PRIMARY else spec["kind"]
    record = {
        "source": source,
        "index": spec["index"],
        "group": group,
        "switch": spec["change"],
        "grid": {},
    }
    data = blocks(rows)
    test = blocks(held)

    def confirm(n):
        return grade_study.schedule(n, data[:10], data[10:-10], data[-10:])

    for key, (alarm, target) in grid.items():
        first = signal(st, alarm, spec["change"])
        order = st.rank(first["at"]) if first["status"] == "timely" else ()
        record["grid"][key] = decide(
            first,
            target,
            st,
            order,
            2,
            data[:3],
            confirm,
            lambda: test,
            dict.fromkeys(range(8), True),
        )
    compare_legacy(record, old)
    return record


def stress(root, grid=GRID):
    """The published detector alignment omits the out-of-budget all-reversed group."""
    count = 0
    with gzip.open(root / "mixed/mixed.jsonl.gz", "rt") as f:
        for spec, line in zip(ps.mixed.schedule(), f, strict=True):
            if spec["kind"] != "triple":
                continue
            trace, batches = ps.mixed.inspect_record(json.loads(line), spec)
            st = Stream.from_records(trace)
            a, b, c, held = ([ps.block(r).restrict(repeat_mixed.ARMS) for r in g] for g in batches)
            rows = a + b + c
            # No pre-existing detector file for these 56 cases. Re-apply
            # the original alarm and selector before comparing against the grid.
            at = st.first("combined", "contract", 1)
            order = st.rank(at) if at is not None and at >= spec["change"] else ()
            ref = {"at": at, "rank": list(order)}
            if order:
                ref.update(
                    alarm_rules.decision(
                        rows,
                        held,
                        dict.fromkeys(range(8), True),
                        order,
                        tuple((1.5 * st.expected[0]).tolist()),
                        True,
                    )
                )
            old = {
                "group": "triple",
                "index": spec["index"],
                "switch": spec["change"],
                "algorithms": {"time": ref},
            }
            yield routine_case("discovery", spec, st, rows, held, old, grid)
            count += 1
    if count != 56:
        raise ValueError("Incomplete triple stress group")


def source_panel(folder, panel):
    if panel == "dbregress":
        for spec, build, phases in db.trial.read_archived(folder):
            yield spec["name"], "sql", len(build["groups"]), db.trial.CHANGE, phases
    elif panel == "language":
        for key, info, records in language.trial.read(folder):
            count, _, phases = language.jobs(info, records)
            yield key, info["mode"], count, language.trial.CHANGE, phases
    else:
        raise ValueError("Choose a source panel")


def compare_source(record, old):
    now = record["grid"][PRIMARY]
    fields = ("at", "status", "choice", "cost", "policy")
    check = {k: now.get(k) for k in fields}
    expected = {
        "at": old.get("alarm", {}).get("index"),
        "status": old["status"],
        "choice": old.get("nominee"),
        "cost": old.get("cost"),
        "policy": old.get("policy"),
    }
    # In the original upstream summary a screened rejection has no nominee or pilot cost field.
    if check["choice"] == 0:
        check.update(choice=None, cost=None)
    if old["name"] != record["index"] or check != expected:
        raise ValueError(
            f"Different primary decision for {record['index']}: {check!r} vs {expected!r}"
        )
    if old.get("unchanged", {}).get("index") != record["unchanged"]["25"]["at"]:
        raise ValueError("Different unchanged stream alarm")
    for phase, key in (("confirmation", "issued"), ("held", "held")):
        if (phase in old) != (key in now):
            raise ValueError("Lost source decision")
        if phase in old:
            d = old[phase]
            if now[key] != {
                "anchor": d["anchor"],
                "rule": d["rule"]["all"],
                "fixed": d["fixed"]["all"],
            }:
                raise ValueError("Decision on unchanged observations changed")


def source_record(panel, name, group, count, change, phases, grid=GRID):
    pre = phases["preflight"][0]
    ref = pre["candidate"]
    st = sham = None
    if ref["valid"] and pre["base"]["valid"]:
        base = [r["base"] for r in phases["reference"].values()]
        if change != len(base):
            raise ValueError("Unexpected number of prior launches")
        sham = db.clocks(ref, base + [r["base"] for r in phases["monitor"].values()])
        st = db.clocks(ref, base + [r["candidate"] for r in phases["monitor"].values()])
        if sham is None or st is None:
            st = sham = None
    record = {
        "source": panel,
        "index": name,
        "group": group,
        "switch": change,
        "grid": {},
        "unchanged": {},
    }
    guard = {a: pre[str(a)]["valid"] for a in range(1, 1 << count)}

    def confirm(n):
        return db.samples(ref, {i: phases["confirm"][i] for i in range(n)}, 3, count)

    def assess():
        return db.samples(ref, phases["assess"], 29, count)

    for key, (alarm, target) in grid.items():
        record["unchanged"][str(100 // alarm.factor)] = signal(sham, alarm, change)
        first = signal(st, alarm, change)
        order = tuple(range(count)) if first["status"] == "timely" else ()
        screen = db.samples(ref, phases["pilot"], 0, count) if order else None
        record["grid"][key] = decide(
            first, target, st, order, count, screen, confirm, assess, guard
        )
    return record


def upstream(root, panel, grid=GRID):
    folder = root / panel
    original = json.loads((folder / "study.json").read_text())["cases"]
    for args, old in zip(source_panel(folder, panel), original, strict=True):
        record = source_record(panel, *args, grid=grid)
        compare_source(record, old)
        yield record


def retained(row, name):
    return row.get("issued", {}).get(name, False) and row.get("held", {}).get(name, False)


def tally(records):
    result = {}
    for source, group in sorted({(r["source"], r["group"]) for r in records}):
        cases = [r for r in records if (r["source"], r["group"]) == (source, group)]
        stats = {"n": len(cases), "settings": {}}
        result[f"{source}/{group}"] = stats
        if "unchanged" in cases[0]:
            stats["unchanged"] = {
                label: dict(Counter(r["unchanged"][label]["status"] for r in cases))
                for label in cases[0]["unchanged"]
            }
        for key in GRID:
            rows = [r["grid"][key] for r in cases]
            changes = Counter(
                (retained(r["grid"][PRIMARY], "rule"), retained(r["grid"][key], "rule"))
                for r in cases
            )
            stats["settings"][key] = {
                "alarms": dict(Counter(x["status"] for x in rows)),
                "nominees": sum(bool(x.get("choice")) for x in rows),
                "issued": {k: sum(x.get("issued", {}).get(k, False) for x in rows) for k in NAMES},
                "supported": {k: sum(retained(x, k) for x in rows) for k in NAMES},
                "gained": changes[False, True],
                "lost": changes[True, False],
            }
    return result


def cross_check(primary, parts):
    """Both diagonals hold alert and target identical to a recorded primary-grid cell."""
    for x, y in zip(primary, parts, strict=True):
        if any(x[k] != y[k] for k in ("source", "index", "group", "switch")):
            raise ValueError("Changed panel order")
        for key in ("25", "5"):
            if x["grid"]["25/" + key] != y["grid"][key + "/" + key]:
                raise ValueError("Diagonal decision differs")
        if any(v["at"] != x["grid"][PRIMARY]["at"] for v in y["grid"].values()):
            raise ValueError("Alarm moved in the target-only comparison")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("results"))
    cli.add_argument("--panel", choices=PANELS, required=True)
    cli.add_argument("--out", type=Path)
    cli.add_argument("--parts", action="store_true")
    cli.add_argument("--primary", type=Path)
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    grid = PARTS if args.parts else GRID
    if args.out is None:
        args.out = Path("runs/scale-parts" if args.parts else "runs/scale")
    if args.panel in ("routines", "stress"):
        generator = routines if args.panel == "routines" else stress
        rows = list(generator(args.root, grid))
    else:
        rows = list(upstream(args.root, args.panel, grid))
    if args.parts:
        primary = args.primary or (args.root / "scale")
        if args.out.resolve() == primary.resolve():
            cli.error("Keep the target-only comparison separate")
        with gzip.open(primary / f"{args.panel}.jsonl.gz", "rt") as f:
            cross_check(map(json.loads, f), rows)
    if not rows or len({(r["source"], r["index"]) for r in rows}) != len(rows):
        raise ValueError("Missing or repeated trajectory")
    stats = tally(rows)
    details = args.out / f"{args.panel}.jsonl.gz"
    dest = args.out / f"{args.panel}.json"
    if args.verify:
        with gzip.open(details, "rt") as f:
            if rows != list(map(json.loads, f)) or stats != json.loads(dest.read_text()):
                raise ValueError("Changed results on the sensitivity grid")
    else:
        args.out.mkdir(parents=True, exist_ok=True)
        raw = "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows)
        details.write_bytes(gzip.compress(raw.encode(), mtime=0))
        dest.write_text(json.dumps(stats, indent=2, sort_keys=True) + "\n")
    print("Checked primary decisions", len(rows))
    for name, doc in stats.items():
        print(name, doc["n"], {k: x["supported"]["rule"] for k, x in doc["settings"].items()})


if __name__ == "__main__":
    main()
