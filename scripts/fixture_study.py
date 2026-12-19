"""Rebuild compatibility and matched timings for the pytest maintenance study."""

from __future__ import annotations

import argparse
import json
import statistics
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from types import SimpleNamespace

import fixture_inputs as fi
import fixture_trial as ft
import replay_reports as series

from kernsight import grades, pilot

SUCCESS = [[stage, "passed"] for stage in ("setup", "call", "teardown")]
MODIFIED = (
    "testing/python/fixtures.py::TestAutouseDiscovery::test_parsefactories_conftest",
    "testing/test_nodes.py::test_ischildnode",
    "testing/test_nodes.py::test_iterparentnodeids",
)


def stable_interface(node):
    return node.split("[")[0] not in MODIFIED


def passing(record):
    if "failure" in record or record["collection_errors"] or record["exit"] not in (0, 1):
        return set()
    present = Counter(record["collected"])
    return {
        node
        for node, events in record["reports"].items()
        if events == SUCCESS and present[node] == 1
    }


def sessions(table, suite):
    era = "early" if suite == "early" else "later"
    ref = {"early": "installed", "later": 0, "updated": 3}[suite]
    summary = {}
    names = {}
    enrolled = 0
    variable = 0
    for filename in fi.PANELS[suite]:
        runs = [table[suite, ref, filename, k] for k in ft.SESSIONS]
        a, b = map(passing, runs)
        all_nodes = set(runs[0].get("collected", [])) | set(runs[1].get("collected", []))
        stable = a & b
        enrolled += len(all_nodes)
        variable += len(a ^ b)
        if not stable:
            raise ValueError("No installed witnesses in " + filename)
        names[filename] = stable
    witnesses = set().union(*names.values())
    if len(witnesses) != sum(map(len, names.values())):
        raise ValueError("Duplicate module test ID")
    for role in fi.CASES[era]:
        removed = []
        status = []
        missing = []
        for seed in ft.SESSIONS:
            lost = set()
            absent = set()
            fails = []
            for filename, expected in names.items():
                observed = table[suite, role, filename, seed]
                lost |= expected - passing(observed)
                absent |= expected - set(observed.get("collected", []))
                if observed.get("exit") not in (0, 1) or observed.get("collection_errors"):
                    fails.append(filename)
            removed.append(lost)
            missing.append(sorted(absent))
            status.append(fails)
        primary, repeated = removed
        summary[str(role)] = {
            "lost": sorted(primary),
            "lost_unedited": sorted(filter(stable_interface, primary)),
            "lost_again": sorted(repeated),
            "lost_twice": sorted(primary & repeated),
            "lost_either": sorted(primary | repeated),
            "uncollected": missing,
            "bad_sessions": status,
        }
    return {
        "basis": str(ref),
        "discovered": enrolled,
        "variable_pass": variable,
        "stable": len(witnesses),
        "stable_unedited": sum(map(stable_interface, witnesses)),
        "modules": {k: len(v) for k, v in names.items()},
        "arms": summary,
    }


def probes(table, era):
    anchor = fi.CASES[era][0]
    reference = {key: table[era, anchor, key] for key in ft.PROBES}
    if any(v.get("exit") != 0 or not v["collected"] for v in reference.values()):
        raise ValueError("Invalid reference probe")
    result = {}
    for role in fi.CASES[era]:
        tested = {key: table[era, role, key] for key in ft.PROBES}
        differences = []
        silent = []
        for label, obs in tested.items():
            if label == "names":
                continue
            ref = reference[label]
            if ref != obs:
                differences.append(label)
                if obs.get("exit") == 0 and ref["events"] != obs["events"]:
                    silent.append(label)
        names = tested["names"].get("names", [])
        result[str(role)] = {
            "differences": differences,
            "silent_events": silent,
            "names": names,
            "identical_names": names == reference["names"]["names"],
            "trace": {k: v.get("events") for k, v in tested.items()},
        }
    return result


def guards(panel, checks):
    result = {}
    for role, node in panel["arms"].items():
        operational = not checks[role]["differences"]
        qualified = operational and not node["lost"]
        result[role] = {
            "stable_tests": not node["lost"],
            "public_probes": operational,
            "checked": qualified,
            "unchanged_tests_and_probes": operational and not node["lost_unedited"],
            "including_names": qualified and checks[role]["identical_names"],
        }
    return result


def ok(a, n):
    return (
        a.get("exit") == 0 and not a.get("collection_errors") and a["n"] == n * 3 and a["ran"] == 0
    )


def center(v):
    return statistics.median(v) if v else None


def timing(samples, variant, limit, base):
    successes = 0
    won = 0
    comparable = 0
    times = []
    src = []
    ratios = []
    for n, _, row in samples:
        now = row[base]
        alt = row[variant]
        if "ns" in alt:
            times.append(alt["ns"])
        if "ns" in now:
            src.append(now["ns"])
        if not (ok(now, n) and ok(alt, n) and now["order"] == alt["order"]):
            continue
        comparable += 1
        ratios.append(1 - alt["ns"] / now["ns"])
        gain = 5 * alt["ns"] < 4 * now["ns"]
        won += gain
        successes += gain and alt["ns"] <= limit
    return {
        "pairs": len(samples),
        "comparable": comparable,
        "hits": successes,
        "relative": won,
        "median_ns": center(times),
        "installed_ns": center(src),
        "median_gain": center(ratios),
    }


