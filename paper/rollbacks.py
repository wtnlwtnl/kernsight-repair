"""Vector figures. Each plotted outcome comes from an archived measurement or exact count."""

from __future__ import annotations

import gzip
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import cubes
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyBboxPatch, Rectangle
from source_rows import record, vector_copy

from kernsight import inspection, minimal, ranges

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = ROOT / "results"
NAVY = "#152f45"
TEAL = "#006d62"
MINT = "#e2f2ed"
RUST = "#ad4316"
HONEY = "#fbede3"
STEEL = "#456888"
SOFT = "#eef3f5"
LINE = "#c5d2db"
GRAY = "#4f6271"
LITE = "#dbe5eb"
WHITE = "#ffffff"
FULL = 513
COL = 251


def read(name):
    return json.loads((DATA / (name + ".json")).read_text())


def packed(name):
    with gzip.open(DATA / (name + ".json.gz"), "rt") as f:
        return json.load(f)


def font():
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 7.4,
            "text.color": NAVY,
            "xtick.color": GRAY,
            "ytick.color": GRAY,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "figure.facecolor": WHITE,
            "savefig.facecolor": WHITE,
            "axes.linewidth": 0.5,
            "axes.edgecolor": GRAY,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.spines.left": False,
            "legend.frameon": False,
            "axes.unicode_minus": True,
        }
    )


class Plate:
    """A figure at final print size. Positions are points from the top left."""

    def __init__(self, w, h):
        self.w = w
        self.h = h
        self.fig = plt.figure(figsize=(w / 72, h / 72))
        self.ax = self.fig.add_axes((0, 0, 1, 1))
        self.ax.set(xlim=(0, w), ylim=(h, 0))
        self.ax.axis("off")

    def text(self, x, y, s, size=7.4, c=NAVY, *, bold=False, align="left", **kw):
        self.ax.text(
            x,
            y,
            str(s),
            ha=align,
            va="center",
            fontsize=size,
            color=c,
            fontweight="bold" if bold else "normal",
            zorder=8,
            **kw,
        )

    def mid(self, x, y, s, size=7.4, c=NAVY, **kw):
        self.text(x, y, s, size, c, align="center", **kw)

    def line(self, x, y, x1, y1, c=LINE, lw=0.65, ls="-", z=2):
        self.ax.plot(
            [x, x1],
            [y, y1],
            color=c,
            linewidth=lw,
            linestyle=ls,
            solid_capstyle="round",
            zorder=z,
        )

    def box(self, x, y, w, h, c, *, edge="none", lw=0.7, r=0, z=0):
        args = {"facecolor": c, "edgecolor": edge, "linewidth": lw, "zorder": z}
        if r:
            patch = FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={r}", **args)
        else:
            patch = Rectangle((x, y), w, h, **args)
        self.ax.add_patch(patch)

    def dot(self, x, y, c, size=4, shape="o", outline="none", lw=0.65, z=5):
        self.ax.plot(
            x,
            y,
            marker=shape,
            markersize=size,
            color=c,
            markeredgecolor=outline,
            markeredgewidth=lw,
            linestyle="",
            zorder=z,
        )

    def save(self, out, name):
        self.fig.savefig(out / f"{name}.pdf", metadata={"Creator": "Matplotlib", "Author": None})
        vector_copy(self.fig, name)
        plt.close(self.fig)


