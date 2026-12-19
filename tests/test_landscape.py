from pathlib import Path

import numpy as np
import pytest

from kernsight import reduction as r


def test_ddmin_tests_splits_then_complements_without_double_charge():
    table = {15, 5}
    order = (1, 2, 4, 8)
    report = r.search("ddmin", order, table.__contains__)
    assert report.selected == 15
    assert report.queries == (15, 3, 12, 1, 2, 4, 8, 14, 13, 11, 7)
    assert r.search("size", order, table.__contains__).selected == 5
    assert r.search("delete", order, table.__contains__).selected == 15
    assert r.search("ddmin", order, {1}.__contains__) == r.Search(0, (15,))
    assert r.search("ddmin", order, {15, 7, 6, 4}.__contains__).selected == 4
    with pytest.raises(ValueError):
        r.search("size", (1, 3), table.__contains__)


def test_all_four_bit_predicates_where_start_is_eligible():
    for bits in range(2**14):

        def query(m, flags=(bits << 1) | (1 << 15)):
            return bool(flags & (1 << m))

        v = r.search("ddmin", (1, 2, 4, 8), query)
        assert query(v.selected)
        assert len(v.queries) == len(set(v.queries))
        assert not any(query(v.selected ^ m) for m in (1, 2, 4, 8) if v.selected & m)


@pytest.fixture
def study(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import landscape_trial

    return landscape_trial


def test_reciprocal_exact_cutoffs_and_ineligibility(study):
    table = np.array([[100, 80, 79, 60], [100, 75, 76, 50], [0, 1, 1, 1]], dtype=np.int64)
    vertices = np.array([[0, 1, 2, 3]])
    valid, votes = study.events(table[:2], vertices, False)
    assert valid.tolist() == [True] and votes[1].tolist() == [[0, 2, 1, 3]]
    valid, none = study.events(table, vertices, False)
    assert not valid[0] and none.shape == (3, 0, 4)
    rates = np.array([[100, 125, 126, 189], [100, 126, 125, 190]])
    valid, votes = study.events(rates, vertices, True)
    assert valid[0] and votes[1].tolist() == [[0, 0, 1, 3]]


def test_published_numeric_parser_without_measurement_guessing(study):
    data = study.source
    values = ["", "0", "7.1", "1.000001", "40", "nan", "1e5", "2.0000001", "-5"]
    assert data.number(data.pa.array(values)).tolist() == [
        0,
        0,
        7100000,
        1000001,
        40000000,
        0,
        0,
        0,
        0,
    ]
    columns = [str(i) for i in range(15)] + ["Request_per_second", "x", "y", "z", "q"]
    result = data.parse_options("Apache", columns, "main")
    assert len(result) == 25 and result[20] == "Request_per_second"
    with pytest.raises(ValueError):
        data.parse_options("Apache", columns[::-1], "broken")


def test_sample_orientation_all_values_and_priority(study, monkeypatch):
    monkeypatch.setattr(study, "PROPOSALS", 20)
    labels = ["AcceptFilter", *[str(i) for i in range(14)]]
    vertices = study.draw("Apache", 6, labels)
    dims = tuple(len(x) for x in study.source.GRID["Apache"])
    x = np.array(np.unravel_index(vertices, dims)).transpose(1, 2, 0)
    for rows in x:
        differing = np.flatnonzero(rows[0] != rows[-1])
        assert len(differing) == 6 and 0 not in differing
        for j, row in enumerate(rows):
            assert set(np.flatnonzero(row != rows[0])) == {
                k for i, k in enumerate(differing) if j & (1 << i)
            }
    assert np.array_equal(vertices, study.draw("Apache", 6, labels))


def test_statistics_distinguish_inclusion_from_smallest(study):
    data = np.zeros((3, 16), dtype=np.uint16)
    data[0, [15, 3, 8]] = 3
    data[1, [15, 5]] = 3
    data[2, 1] = 3
    stats = study.audit_reductions(data, 3, 4, [1, 2, 7])
    obj = stats["policies"]["ddmin"]
    assert obj["excess"] == 1 and obj["larger_than_smallest"] == 2
    assert stats["missed_start"] == 1
    assert stats["policies"]["size"]["minimal"] == 3
