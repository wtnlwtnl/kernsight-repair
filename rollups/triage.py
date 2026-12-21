"""Advise which batch comparison to inspect. Input contains only already visible facts.

No network access, study data or third-party modules. See TRIAGE.md for the JSON format.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

GOALS = ("gain", "amount", "union")
TRUST = ("verified", "one-count", "one-row")
ORDERS = ("total", "capacity", "given")


def require(test, message):
    if not test:
        raise ValueError(message)


def unique_object(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate JSON field")
    return obj


def names(values):
    require(
        isinstance(values, list) and all(isinstance(x, str) and x.strip() for x in values),
        "use lists of nonempty string identifiers",
    )
    require(len(set(values)) == len(values), "duplicate key")
    return set(values)


def inputs(doc):
    require(isinstance(doc, dict) and set(doc) == {"targets", "rows"}, "need targets and rows")
    t = doc["targets"]
    require(isinstance(t, dict) and set(t) == {"primary", "secondary"}, "need both target categories")
    categories = names(t["primary"]), names(t["secondary"])
    keys = categories[0] | categories[1]
    require(
        keys and categories[0].isdisjoint(categories[1]), "need disjoint targets, nonempty overall"
    )
    rows = doc["rows"]
    require(isinstance(rows, list) and rows, "need at least one row")
    ids = set()
    opened, pending, violations = {}, [], {}
    for row in rows:
        require(
            isinstance(row, dict) and {"id", "counts"} <= set(row) <= {"id", "counts", "matches"},
            "each row needs id, counts, and optionally matches",
        )
        name, counts = row["id"], row["counts"]
        require(
            isinstance(name, str) and name.strip() and name not in ids, "missing or repeated row ID"
        )
        ids.add(name)
        require(
            counts is None
            or (
                isinstance(counts, list)
                and len(counts) == 2
                and all(type(k) is int and k >= 0 for k in counts)
            ),
            f"invalid counts in {name}",
        )
        caps = [
            len(c) if counts is None else min(counts[j], len(c)) for j, c in enumerate(categories)
        ]
        if "matches" not in row:
            pending.append((name, -1 if counts is None else sum(counts), caps))
        else:
            hits = names(row["matches"])
            require(hits <= keys, f"unknown target in {name}")
            opened[name] = hits
            excess = sum(max(0, len(hits & c) - b) for c, b in zip(categories, caps))
            if excess:
                violations[name] = excess
    return categories, opened, pending, violations


def extrema(total, observed, largest, caps):
    """Solve three integral cut inequalities by bisection for a given set of limits."""
    n_seen = sum(observed)
    cover = max([largest] + [sum(min(n, b) for n, b in zip(observed, x)) for x in caps])
    supply = [
        min(d - n, sum(row[j] for row in caps)) for j, (d, n) in enumerate(zip(total, observed))
    ]
    demands = [*supply, sum(supply)]
    arcs = [[*row, sum(row)] for row in caps]
    lower, upper = largest, sum(total)
    while lower < upper:
        k = (lower + upper) // 2
        if all(sum(min(x[j], k) for x in arcs) >= v for j, v in enumerate(demands)):
            upper = k
        else:
            lower = k + 1
    return n_seen - cover, n_seen + sum(supply) - lower, n_seen + sum(supply)


def scenarios(total, caps, remaining):
    """Try each possible site of an unobserved error, independent of its identity."""
    yield caps
    for i, x in enumerate(caps):
        if remaining == "one-row":
            yield caps[:i] + [total] + caps[i + 1 :]
        if remaining == "one-count":
            for j in range(2):
                if x[j] < total[j]:
                    raised = list(x)
                    raised[j] += 1
                    yield caps[:i] + [raised] + caps[i + 1 :]


def endpoints(groups, opened, pending, remaining, answers):
    """Construct completions using only the visible data, never a stored answer."""
    covered = set().union(*opened.values())
    used = [sorted(group & covered) for group in groups]
    total = list(map(len, groups))
    rows = [name for name, _, _ in pending]
    scenarios_for_answers = list(scenarios(total, [x[2] for x in pending], remaining))

    def outcome(hypothetical, bounds, maximize):
        all_sets = list(opened.values()) + list(hypothetical.values())
        union = len(set().union(*all_sets))
        gain = union - max(map(len, all_sets))
        expected = (bounds[1], bounds[2]) if maximize else (bounds[0], len(covered))
        require((gain, union) == expected, "unable to construct bound witness")
        return dict(union=union, additional=gain, hypothetical=hypothetical)

    def low(i):
        hypothetical = {name: [] for name in rows}
        caps = scenarios_for_answers[i]
        if rows:
            candidate = [used[0][:a] + used[1][:b] for a, b in caps]
            j = max(range(len(rows)), key=lambda t: len(candidate[t]))
            hypothetical[rows[j]] = candidate[j]
        return outcome(hypothetical, answers[i], False)

    def high(i):
        # Use primary slots that displace no secondary capacity first.
        caps = scenarios_for_answers[i]
        limit = answers[i][2] - answers[i][1]
        pool = [sorted(group - covered, reverse=True) for group in groups]
        invented = {name: [] for name in rows}

        def take(name, j, n):
            for _ in range(min(len(pool[j]), n)):
                invented[name].append(pool[j].pop())

        for name, (a, b) in zip(rows, caps):
            take(name, 0, min(a, max(0, limit - b)))
        for name, (a, b) in zip(rows, caps):
            take(name, 0, min(a, limit) - len(invented[name]))
            take(name, 1, min(b, limit - len(invented[name])))
        return outcome(invented, answers[i], True)

    options = range(len(answers))
    smallest = min(options, key=lambda i: answers[i][0])
    biggest = max(options, key=lambda i: answers[i][1:])
    union = max(options, key=lambda i: answers[i][2])
    result = dict(minimum=low(smallest), maximum=high(biggest))
    if answers[biggest][2] != answers[union][2]:
        result["largest_union"] = high(union)
    return result


def advise(doc, goal="gain", trust="verified", order=None, *, witnesses=False):
    order = order or ("total" if goal == "gain" else "capacity")
    require(goal in GOALS and trust in TRUST and order in ORDERS, "unknown decision setting")
    groups, opened, pending, violations = inputs(doc)
    covered = set().union(*opened.values())
    total = list(map(len, groups))
    seen = [len(covered & c) for c in groups]
    need = [d - v for d, v in zip(total, seen)]
    largest = max((len(s) for s in opened.values()), default=0)
    spent = len(violations) if trust == "one-row" else sum(violations.values())
    invalid = spent > int(trust != "verified")
    remaining = "verified" if spent else trust

    # On an observed breach, stop relying on any unread summary.
    caps = [total if invalid else row[2] for row in pending]
    answers = [extrema(total, seen, largest, c) for c in scenarios(total, caps, remaining)]
    lo = min(x[0] for x in answers)
    hi = max(x[1] for x in answers)
    possible = max(x[2] for x in answers)
    decided = {"gain": lo > 0 or hi == 0, "amount": lo == hi, "union": possible == len(covered)}[goal]
    stop = not pending if invalid else decided

    choice = None
    if not stop:
        # List order resolves ties. A suspect zero row can still add a match.
        choices = []
        for name, reported, limits in pending:
            room = sum(min(a, b) for a, b in zip(need, limits))
            improves = goal != "union" and sum(limits) > largest
            if room or improves or remaining != "verified" or invalid:
                choices.append((name, reported, room, sum(limits)))
        require(bool(choices), "decision unresolved but no candidate")
        score = {"given": 0, "total": 1, "capacity": 2 if max(x[2] for x in choices) > 0 else 3}[
            order
        ]
        choice = choices[0][0] if not score else max(choices, key=lambda x: x[score])[0]

    result = dict(
        goal=goal,
        trust=trust,
        order=order,
        opened=len(opened),
        unread=len(pending),
        stop=stop,
        next=choice,
        observed_excess=violations,
        assumption_failed=invalid,
        best_observed=largest,
        additional_bounds=[lo, hi],
        additional_exists=lo > 0 if lo > 0 or hi == 0 else None,
        matched_keys=sorted(covered),
        union_bounds=[len(covered), possible],
        not_yet_matched=sorted(set.union(*groups) - covered),
    )
    if witnesses:
        result["completions"] = (
            None if invalid else endpoints(groups, opened, pending, remaining, answers)
        )
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("file", type=Path, nargs="?", help="JSON state (default stdin)")
    p.add_argument("--goal", choices=GOALS, default="gain")
    p.add_argument("--trust", choices=TRUST, default="verified")
    p.add_argument("--order", choices=ORDERS)
    p.add_argument("--witnesses", action="store_true", help="show hypothetical endpoint completions")
    args = p.parse_args()
    try:
        raw = sys.stdin.buffer.read() if args.file is None else args.file.read_bytes()
        state = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
        result = advise(state, args.goal, args.trust, args.order, witnesses=args.witnesses)
    except (ValueError, OSError) as e:
        p.error(str(e))
    print(json.dumps(result, indent=2, ensure_ascii=True, allow_nan=False))


if __name__ == "__main__":
    main()
