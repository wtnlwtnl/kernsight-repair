"""Fit and verify offline breakpoints, then ask which additional matches remain."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import subprocess
from collections import Counter, defaultdict
from itertools import groupby
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory

from bounds import gain_bounds
from history import inspect, read_history
from records import ROOT, X86, Reader, check
from score import write

HORIZONS = (1, 3, 5, 10, 20)
METHODS = ("binseg", "pelt")
WINDOW = 24
HISTORY = ROOT / "history"
FROZEN = HISTORY / "cuts.txt.gz"


def blocks(trace):
    for present, run in groupby(enumerate(trace), lambda pair: pair[1] is not None):
        if present:
            points = list(run)
            if len(points) >= WINDOW:
                yield points[0][0], tuple(v for i, v in points)


def panel(e):
    keys = e.flags()
    if not keys or len(e.common(keys)) != len(keys):
        return (), ()
    names = {e.cells[k]["benchmark"] for k in keys}
    controls = e.common(
        k
        for k, v in e.whole.items()
        if e.cells[k]["target"] == X86 and e.cells[k]["benchmark"] in names and not v.relevant
    )
    return keys, controls


def prefix_ok(e, k, trace, pos):
    return (
        trace is not None
        and pos >= WINDOW
        and pos + max(HORIZONS) <= len(trace)
        and None not in trace[pos - WINDOW : pos + max(HORIZONS)]
        and inspect(e.whole[k], trace, pos, 5) == "ok"
    )


def samples(where, traces, cohort):
    for k, trace in sorted(traces.items()):
        for start, x in blocks(trace):
            yield (0, k, start, 0), x
    for e in cohort:
        pos = where[e.row["version"]]
        check(where[e.row["base"]] == pos - 1, "misaligned base")
        flags, controls = panel(e)
        for k in (*flags, *controls):
            trace = traces.get(k)
            if prefix_ok(e, k, trace, pos):
                for h in HORIZONS:
                    yield (e.pr, k, pos - WINDOW, h), trace[pos - WINDOW : pos + h]


def encode(x):
    return " ".join(map(str, x)).encode("ascii")


def fit(out):
    with TemporaryDirectory() as temp:
        data, results = Path(temp) / "input", Path(temp) / "fitted"
        tags = []
        with data.open("wb") as stream:
            for idx, x in samples(*read_history(HISTORY), Reader().cohort()):
                raw = encode(x)
                tags.append(",".join(map(str, idx)) + "," + hashlib.sha256(raw).hexdigest())
                stream.write(raw + b"\n")
        print("input rows", len(tags), flush=True)
        subprocess.run(
            [
                "R",
                "--vanilla",
                "--slave",
                "--file=" + str(ROOT / "src/locate.R"),
                "--args",
                data,
                results,
            ],
            check=True,
        )
        lines = results.read_text().splitlines()
        raw = "".join(f"{tag}|{line}\n" for tag, line in zip(tags, lines, strict=True)).encode(
            "ascii"
        )
        check(not out.exists(), "use a fresh output file")
        out.write_bytes(gzip.compress(raw, mtime=0))


def unpack(raw, x, method):
    token, *values = raw.split(",")
    cuts = [int(x) for x in values]
    check(token in {"failed", "ok", "constant", "cap"}, "unknown fit status")
    check((token == "constant") == (min(x) == max(x)), "constant series")
    check(cuts == sorted(set(cuts)) and all(0 < i < len(x) for i in cuts), "cut outside series")
    if token in {"constant", "failed"}:
        check(not cuts, "unexpected breakpoints")
    if token == "cap":
        check(method == "binseg" and len(cuts) == 5, "unexpected cap")
    if method == "binseg":
        check(len(cuts) <= 5, "too many cuts")
    return token, cuts


def directions(x, cuts):
    bounds = [0, *cuts, len(x)]
    out = {}
    for a, b, c in zip(bounds, bounds[1:], bounds[2:]):
        delta = sum(x[b:c]) * (b - a) - sum(x[a:b]) * (c - b)
        out[b] = (delta > 0) - (delta < 0)
    return out


def decode(out, series):
    with gzip.open(out, "rt", encoding="ascii") as stream:
        for (idx, x), row in zip(series, stream, strict=True):
            tag, *fits = row.strip().split("|")
            *nums, digest = tag.split(",")
            check(
                tuple(map(int, nums)) == idx and digest == hashlib.sha256(encode(x)).hexdigest(),
                "series key",
            )
            yield (
                idx,
                x,
                [
                    (method, *unpack(raw, x, method))
                    for method, raw in zip(METHODS, fits, strict=True)
                ],
            )


def selection(values):
    return {
        "supported": True,
        "binseg": values[0] > 0,
        "pelt": values[1] > 0,
        "both": min(values) > 0,
    }


def inventory(fits, where, traces, reader):
    full = {}
    short = {}
    stats = defaultdict(Counter)
    versions = {where[e["version"]] for e in reader.events.values()}
    for (event, k, start, h), x, output in decode(fits, samples(where, traces, reader.cohort())):
        signs = []
        good = True
        for method, status, cuts in output:
            labels = directions(x, cuts)
            d = stats[h, method]
            d.update(
                records=1,
                observations=len(x),
                cap=int(status == "cap"),
                constant=int(status == "constant"),
                failed=int(status == "failed"),
                cuts=len(cuts),
                up=sum(y > 0 for y in labels.values()),
                down=sum(y < 0 for y in labels.values()),
                any_cut=int(bool(cuts)),
            )
            good = good and status != "failed"
            signs.append(labels)
        if not good:
            continue
        if event:
            short[event, k, h] = tuple(row.get(WINDOW, 0) for row in signs)
        else:
            for pos in versions.intersection(range(start + 5, start + len(x) - 5 + 1)):
                check((k, pos) not in full, "overlapping runs")
                full[k, pos] = tuple(row.get(pos - start, 0) for row in signs)
    table = [dict(post=horizon, method=method, **d) for (horizon, method), d in stats.items()]
    return full, short, table


def winners(e, keys):
    hits, missing = e.bits(keys)
    check(not any(missing), "missing probe")
    size = {m.number: h.bit_count() for m, h in zip(e.meta, hits, strict=True)}
    best = max(size.values())
    ids = {k for k, v in size.items() if v == best}
    total = 0
    for row in hits:
        total |= row
    return size, ids, total.bit_count(), best


def retained(e, flags, subset):
    before, old, _, limit = winners(e, flags)
    _, ids, union, best = winners(e, subset)
    enabled = bool(subset)
    return dict(
        full=len(flags),
        kept=len(subset),
        best=best,
        union=union,
        gain=union - best,
        covered_before=limit,
        original_ids=" ".join(map(str, sorted(old))),
        best_ids=" ".join(map(str, sorted(ids))) if enabled else "",
        common=int(bool(old & ids)) if enabled else None,
        loss_min=limit - max(before[k] for k in ids) if enabled else None,
        loss_max=limit - min(before[k] for k in ids) if enabled else None,
    )


def full_trigger(e, records, flags):
    agreed = [k for k, pair in records.items() if min(pair) > 0]
    known = len(e.common(agreed))
    bounds = gain_bounds(*e.bits(agreed)) if agreed else None
    return dict(
        event=e.pr,
        available=len(records),
        agreed=len(agreed),
        common=known,
        rust=len(flags),
        rust_kept=len(set(agreed) & set(flags)),
        outside=sum(k not in flags for k in agreed),
        complete=int(bool(agreed) and known == len(agreed)),
        gain_low=bounds.gain_low if bounds else None,
        gain_high=bounds.gain_high if bounds else None,
        keys=" ".join(map(str, sorted(agreed))),
    )


def recompute(where, traces, full, short, cohort):
    audit = []
    by_event = []
    changes = []
    for e in cohort:
        pos = where[e.row["version"]]
        supported = {
            k: full[k, pos]
            for k, obs in e.whole.items()
            if e.cells[k]["target"] == X86
            and (k, pos) in full
            and inspect(obs, traces.get(k), pos, 5) == "ok"
        }
        audit.append(full_trigger(e, supported, e.flags()))
        flags, controls = panel(e)
        if not flags:
            continue
        verdicts = {}
        for group, keys in (("flag", flags), ("control", controls)):
            for k in keys:
                prefixes = [short.get((e.pr, k, h)) for h in HORIZONS]
                if None in prefixes:
                    prefixes = [None] * len(HORIZONS)
                both = [min(d) > 0 for d in prefixes if d is not None]

                def mark(pair):
                    if pair is None:
                        return "na"
                    return "".join("+" if t > 0 else "-" if t < 0 else "0" for t in pair)

                changes.append(
                    dict(
                        event=e.pr,
                        cell=k,
                        kind=group,
                        full=mark(supported.get(k)),
                        **{
                            f"post_{h}": mark(pair)
                            for h, pair in zip(HORIZONS, prefixes, strict=True)
                        },
                        ever=int(any(both)) if both else None,
                        lost_later=int(any(a and not b for a, b in zip(both, both[1:])))
                        if both
                        else None,
                    )
                )
                for h, outcome in zip((0, *HORIZONS), (supported.get(k), *prefixes), strict=True):
                    verdicts[h, k] = selection(outcome) if outcome is not None else {}
        for h in (0, *HORIZONS):
            for rule in ("supported", *METHODS, "both"):
                kept = [k for k in flags if verdicts[h, k].get(rule)]
                matched = sum(bool(verdicts[h, k].get(rule)) for k in controls)
                by_event.append(
                    dict(
                        event=e.pr,
                        post=h,
                        method=rule,
                        controls=len(controls),
                        retained_controls=matched,
                        **retained(e, flags, kept),
                    )
                )
    return audit, by_event, changes


def summary(by_event):
    for h in (0, *HORIZONS):
        for rule in ("supported", *METHODS, "both"):
            r = [k for k in by_event if (k["post"], k["method"]) == (h, rule)]
            d = [k for k in r if k["kept"] > 0]
            yield dict(
                post=h,
                method=rule,
                events=len(r),
                eligible=len(d),
                no_trigger=len(r) - len(d),
                kept=sum(k["kept"] for k in d),
                retained_controls=sum(k["retained_controls"] for k in r),
                positive=sum(k["gain"] > 0 for k in d),
                extra=sum(k["gain"] for k in d),
                conditional=mean(k["gain"] / k["kept"] for k in d) if d else None,
                unconditioned=mean(k["gain"] / k["full"] for k in r),
                disjoint=sum(not k["common"] for k in d),
                can_lose=sum(k["loss_max"] > 0 for k in d),
                loss_low=sum(k["loss_min"] for k in d),
                loss_high=sum(k["loss_max"] for k in d),
            )


def analyze(path):
    if path.resolve() == FROZEN.resolve():
        check(
            hashlib.sha256(path.read_bytes()).hexdigest()
            == (HISTORY / "cuts.sha256").read_text().split()[0],
            "cut checksum",
        )
    where, traces = read_history(HISTORY)
    r = Reader()
    full, short, stats = inventory(path, where, traces, r)
    audit, detail, changes = recompute(where, traces, full, short, r.cohort())
    return dict(
        segmentation_fits=stats,
        segmentation_keys=changes,
        segmentation_panel=detail,
        segmentation_summary=list(summary(detail)),
        segmentation_triggers=audit,
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--fit", type=Path, help="Regenerate fits with R to this new path, then stop")
    ap.add_argument("--cuts", type=Path, default=FROZEN)
    ap.add_argument("--output", type=Path, default=ROOT / "results")
    args = ap.parse_args()
    if args.fit:
        fit(args.fit)
    else:
        for name, rows in analyze(args.cuts).items():
            print(name, len(rows))
            write(args.output / (name + ".csv"), rows)
