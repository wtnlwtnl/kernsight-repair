"""Event-time measurements for a trace-based propagation check.

The recorder has no concept of a failure boundary. Names join events to
service slots, span references pair calls and assign observed waiting time.
All time arithmetic within a host uses signed nanoseconds.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

NS = 1_000_000_000
STEP = 10
WARM = 12
BINS = 40
METRICS = {
    "k8s.pod.cpu.usage": ("cpu", 1000.0, "mean"),
    "k8s.pod.memory.working_set": ("memory", 1 / 2**20, "mean"),
    "k8s.container.ready": ("ready", 1.0, "min"),
    "k8s.container.restarts": ("restarts", 1.0, "max"),
}
HEALTH = ("cpu", "memory", "ready", "restarts", "samples", "logs", "log_errors")
DURATION = ("mean", "p90", "max")
SPANS = tuple(f"{s}_{f}" for s in ("server", "client") for f in (*DURATION, "n", "errors"))
LINKED = (
    *(f"local_{f}" for f in DURATION),
    "local_errors",
    *(
        f"{s}_{f}"
        for s in ("incoming", "outgoing")
        for f in (*DURATION, "n", "propagated", "added")
    ),
)
COLUMNS = (*HEALTH, *SPANS, *LINKED)


@dataclass(frozen=True)
class Recording:
    start: int
    services: tuple[str, ...]
    values: np.ndarray  # nonnegative bin x service x channel
    diagnostics: dict[str, int]


def covered(starts, ends, parent, size):
    """Length of the interval union at each server, including concurrent calls."""
    starts, ends, parent = (np.asarray(v, dtype=np.int64) for v in (starts, ends, parent))
    if not (len(parent) == len(starts) == len(ends)) or np.any(ends < starts):
        raise ValueError("Invalid local interval")
    if not len(parent):
        return np.zeros(size, dtype=np.int64)
    if np.any(parent < 0) or np.any(parent >= size):
        raise ValueError("Unknown server")
    idx = np.lexsort((starts, parent))
    s, e, p = starts[idx], ends[idx], parent[idx]
    frontier = pd.Series(e).groupby(p, sort=False).cummax().to_numpy()
    prior = np.where(p[1:] == p[:-1], np.maximum(s[1:], frontier[:-1]), s[1:])
    extra = np.maximum(e - np.r_[s[0], prior], 0)
    total = np.zeros(size, dtype=np.int64)
    np.add.at(total, p, extra)
    return total


def parent_links(trace):
    """Map to an earlier-completing duplicate if a span occurs in two shards.

    The fast path uses globally unique span IDs and checks trace equality.
    In the presence of collisions use the full (trace ID, span ID) key.
    """
    span = pd.Index(trace.span_id)
    if span.is_unique:
        parent = span.get_indexer(trace.parent_span_id)
        keys = trace.trace_id.to_numpy()
        parent[keys != keys[parent]] = -1
    else:
        identifier = pd.MultiIndex.from_frame(trace[["trace_id", "span_id"]])
        reference = pd.MultiIndex.from_frame(trace[["trace_id", "parent_span_id"]])
        parent = identifier.get_indexer(reference)
    return parent


def nesting(parent, service, start, end, server, client):
    """Find local enclosing server through completed local wrapper spans."""
    src = np.flatnonzero(client)
    cur = parent[src]
    last = end[src].copy()
    enclosing = np.full(len(src), -1, dtype=np.int64)
    active = np.arange(len(src))
    # A cap protects against corrupt cyclic traces or implausible wrapper depths.
    for _ in range(64):
        active = active[(cur[active] >= 0) & (service[cur[active]] == service[src[active]])]
        if not len(active):
            break
        found = server[cur[active]]
        target = active[found]
        dest = cur[target]
        inside = (start[src[target]] >= start[dest]) & (last[target] <= end[dest])
        enclosing[target[inside]] = dest[inside]
        active = active[~found]
        if not len(active):
            break
        last[active] = np.maximum(last[active], end[cur[active]])
        cur[active] = parent[cur[active]]
    matched = enclosing >= 0
    return src[matched], enclosing[matched]


def _stamp(frame):
    return frame.time.dt.as_unit("ns").astype("int64").to_numpy()


def _group_stats(out, tag, idx, durations, flags=None):
    if not len(idx):
        return
    data = pd.Series(durations / 1e6).groupby(idx, sort=False)
    for name, y in (("mean", data.mean()), ("p90", data.quantile(0.9)), ("max", data.max())):
        out[tag + "_" + name][y.index] = y.to_numpy()
    if tag != "local":
        out[tag + "_n"] += np.bincount(idx, minlength=len(out[tag + "_n"]))
    if flags is not None:
        out[tag + "_errors"] += np.bincount(idx[flags], minlength=len(out[tag + "_errors"]))


def _clean(frame):
    if frame.empty:
        return frame
    valid = frame.time.notna() & frame.service_name.notna() & (frame.service_name != "")
    return frame[valid] if not valid.all() else frame


def collect(metrics, logs, traces):
    """Summarise recombined telemetry, using the first reporting time as origin."""
    metrics, logs, tr = map(_clean, (metrics, logs, traces))
    if metrics.empty:
        raise ValueError("No metric clock")
    origin = int(_stamp(metrics).min() // NS)
    # A uint64 difference can wrap on a shorter caller. Convert before subtracting.
    valid = tr.duration.between(0, 24 * 3600 * NS) & tr.span_id.notna() & tr.trace_id.notna()
    invalid = int((~valid).sum())
    if invalid:
        tr = tr[valid]
    stamp = _stamp(tr)
    finish = stamp + tr.duration.to_numpy(dtype=np.int64)
    choice = (finish < (origin + BINS * STEP) * NS) & (finish >= origin * NS)
    tr = tr[choice].reset_index(drop=True)
    stamp, finish = stamp[choice], finish[choice]
    duplicates = 0
    if not tr.span_id.is_unique:
        # Resolve duplicate keys once, by first available completion time.
        order = np.argsort(finish, kind="stable")
        repeated = tr.iloc[order].duplicated(["trace_id", "span_id"]).to_numpy()
        duplicates = int(repeated.sum())
        if duplicates:
            keep = np.sort(order[~repeated])
            tr = tr.iloc[keep].reset_index(drop=True)
            stamp, finish = stamp[keep], finish[keep]

    def bins(t):
        return (t - origin * NS) // (NS * STEP)

    def warm_services(frame, times):
        use = (times >= 0) & (times < WARM)
        return set(frame.service_name[use].unique())

    mt, lt, tt = bins(_stamp(metrics)), bins(_stamp(logs)), bins(finish)
    roster = pd.Index(
        sorted(warm_services(metrics, mt) | warm_services(logs, lt) | warm_services(tr, tt))
    )
    n = len(roster)
    if n == 0:
        raise ValueError("No warm services")
    size = BINS * n
    out = {k: np.zeros(size) for k in COLUMNS}
    for k in METRICS.values():
        out[k[0]][:] = np.nan
    ms = roster.get_indexer(metrics.service_name)
    present = (mt >= 0) & (mt < BINS) & (ms >= 0) & np.isfinite(metrics.value.to_numpy())
    key = mt * n + ms
    names = metrics.metric.to_numpy()
    values = metrics.value.to_numpy()
    for label, (var, scale, mode) in METRICS.items():
        sel = present & (names == label)
        if not sel.any():
            out[var][:] = 0
            continue
        y = pd.Series(values[sel]).groupby(key[sel], sort=False).agg(mode)
        out[var][y.index] = np.maximum(0, y.to_numpy() * scale)
        out[var] = pd.DataFrame(out[var].reshape(BINS, n)).ffill().fillna(0).to_numpy().ravel()
        if var == "cpu":
            out["samples"] = np.bincount(key[sel], minlength=size)
    ls = roster.get_indexer(logs.service_name)
    sel = (lt >= 0) & (lt < BINS) & (ls >= 0)
    key = lt[sel] * n + ls[sel]
    err = (
        logs.message[sel]
        .astype("string")
        .str.contains("error|fail|exception|timeout|refused", case=False, regex=True, na=False)
        .to_numpy(dtype=bool)
    )
    out["logs"] = np.bincount(key, minlength=size)
    out["log_errors"] = np.bincount(key[err], minlength=size)

    s = roster.get_indexer(tr.service_name)
    key = tt * n + s
    kind = tr["attr.span_kind"].to_numpy()
    server = kind == "Server"
    client = (kind == "Client") & tr["attr.http.request.method"].notna().to_numpy()
    error = (
        (tr["attr.status_code"].fillna("").str.lower() == "error")
        | (tr["attr.http.response.status_code"].fillna(0) >= 400)
    ).to_numpy(dtype=bool)
    duration = finish - stamp
    for tag, mask in (("server", server), ("client", client)):
        ix = mask & (s >= 0)
        _group_stats(out, tag, key[ix], duration[ix], error[ix])
    parent = parent_links(tr)
    c, p = nesting(parent, s, stamp, finish, server, client & (s >= 0))
    waiting = covered(stamp[c], finish[c], p, len(tr))
    local = duration - waiting
    if (local < 0).any():
        raise AssertionError("Overlapping intervals subtracted twice")
    propagated = np.zeros(len(tr), bool)
    propagated[p[error[c]]] = True
    ix = server & (s >= 0)
    _group_stats(out, "local", key[ix], local[ix], (error & ~propagated)[ix])

    # Join at the later completion. Skew does not enter the duration difference.
    recv = np.flatnonzero(server & (s >= 0) & (parent >= 0) & (s[parent] >= 0) & (s != s[parent]))
    send = parent[recv]
    paired_at = np.maximum(tt[recv], tt[send])
    diff = np.maximum(duration[send] - duration[recv], 0)
    for tag, which in (("incoming", recv), ("outgoing", send)):
        idx = paired_at * n + s[which]
        _group_stats(out, tag, idx, diff)
        for suffix, flag in (
            ("propagated", error[recv] & ~error[send]),
            ("added", error[send] & ~error[recv]),
        ):
            out[tag + "_" + suffix] = np.bincount(idx[flag], minlength=size)
    data = np.stack([out[q] for q in COLUMNS], axis=1).reshape(BINS, n, -1)
    if not np.isfinite(data).all() or (data < 0).any():
        raise ValueError("Non-finite or negative measurement")
    return Recording(
        origin,
        tuple(roster),
        data.astype("f"),
        {
            "spans": len(tr),
            "invalid": invalid,
            "duplicates": duplicates,
            "services": n,
            "clients": int(client.sum()),
            "servers": int(server.sum()),
            "unknown_spans": int((s < 0).sum()),
            "local_matches": len(c),
            "edge_matches": len(recv),
            "non_nested_edges": int(
                np.sum((stamp[recv] < stamp[send]) | (finish[recv] > finish[send]))
            ),
            "longer_receivers": int(np.sum(duration[recv] > duration[send])),
            "no_cpu_bins": int((out["samples"].reshape(BINS, n).sum(axis=1) == 0).sum()),
        },
    )