def motivating(out):
    """Illustrative observed time distributions, not performance predictions."""
    with gzip.open(DATA / "mixed/mixed.jsonl.gz", "rt") as f:
        case = next(v for v in map(json.loads, f) if v["spec"]["index"] == 4)
    assert case["spec"]["keys"] == ["d377cc9", "65bca65", "235113e"]
    trace = np.array(case["trace"])
    caps = 1.5 * np.median(trace[:16], axis=0)
    held = np.array([x[2] for x in case["trials"][-1]])
    assert held.shape == (20, 8, 3)
    assert all(all(row[3][m] for m in (0, 1, 4, 5)) for row in case["trials"][-1])
    a = Plate(COL, 106)
    a.text(1, 7, "Rollback", bold=True)
    a.mid(75, 7, "Total (ms)", bold=True)
    a.mid(143, 7, "Stage C (ms)", bold=True)
    a.mid(197, 7, "Job", bold=True)
    a.mid(232, 7, "+ local", bold=True)
    a.line(1, 15, 250, 15, NAVY)
    a.box(0, 36, 251, 17, HONEY)
    a.box(0, 70, 251, 17, MINT)
    scale = [(49, 56, 24, (0, 12, 24)), (117, 52, 3, (0, 1.5, 3))]
    for left, width, limit, ticks in scale:
        a.line(left, 88, left + width, 88)
        for t in ticks:
            x = left + width * t / limit
            a.line(x, 17, x, 91, LINE, 0.42)
            a.mid(x, 98, t, 7, GRAY)
    for x, lim in [(49 + 56 * caps.sum() / 24e6, 24), (117 + 52 * caps[-1] / 3e6, 3)]:
        a.line(x, 17, x, 87, RUST, 0.85, (0, (2, 2)))
    goals = [minimal.Target(tuple(caps), (0, 2), local=b) for b in (False, True)]
    scores = []
    for i, (m, name) in enumerate(((0, "Current"), (1, "A"), (4, "C"), (5, "A + C"))):
        y = 27 + 17 * i
        a.text(2, y, name, 7.7, bold=i in (1, 3))
        x = held[:, m, :] / 1e6
        for (left, w, hi, _), column in zip(scale, (x.sum(axis=1), x[:, 2]), strict=True):
            low, med, high = left + w * np.quantile(column, (0.25, 0.5, 0.75)) / hi
            a.line(low, y, high, y, STEEL, 2.9)
            a.dot(med, y, NAVY, 4.7, outline=WHITE)
        counts = [sum(bool(g.timely(arr[0], arr[m])) for arr in held) for g in goals]
        scores.append(counts)
        for k, arr in enumerate(held, 1):
            record(
                "f1_requests",
                request=k,
                variant=name,
                installed_ms=sum(arr[0]) / 1e6,
                total_ms=sum(arr[m]) / 1e6,
                stage_C_ms=arr[m, 2] / 1e6,
                job_limit_ms=caps.sum() / 1e6,
                stage_C_limit_ms=caps[2] / 1e6,
                job_hit=int(goals[0].timely(arr[0], arr[m])),
                all_hit=int(goals[1].timely(arr[0], arr[m])),
            )
        for x, count in zip((197, 232), counts, strict=True):
            a.mid(
                x,
                y,
                f"{count}/20",
                7.6,
                TEAL if count > 10 else RUST if i == 1 else NAVY,
                bold=count > 10 or i == 1,
            )
    assert scores == [[0, 0], [19, 0], [1, 0], [20, 19]]
    a.save(out, "contracts")


def cube(out):
    case = cubes.cases()[1]
    hit = np.asarray(cubes.hit_matrix(case["times"]), dtype=bool)
    counts = hit.sum(axis=1)
    both = hit[6] & ~hit[2] & ~hit[4]
    assert both.sum() == 4 and list(counts) == [0, 1, 6, 0, 0, 0, 10, 0]
    a = Plate(FULL, 160)
    a.text(1, 7, "(a)  Three lrzip switches", 8.4, bold=True)
    a.text(198, 7, "(b)  Each column is one of 13 measured workloads", 8.4, bold=True)
    a.line(0, 16, 183, 16, NAVY)
    a.line(198, 16, 512, 16, NAVY)
    ax, ay = np.array([77.0, 0.0]), np.array([45.0, -34.0])
    az = np.array([0.0, -61.0])
    pt = [
        np.array((27.0, 127.0)) + ax * (m & 1) + ay * ((m >> 1) & 1) + az * ((m >> 2) & 1)
        for m in range(8)
    ]
    terms = ["Now", *cubes.LABELS[1:]]
    for m in range(8):
        for d in (1, 2, 4):
            if m & d:
                continue
            x, y = pt[m]
            u, v = pt[m + d]
            important = m in (0, 2, 4) and m + d in (2, 4, 6)
            a.line(
                x,
                y,
                u,
                v,
                TEAL if important else "#8199ac",
                1.35 if important else 0.77,
                (0, (3, 2)) if m in (2, 3) and not important else "-",
            )
    for m, (x, y) in enumerate(pt):
        selected = m == 6
        edge = TEAL if m in (2, 4, 6) else GRAY
        a.box(x - 19, y - 8, 38, 16, TEAL if selected else WHITE, edge=edge, lw=0.9, r=2.2, z=4)
        a.mid(
            x, y, terms[m] + "  " + str(counts[m]), 7.4, WHITE if selected else NAVY, bold=selected
        )
    a.mid(92, 150, "Labels show the switch set and hits.", 7.1, GRAY)
    a.text(199, 26, "Set", 7.3, bold=True)
    a.mid(493, 26, "Hits", 7.3, bold=True)
    xs = np.arange(13) * 17.4 + 257
    for j, x in enumerate(xs, 1):
        a.mid(x, 26, j, 7.2, GRAY)
    for i, m in enumerate((0, 1, 2, 4, 3, 5, 6, 7)):
        y = 40 + 12.4 * i
        if m == 6:
            a.box(197, y - 6, 315, 12.0, MINT)
        a.text(199, y, terms[m], 7.5, TEAL if m == 6 else NAVY, bold=m in (2, 4, 6))
        for x, h in zip(xs, hit[m], strict=True):
            if h:
                a.dot(x, y, TEAL if m == 6 else STEEL, 6.1)
            else:
                a.line(x - 2, y, x + 2, y, LINE, 0.9)
        a.mid(493, y, str(counts[m]), 7.6, bold=m in (2, 4, 6))
    a.line(198, 136, 512, 136, NAVY)
    a.text(199, 148, "Joint", 7.4, RUST, bold=True)
    for x, b in zip(xs, both, strict=True):
        if b:
            a.dot(x, 148, RUST, 6, "D")
        else:
            a.line(x - 2, 148, x + 2, 148, LINE, 0.9)
    a.mid(493, 148, int(both.sum()), 7.6, RUST, bold=True)
    a.save(out, "cube")


