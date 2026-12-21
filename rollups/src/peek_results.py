"""Check parser repairs against the same targets, syntax outputs and crate inputs."""

from __future__ import annotations

import argparse
import json
import random
import re
from collections import defaultdict
from fractions import Fraction
from pathlib import Path

from decisions import cost
from factorial_results import HELLO, X, summarize_runs, validate, witnesses
from local import abi_checks
from records import ROOT, check
from repair_results import BASE, BENCHMARKS, BUILDS, SPEC, difference, read_runs, review
from score import write


def read(p):
    return json.loads(p.read_bytes())


def inputs(before, name):
    """Retrieve one source-compiled state with matching object and link profiles."""
    point = read(before / "observations" / (name + ".json"))
    first = read(before / "observations/A-111.json")
    values, tests, _ = validate(point, name, first)
    linked = read(before / "linked" / (name + ".json"))
    check(linked["label"] == name and linked["binaries"] == point["binaries"], "output pairing")
    check(linked["source"] == point["inputs"]["helloworld.rs"], "hello checksum")
    for raw in set(BENCHMARKS.values()):
        check(point["inputs"][raw + ".rs"] == SPEC["inputs"][raw]["sha256"], "suite checksum")
    for k in ("path1", "path8"):
        check(SPEC["inputs"][k]["sha256"] == point["inputs"][k + ".rs"], "path checksum")
    links = summarize_runs(name, linked["runs"], True)
    return dict(object=values, link=values | links), tests, point


def syntax(label, rows, ref):
    for item, x, y in zip(SPEC["syntax"]["files"], rows, ref, strict=True):
        check(x["name"] == item["name"] == y["name"], "wrong syntax test")
        check(
            re.fullmatch(r"[0-9a-f]{64}", x["stdout"]) and re.fullmatch(r"[0-9a-f]{64}", x["stderr"]),
            "syntax digest",
        )
        check(x["out_bytes"] >= 0 and x["err_bytes"] >= 0, "output length")
        check(x["status"] in (0, 1) or x["crash"], "unexpected status")
        fields = ("status", "stdout", "stderr")
        yield dict(
            version=label,
            name=item["name"],
            source_bytes=item["bytes"],
            status=x["status"],
            whole_status=y["status"],
            crash=x["crash"],
            same_status=int(x["status"] == y["status"]),
            same_ast=int(x["stdout"] == y["stdout"]),
            same_diagnostics=int(x["stderr"] == y["stderr"]),
            output=int(x["out_bytes"] > 0),
            both_status0=int(x["status"] == y["status"] == 0),
            different=int(any(x[k] != y[k] for k in fields)),
        )


def extra_counts(label, d, kind):
    group = defaultdict(list)
    if kind == "link":
        names = HELLO
        seed = "additional:" + label
    else:
        # Same insertion order as the pinned six-crate experiment.
        names = ("itoa", "ryu", "arrayvec", "smallvec", "memchr", "unicode-ident")
        seed = "162487-" + label
    order = [(n, r) for r in (1, 2, 3) for n in names]
    random.Random(seed).shuffle(order)
    for pos, ((name, rep), q) in enumerate(zip(order, d[kind], strict=True), 1):
        check(
            q["position"] == pos and d["started"] <= q["started"] <= q["ended"] <= d["ended"],
            "time order",
        )
        if kind == "link":
            check((q["input"], q["repeat"]) == (name, rep), "link sequence")
        else:
            check((q["crate"], q["repetition"]) == (name, rep), "metadata sequence")
            check(q["version"] == SPEC["libraries"][name]["version"], "wrong crate")
        if not q["status"]:
            group[name].append(dict(repeat=rep, instructions=q["instructions"]))
    return {k: cost(group[k]) if len(group[k]) == 3 else None for k in names}


def maximum(points, parent, policy):
    """Largest of the five exact, parent-relative excesses, with zero as a floor."""
    check(policy in ("low", "median", "high"), "unknown range policy")
    idx = ("low", "median", "high").index(policy)
    if any(points[k] is None for k in X):
        return None, []
    cap = {}
    for k in X:
        denom = parent[k][2 - idx]
        cap[k] = Fraction(points[k][idx] - denom, denom)
    largest = max(Fraction(), *cap.values())
    return largest, [k for k, v in cap.items() if v == largest and largest > 0]


def contract(label, mode, points, parent, passed):
    for p in ("low", "median", "high"):
        cap, inputs_ = maximum(points, parent, p)
        for b in (10, 20, 50, 100):
            within = None if cap is None else int(cap * 10000 <= b)
            yield dict(
                version=label,
                mode=mode,
                estimate=p,
                cap_bp=b,
                required_pct=None if cap is None else 100 * float(cap),
                bottleneck=" ".join(inputs_),
                performance=within,
                behavior=passed,
                feasible=int(bool(within) and bool(passed)) if within is not None else None,
            )


