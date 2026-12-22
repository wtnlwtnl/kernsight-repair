"""Retrospective cost of changing the target list, preserving every PR result once read."""

from __future__ import annotations

from collections import defaultdict
from itertools import product

from attention import dataset
from records import ROOT, check, rows
from reuse import advise, challenges, core, escape, gap, maximal
from score import write

RESULTS = ROOT / "results"


def minimum(doc, truth):
    """Smallest reusable certificate with hindsight, including the all-zero exception."""
    groups, opened, pending, broken = core["inputs"](doc)
    check(
        not opened and not broken and set(truth) == {r[0] for r in pending}, "need an unopened table"
    )
    active = {}
    for name, _, cap in pending:
        h = truth[name]
        possible = set().union(*(g for g, n in zip(groups, cap) if n))
        check(h <= possible and all(len(h & g) <= n for g, n in zip(groups, cap)), "invalid matches")
        if possible:
            active[name] = possible

    answers = []
    family = maximal(truth)
    if family:
        # A certificate that exhibits some matches must fix the union.
        frontier = challenges(groups, family)
        chosen = {n for n, _, cap in pending if escape(frontier, cap) is not None}
        shown = {frozenset(truth[n]) for n in chosen}
        chosen.update(n for n, h in family.items() if frozenset(h) not in shown)
        answers.append(chosen)
    # With no observed match, two rows must not be able to take distinct keys.
    required = {n for n, h in truth.items() if h}
    singleton = defaultdict(set)
    for name, pool in active.items():
        if len(pool) == 1:
            singleton[min(pool)].add(name)
    for keep in (set(), *({n} for n in active), *singleton.values()):
        if required <= keep:
            answers.append(set(active) - keep)
    check(answers, "no certificate")
    return sorted(min(answers, key=len))


def start(panel):
    targets = {
        label: [str(k) for k, t, *_ in panel["keys"] if t == j]
        for j, label in enumerate(("primary", "secondary"))
    }
    doc = dict(
        targets=targets,
        rows=[
            dict(id=str(x["pr"]), counts=list(x["counts"]) if x["counts"] is not None else None)
            for x in panel["rows"]
        ],
    )
    truth = {str(k): set(map(str, v)) for k, v in panel["answers"]["hits"].items()}
    return doc, truth


def reveal(doc, truth, selected):
    """The only interface for releasing a stored outcome to a reader."""
    return dict(
        targets=doc["targets"],
        rows=[
            r | dict(matches=sorted(truth[r["id"]])) if r["id"] in selected else r
            for r in doc["rows"]
        ],
    )


def fixed(doc, truth, goal, seen=()):
    path = list(seen)
    while True:
        state = core["advise"](reveal(doc, truth, path), goal)
        check(not state["assumption_failed"], "undercount")
        if state["stop"]:
            return path
        name = state["next"]
        check(name in truth and name not in path, "bad fixed request")
        path.append(name)


def flexible(doc, truth, policy="staged", seen=()):
    path = list(seen)
    stages = []
    while True:
        state = advise(reveal(doc, truth, path), policy)
        check(not state["violated"], "undercount")
        if state["stop"]:
            check(
                state["gain_on_full_list"] == [gap(truth, set.union(*core["inputs"](doc)[0]))] * 2,
                "wrong final value",
            )
            return path, stages
        name = state["next"]
        check(name in truth and name not in path, "bad flexible request")
        path.append(name)
        stages.append(state["stage"])


def shortcuts(doc, truth, initial):
    """These comparison rules use no challenge search."""
    sign = reveal(doc, truth, initial)
    result = core["advise"](sign)
    check(result["stop"], "initial read path did not settle sign")
    if not result["additional_exists"]:
        return dict.fromkeys(("after_sign", "pairs", "one_cover"), list(initial))
    whole = fixed(doc, truth, "union", initial)
    groups, shown, pending, _ = core["inputs"](reveal(doc, truth, whole))
    ordered = sorted(pending, key=lambda row: -row[1])
    all_visible = initial + [name for name, total, cap in core["inputs"](sign)[2] if total != 0]
    large = whole + [name for name, _, cap in pending if sum(cap) >= 2]
    detail = list(whole)
    for name, _, cap in ordered:
        if sum(cap) < 2:
            continue
        pool = set().union(*(g for g, n in zip(groups, cap) if n))
        if any(pool <= matches for matches in shown.values()):
            continue
        shown[name] = truth[name]
        detail.append(name)
    return dict(after_sign=all_visible, pairs=large, one_cover=detail)


