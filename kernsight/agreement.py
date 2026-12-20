"""Compare the *actions* of two ordered deadline rules on a shared set of stages."""

from .deadlines import Rule


def disagreement(left: Rule, right: Rule, retained: tuple[int, ...] | None = None):
    """Return an original-width disagreement mask, or None on exact agreement.

    'retained' lists left-stage indices in the order used on the right.
    All other deadlines on the left are waived. The edit bits must use
    identical identifiers in the two rules. Compare only proposed maps.
    This does not certify either set of timings or even the new anchor.
    """
    if retained is None:
        retained = tuple(range(left.width))
    if (
        len(retained) != right.width
        or any(type(i) is not int or i < 0 or i >= left.width for i in retained)
        or len(set(retained)) != len(retained)
    ):
        raise ValueError("Expected one distinct original index per retained stage")

    def lift(s):
        return sum(1 << i for j, i in enumerate(retained) if s >> j & 1)

    def project(s):
        return sum(1 << j for j, i in enumerate(retained) if s >> i & 1)

    # For any differing input, enlarge it to the intersection of the
    # two selected cover sets. Earlier cases cannot start covering an
    # input when it grows. The same two alternatives therefore still win.
    a = [left.all] + [mask for mask, _ in left.cases]
    b = [lift(right.all)] + [lift(mask) for mask, _ in right.cases]
    for u in a:
        for v in b:
            point = u & v
            if left.lookup(point) != right.lookup(project(point)):
                return point
    return None
