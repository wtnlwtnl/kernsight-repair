"""Descriptive comparison of two ratios on different revision pairs. See context/RECOVERY.md."""

from collections import defaultdict

from records import check


def offsets(p, w, j, k):
    check(min(p, w, j, k) > 0 and w > p, "expected positive counts on an increased key")
    half = (j * j * p) >= (k * k * w)
    full = (j * p) >= (k * w)
    check(not full or half, "ratio inequality")
    return int(half), int(full)


def size_test(item, ref):
    check(ref in ("whole", "member"), "denominator")
    p, w = item["initial_parent"], item["initial_whole"]
    v = item["initial_" + ref]
    j = item["action_base"]
    k = item["action_value"]
    check((j is None) == (k is None) == (item["action_sign"] is None), "incomplete pair")
    check(v is not None and v > p, "missing or decreasing reference")
    half = full = near = flagged = None
    if j is not None:
        half, full = offsets(p, v, j, k)
        near = int(500 * abs(j - w) <= w)
        flagged = int(item["action_sign"] == -1)
        check(not flagged or j > k, "increase marked as decrease")
    return dict(
        label=item["label"],
        ref=ref,
        cell=item["cell"],
        group=item["group"],
        parent=p,
        version=v,
        whole=w,
        before=j,
        after=k,
        low_drift=near,
        flagged=flagged,
        half=half,
        full=full,
    )


def summarize(pairs):
    groups = defaultdict(list)
    for item in pairs:
        for name in ("all", item["group"]):
            groups[item["label"], item["ref"], name].append(item)
    for (label, ref, name), subset in groups.items():
        for sample in ("observed", "low_drift"):
            tests = [
                r
                for r in subset
                if r["half"] is not None and (sample == "observed" or r["low_drift"])
            ]
            yield dict(
                label=label,
                ref=ref,
                group=name,
                sample=sample,
                original=len(subset),
                missing=sum(r["before"] is None for r in subset),
                included=len(tests),
                flagged=sum(r["flagged"] for r in tests),
                half=sum(r["half"] for r in tests),
                half_flagged=sum(r["flagged"] * r["half"] for r in tests),
                full=sum(r["full"] for r in tests),
                full_flagged=sum(r["flagged"] * r["full"] for r in tests),
            )


def analyze(rows):
    pairs = []
    for item in rows:
        check((item["group"] == "target") == (item["member_sign"] == 1), "wrong target")
        pairs.append(size_test(item, "whole"))
        if item["group"] == "target":
            pairs.append(size_test(item, "member"))
    return pairs, list(summarize(pairs))