@dataclass(frozen=True)
class Budget:
    cap: float

    @property
    def limits(self):
        return (self.cap,) * 3

    def timely(self, control, arm):
        return 5 * arm[0] < 4 * control[0] and arm[0] <= self.cap


def make_block(observation, required):
    n, seed, row = observation
    order = tuple(m for m in row if m in required)
    if not ok(row[0], n) or any("ns" not in row[m] for m in required):
        return None
    return pilot.Block(
        seed,
        order,
        {m: (row[m]["ns"],) for m in order},
        {m: ok(row[m], n) and row[m]["order"] == row[0]["order"] for m in order},
    )


def choose(blocks, cap):
    if len(blocks) != 29:
        raise ValueError("Missing decision block")
    # Failure on a required observation prevents approval. A policy cannot see
    # other arms or unused later draws, even to infer whether they failed.
    fail = {"unavailable": True, "eligible": 0}
    first = [make_block(row, range(7)) for row in blocks[:3]]
    if any(x is None for x in first):
        return fail
    pick = pilot.nominate(first, Budget(cap), (0, 1, 2), rule="separate")
    if pick.mask:
        trial = grades.Trial(pick, 26)
        for row in blocks[3:]:
            if not trial.needed:
                break
            value = make_block(row, trial.needed)
            if value is None:
                return fail
            trial.add(value)
        d = trial.result()
    else:
        d = grades.decide(pick, (), 26)
    if d.full_cost > 73:
        raise ValueError("Unexpected planner")
    return {
        "unavailable": False,
        "pilot": {str(k): list(v) for k, v in pick.counts.items()},
        "eligible": d.eligible,
        **asdict(d),
    }


def assess(samples, cap, gate):
    if len(samples) != 49 or len({r[1] for r in samples}) != 49:
        raise ValueError("Missing or duplicate cube blocks")
    decision = choose(samples[:29], cap)
    active = decision["eligible"]
    retained = {name: active if active and gate[str(active)][name] else 0 for name in gate["0"]}
    stats = {m: timing(samples[29:], m, cap, 0) for m in range(8)}
    for m, t in stats.items():
        for predicate, key in (("attains", "hits"), ("relative_only", "relative")):
            t[predicate] = t["comparable"] == 20 and t[key] > 10
    for m, t in stats.items():
        for predicate in ("attains", "relative_only"):
            t["minimal_" + predicate] = t[predicate] and not any(
                r[predicate] for i, r in stats.items() if i and i != m and m & i == i
            )
    return {
        "limit_ns": cap,
        "decision": decision,
        "retained": retained,
        "assessment": {str(k): v for k, v in stats.items()},
    }


def read_original(folder):
    case, seed = next(z for z in series.schedule() if z[0]["name"] == "classes")
    return series.trial(folder, case, seed, SimpleNamespace(verify=True, verify_source=False))


def analyze(out, reports):
    doc = ft.read(out)
    profiles = {}
    modules = {}
    samples = defaultdict(dict)
    for record in doc["calls"]:
        group, idx, (era, role, mode, label, n, seed, suite) = record["task"]
        value = record["answer"]
        if mode == "probe":
            profiles[era, role, label] = value
        elif mode == "module":
            modules[suite, role, label, seed] = value
        else:
            samples[group, label].setdefault(idx, (n, seed, {}))[2][role] = value
    suites = {k: sessions(modules, k) for k in fi.PANELS}
    views = {k: probes(profiles, k) for k in fi.CASES}
    bounds = {k: guards(suites[k], views[k]) for k in fi.CASES}
    original = read_original(reports)
    cap = 1.5 * original["warm_ns"]
    one = list(samples["local", "unittest"].values())
    related = list(samples["transfer", "unittest"].values())
    test = timing(one, "local", cap, "installed")
    accepted = test["hits"] >= 10 and test["comparable"] == 13
    bases = {}
    for label in ft.MEASURES:
        draws = list(samples["reference", label].values())
        if len(draws) != 16 or not all(ok(row["previous"], n) for n, _, row in draws):
            raise ValueError("No 2019 reference")
        limit = 1.5 * statistics.median(row["previous"]["ns"] for _, _, row in draws)
        bases[label] = assess(list(samples["cube", label].values()), limit, bounds["later"])
    return {
        "calls": len(doc["calls"]),
        "panels": suites,
        "probes": views,
        "guards": bounds,
        "historical": {
            "reference_warm_ns": original["warm_ns"],
            "limit_ns": cap,
            "retained": original["intervention"]["active"],
            "initial": test,
            "time_eligible": accepted,
            "local_after_checks": {
                k: (v and accepted) for k, v in bounds["early"]["local"].items()
            },
            "changed_counts": {
                str(n): {
                    r: timing([x for x in related if x[0] == n], r, cap, "installed")
                    for r in ("local", "previous")
                }
                for n in sorted({x[0] for x in related})
            },
            "transfer": timing(related, "local", cap, "installed"),
        },
        "options": bases,
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=ft.ROOT)
    cli.add_argument("--reports", type=Path, default=Path("results/reports"))
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    result = analyze(args.out, args.reports)
    path = args.out / "study.json"
    if args.verify:
        if json.loads(path.read_text()) != result:
            raise ValueError("Fixture results changed")
    else:
        with path.open("x") as f:
            json.dump(result, f, indent=2, allow_nan=False)
            f.write("\n")
    print(json.dumps(result["historical"], indent=2))
    for label, view in result["options"].items():
        print(label, view["decision"], view["retained"])


if __name__ == "__main__":
    main()
