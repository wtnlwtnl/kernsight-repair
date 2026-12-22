"""Replay observable stability versus certificates on an identical order of details.

See context/PLATEAU.md. No fitting, unread outcomes, stopping on empty prefixes
for heuristics, or comparison with testing-time mutation scores.
"""

from __future__ import annotations

from itertools import groupby

from attention import dataset
from gain_bounds import Panel
from records import ROOT, check, rows
from reuse import maximal
from score import write

RUNS = (1, 2, 3, 5)
MEASURES = ("cardinality", "family", "union")
TARGETS = ("sign", "union", "amount")
RESULTS = ROOT / "results"


def trail(panel, lookup):
    """Yield states before and after each opening. Never look ahead to obtain them."""
    known, details = {}, {}
    lengths = dict.fromkeys(MEASURES, 0)
    previous = {}
    candidates = [i for i in panel.display if any(panel.bounds[i])]
    for cost in range(len(candidates) + 1):
        if cost:
            i = candidates[cost - 1]
            details[i] = mask = lookup(i)
            known[i] = frozenset(j for j in range(panel.full.bit_length()) if mask >> j & 1)
        state = panel.evaluate(details)
        family = frozenset(maximal(known).values())
        measures = dict(cardinality=len(family), family=family, union=state.count)
        if state.count:
            lengths = {m: lengths[m] + 1 if measures[m] == previous.get(m) else 0 for m in MEASURES}
            previous = measures
        yield state, lengths, tuple(details)


def stopped(steps):
    """First eligible opening for each rule. Record whether it fired by exhaustion."""
    events = [(s, counts) for s, counts, _ in steps]
    tests = [("first", 0, [bool(s.count) for s, _ in events])]
    tests.extend((kind, k, [c[kind] >= k for _, c in events]) for kind in MEASURES for k in RUNS)
    tests.extend(
        ("bound_" + name, 0, [getattr(s, attr) for s, _ in events])
        for name, attr in zip(TARGETS, ("sign", "union_exact", "exact"), strict=True)
    )
    for name, k, reached in tests:
        yield name, k, reached.index(True) if any(reached) else len(events) - 1, any(reached)


def evaluate(panel, lookup, keys, members, window, event):
    states = list(trail(panel, lookup))
    end, _, order = states[-1]
    check(end.union_exact and end.exact, "unresolved after all relevant rows")
    answers = []
    for rule, k, cost, triggered in stopped(states):
        state, _, opened = states[cost]
        observed = state.count - state.largest
        check(
            state.low <= min(observed, end.low) <= max(observed, end.low) <= state.high
            and state.count <= end.count,
            "answers outside interval",
        )
        missed = end.count - state.count
        wrong = dict(
            sign=int(bool(observed) != bool(end.low)),
            union=int(missed > 0),
            amount=int(observed != end.low),
        )
        uncertain = dict(
            sign=int(not state.sign), union=int(not state.union_exact), amount=int(not state.exact)
        )
        check(all(wrong[t] <= uncertain[t] for t in TARGETS), "invalid early stop")
        if rule.startswith("bound_"):
            check(not uncertain[rule[6:]], "failed certificate")
        answers.append(
            dict(
                window=window,
                event=event,
                rule=rule,
                k=k,
                candidates=len(order),
                flags=len(keys),
                true_union=end.count,
                true_gain=end.low,
                reads=cost,
                triggered=int(triggered),
                early=int(cost < len(order)),
                gain=observed,
                lower=state.low,
                upper=state.high,
                missed=missed,
                false_positive=int(observed and not end.low),
                false_negative=int(not observed and bool(end.low)),
                **{"wrong_" + t: wrong[t] for t in TARGETS},
                **{"uncertain_" + t: uncertain[t] for t in TARGETS},
                inspected=" ".join(str(members[i]) for i in opened),
            )
        )
    return answers


def replay(batch, gain, union):
    keys = [r[0] for r in batch["keys"]]
    primary = sum(1 << j for j, item in enumerate(batch["keys"]) if item[1] == 0)
    members = [r["pr"] for r in batch["rows"]]
    detail = batch["answers"]["hits"]
    panel = Panel([r["counts"] for r in batch["rows"]], primary, len(keys), range(len(members)))

    def read(i):
        hits = set(detail[members[i]])
        check(hits <= set(keys), "target list changed")
        return sum(1 << j for j, key in enumerate(keys) if key in hits)

    results = evaluate(panel, read, keys, members, batch["window"], batch["pr"])
    for i in set(panel.path) - set(panel.active):
        check(read(i) == 0, "skipped a match")
    costs = {r["rule"]: r["reads"] for r in results if r["rule"].startswith("bound_")}
    check(
        results[0]["true_union"] == int(union["attainable"])
        and results[0]["true_gain"] == int(gain["gain"])
        and costs["bound_union"] >= int(union["display"])
        and costs["bound_sign"] >= int(gain["display_sign"])
        and costs["bound_amount"] >= int(gain["display_exact"]),
        "disagreement with certificate replay",
    )
    return results


def summary(data):
    def group(r):
        return r["window"], r["rule"], r["k"]

    metrics = (
        "candidates",
        "true_union",
        "reads",
        "triggered",
        "early",
        "missed",
        "false_positive",
        "false_negative",
        *("wrong_" + t for t in TARGETS),
        *("uncertain_" + t for t in TARGETS),
    )
    for (window, rule, k), part in groupby(sorted(data, key=group), group):
        items = list(part)
        targets = (rule[6:],) if rule.startswith("bound_") else TARGETS
        fields = {"candidates", "reads", "early", "triggered", "true_union"}
        for t in targets:
            fields.update(["wrong_" + t, "uncertain_" + t])
        if "union" in targets:
            fields.add("missed")
        if "sign" in targets:
            fields.update(["false_positive", "false_negative"])
        yield dict(
            window=window,
            rule=rule,
            k=k,
            events=len(items),
            **{m: sum(x[m] for x in items) if m in fields else "" for m in metrics},
        )


def main():
    gain = {int(x["event"]): x for x in rows(RESULTS / "gain_panels.csv")}
    union = {int(x["event"]): x for x in rows(RESULTS / "certificate_costs.csv")}
    out = []
    for batch in dataset():
        event = batch["pr"]
        out.extend(replay(batch, gain.pop(event), union.pop(event)))
    check(not gain and not union, "coverage")
    write(RESULTS / "plateau_panels.csv", out)
    write(RESULTS / "plateau_summary.csv", list(summary(out)))


if __name__ == "__main__":
    main()
