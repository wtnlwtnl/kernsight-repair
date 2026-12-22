"""Verify and analyze Rust #165760 source runs. Only the Python standard library is needed."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from collections import defaultdict
from pathlib import Path
from statistics import median

from decisions import DROPS, LETTERS, Menu, cost, decisions, error_summary
from local import abi_checks
from records import ROOT, X86, Reader, check
from score import write
from stability import analyze as sensitivity
from stability import checks as placebos

HERE = ROOT / "factorial"
sys.path.insert(0, str(HERE))
from design import EXPECTED, NEGATIVE, NUMBERS, UI, X, state, variants  # noqa: E402

LOCK = json.loads((HERE / "tree_hashes.json").read_bytes())
HELLO = ("hello_debug", "hello_opt")
INPUTS = (*X, NEGATIVE)
ORDER = tuple(variants())


def summarize_runs(label, runs, link=False):
    keys = HELLO if link else INPUTS
    order = [(k, i) for i in (1, 2, 3) for k in keys]
    random.Random(("link-" if link else "") + "165760:" + label).shuffle(order)
    check([(r["input"], r["repeat"]) for r in runs] == order, "measurement order")
    group = defaultdict(list)
    for i, r in enumerate(runs, 1):
        check(r["status"] == 0 and r["position"] == i and r["started"] <= r["ended"], "unsupported")
        group[r["input"]].append(r)
    return {k: cost(group[k]) for k in keys}


def field_witness(b):
    def lines(diag):
        return {x[0] for x in diag["positions"]}

    return b["status"] == 1 and any(
        r["level"] == "error"
        and lines(r) == {6, 7}
        and {11, 16, 21} <= set().union(*(lines(n) for n in r["children"] if n["level"] == "note"))
        for r in b["reports"]
    )


def diagnostic_witnesses(d):
    for k, n in UI.items():
        check(d[k]["file"] == n and d[k]["status"] in (0, 1), "diagnostic input or tool failure")
    b, c, h = (d[k] for k in "BCD")

    grouped = field_witness(b)
    accepted = c["status"] == 0 and not any(r["level"] == "error" for r in c["reports"])
    path = h["status"] == 0 and any(
        r["level"] == "note"
        and r["message"] == "showing the spans of the path"
        and r["positions"] == [[20, 17, 20, 23]]
        for r in h["reports"]
    )
    return dict(diagnostic=int(grouped), move=int(accepted), path=int(path))


def witnesses(d, symbols):
    behavior = diagnostic_witnesses(d)
    check(len(symbols) == 9 and all(x["supported"] for x in symbols), "unsupported target")
    values = {x["target"].split("-")[-1] + "_" + x["test"]: x["matched"] for x in symbols}
    spelling = values["msvc_assembly_target"] == values["gnu_assembly_target"] == 3
    return dict(
        spelling=int(spelling),
        **behavior,
        all_four=int(spelling and all(behavior.values())),
        **values,
    )


def validate(record, label, first):
    check(label == record["label"], "wrong record")
    source = record["source"]
    check(
        source["tree"] == LOCK[label] and (source["revision"], source["present"]) == state(label),
        "wrong source tree",
    )
    check(
        all(
            record[k] == first[k]
            for k in (
                "inputs",
                "compiler",
                "rustdoc",
                "valgrind",
                "binutils",
                "fixtures",
                "bootstrap",
                "emitted",
            )
        ),
        "different tool or workload",
    )
    check(
        record["bootstrap"] == hashlib.sha256((HERE / "boot.toml.in").read_bytes()).hexdigest(),
        "build flags",
    )
    check(all(record["ui"][k]["sha256"] == first["ui"][k]["sha256"] for k in UI), "different tests")
    check(
        [r["depth"] for r in record["emitted"]] == [1, 4, 8]
        and len({(r["bytes"], r["sha256"]) for r in record["emitted"]}) == 1,
        "different constants",
    )
    checks = abi_checks(label, record["abi"])
    return (summarize_runs(label, record["observations"]), witnesses(record["ui"], checks), checks)


def as_menu(points):
    def context(s):
        return "-" + "".join("0" if x in s else "1" for x in "BCD")

    states = {s: ("Z" if "A" in s else "A") + context(s) for s in DROPS}
    additions = {c: "parent-" + c for c in LETTERS}
    alt = {s: "R" + context(s) for s in DROPS if "A" in s}
    return Menu(points, "parent-0", states, additions, alt)


def contrast(menu, old, new, k):
    a, b = menu.values[old][k], menu.values[new][k]
    ref = menu.values[menu.parent][k].mid
    return dict(
        start=old,
        end=new,
        input=k,
        delta=b.mid - a.mid,
        relative_bp=(b.mid - a.mid) * 10000 / a.mid,
        parent_bp=(b.mid - a.mid) * 10000 / ref,
        min_bp=(b.low - a.high) * 10000 / a.high,
        max_bp=(b.high - a.low) * 10000 / a.low,
    )


def pairs(menu):
    for c in LETTERS:
        for s in DROPS:
            if c in s:
                continue
            plus = "".join(sorted(s + c))
            a, b = menu.states[s], menu.states[plus]
            # Always use absence -> presence to display the cost of keeping an edit.
            for k in INPUTS:
                yield dict(effect=c, pr=NUMBERS[c], context=s, **contrast(menu, b, a, k))
                if c == "A":
                    alt = menu.replacements[plus]
                    yield dict(effect="R", pr=NUMBERS["R"], context=s, **contrast(menu, b, alt, k))
                    yield dict(
                        effect="A_to_R", pr=NUMBERS["R"], context=s, **contrast(menu, a, alt, k)
                    )


def paired_modes(objects, links):
    """Compare link and object costs within each binary, using repeat for W in both."""
    for item in pairs(objects):
        k = item["input"]
        if k not in HELLO:
            continue
        a, b = item["start"], item["end"]
        other = contrast(links, a, b, k)
        oa, ob = objects.values[a][k], objects.values[b][k]
        la, lb = links.values[a][k], links.values[b][k]

        def ratio(numerator, denominator):
            # The difference of two integer products retains even small gaps.
            return 10000 * (numerator - denominator) / denominator

        yield dict(
            effect=item["effect"],
            context=item["context"],
            input=k,
            left="repeat" if a == objects.whole else a,
            right="repeat" if b == objects.whole else b,
            object_bp=item["relative_bp"],
            link_bp=other["relative_bp"],
            excess_bp=ratio(lb.mid * oa.mid, la.mid * ob.mid),
            min_excess_bp=ratio(lb.low * oa.low, la.high * ob.high),
            max_excess_bp=ratio(lb.high * oa.high, la.low * ob.low),
        )


def ranges(paired):
    groups = defaultdict(list)
    for item in paired:
        groups[item["effect"], item["input"]].append(item)
    for (effect, k), cases in groups.items():
        check(len(cases) == 8, "contexts")
        original = next(r for r in cases if r["context"] == "")
        vals = [r["relative_bp"] for r in cases]
        yield dict(
            effect=effect,
            input=k,
            planned=int(EXPECTED.get(k) == effect),
            n=len(vals),
            full_bp=original["relative_bp"],
            full_ir=original["delta"],
            low_bp=min(vals),
            median_bp=median(vals),
            high_bp=max(vals),
            n_up=sum(r > 0 for r in vals),
            separated_up=sum(r["min_bp"] > 0 for r in cases),
            separated_down=sum(r["max_bp"] < 0 for r in cases),
        )


def load(measured, linked):
    def read(path):
        return json.loads(path.read_bytes())

    originals = {}
    true_link = {}
    functional = []
    symbols = []
    counts = []
    first = read(measured / "A-111.json")
    for label in ORDER:
        r = read(measured / (label + ".json"))
        points, witness, tests = validate(r, label, first)
        functional.append(
            dict(
                state=label,
                present=state(label)[1],
                tree=r["source"]["tree"],
                driver=r["binaries"]["driver"],
                **witness,
            )
        )
        symbols.extend(tests)
        originals[label] = points
        items = [("object" if k in HELLO else "shared", k, v) for k, v in points.items()]
        if label != "A-111":
            link = read(linked / (label + ".json"))
            check(
                link["label"] == label
                and link["binaries"] == r["binaries"]
                and link["source"] == r["inputs"]["helloworld.rs"],
                "linking or hash mismatch",
            )
            y = summarize_runs(label, link["runs"], True)
            true_link["A-111" if label == "repeat" else label] = points | y
            items.extend(("link", k, v) for k, v in y.items())
        for mode, k, y in items:
            counts.append(
                dict(
                    state=label,
                    input=k,
                    mode=mode,
                    **y._asdict(),
                    spread_bp=10000 * (y.high - y.low) / y.mid,
                )
            )
    repeated = originals.pop("repeat")
    drift = []
    for k in INPUTS:
        a, b = originals["A-111"][k], repeated[k]
        drift.append(
            dict(
                input=k,
                first=a.mid,
                rebuild=b.mid,
                drift_bp=10000 * (b.mid - a.mid) / a.mid,
                separated=int(a.high < b.low or b.high < a.low),
            )
        )
    obj, link = as_menu(originals), as_menu(true_link)
    matched = as_menu(originals | {obj.whole: repeated})
    mode_effects = list(paired_modes(matched, link))
    check(len(mode_effects) == 96, "incomplete mode pairs")
    return (
        {"object": obj, "link": link},
        dict(builds=functional, checks=symbols, counts=counts, drift=drift, paired_mode=mode_effects),
    )


def summarize(menus, outputs):
    def add(label, mode, rs):
        outputs.setdefault(label, []).extend(dict(mode=mode, **row) for row in rs)

    flags = {r["state"]: r for r in outputs["builds"]}
    for mode, menu in menus.items():

        def allowed(k, menu=menu, mode=mode):
            return {
                v
                for v in menu.edits(True)
                if flags["repeat" if mode == "link" and v == "A-111" else v][k]
            }

        conditions = [
            ("remove", set(flags), (), False),
            ("spell", allowed("spelling"), (), False),
            ("replace", allowed("spelling"), (), True),
            ("all_witnesses", allowed("all_four"), (), True),
        ]
        scopes = {k: (k,) for k in X} | {"all": X}
        choices, frontiers = decisions(menu, scopes, conditions)
        add("decisions", mode, choices)
        add("critical", mode, frontiers)
        names = {k: ("helloworld" if k in HELLO else k) for k in X}
        add("stability", mode, sensitivity(menu, X, conditions, names))
        paired = list(pairs(menu))
        add("pairs", mode, paired)
        add("ranges", mode, ranges(paired))
        add(
            "from_parent",
            mode,
            (
                contrast(menu, menu.parent, v, k)
                for v in menu.values
                if v != menu.parent
                for k in INPUTS
            ),
        )
        errors = list(menu.point_errors(X))
        add("errors", mode, errors)
        add("prediction", mode, (r for r in error_summary(errors) if r["group"] == "common"))
    outputs["variability"] = list(placebos(outputs["counts"]))
    return outputs


def correspondence(tables, e):
    """Identify the service comparison behind each probe without equating the two costs."""
    named = {
        "hello_debug": (186, "helloworld", "debug"),
        "hello_opt": (192, "helloworld", "opt"),
        "unused": (604, "unused-warnings", "check"),
        "derive_doc": (136, "derive", "doc-json"),
    }
    check(e.pr == 165760 and len(e.meta) == 24, "wrong rollup")
    anchors = {(r["mode"], r["input"], r["end"]): r["relative_bp"] for r in tables["from_parent"]}
    for row in tables["ranges"]:
        k, letter, mode = row["input"], row["effect"], row["mode"]
        if letter != EXPECTED.get(k, "D"):
            continue
        if k not in HELLO and mode == "object":
            continue
        member = NUMBERS[letter]
        idx = [m.number for m in e.meta].index(member)
        cell, historical, whole = None, None, None
        if k in named:
            cell, bench, profile = named[k]
            details = e.cells[cell]
            check(
                (details["target"], details["benchmark"], details["profile"], details["scenario"])
                == (X86, bench, profile, "full"),
                "cell dimension",
            )
            obs = e.observed(idx, cell)
            check(obs and obs.hit() and cell in e.flags(), "missing original match")
            historical, whole = 10000 * obs.shift, 10000 * e.whole[cell].shift
        yield dict(
            input=k,
            mode=mode if k in HELLO else "shared",
            effect=letter,
            pr=member,
            cell=cell,
            service_add_bp=historical,
            service_whole_bp=whole,
            parent_add_bp=anchors[mode, k, "parent-" + letter],
            local_whole_bp=anchors[mode, k, "A-111"],
            last_bp=row["full_bp"],
            min_bp=row["low_bp"],
            max_bp=row["high_bp"],
            positive=row["n_up"],
            separated_up=row["separated_up"],
            separated_down=row["separated_down"],
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--measured", type=Path, default=HERE / "observations")
    p.add_argument("--linked", type=Path, default=HERE / "linked")
    p.add_argument("--output", type=Path, default=HERE / "results")
    args = p.parse_args()
    tables = summarize(*load(args.measured, args.linked))
    event = next(e for e in Reader().cohort() if e.pr == 165760)
    tables["correspondence"] = list(correspondence(tables, event))
    for k, t in tables.items():
        write(args.output / (k + ".csv"), t)
    print(len(tables["builds"]), "builds,", len(tables["counts"]) * 3, "counts")
    for r in tables["decisions"]:
        if r["method"] == "observed" and r["scope"] == "all" and r["tolerance"] == "0.2%":
            print(r["mode"], r["condition"], r["min_edits"], r["ties"])
