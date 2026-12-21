"""Exact decisions and predictions for small tables of measured compiler variants.

No assumptions about monotonicity, independence or additivity enter the
measured optimum. Only point predictions make an additive assumption.
"""

from __future__ import annotations

import itertools as it
from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction
from statistics import mean, median
from typing import NamedTuple

from records import check

LETTERS = "ABCD"
DROPS = tuple("".join(c) for n in range(5) for c in it.combinations(LETTERS, n))
GRID = {"0.1%": 10, "0.2%": 20, "0.5%": 50, "1%": 100}


class Cost(NamedTuple):
    low: int
    mid: int
    high: int


def cost(runs):
    check(sorted(r["repeat"] for r in runs) == [1, 2, 3], "missing repetition")
    counts = sorted(r["instructions"] for r in runs)
    check(all(type(n) is int and n > 0 for n in counts), "bad instruction count")
    return Cost(*counts)


@dataclass(frozen=True)
class Menu:
    # Actual builds, keyed by their original label. Replacement states,
    # if present, must be disjoint from pure removal states.
    values: dict[str, dict]
    parent: str
    states: dict[str, str]  # removed letters -> version
    additions: dict[str, str]  # letter -> parent with exactly that change
    replacements: dict[str, str] | None = None  # replaced A plus removed B,C,D

    def __post_init__(self):
        check(set(self.states) == set(DROPS) and len(set(self.states.values())) == 16, "not a 4-cube")
        check(set(self.additions) == set(LETTERS), "incomplete parent controls")
        names = set(self.states.values()) | set(self.additions.values()) | {self.parent}
        if self.replacements:
            check(set(self.replacements) == {s for s in DROPS if "A" in s}, "replacement contexts")
            check(len(set(self.replacements.values()) - names) == 8, "repeated replacement")
            names.update(self.replacements.values())
        check(names == self.values.keys(), "measured choices and names disagree")
        check(
            all(row.keys() == self.values[self.parent].keys() for row in self.values.values()),
            "sparse input",
        )
        if self.complete:
            check(
                all(self.additions[i] == self.states[LETTERS.replace(i, "")] for i in LETTERS),
                "mismatched anchor",
            )
        else:
            check(
                not (set(self.additions.values()) | {self.parent}) & set(self.states.values()),
                "partial overlap",
            )

    @property
    def whole(self):
        return self.states[""]

    @property
    def complete(self):
        """Whether the removal cube spans the entire rollup, including the true parent."""
        return self.states[LETTERS] == self.parent

    @property
    def models(self):
        return ("constant", "subtract", "backout") + (("remain",) if self.complete else ())

    def edits(self, allow_replacement=False):
        out = {v: len(k) for k, v in self.states.items()}
        if allow_replacement:
            check(self.replacements, "no forward replacements")
            out.update({v: len(k) for k, v in self.replacements.items()})
        return out

    def predict(self, model, drop, key):
        check(model in self.models and drop in DROPS, "unavailable prediction")

        def y(name):
            return self.values[name][key].mid

        p, w = y(self.parent), y(self.whole)
        if model == "constant":
            return w
        if model == "subtract":
            return w - sum(y(self.additions[c]) - p for c in drop)
        if model == "backout":
            return w - sum(w - y(self.states[c]) for c in drop)
        return p + sum(y(self.additions[c]) - p for c in LETTERS if c not in drop)

    def point_errors(self, group):
        for drop, name in self.states.items():
            for key in group:
                for model in self.models:
                    y = self.values[name][key].mid
                    p = self.values[self.parent][key].mid
                    hat = self.predict(model, drop, key)
                    used = {self.whole, self.parent}
                    if model in ("remain", "subtract"):
                        used.update(self.additions.values())
                    if model == "backout":
                        used.update(self.states[c] for c in LETTERS)
                    common = len(drop) == 2 if self.complete else len(drop) >= 2
                    check(not (common and name in used), "leakage on common set")
                    yield dict(
                        state=name,
                        removed=drop,
                        n=len(drop),
                        input=key,
                        model=model,
                        parent=p,
                        observed=y,
                        raw_prediction=hat,
                        anchor=int(name in used),
                        common=int(common),
                        error_bp=10000 * (hat - y) / p,
                    )

    def excesses(self, inputs, gains=(), *, method="observed", replace=False):
        """Return the exact rational excess for each candidate, relative to each requested reference."""
        check(inputs and not set(inputs) & set(gains), "contradictory inputs")
        check(
            method in ("observed", "range", "favorable") or (not replace and method in self.models),
            "method",
        )
        name_to_drop = {v: k for k, v in self.states.items()}
        out = {}
        for name in self.edits(replace):
            row = {}
            for key in (*inputs, *gains):
                ref = self.whole if key in gains else self.parent
                r = self.values[ref][key]
                y = self.values[name][key]
                if name == ref:
                    delta = Fraction(0)
                elif method == "range":
                    delta = Fraction(y.high - r.low, r.low)
                elif method == "favorable":
                    delta = Fraction(y.low - r.high, r.high)
                else:
                    v = y.mid
                    if method != "observed" and name not in (self.whole, self.parent):
                        v = self.predict(method, name_to_drop[name], key)
                    delta = Fraction(v - r.mid, r.mid)
                row[key] = delta
            out[name] = row
        return out


