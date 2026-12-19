import hashlib

import pytest

from scripts.propagation_audit import BASE, inventory


def test_header_equivalence_and_marker_exclusion():
    lines = [f"{d}/{file}\n" for d in ("one", "two") for file in BASE] + ["one/.invalid\n"]
    index = [
        {"id": hashlib.sha256(d.encode()).hexdigest(), "sha256": str(i)}
        for i, d in enumerate(("two", "one"))
    ]
    audit = inventory(lines, index, index[:1])
    assert audit["directories"] == 2
    assert audit["marked"] == [1]
    assert audit["review_sample"] == audit["review_overlap"] == 1
    assert audit["entries"] == len(lines)
    for broken in (lines[1:], lines + ["one/.invalid"], lines + ["a/b/nested"]):
        with pytest.raises(ValueError):
            inventory(broken, index, [])
    with pytest.raises(ValueError):
        inventory(lines, index[1:], [])