def votes(out):
    folder = ROOT / "examples" / "range"
    first = inspection.alarm(folder / "history.csv", 3)
    geo = ranges.Geometry.from_target(minimal.Target(tuple(first["limits_ns"]), (2, 1)))
    rows = list(inspection.observations(folder / "blocks.csv", 3))[3:]
    slots = (6, 2, 4)
    scores = [
        dict(zip(keys, geo.votes(row, 6, keys)[0], strict=True))
        for row in rows
        if (keys := tuple(k for k in slots if k in row.elapsed))
    ]
    assert len(rows) == 13 and sum(map(len, scores)) == 33
    a = Plate(FULL, 135)
    a.text(1, 7, "(a)  Nested requirements", 8.3, bold=True)
    a.text(215, 7, "(b)  Confirmation requests after the pilot", 8.3, bold=True)
    a.line(1, 16, 197, 16, NAVY)
    a.line(215, 16, 512, 16, NAVY)
    a.text(1, 29, "Minimum time saved", 7.5, bold=True)
    a.text(1, 45, "Hardest", 7.4)
    a.text(1, 60, "Easiest", 7.4)
    a.text(1, 78, "Job limit as a multiple of baseline", 7.5, bold=True)
    a.text(1, 94, "Hardest", 7.4)
    a.text(1, 109, "Easiest", 7.4)
    for y, ends in [
        (45, ("20%", "31.03%")),
        (60, ("20%", "8.97%")),
        (94, ("1.5", "1.3897")),
        (109, ("1.5", "1.6103")),
    ]:
        a.mid(69, y, ends[0], 7.3)
        a.line(89, y, 139, y, STEEL, 0.75)
        a.dot(140, y, STEEL, 4, ">")
        a.mid(170, y, ends[1], 7.5, RUST if y in (45, 94) else TEAL, bold=True)
    a.text(1, 127, "All stage limits at the hard end, none at the easy end.", 6.85, GRAY)
    a.text(215, 28, "Action", 7.3, bold=True)
    xs = np.arange(13) * 17.3 + 274
    for i, x in enumerate(xs, 1):
        a.mid(x, 28, i, 7.0, GRAY)
    for j, m in enumerate(slots):
        y = 46 + j * 19
        a.text(215, y, ("BC hit", "B miss", "C miss")[j], 7.5, bold=True)
        for i, (x, values) in enumerate(zip(xs, scores, strict=True)):
            if m not in values:
                a.box(x - 7.9, y - 7.8, 15.8, 15.6, WHITE, edge=LINE, r=0.9)
                a.line(x - 4, y + 4, x + 4, y - 4, LINE, 0.85)
            else:
                level = values[m]
                fg, txt = (
                    (TEAL, "20")
                    if level == ranges.LAST
                    else (RUST, "×")
                    if level < 0
                    else (NAVY, f"{(level - 1) / 100:.1f}")
                )
                a.box(
                    x - 7.9,
                    y - 7.8,
                    15.8,
                    15.6,
                    MINT if level == ranges.LAST else HONEY if level < 0 else SOFT,
                    r=0.9,
                )
                a.mid(x, y, txt, 6.8 if len(txt) > 3 else 7.4, fg, bold=level < 0)
    a.line((xs[9] + xs[10]) / 2, 35, (xs[9] + xs[10]) / 2, 95, STEEL, 0.78, (0, (2, 1)))
    a.text(215, 106, "10 votes required", 7.5, bold=True)
    a.text(304, 106, "Both subsets have 10 by request 10.", 7.3)
    a.text(215, 124, "BC", 7.5, bold=True)
    a.text(235, 124, "Its tenth largest supported radius is 11.03 points.", 7.4, TEAL, bold=True)
    assert sorted((x[6] for x in scores), reverse=True)[9] == 1104
    a.save(out, "vote_path")


