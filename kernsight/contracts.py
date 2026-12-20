"""Describe the timing ranges supported by a confirmed rule."""

from . import ranges


def box(level):
    if level < 0:
        return None
    bp = max(0, level - 1)
    return {
        "any_subset_of_local_limits": level >= 1,
        "radius_basis_points": bp if level >= 1 else None,
        "strict_savings_percent": [(ranges.GAIN + s * bp) / 100 for s in (-1, 1)],
        "time_ceiling_multiple": [(ranges.CAP + s * bp) / ranges.SCALE for s in (-1, 1)],
    }
