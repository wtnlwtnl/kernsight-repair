"""Could a simple check for code generation explain the pattern at the symbol reversal?"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

from decision_audit import triples
from records import ROOT, check, rows
from score import write
from transfer_inputs import selected

STRATA = (("profile",), ("profile", "scenario"), ("profile", "benchmark"))
FOLDER = ROOT / "repair/removals"


def comparison(inputs, field):
    check(field in ("matched", "codegen"), "unknown selection rule")
    observed = {r["cell"] for r in inputs if r["improved"]}
    chosen = {r["cell"] for r in inputs if r[field]}
    check(len(inputs) == len({r["cell"] for r in inputs}), "duplicate key")
    return dict(
        rule=field,
        total=len(inputs),
        selected=len(chosen),
        improved=len(observed),
        both=len(chosen & observed),
        selected_only=len(chosen - observed),
        missed=len(observed - chosen),
        neither=len(inputs) - len(chosen | observed),
    )


def stratify(inputs, fields):
    """Both comparison types must exist within the same group. Never fill empty strata."""
    grouped = defaultdict(list)
    for r in inputs:
        if r["codegen"]:
            grouped[tuple(r[k] for k in fields)].append(r)
    n = targets = controls = improves_a = improves_b = a_only = b_only = both = neither = 0
    for items in grouped.values():
        x = [r["improved"] for r in items if r["matched"]]
        y = [r["improved"] for r in items if not r["matched"]]
        if not x or not y:
            continue
        n += 1
        a, b = sum(x), sum(y)
        targets += len(x)
        controls += len(y)
        improves_a += a
        improves_b += b
        a_only += a * (len(y) - b)
        b_only += (len(x) - a) * b
        both += a * b
        neither += (len(x) - a) * (len(y) - b)
    return dict(
        stratum="_".join(fields),
        strata=len(grouped),
        mixed=n,
        target=targets,
        other=controls,
        target_improved=improves_a,
        other_improved=improves_b,
        pairs=a_only + b_only + both + neither,
        target_only=a_only,
        other_only=b_only,
        both=both,
        neither=neither,
    )


def service():
    keys = {r["cell"]: r for r in rows(ROOT / "archive/cells.csv")}
    results = {}
    for item in rows(ROOT / "results/actions.csv"):
        if item["label"] != "abi_revert":
            continue
        cell = item["cell"]
        record = keys[cell]
        group = item["group"]
        check(
            cell not in results
            and group in ("target", "other", "unmatched")
            and item["others_complete"] == "1"
            and item["action_base"]
            and (item["member_sign"] == "1") == (group == "target"),
            "incomplete symbol match or reversal",
        )
        results[cell] = dict(
            cell=cell,
            benchmark=record["benchmark"],
            profile=record["profile"],
            scenario=record["scenario"],
            matched=int(group == "target"),
            in_union=int(group != "unmatched"),
            codegen=int(record["profile"] in ("debug", "opt")),
            improved=int(item["action_sign"] == "-1"),
        )
    check(len(results) == 158 and sum(r["improved"] for r in results.values()) == 77, "service panel")
    return results


def link_option(args):
    options = [a[len("--emit=") :] for a in args if a.startswith("--emit=")]
    options.extend(args[i + 1] for i, v in enumerate(args) if v == "--emit")
    return int(any(x.partition("=")[0] == "link" for v in options for x in v.split(",")))


def local(service_keys, label, original, candidate, mode):
    for k, cfg in sorted(selected().items()):
        r = service_keys[str(k)]
        check(
            all(r[f] == cfg[f] for f in ("benchmark", "profile", "scenario"))
            and bool(r["matched"]) == (cfg["group"] in ("leader", "overlap"))
            and bool(r["in_union"]) == (cfg["group"] != "unmatched"),
            "different panel",
        )
        observed = []
        for tag, folder in (("whole", original), (label, candidate)):
            rec = json.loads((folder / f"{tag}-{k}.json").read_bytes())
            check(rec["label"] == tag and rec["cell"] == k, "different exposure")
            check(link_option(rec["argv"]) == r["codegen"], "unexpected output request")
            observed.append(triples(rec["runs"]))
        before, after = observed
        ref, x = (before[0], after[2]) if mode == "range" else (before[1], after[1])
        yield r | {"improved": int(10000 * x <= 9980 * ref)}


def report(panels):
    keys, overall, strata = [], [], []
    for (label, mode), items in panels.items():
        base = dict(label=label, mode=mode)
        keys.extend({**base, **r} for r in items)
        for sample in ("all", "union"):
            subset = [r for r in items if sample == "all" or r["in_union"]]
            head = dict(**base, scope=sample)
            overall.extend({**head, **comparison(subset, f)} for f in ("codegen", "matched"))
            strata.extend({**head, **stratify(subset, f)} for f in STRATA)
    return dict(profile_keys=keys, profile_rule=overall, profile_strata=strata)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--service-only", action="store_true", help="check the actual revert in the public records"
    )
    p.add_argument("--transfer", type=Path, default=ROOT / "repair/transfer/observations")
    p.add_argument("--deletions", type=Path, default=FOLDER / "observations")
    p.add_argument("--output", type=Path)
    a = p.parse_args()
    dest = a.output or (ROOT if a.service_only else FOLDER) / "results"
    initial = service()
    if a.service_only:
        panels = {("revert", "service"): list(initial.values())}
    else:
        panels = {}
        for name in ("replacement", "drop-a", "joint"):
            for mode in ("median", "range"):
                other = a.deletions if name == "drop-a" else a.transfer
                panels[name, mode] = list(local(initial, name, a.transfer, other, mode))
    for n, records in report(panels).items():
        write(dest / (n + ".csv"), records)
        print(n, len(records))
