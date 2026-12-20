"""Count complete deadline policies under an explicit finite workload distribution.

The table cell for one action and workload is -1 when the job fails,
or a bit mask of met operation limits on a job hit. Outputs are outside
the scope of these calculations. An operation need not correspond to
an editable option.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from itertools import combinations, combinations_with_replacement
from math import comb, prod

from . import deadlines, grades, pilot

METHODS = ("fixed", "switch", "boundary")


def bits(mask):
    while mask:
        item = mask & -mask
        yield item.bit_length() - 1
        mask ^= item


@lru_cache(maxsize=2048)
def down(mask):
    """A bit per deadline selection, including bit zero for the empty selection."""
    if mask <= 0:
        return int(mask == 0)
    return 1 + sum(1 << i for i in pilot.subsets(mask))


def minimal(values):
    keep = []
    for v in sorted(set(values), key=lambda x: (x.bit_count(), x)):
        if not any(v & prev == prev for prev in keep):
            keep.append(v)
    return tuple(keep)


def weights(n):
    """All size-three unordered draws, with the number of orderings."""
    for a, b, c in combinations_with_replacement(range(n), 3):
        yield (a, b, c), 1 if a == c else (3 if a == b or b == c else 6)


@lru_cache(maxsize=8192)
def sequences(n, k, mass):
    """Count sequences delivering k votes to every condition, keeping within-row dependence."""
    width = len(mass[0][0])
    w = sum(c for _, c in mass)
    if width == 1:
        yes = sum(c for v, c in mass if v[0])
        return sum(comb(n, i) * yes**i * (w - yes) ** (n - i) for i in range(k, n + 1))

    # Reserve one binary field per condition. The top bit signals that
    # its count of missed votes just exceeded n-k. A single increment
    # cannot carry beyond the field. Discard that state immediately.
    limit = n - k
    stride = 1 + limit.bit_length()
    high = 1 << (stride - 1)
    unit = sum(1 << (j * stride) for j in range(width))
    bad = unit * high
    initial = unit * (high - limit - 1)
    weights = []
    perfect = 0
    for vector, count in mass:
        delta = sum((1 - v) << (j * stride) for j, v in enumerate(vector))
        if delta:
            weights.append((delta, count))
        else:
            perfect += count
    # First count sequences of non-perfect workloads. Then interleave
    # the remaining perfect workloads at any positions using a binomial.
    states = {initial: 1}
    total = perfect**n
    for j in range(1, n + 1):
        following = {}
        for state, ways in states.items():
            for delta, count in weights:
                resulting = state + delta
                if not resulting & bad:
                    following[resulting] = following.get(resulting, 0) + ways * count
        states = following
        if not states:
            break
        total += comb(n, j) * perfect ** (n - j) * sum(states.values())
    return total


@lru_cache(maxsize=32768)
def probability_count(n, k, w, events):
    if not events or not 0 < k <= n or not all(0 <= x < 1 << w for x in events):
        raise ValueError("Invalid set of required votes")
    if 0 in events or (2 * k > n and any(a & b == 0 for a, b in combinations(events, 2))):
        return 0
    mass = Counter(tuple((x >> i) & 1 for x in events) for i in range(w))
    return sequences(n, k, tuple(sorted(mass.items())))


@lru_cache(maxsize=1024)
def support_masks(width, observations):
    """Zeta transform. Each entry records precisely which named workloads hit."""
    marks = [0] * (1 << width)
    for j, x in enumerate(observations):
        if x >= 0:
            marks[x] |= 1 << j
    for i in range(width):
        step = 1 << i
        for base in range(0, len(marks), 2 * step):
            for idx in range(base, base + step):
                marks[idx] |= marks[idx + step]
    return tuple(marks)


@lru_cache(maxsize=1024)
def majority(width, observations):
    """Bit sets of deadline choices with a strict majority of hits or misses."""
    w = len(observations)
    passed = failed = 0
    for i, event in enumerate(support_masks(width, observations)):
        yes = 2 * event.bit_count()
        if yes > w:
            passed |= 1 << i
        elif yes < w:
            failed |= 1 << i
    return passed, failed


@lru_cache(maxsize=4096)
def border(width, labels):
    """Minimal uncovered selections as a transversal of the omitted deadlines."""
    full = (1 << width) - 1
    masks = (0,)
    for label in labels:
        complement = full ^ label
        masks = minimal(x | 1 << bit for x in masks for bit in bits(complement))
    return masks


@dataclass(frozen=True)
class Decision:
    events: tuple[int, ...]
    correct: bool
    mass: int


@lru_cache(maxsize=1024)
def explicit_mapping(rule):
    return tuple(rule.lookup(j) for j in range(rule.all + 1))


class Population:
    def __init__(self, width, cells):
        if (
            type(width) is not int
            or not 2 <= width <= 10
            or len(cells) not in (4, 8)
            or width < len(cells).bit_length() - 1
        ):
            raise ValueError("Need ten or fewer deadlines and two or three settings")
        self.width = width
        self.w = len(cells[0])
        self.candidates = len(cells).bit_length() - 1
        self.actions = pilot.family(tuple(range(self.candidates)))
        self.table = tuple(tuple(int(x) for x in row) for row in cells)
        self.all = (1 << width) - 1
        self.universe = (1 << (1 << width)) - 1
        self.names = (1 << self.w) - 1
        if (
            not 1 <= self.w <= 10
            or any(
                len(row) != self.w or any(x < -1 or x > self.all for x in row) for row in self.table
            )
            or any(x != -1 for x in self.table[0])
        ):
            raise ValueError("Invalid job or operation event table")
        self.votes = {a: support_masks(width, self.table[a]) for a in self.actions}
        self.good = {}
        self.labels = {}
        for a in self.actions:
            ok = majority(width, self.table[a])[0]
            self.labels[a] = tuple(t for t in self.actions if t != a and t & a == t)
            for t in self.labels[a]:
                ok &= majority(width, self.table[t])[1]
            self.good[a] = ok
        self.outcomes = {}

    def available(self):
        anchor = complete = fixed = simple = False
        for a, ok in self.good.items():
            if not ok & (1 << self.all):
                continue
            anchor = True
            fixed |= ok == self.universe
            choices = ok
            for b in self.labels[a]:
                choices |= self.good[b]
                for j in range(self.width):
                    free = down(self.all ^ (1 << j))
                    if free & self.good[b] == free and (free | ok) == self.universe:
                        simple = True
            complete |= choices == self.universe
        return int(anchor), int(complete), int(fixed or simple), int(fixed)

    def propose(self, draw):
        hits = {a: tuple(self.table[a][i] for i in draw) for a in self.actions}
        m = next((a for a in self.actions if hits[a].count(self.all) >= 2), 0)
        if not m:
            return ()
        same = deadlines.Rule(self.width, m)
        if not self.labels[m]:
            return (same,) * 3
        major = {}
        candidates = {}
        bit = None
        for a in self.labels[m]:
            success = [x for x in hits[a] if x >= 0]
            if len(success) >= 2:
                for left, right in combinations(success, 2):
                    candidates.setdefault(left & right, a)
                if bit is None:
                    j = max(
                        range(self.width),
                        key=lambda j: sum((d | (1 << j)) == self.all for d in success),
                    )
                    bit = (self.all ^ (1 << j), a)
            first, second, third = map(down, hits[a])
            major[a] = (first & second) | (first & third) | (second & third)
        if bit is None:
            return (same,) * 3
        order = self.labels[m]
        case = tuple(
            sorted(
                (
                    (d, a)
                    for d, a in candidates.items()
                    if not any(d != x and d & x == d for x in candidates)
                ),
                key=lambda item: (order.index(item[1]), item[0]),
            )
        )
        rule = deadlines.Rule(self.width, m, case)
        # Cross-check the union and assigned owners by simultaneous set algebra.
        seen = 0
        for d, a in case:
            requested = down(d) & ~seen
            if not requested or requested & ~major[a]:
                raise ValueError("Assigned a deadline not supported by the pilot")
            seen |= requested
        if seen != major[order[0]] | major[order[1]]:
            raise ValueError("Pilot did not preserve the eligible region")
        return same, deadlines.Rule(self.width, m, (bit,)), rule

    def requirements(self, rule):
        """Validate both direct enumeration and the compressed certificate."""
        s = rule.default
        all_votes = {self.votes[s][self.all]}
        for d, a in rule.cases:
            all_votes.add(self.votes[a][d])
        frontier = border(self.width, tuple(d for d, _ in rule.cases))
        for j in frontier:
            for t in self.labels[s]:
                all_votes.add(self.names ^ self.votes[t][j])
        required = minimal(all_votes)
        actual = all(2 * v.bit_count() > self.w for v in required)
        # Independently examine every mask without using monotonicity. The
        # direct set of voters can be larger before discarding redundant tests.
        direct = set()
        for j, a in enumerate(explicit_mapping(rule)):
            direct.add(self.votes[a][j])
            for t in self.labels[a]:
                direct.add(self.names ^ self.votes[t][j])
        if minimal(direct) != required:
            raise ValueError("Explicit and boundary conditions disagree")
        return required, actual

    def decision(self, rule):
        if rule not in self.outcomes:
            required, truth = self.requirements(rule)
            n, k = horizon(self.candidates, rule.default)
            mass = probability_count(n, k, self.w, required)
            if not truth and 20 * mass > self.w**n:
                raise ValueError("Conditional false-claim probability exceeds 5 percent")
            self.outcomes[rule] = Decision(required, truth, mass)
        return self.outcomes[rule]

    def pilots(self):
        # Equal workload columns are exchangeable, also in the pilot.
        groups = {}
        for j in range(self.w):
            signature = tuple(self.table[a][j] for a in self.actions)
            groups.setdefault(signature, []).append(j)
        values = list(groups.values())
        result = Counter()
        for ids, n in weights(len(values)):
            members = [values[i][0] for i in ids]
            result[self.propose(members)] += n * prod(len(values[i]) for i in ids)
        if sum(result.values()) != self.w**3:
            raise ValueError("Incomplete set of pilot outcomes")
        return result

    def calculate(self):
        capacity = longest(self.candidates)
        out = Counter()
        for proposals, frequency in self.pilots().items():
            if not proposals:
                continue
            out["proposal"] += frequency
            anchor = proposals[0].default
            n, k = horizon(self.candidates, anchor)
            scale = self.w ** (capacity - n)
            anchor_events = minimal(
                [
                    self.votes[anchor][self.all],
                    *(self.names ^ self.votes[a][self.all] for a in self.labels[anchor]),
                ]
            )
            anchor_true = all(2 * v.bit_count() > self.w for v in anchor_events)
            amass = probability_count(n, k, self.w, anchor_events) * scale
            out["anchor_issued"] += frequency * amass
            out["anchor_true"] += frequency * amass * int(anchor_true)
            truths = {}
            for name, rule in zip(METHODS, proposals, strict=True):
                test = self.decision(rule)
                counts = test.mass * scale
                if counts > amass:
                    raise ValueError("Complete decisions exceed the original anchor")
                out[name + "_issued"] += counts * frequency
                out[name + "_true"] += counts * frequency * int(test.correct)
                out[name + "_pilot_true"] += frequency * int(test.correct)
                if not test.correct:
                    out[name + "_maximum"] = max(out[name + "_maximum"], counts)
                truths[name] = counts * int(test.correct)
                if name == "boundary" and rule.cases:
                    kind = "one_gate" if rule.single_gate else "other_rule"
                    out[kind] += frequency * truths[name]
            contrast = truths["boundary"] - truths["switch"]
            out["pilot_gain"] += max(contrast, 0) * frequency
            out["pilot_loss"] += max(-contrast, 0) * frequency
            joint = 0
            if truths["boundary"] and truths["switch"]:
                combined = minimal(
                    self.decision(proposals[1]).events + self.decision(proposals[2]).events
                )
                joint = probability_count(n, k, self.w, combined) * scale
            out["gain"] += (truths["boundary"] - joint) * frequency
            out["loss"] += (truths["switch"] - joint) * frequency
            if proposals[1] != proposals[2]:
                out["changed"] += frequency
        if out["gain"] - out["loss"] != out["boundary_true"] - out["switch_true"]:
            raise ValueError("Pilot contrast failed")
        return dict(out)


@lru_cache(maxsize=8)
def horizon(candidates, mask):
    d = grades.design(
        21 if candidates == 3 else 12, 1 << mask.bit_count(), 26 if candidates == 3 else 17
    )
    return d.n, d.k


def longest(candidates):
    return max(horizon(candidates, m)[0] for m in (1, 3))