def onset(out):
    """Follow the same release as the motivating example up to a single pilot choice."""
    from kernsight import pilot
    from kernsight.jobs import Observation
    from kernsight.monitor import Stream

    with gzip.open(DATA / "mixed/mixed.jsonl.gz", "rt") as f:
        doc = next(x for x in map(json.loads, f) if x["spec"]["index"] == 4)
    spec = doc["spec"]
    timeline = [Observation(tuple(x), tuple(spec["counts"])) for x in doc["trace"]]
    s = Stream.from_records(timeline)
    t = s.first("combined", "contract", 1)
    assert t == 26 and spec["change"] == 25
    r = s.rank(t)
    assert r == (0, 2, 1)
    target = minimal.Target(tuple(1.5 * s.expected[t]), r[:2])
    a = Plate(FULL, 119)
    a.text(1, 6, "(a)  Stage time / baseline", bold=True)
    a.text(152, 6, "(b)  Pilot hits", bold=True)
    a.line(1, 14, 143, 14, NAVY)
    a.line(152, 14, 250, 14, NAVY)
    x = lambda i: 17 + (i - 16) * 11.0
    y = lambda v: 90 - 15.5 * v
    cut = (x(t - 1) + x(t - 2)) / 2
    a.box(cut, y(4.3), 143 - cut, y(0) - y(4.3), HONEY)
    for z in (0, 1, 2, 3, 4):
        a.text(9, y(z), f"{z}", 7, GRAY, align="right")
        a.line(14, y(z), 142, y(z), LINE if z != 1 else GRAY, 0.5, (0, (2, 1)) if z == 1 else "-")
    for j, c, marker in ((1, STEEL, "s"), (0, RUST, "o"), (2, TEAL, "D")):
        values = s.times[: t + 1, j] / s.expected[: t + 1, j]
        for i in range(16, t + 1):
            record(
                "f2a_alarm",
                request=i + 1,
                stage="ABC"[j],
                measured_ns=s.times[i, j],
                baseline_ns=s.expected[i, j],
                ratio=values[i],
                installed=int(i >= spec["change"]),
                first_alarm=int(i == t),
            )
            if i > 16:
                a.line(x(i - 1), y(values[i - 1]), x(i), y(values[i]), c, 1.1)
            a.dot(x(i), y(values[i]), c, 3.65, marker, WHITE, 0.38)
        a.mid(136, y(values[-1]), "ABC"[j], 7.5, c, bold=True)
    for i in range(16, t + 1, 2):
        a.mid(x(i), 99, i + 1, 7, GRAY)
    a.mid(72, 112, "Request number", 7.25, GRAY)
    a.text(36, 38, "One high value", 6.9, TEAL)
    a.line(30, y(3.08), 34, 40, TEAL)
    a.mid(cut + 6, 21, "Switch", 7, RUST, bold=True)
    a.line(cut, y(4.3), cut, 90, RUST, 0.8, (0, (2, 1.6)))
    for x0, name in ((166, "Set"), (199, "Job"), (233, "+ local")):
        a.mid(x0, 23, name, 7.3, bold=True)
    for i, m in enumerate(pilot.family(r)):
        row = 36 + i * 14
        a.mid(166, row, "".join(k for j, k in enumerate("ABC") if m >> j & 1), 7.3, bold=True)
        for x0, job in [(199, True), (233, False)]:
            selected = job and m == 1 or not job and m == 5
            n = sum(
                v[3][m] and target.timely(v[2][0], v[2][m], total_only=job)
                for v in doc["trials"][0][:3]
            )
            record(
                "f2b_pilot",
                action="".join(k for j, k in enumerate("ABC") if m >> j & 1),
                target="job" if job else "all",
                hits=n,
                requests=3,
                chosen=int(selected),
            )
            if selected:
                assert n == 3
                a.box(x0 - 14.5, row - 6.2, 29, 12.4, TEAL, r=1)
            a.mid(
                x0, row, f"{n}/3", 7.35, WHITE if selected else NAVY if n else GRAY, bold=selected
            )
    a.line(152, 71, 250, 71)
    a.line(257, 1, 257, 117, LINE, 0.45)
    a.text(265, 6, "(c)   Confirmation under each choice of deadlines", bold=True)
    a.line(265, 14, 512, 14, NAVY)
    report = json.loads((ROOT / "examples/deadlines/review.json").read_text())
    entries = report["certificate"]["conditions_at_extremes"]
    match = next(x for x in packed("deadlines/discovery") if x["index"] == 4)
    assert match["cases"] == [[3, 1]] and match["level"] == report["timing_level"]
    r = (report["timing_level"] - 1) / 100
    for label, y0 in (
        ("Protect", 23),
        ("Revert", 39),
        ("Hits", 56),
        ("A misses", 69),
        ("C misses", 82),
    ):
        a.text(265, y0, label, 7.1, bold=y0 in (23, 39))
    for i, (key, data) in enumerate(entries.items()):
        record(
            "f2c_confirmation",
            protected=key,
            action=data["action"],
            hits=data["valid_hits"],
            misses_A=data["proper_subset_valid_misses"].get("A"),
            misses_C=data["proper_subset_valid_misses"].get("C"),
            required=10,
            requests=13,
            radius_pp=r,
        )
        px = 318 + 25.8 * i
        accent = TEAL if i < 4 else STEEL
        a.mid(px, 23, ("–" if key == "none" else key), 7.1, bold=True)
        a.box(px - 12, 32, 24, 14, accent, r=1)
        a.mid(px, 39, data["action"], 7.6, WHITE, bold=True)
        a.mid(px, 56, data["valid_hits"], 7.4, bold=True)
        for y0, letter in ((69, "A"), (82, "C")):
            count = data["proper_subset_valid_misses"].get(letter)
            if count == 10:
                a.box(px - 11.9, y0 - 5.6, 23.8, 11.2, HONEY, r=0.7)
            a.mid(
                px,
                y0,
                count if count is not None else "–",
                7.3,
                RUST if count == 10 else (NAVY if count else LINE),
                bold=count == 10,
            )
    a.line(408.3, 19, 408.3, 88, LINE, 0.65)
    a.line(265, 92, 512, 92)
    a.text(265, 101, f"Radius  {r:.2f} points", 7.25, TEAL, bold=True)
    a.text(512, 101, "Need 10 of 13 per row", 7.25, GRAY, align="right")
    a.text(265, 113, "Does C have a deadline?", 7.1)
    a.text(390, 113, "No   →   A", 7.1, TEAL, bold=True)
    a.text(512, 113, "Yes   →   AC", 7.1, STEEL, bold=True, align="right")
    a.save(out, "onset")


