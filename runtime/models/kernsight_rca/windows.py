"""Shared conservative fast paths for the AMTrace event rankers."""

from __future__ import annotations

import numpy as np


def ordered_times(frame):
    """Index immutable, ascending numeric timestamps once per node."""
    times = frame["t_window"].to_numpy(copy=False)
    if times.dtype not in (np.dtype("float64"), np.dtype("int64")):
        return None
    if not np.isfinite(times).all() or (times[1:] < times[:-1]).any():
        return None
    if times.dtype.kind == "i" and ((times < -(2**53)).any() or (times > 2**53).any()):
        return None
    return times.astype(np.float64, copy=False)


def select_windows(frame, start, end, history, minimum, times=None):
    """Select [start-history, start) and [start, end], keeping input order."""
    lower = start - history
    if times is None or not (np.isfinite(start) and np.isfinite(end) and np.isfinite(lower)):
        t = frame["t_window"]
        normal = frame[(t < start) & (t >= lower)]
        if len(normal) < minimum:
            normal = frame[t < start].tail(minimum * 3)
        return normal, frame[(t >= start) & (t <= end)]

    lo, mid = times.searchsorted([lower, start], side="left")
    hi = times.searchsorted(end, side="right")
    if mid - lo < minimum and minimum > 0:
        lo = max(0, mid - minimum * 3)
    return frame.iloc[lo:mid], frame.iloc[mid:hi]


def finite_matrix(frame):
    """Leave coercion, nulls and less common dtypes to the reference path."""
    if not frame.columns.is_unique or any(
        dt not in (np.dtype("float64"), np.dtype("int64")) for dt in frame.dtypes
    ):
        return None
    values = frame.to_numpy(copy=False)
    if not np.isfinite(values).all():
        return None
    # Preserve distinct integer levels when pandas upcasts a mixed frame.
    if (values >= 2**53).any() or (values <= -(2**53)).any():
        return None
    return values


def finite_frames(normal, abnormal):
    """Retain a feature unless *both* windows are individually constant."""
    if not normal.columns.equals(abnormal.columns) or len(normal) < 2 or len(abnormal) < 1:
        return None
    x, y = finite_matrix(normal), finite_matrix(abnormal)
    if x is None or y is None:
        return None
    keep = (x != x[0]).any(axis=0) | (y != y[0]).any(axis=0)
    cols = normal.columns[keep].tolist()
    return normal[cols].copy(), abnormal[cols].copy()
