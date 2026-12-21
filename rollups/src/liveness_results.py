"""Verify the dead-code scan extension without compiling or importing the runner."""

from __future__ import annotations

import argparse
import random
import re
from collections import defaultdict, deque
from pathlib import Path

from decisions import cost
from peek_results import evaluate_records, extra_counts, read
from records import ROOT, check
from repair_results import BASE, EXTRA, LINT, SPEC, difference, hashed, read_runs
from score import write

VERSIONS = ("whole", "both", "split", "joint")
PREVIOUS = {"split": "whole", "joint": "both"}


def skip_equality(sites=2, mutant=None):
    """Explore the reachable product, representing the original set by bit positions."""
    check(0 <= sites <= 6 and mutant in (None, "suppress", "merge"), "unknown comparison")
    start = (0, False, False, 0)
    queue = deque([(start, [])])
    reached = {start}
    edges = 0
    while queue:
        (orig, live, allowed, tagged), path = queue.popleft()
        for k in range(2 * (sites + 1)):
            edges += 1
            flag = k % 2
            # Even keys encode No. A new No also marks the corresponding Yes key.
            bit = 1 << k
            update = bit | (1 << (k | 1))
            old_skip = bool(orig & (1 | bit))
            old_next = orig if old_skip else orig | update
            a, b, c = live, allowed, tagged
            if live or (mutant == "suppress" and allowed):
                new_skip = True
            elif k < 2 or mutant == "merge":
                if flag:
                    new_skip, b = allowed, True
                else:
                    new_skip, a = False, True
            else:
                new_skip = bool(tagged & bit)
                c |= update
            if old_skip != new_skip:
                return dict(counterexample=path + [k])
            nxt = old_next, a, b, c
            if nxt not in reached:
                reached.add(nxt)
                queue.append((nxt, path + [k]))
    return dict(states=len(reached), edges=edges)


def check_design():
    check(EXTRA["original"] == hashed(BASE / "manifest.json"), "earlier inputs changed")
    check(EXTRA["patch"] == hashed(LINT / "split.patch"), "incorrect patch")
    check(EXTRA["aliases"]["blanket"] == SPEC["inputs"]["unused-warnings"]["sha256"], "alias case")
    check(EXTRA["aliases"]["blanket"] != EXTRA["aliases"]["imports"], "missing activation control")
    names = {x["name"] for x in EXTRA["ui"]}
    check(len(names) == 241 and len(EXTRA["ui"]) == len(names), "wrong UI set")
    check(all(re.search("dead[-_]code|(?:^|/)derives?/", n, re.I) for n in names), "UI filtering")
    check(sorted(names & {x["name"] for x in SPEC["ui"]}) == EXTRA["overlap"], "UI overlap")
    check({k: v["previous"] for k, v in EXTRA["builds"].items()} == PREVIOUS, "tree links")
    control = read(LINT / "state.json")
    check(control["driver"] == hashed(LINT / "state.rs") and control["status"] == 0, "state driver")
    oracle = skip_equality()
    expected = dict(
        states=[oracle["states"]],
        edges=[oracle["edges"]],
        stress=[200000],
        **{m: skip_equality(mutant=m)["counterexample"] for m in ("merge", "suppress")},
    )
    check(control["output"] == expected, "independent state count or counterexample differs")


def probe(label, record, spot):
    check(record["label"] == spot["label"] == label, "probe identity")
    check(spot["settings"] == hashed(LINT / "inputs.json"), "probe input manifest")
    check(spot["binaries"] == record["binaries"], "probe used a different compiler")
    expected = [(k, r) for r in range(1, 4) for k in ("blanket", "imports")]
    random.Random("liveness:" + label).shuffle(expected)
    groups = defaultdict(list)
    for pos, (key, q) in enumerate(zip(expected, spot["runs"], strict=True), 1):
        check((q["input"], q["repeat"]) == key and pos == q["position"], "probe order")
        check(spot["started"] <= q["started"] <= q["ended"] <= spot["ended"], "probe clock")
        if q["status"] == 0:
            groups[q["input"]].append(q)
    for x, y in zip(spot["tests"], EXTRA["ui"], strict=True):
        check(all(x[k] == v for k, v in y.items()), "diagnostic source mismatch")
        check(x["status"] in (0, 1) or x["crash"], "untagged crash")
        check(all(re.fullmatch("[a-f0-9]{64}", x[k]) for k in ("stdout", "stderr")), "probe outputs")
    return {k: cost(groups[k]) if len(groups[k]) == 3 else None for k in ("blanket", "imports")}