def universal(panel, doc, truth, reference):
    keys = set.union(*core["inputs"](doc)[0])
    g = gap(truth, keys)
    opt = minimum(doc, truth)
    check(advise(reveal(doc, truth, opt))["stop"], "invalid optimum")
    costs = {}
    visits = {}
    for goal, col in (
        ("gain", "display_sign"),
        ("amount", "capacity_exact"),
        ("union", "union_cost"),
    ):
        path = fixed(doc, truth, goal)
        check(len(path) == int(reference[col]), "fixed-target cost changed")
        visits[goal] = path
        costs[goal + "_reads"] = len(path)
        costs[goal + "_enough"] = int(advise(reveal(doc, truth, path))["stop"])
    simple = shortcuts(doc, truth, visits["gain"])
    for trial in simple.values():
        check(
            len(trial) == len(set(trial)) >= len(opt) and advise(reveal(doc, truth, trial))["stop"],
            "shortcut failed",
        )
    after, extra = flexible(doc, truth, seen=visits["union"])
    staged, actions = flexible(doc, truth)
    total, _ = flexible(doc, truth, "total")
    active = [r["id"] for r in doc["rows"] if r["counts"] is None or sum(r["counts"]) > 0]
    check(advise(reveal(doc, truth, active))["stop"], "nonzero rows insufficient")
    check(len(opt) <= min(map(len, (after, staged, total, active))), "minimum cost violated")
    check(g or len(opt) == int(reference["sign_min"]), "zero-panel minimum changed")
    check(actions.count("sign") == costs["gain_reads"], "staged prefix disagrees")
    check(len(after) == len(extra) + costs["union_reads"], "repeated union reads")
    return dict(
        window=panel["window"],
        event=panel["pr"],
        d=len(keys),
        m=len(truth),
        gain=g,
        maximal=len(maximal(truth)),
        **costs,
        **{k: len(v) for k, v in simple.items()},
        **{k + "_rows": " ".join(v) for k, v in simple.items()},
        nonzero=len(active),
        minimum=len(opt),
        staged=len(staged),
        add_union=actions.count("union"),
        add_challenger=actions.count("counterexample"),
        optimal=int(len(staged) == len(opt)),
        total=len(total),
        union_first=len(after),
        minimum_rows=" ".join(opt),
        staged_rows=" ".join(staged),
        total_rows=" ".join(total),
        union_first_rows=" ".join(after),
    )


def restrict(doc, truth, keys):
    return dict(
        targets={t: sorted(keys & set(g)) for t, g in doc["targets"].items()}, rows=doc["rows"]
    ), {n: h & keys for n, h in truth.items()}


def historical(event, doc, truth, menus, prior):
    reads = {}
    gains = {}
    check(set(menus) == set.union(*core["inputs"](doc)[0]), "menu support differs")
    for post in (5, 20):
        ks = {k for k, r in menus.items() if r["post_" + str(post)] == "++"}
        d, t = restrict(doc, truth, ks)
        gains[post] = gap(t, ks)
        reads[post] = fixed(d, t, "gain") if ks else []
        row = prior[event, post]
        check(
            len(ks) == int(row["kept"]) and gains[post] == int(row["gain"]),
            "segmentation decision differs",
        )
        if post == 20:
            late = fixed(d, t, "gain", reads[5]) if ks else reads[5]
    extra = len(late) - len(reads[5])
    return dict(
        event=event,
        kept5=int(prior[event, 5]["kept"]),
        kept20=int(prior[event, 20]["kept"]),
        gain5=gains[5],
        gain20=gains[20],
        early=len(reads[5]),
        late=len(reads[20]),
        separate=len(reads[5]) + len(reads[20]),
        unresolved=int(extra > 0),
        extra=extra,
        reused=len(late),
        changed=int(bool(gains[5]) != bool(gains[20])),
        early_rows=" ".join(reads[5]),
        late_rows=" ".join(reads[20]),
        extra_rows=" ".join(late[len(reads[5]) :]),
    )


def totals(data, fields):
    return {k: sum(r[k] for r in data) for k in fields.split()}


def overall(records):
    for window in ("main", "later"):
        pool = [r for r in records if r["window"] == window]
        for subset, chosen in (
            ("all", pool),
            ("gain", [r for r in pool if r["gain"]]),
            ("zero", [r for r in pool if not r["gain"]]),
        ):
            yield dict(
                window=window,
                subset=subset,
                events=len(chosen),
                **totals(
                    chosen,
                    "m gain_reads gain_enough amount_reads amount_enough union_reads union_enough "
                    "after_sign pairs one_cover nonzero minimum staged add_union add_challenger optimal total union_first",
                ),
            )


def changes(records):
    for scope, batch in (
        ("all", records),
        ("both", [r for r in records if r["kept5"] and r["kept20"]]),
    ):
        transitions = {
            f"p{i}{j}": sum((int(r["gain5"] > 0), int(r["gain20"] > 0)) == (i, j) for r in batch)
            for i, j in product((0, 1), repeat=2)
        }
        yield dict(
            scope=scope,
            events=len(batch),
            **transitions,
            changes_without_new_read=sum(r["changed"] and not r["extra"] for r in batch),
            **totals(batch, "kept5 kept20 changed early late separate unresolved extra reused"),
        )


def main():
    detail = []
    history = []
    menus = defaultdict(dict)
    for r in rows(RESULTS / "segmentation_keys.csv"):
        if r["kind"] == "flag":
            menus[int(r["event"])][r["cell"]] = r
    prior = {
        (int(r["event"]), int(r["post"])): r
        for r in rows(RESULTS / "segmentation_panel.csv")
        if r["method"] == "both" and r["post"] in ("5", "20")
    }
    counts = {int(r["event"]): r for r in rows(RESULTS / "gain_panels.csv")}
    for panel in dataset():
        doc, truth = start(panel)
        event = panel["pr"]
        detail.append(universal(panel, doc, truth, counts.pop(event)))
        if panel["window"] == "main":
            history.append(historical(event, doc, truth, menus.pop(event), prior))
    check(not menus and not counts and len(history) == 73, "incomplete support")
    write(RESULTS / "reuse_panels.csv", detail)
    write(RESULTS / "reuse_summary.csv", list(overall(detail)))
    write(RESULTS / "horizon_reuse.csv", history)
    write(RESULTS / "horizon_reuse_summary.csv", list(changes(history)))


if __name__ == "__main__":
    main()
