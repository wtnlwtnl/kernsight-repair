"""Control for a shared low parent using measured PRs that changed only the tests tree."""

from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path
from statistics import mean

from bounds import gain_bounds, union_masks
from records import ROOT, X86, Reader, check, service_flag
from reference_trees import inspect
from score import write


def detail(sets, n):
    """A mask per configuration. Bits index members."""
    check(n > 0 and all(0 <= v < (1 << n) for v in sets), "invalid match vector")
    covered = sum(bool(m) for m in sets)
    best = max(sum((m >> i) & 1 for m in sets) for i in range(n))
    return dict(union=covered, best=best, gain=covered - best)


def limits(choices, n):
    """Each key permits a chain of nested sets in order of increasing reference.

    For the lower bound, fix a potential best member. Where it can match,
    let it do so. Else minimize coverage. For the upper bound take the
    smallest nonempty set on each key if possible. This weakly maximizes
    all losses at once.
    """
    check(choices and n > 0, "empty decision")
    for masks in choices:
        check(
            masks and 0 <= masks[0] < 1 << n and all(x & y == y for x, y in zip(masks, masks[1:])),
            "not a decreasing chain",
        )
    low = min(sum(bool(m[-1]) and not (m[0] >> i & 1) for m in choices) for i in range(n))
    keep = [min((m for m in mask if m), default=0) for mask in choices]
    high = detail(keep, n)["gain"]

    def transpose(col):
        return [sum(((r[col] >> i) & 1) << j for j, r in enumerate(choices)) for i in range(n)]

    must = transpose(-1)
    can = transpose(0)
    loose = gain_bounds(must, [a ^ b for a, b in zip(must, can)])
    check(loose.gain_low == low <= high <= loose.gain_high, "bounds out of order")
    return low, high, loose.gain_high


def increase(reference, obs):
    return obs.b > reference and service_flag(reference, obs.b, obs.barrier)


def negative_control(e, eligible):
    """The same-build hypothesis is imperfect even for identical non-test trees."""
    keys = [k for k in e.cells if e.cells[k]["target"] == X86]
    flagged = e.flags()
    for i in eligible:
        panel = [e.data[i][k] for k in keys if k in e.data[i]]
        on_d = [e.observed(i, k) for k in flagged if e.observed(i, k)]
        yield dict(
            event=e.pr,
            member=e.meta[i].number,
            n=len(panel),
            up=sum(v.hit() for v in panel),
            down=sum(v.hit(sign=-1) for v in panel),
            up20=sum(v.hit(20) for v in panel),
            up50=sum(v.hit(50) for v in panel),
            d=len(flagged),
            common=len(on_d),
            matches=sum(v.hit() for v in on_d),
            controls=len(eligible),
        )


def flagged_keys(e, eligible):
    """Show corresponding outcomes for every key flagged on a verified control."""
    for i in eligible:
        for k, v in e.data[i].items():
            if e.cells[k]["target"] != X86 or not v.relevant:
                continue
            w = e.whole.get(k)
            available = [e.meta[j].number for j, x in enumerate(e.data) if k in x and x[k].a == v.a]
            positive = [
                e.meta[j].number
                for j, x in enumerate(e.data)
                if k in x and x[k].a == v.a and x[k].hit()
            ]
            baseline = [e.data[t][k].b for t in eligible if k in e.data[t] and e.data[t][k].a == v.a]
            yield dict(
                event=e.pr,
                member=e.meta[i].number,
                cell=k,
                benchmark=e.cells[k]["benchmark"],
                parent=v.a,
                member_value=v.b,
                whole=w.b if w and w.a == v.a else None,
                whole_hit=int(w.hit()) if w and w.a == v.a else None,
                bp=10000 * v.shift,
                controls=len(baseline),
                between_bp=(max(baseline) - min(baseline)) * 10000 / min(baseline),
                available=len(available),
                increasing=len(positive),
                positive_members=" ".join(map(str, positive)),
            )


def rotations(e, eligible):
    if len(eligible) < 3:
        return
    common = set.intersection(*(set(e.data[i]) for i in eligible))
    common = {
        k
        for k in common
        if e.cells[k]["target"] == X86 and len({e.data[i][k].a for i in eligible}) == 1
    }
    for pivot in eligible:
        members = [i for i in eligible if i != pivot]
        keys = [k for k in common if e.data[pivot][k].hit()]
        masks = [sum(int(e.data[i][k].hit()) << j for j, i in enumerate(members)) for k in keys]
        yield dict(
            event=e.pr,
            pseudo_whole=e.meta[pivot].number,
            shared=len(common),
            alternatives=len(members),
            d=len(keys),
            **detail(masks, len(members)),
        )