def unrestricted(out):
    """All instances over five percent. Cases ordered by system then original enumeration."""
    report = read("workloads/ranges")
    cases = []
    for system, data in report.items():
        for d, v in data.items():
            assert v["unadjusted_above_five"] == len(v["examples"])
            for ex in v["examples"]:
                assert int(d) in (2, 3)
                one, two = (
                    ex["counts"][name] * 100 / ex["scale"] for name in ("point_error", "two_error")
                )
                assert two <= 5 < one
                cases.append((system, int(d), ex["position"], one, two))
    assert len(cases) == 7
    a = Plate(COL, 129)
    a.text(1, 6, "System", 7.3, bold=True)
    a.text(59, 6, "ID", 7.3, bold=True, align="right")
    a.dot(85, 6, TEAL, 4.8, "o")
    a.text(92, 6, "Two tails", 7.2, TEAL, bold=True)
    a.dot(163, 6, RUST, 5.4, "D")
    a.text(171, 6, "Point cutoff", 7.2, RUST, bold=True)
    a.line(0, 14, 250, 14, NAVY)
    a.box(0, 68.5, 250, 39, SOFT)

    def x(p):
        return 71 + p * 19.35

    for tick in (0, 2, 4, 5, 6, 8):
        xx = x(tick)
        a.line(
            xx,
            17,
            xx,
            107,
            GRAY if tick == 5 else LINE,
            0.9 if tick == 5 else 0.45,
            (0, (2, 1)) if tick == 5 else "-",
        )
        a.mid(xx, 114, tick, 7.2, NAVY if tick == 5 else GRAY, bold=tick == 5)
    for j, (key, d, i, one, two) in enumerate(cases):
        y = 23 + 13 * j
        a.text(1, y, "Z3" if key == "z3" else key, 7.3)
        a.text(59, y, i, 7.2, GRAY, align="right")
        a.line(x(two), y, x(one), y, STEEL, 1.0)
        a.dot(x(two), y, TEAL, 5.0, "o", WHITE, 0.35)
        a.dot(x(one), y, RUST, 5.1, "D", WHITE, 0.35)
        back = {"edgecolor": "none", "facecolor": SOFT if j > 3 else WHITE, "pad": 0.35}
        a.text(x(two) - 5, y, f"{two:.2f}", 7.15, TEAL, align="right", bbox=back)
        a.text(x(one) + 5, y, f"{one:.2f}", 7.15, RUST, bbox=back)
    a.mid(151, 125, "Chance of at least one false inclusion (%)", 7.1)
    a.save(out, "free_error")


