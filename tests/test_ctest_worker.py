"""Use declared suite identities rather than searching unstructured logs for a time."""

import pytest

from scripts.ctest_worker import MARK, observe


def sample():
    return (
        b"    1/2   Test #1: api ..............   Passed    0.23 sec\n"
        b"    2/2   Test #2: more .............   Passed    1.12 sec\n"
        b"Total Test time (real) =   1.36 sec\n"
        + MARK
        + b'<testsuite tests="2" failures="0" disabled="0" skipped="0">'
        b'<testcase name="api" status="run"></testcase>'
        b'<testcase name="more" status="run"><system-out>[       OK ] T.foo (415 ms)\n</system-out></testcase>'
        b"</testsuite>"
    )


def test_outer_and_inner_clocks():
    a = observe(sample(), "api")
    assert a["suite_ns"] == 1360000000 and a["test_ns"] == 230000000
    assert a["roster"] == ["api", "more"] and a["method"] == "CTest"
    b = observe(sample(), "T.foo")
    assert b["test_ns"] == 415000000 and b["host"] == "more" and b["method"] == "inner"
    with pytest.raises(ValueError):
        observe(sample(), "T.f")


@pytest.mark.parametrize(
    "target,replacement",
    [
        (MARK, b""),
        (b'failures="0"', b'failures="1"'),
        (b'status="run"', b'status="notrun"'),
        (b"0.23 sec", b"0.00 sec"),
        (b"0.23 sec", b"3.00 sec"),
        (b'name="api"', b'name="more"'),
        (b"1.36 sec", b"1.36 ms"),
        (b"api ...", b"api_c ..."),
        (b'tests="2"', b'tests="3"'),
        (b"<system-out>", b"<skipped/><system-out>"),
    ],
)
def test_bad_run_cannot_succeed(target, replacement):
    with pytest.raises(ValueError):
        observe(sample().replace(target, replacement), "api")
