from pathlib import Path

from kernsight import reduction


def test_published_vertices_and_matched_examples(monkeypatch):
    here = Path(__file__).resolve().parents[1] / "paper"
    monkeypatch.syspath_prepend(str(here))
    import cubes

    a, b, c = [cubes.hit_matrix(x["times"]) for x in cubes.cases()]
    assert [sum(row) for row in a] == [0, 0, 9, 4, 0, 3, 2, 12]
    assert reduction.search("ddmin", (1, 2, 4), lambda i: sum(a[i]) >= 7).selected == 2
    assert reduction.search("delete", (1, 2, 4), lambda i: sum(a[i]) >= 7).selected == 7
    assert sum(b[6]) == 10 and sum(b[2]) == 6 and sum(b[4]) == 0
    assert sum(x and not y and not z for x, y, z in zip(b[6], b[2], b[4], strict=True)) == 4
    assert sum(c[7]) == 2 and sum(c[2]) == 11 and sum(c[4]) == 11
    assert cubes.render() == (here / "explorer.html").read_text()