def feasibility(out):
    from kernsight.service_levels import minimum

    a = Plate(COL, 134)
    a.text(1, 6, "Minimum confirmation runs (log scale)", 7.4, bold=True)

    def y(n):
        return 101 - 86 * np.log(n / 5) / np.log(640 / 5)

    def x(q):
        return 26 + 205 * (q - 50) / 49

    for n in (10, 20, 40, 80, 160, 320, 640):
        a.line(
            24,
            y(n),
            233,
            y(n),
            GRAY if n == 80 else LINE,
            0.7 if n == 80 else 0.42,
            (0, (2, 1)) if n == 80 else "-",
        )
        a.text(20, y(n), n, 7, GRAY, align="right", bold=n == 80)
    for z in (50, 60, 70, 80, 90, 95, 99):
        a.line(x(z), 15, x(z), y(10), LINE, 0.42)
        a.mid(x(z), y(10) + 9, z, 7, GRAY)
    a.mid(126, 111, "Required success probability (%)", 7.25)
    for sz, c, dash, x0 in [
        (4, NAVY, (0, (2, 1.2)), 192),
        (3, STEEL, (0, (4, 1.2)), 130),
        (2, RUST, "-", 68),
        (1, TEAL, "-", 5),
    ]:
        xs = np.array([x(i) for i in range(50, 100)])
        yy = np.array([y(minimum(sz, i)) for i in range(50, 100)])
        a.ax.step(xs, yy, where="post", color=c, lw=1.15, ls=dash, zorder=7 - sz)
        a.line(x0, 126, x0 + 14, 126, c, 1.35, dash)
        a.text(x0 + 18, 126, f"{sz} edit" + ("s" if sz > 1 else ""), 7.1, c, bold=True)
    a.line(x(90) - 11, y(62) + 12, x(90), y(62), RUST, 0.7, z=8)
    a.dot(x(90), y(62), RUST, 4.5, "o", WHITE, 0.6, z=9)
    a.text(
        x(90) - 13,
        y(62) + 14,
        "62",
        7.2,
        RUST,
        align="right",
        bold=True,
        bbox={"edgecolor": "none", "facecolor": WHITE, "pad": 0.4},
    )
    a.line(x(95) - 13, y(120) - 10, x(95), y(120), RUST, 0.7, z=8)
    a.dot(x(95), y(120), RUST, 4.5, "o", WHITE, 0.6, z=9)
    a.text(
        x(95) - 15,
        y(120) - 11,
        "120",
        7.2,
        RUST,
        align="right",
        bold=True,
        bbox={"edgecolor": "none", "facecolor": WHITE, "pad": 0.4},
    )
    a.text(x(52), y(80) - 6, "80-call budget", 7.3, GRAY, bold=True)
    a.save(out, "minimum")


def make(out):
    font()
    for plot in (motivating, cube, votes, onset, unrestricted, feasibility):
        plot(out)


if __name__ == "__main__":
    make(HERE / "build")