def error_summary(rows):
    """The broad set only applies in the second case to models without parent additions."""
    data = defaultdict(list)
    for r in rows:
        if r["common"]:
            data[r["model"], "common"].append(r)
        if 2 <= r["n"] <= 3 and r["model"] in ("constant", "backout"):
            check(not r["anchor"], "test uses training value")
            data[r["model"], "two_or_three"].append(r)
    for (model, group), block in data.items():
        errors = [abs(row["error_bp"]) for row in block]
        yield dict(
            model=model,
            group=group,
            n=len(errors),
            mae_bp=mean(errors),
            median_abs_bp=median(errors),
            max_abs_bp=max(errors),
            bias_bp=mean(row["error_bp"] for row in block),
        )


class Solutions(NamedTuple):
    size: int | None
    ties: tuple[str, ...]

    def report(self):
        return dict(min_edits=self.size if self.ties else "none", ties=" ".join(self.ties))


def best(passing, edits):
    options = sorted((edits[name], name) for name in passing)
    if not options:
        return Solutions(None, ())
    size = options[0][0]
    return Solutions(size, tuple(name for n, name in options if n == size))


def passing(excess, eligible, tolerance):
    return {
        name
        for name, row in excess.items()
        if name in eligible and all(delta <= tolerance[key] for key, delta in row.items())
    }


def thresholds(inputs, gains=(), transferred=None):
    for pct, bp in GRID.items():
        yield pct, {k: Fraction(bp, 10000) for k in (*inputs, *gains)}
    if transferred:
        yield "service", {k: transferred[k] for k in (*inputs, *gains)}


def critical(excess, eligible, edits):
    for name, row in excess.items():
        maximum = max(row.values())
        worst = " ".join(str(k) for k, v in row.items() if v == maximum)
        yield dict(
            state=name,
            edits=edits[name],
            functional=int(name in eligible),
            worst=worst,
            max_excess_bp=10000 * float(maximum),
            required_bp=10000 * max(float(maximum), 0.0),
        )


def decisions(menu, cohorts, constraints, *, transferred=None):
    """One measured and projected table per scope and witness requirement.

    constraints entries are (name, list of eligible builds, extra protected
    workloads, whether to include replacement builds).
    """
    choices = []
    frontiers = []
    for scope, inputs in cohorts.items():
        for condition, eligible, gains, replace in constraints:
            base = dict(scope=scope, condition=condition, targets=len(inputs), gains=len(gains))
            edits = menu.edits(replace)
            methods = ("observed", "range") + (() if replace else menu.models)
            truth_by_level = {}
            for method in methods:
                excess = menu.excesses(inputs, gains, method=method, replace=replace)
                if method in ("observed", "range"):
                    frontiers.extend(
                        dict(**base, method=method, **r) for r in critical(excess, eligible, edits)
                    )
                for pct, caps in thresholds(inputs, gains, transferred):
                    passed = passing(excess, eligible, caps)
                    choice = best(passed, edits)
                    if method == "observed":
                        truth_by_level[pct] = (passed, choice)
                    truth, optimum = truth_by_level[pct]
                    choices.append(
                        dict(
                            **base,
                            tolerance=pct,
                            method=method,
                            **choice.report(),
                            n_feasible=len(passed),
                            feasible=" ".join(sorted(passed)),
                            extra=len(passed - truth),
                            missed=len(truth - passed),
                            size_agrees=int(choice.size == optimum.size),
                            ties_agree=int(choice.ties == optimum.ties),
                            invalid_ties=len(set(choice.ties) - truth),
                        )
                    )
    return choices, frontiers


def monotonicity(states, passed):
    """Adjacent pairs where deleting one additional member loses feasibility."""
    return [
        (name, states["".join(sorted(s + c))])
        for s, name in states.items()
        if name in passed
        for c in LETTERS
        if c not in s and states["".join(sorted(s + c))] not in passed
    ]