def evaluate(folder, source):
    data = {name: read(folder / (name + ".json")) for name in BUILDS}
    return evaluate_records(data, source)


def evaluate_records(data, source):
    parent, _, ref = inputs(source, "parent-0")
    config = read(ROOT / "case/assets.json")
    reference = (ROOT / "case/observations/base.jsonl").read_text().splitlines()
    editions = {
        q["crate"]: q["edition"] for q in map(json.loads, reference) if q["kind"] == "profile"
    }
    for name, item in SPEC["libraries"].items():
        check(all(item[k] == v for k, v in config[name + ".crate"].items()), "crate inventory")
    summary, detail, bindings, requirements, crates, comparisons = [], [], [], [], [], []
    seen = {}
    costs = {}
    for name, record in data.items():
        behavior, diagnostics = review(name, record, data["whole"])
        values, _ = read_runs(name, record, seen)
        d = record["additional"]
        check(
            record["runs"][-1]["ended"] <= d["started"] <= d["ended"] <= record["ended"],
            "extra block",
        )
        check(
            ref["fixtures"] == d["fixtures"]
            and ref["compiler"] == record["compiler"]
            and ref["valgrind"] == record["valgrind"],
            "reference version mismatch",
        )
        ab = abi_checks(name, d["abi"])
        flags = witnesses(record["ui"], ab)
        bindings.extend(ab)
        s = list(syntax(name, d["syntax"], data["whole"]["additional"]["syntax"]))
        detail.extend(s)
        metadata = extra_counts(name, d, "metadata")
        links = extra_counts(name, d, "link")
        check(set(metadata) == set(SPEC["libraries"]), "crate roster")
        check(
            all(q["edition"] == editions[q["crate"]] for q in d["metadata"]),
            "different crate edition",
        )
        check(behavior["changed"] == sum(r["different"] for r in diagnostics), "diagnostic count")
        summary.append(
            dict(
                version=name,
                **flags,
                diagnostics=len(diagnostics),
                changed=behavior["changed"],
                crash=behavior["crash"],
                ast=len(s),
                exited_zero=sum(r["status"] == 0 for r in s),
                ast_written=sum(r["output"] for r in s),
                same_success=sum(r["both_status0"] and not r["different"] for r in s),
                ast_changed=sum(1 - r["same_ast"] for r in s),
                stderr_changed=sum(1 - r["same_diagnostics"] for r in s),
                ast_or_error_changed=sum(r["different"] for r in s),
                ast_crash=sum(r["crash"] for r in s),
            )
        )
        costs[name] = {"object": values, "link": values | links, "metadata": metadata}
        for mode in ("object", "link"):
            requirements.extend(
                contract(name, mode, costs[name][mode], parent[mode], flags["all_four"])
            )
    # R alone in its original experimental context. Keep separate from the six new builds.
    costs["R-111"], r_tests, _ = inputs(source, "R-111")
    for mode in ("object", "link"):
        requirements.extend(
            contract("R-111", mode, costs["R-111"][mode], parent[mode], r_tests["all_four"])
        )
    for name, groups in costs.items():
        for k, v in groups.get("metadata", {}).items():
            base = costs["whole"]["metadata"][k]
            crates.append(
                dict(
                    version=name,
                    library=k,
                    whole=base.mid if base else None,
                    low=v.low if v else None,
                    mid=v.mid if v else None,
                    high=v.high if v else None,
                    **difference(v, base),
                )
            )
        for mode in ("object", "link"):
            for k in X:
                v = groups[mode][k]
                refs = {
                    "parent": parent[mode][k],
                    "whole": costs["whole"][mode][k],
                    "R-111": costs["R-111"][mode][k],
                }
                for key, b in refs.items():
                    comparisons.append(
                        dict(
                            version=name,
                            mode=mode,
                            input=k,
                            baseline=key,
                            count=v.mid if v else None,
                            reference=b.mid if b else None,
                            **difference(v, b),
                        )
                    )
    return dict(
        syntax=detail,
        extended_behavior=summary,
        symbols=bindings,
        requirements=requirements,
        libraries=crates,
        five_inputs=comparisons,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--observed", type=Path, default=BASE / "observations")
    p.add_argument("--source", type=Path, default=ROOT / "factorial")
    p.add_argument("--output", type=Path, default=BASE / "results")
    args = p.parse_args()
    for label, rows in evaluate(args.observed, args.source).items():
        write(args.output / (label + ".csv"), rows)
        print(label, len(rows))