def score(e, eligible):
    keys = e.flags()
    others = [i for i in range(len(e.data)) if i not in eligible]
    if not keys or not others or e.common(keys) != keys:
        return
    full, _ = e.bits(keys)
    original = union_masks(full).bit_count() - max(m.bit_count() for m in full)
    retained = [full[i] for i in others]
    target = union_masks(retained).bit_count() - max(m.bit_count() for m in retained)
    n = len(others)
    for method in ["split", "shared"]:
        anchors = defaultdict(list)
        choices = []
        for k in keys:
            whole = e.whole[k]
            candidates = [("P", whole.a)] + [
                (str(e.meta[i].number), e.data[i][k].b) for i in eligible
            ]
            lookup = {}
            for name, value in candidates:
                row = 0
                if method == "split" or increase(value, whole):
                    row = sum(int(increase(value, e.data[i][k])) << j for j, i in enumerate(others))
                anchors[name].append(row)
                check(lookup.setdefault(value, row) == row, "tied references disagree")
            choices.append([lookup[key] for key in sorted(lookup)])
        low, high, relaxed = limits(choices, n)
        single = [detail(matches, n) for matches in anchors.values()]
        gains = [s["gain"] for s in single]
        smin, smax = min(gains), max(gains)
        check(low <= smin <= smax <= high, "reference bounds")
        check(gains[0] == target, "baseline disagreement")
        base = dict(
            event=e.pr,
            method=method,
            d=len(keys),
            controls=len(eligible),
            remaining=n,
        )
        summary = dict(
            **base,
            original=original,
            parent=gains[0],
            first=gains[1],
            one_low=smin,
            one_high=smax,
            every=detail([m[-1] for m in choices], n)["gain"],
            any=detail([m[0] for m in choices], n)["gain"],
            low=low,
            high=high,
            relaxed=relaxed,
            volatile_keys=sum(len(set(m)) > 1 for m in choices),
        )
        trials = [
            dict(**base, anchor=anchor, matches=sum(x.bit_count() for x in anchors[anchor]), **r)
            for anchor, r in zip(anchors, single, strict=True)
        ]
        yield summary, trials


def summarize(results):
    for method in ("split", "shared"):
        items = [r for r in results if r["method"] == method]
        check(items, "no eligible events")
        for k in (
            "original",
            "parent",
            "first",
            "one_low",
            "one_high",
            "every",
            "any",
            "low",
            "high",
            "relaxed",
        ):
            yield dict(
                method=method,
                choice=k,
                events=len(items),
                d=sum(r["d"] for r in items),
                positive=sum(r[k] > 0 for r in items),
                mean_gain=mean(r[k] / r["d"] for r in items),
                pooled=sum(r[k] for r in items),
                lost=sum(r["original"] > 0 and r[k] == 0 for r in items),
                gained=sum(r["original"] == 0 and r[k] > 0 for r in items),
                changed=sum(r[k] != r["original"] for r in items),
            )


def analyze(reader):
    trees = list(inspect(reader))
    controls = {(r["event"], r["member"]) for r in trees if r["verified"]}
    phases = []
    flagged = []
    placebo = []
    summary = []
    trials = []
    for e in reader.cohort():
        chosen = [i for i, m in enumerate(e.meta) if (e.pr, m.number) in controls]
        if chosen:
            phases.extend(negative_control(e, chosen))
            flagged.extend(flagged_keys(e, chosen))
            placebo.extend(rotations(e, chosen))
            for panel, details in score(e, chosen):
                summary.append(panel)
                trials.extend(details)
    check(len(phases) == len(controls), "unverified control")
    return dict(
        verified_controls=trees,
        control_flags=phases,
        control_cells=flagged,
        control_rotations=placebo,
        reference_ranges=summary,
        reference_trials=trials,
        reference_summary=list(summarize(summary)),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=ROOT / "results")
    args = p.parse_args()
    for k, rs in analyze(Reader()).items():
        print(k, len(rs))
        write(args.output / (k + ".csv"), rs)