def savings(after, before):
    left, right = before["blanket"], before["imports"]
    a, b = after["blanket"], after["imports"]
    if None in (left, right, a, b):
        return dict(positive=None, control=None, contrast=None, low=None, high=None)
    active = left.mid - a.mid
    inactive = right.mid - b.mid
    return dict(
        positive=active,
        control=inactive,
        contrast=active - inactive,
        low=left.low - a.high - right.high + b.low,
        high=left.high - a.low - right.low + b.high,
    )


def compare_outputs(label, ref, kind, x, y):
    for a, b in zip(x, y, strict=True):
        check(a["name"] == b["name"], "different input order")
        changed = [k for k in ("status", "stdout", "stderr") if a[k] != b[k]]
        yield dict(
            version=label,
            baseline=ref,
            suite=kind,
            name=a["name"],
            status=a["status"],
            original=b["status"],
            crash=a["crash"],
            original_crash=b["crash"],
            both_zero=int(a["status"] == b["status"] == 0),
            changed=int(bool(changed)),
            fields=" ".join(changed),
        )


def candidate_tables(extra):
    """Keep the two new arms and preserve each table's existing version field."""
    result = {}
    for name, observations in extra.items():
        if name == "syntax":
            continue
        key = "variant" if name == "symbols" else "version"
        selected = [r for r in observations if r[key] in PREVIOUS]
        check({r[key] for r in selected} == PREVIOUS.keys(), "missing candidate in " + name)
        result[name] = selected
    return result


def evaluate(original, candidates, probes, source):
    check_design()
    data = {v: read((candidates if v in PREVIOUS else original) / (v + ".json")) for v in VERSIONS}
    control = {v: read(probes / (v + ".json")) for v in VERSIONS}
    extra = evaluate_records(data, source)
    # The two previous arms already have full dumps of all syntax comparisons.
    tables = candidate_tables(extra)
    costs, seen, aliases = {}, {}, {}
    results, changes, summary, activations = [], [], [], []
    for v, record in data.items():
        aliases[v] = probe(v, record, control[v])
        points, _ = read_runs(v, record, seen)
        other = record["additional"]
        costs[v] = {
            k: val
            for k, val in points.items()
            if k in ("hello_debug", "hello_opt", "unused", "derive_doc", "path1", "path4", "path8")
        }
        costs[v].update({"link_" + k: c for k, c in extra_counts(v, other, "link").items()})
        costs[v].update(extra_counts(v, other, "metadata"))
        costs[v].update(aliases[v])
        check(len(costs[v]) == 17, "incomplete input list")
    check(seen["unused"] == (EXTRA["arguments"][0], EXTRA["arguments"][1:]), "ordinary command")
    for v, old in PREVIOUS.items():
        activations.append(dict(version=v, baseline=old, **savings(aliases[v], aliases[old])))
        for key, point in costs[v].items():
            ref = costs[old][key]
            results.append(
                dict(
                    version=v,
                    baseline=old,
                    input=key,
                    reference=ref.mid if ref else None,
                    low=point.low if point else None,
                    mid=point.mid if point else None,
                    high=point.high if point else None,
                    **difference(point, ref),
                )
            )
    for v, old in [*PREVIOUS.items(), ("both", "whole"), ("joint", "whole")]:
        for name, rows, n in (
            ("field", control, 241),
            ("diagnostics", data, 101),
            ("syntax", data, 856),
        ):

            def fetch(record, name=name):
                return (
                    record["tests"]
                    if name == "field"
                    else record["diagnostics"]
                    if name == "diagnostics"
                    else record["additional"]["syntax"]
                )

            delta = list(compare_outputs(v, old, name, fetch(rows[v]), fetch(rows[old])))
            check(len(delta) == n, "output omissions")
            changes.extend(delta)
            summary.append(
                dict(
                    version=v,
                    baseline=old,
                    suite=name,
                    n=n,
                    changed=sum(x["changed"] for x in delta),
                    both_success=sum(x["both_zero"] for x in delta),
                    both_reject=sum(x["status"] == x["original"] == 1 for x in delta),
                    crash=sum(x["crash"] for x in delta),
                    either_crash=sum(bool(x["crash"] or x["original_crash"]) for x in delta),
                )
            )
    return dict(**tables, paired=results, outputs=changes, behavior=summary, activation=activations)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--original", type=Path, default=BASE / "observations")
    p.add_argument("--candidates", type=Path, default=LINT / "candidates")
    p.add_argument("--probes", type=Path, default=LINT / "probes")
    p.add_argument("--source", type=Path, default=ROOT / "factorial")
    p.add_argument("--output", type=Path, default=LINT / "results")
    a = p.parse_args()
    results = evaluate(a.original, a.candidates, a.probes, a.source)
    for name, rows in results.items():
        write(a.output / (name + ".csv"), rows)
        print(name, len(rows))
