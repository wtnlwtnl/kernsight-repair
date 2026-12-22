"""Render the journal figures directly from the released measurements and estimates."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import patches

from records import ROOT, check

# The journal's single column measures 119 mm. Coordinates of schematic figures are mm.
WIDTH = 119.0
INK = "#182B3B"
FADE = "#435767"
GRID = "#DDE4E7"
PALE = "#F2F5F6"
BLUE = "#20567D"
TEAL = "#00786F"
LT = "#D3E7E4"
RUST = "#AB4112"
GOLD = "#E08936"
GREY = "#A6B3BD"
PURPLE = "#674C8A"
WHITE = "#FFFFFF"
FONT = "Liberation Sans"
mpl.rcParams.update(
    {
        "font.family": FONT,
        "font.size": 8.4,
        "pdf.fonttype": 42,
        "axes.labelsize": 8.4,
        "axes.linewidth": 0.6,
        "axes.spines.right": False,
        "axes.spines.top": False,
        "axes.spines.left": False,
        "axes.edgecolor": GREY,
        "axes.axisbelow": True,
        "axes.labelcolor": INK,
        "xtick.color": FADE,
        "ytick.color": FADE,
        "text.color": INK,
        "lines.solid_capstyle": "round",
        "xtick.major.size": 2,
        "ytick.major.size": 0,
        "xtick.labelsize": 8,
        "ytick.labelsize": 8,
        "legend.fontsize": 8,
        "legend.frameon": False,
        "legend.borderpad": 0,
        "legend.handletextpad": 0.5,
        "legend.columnspacing": 1.0,
        "axes.grid": False,
        "grid.color": GRID,
        "grid.linewidth": 0.6,
        "axes.unicode_minus": True,
        "savefig.facecolor": WHITE,
        "figure.facecolor": WHITE,
    }
)
PAPER = ROOT / "manuscript"


def read(name, folder="results", **kw):
    return pd.read_csv(ROOT / folder / (name + ".csv"), **kw)


def canvas(h):
    fig = plt.figure(figsize=(WIDTH / 25.4, h / 25.4))
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set(xlim=(0, WIDTH), ylim=(0, h))
    ax.axis("off")
    return fig, ax


def text(ax, x, y, word, color=INK, b=False, align="left", sz=8.25, **kw):
    return ax.text(
        x,
        y,
        word,
        color=color,
        weight="bold" if b else "normal",
        fontsize=sz,
        ha=align,
        va="center",
        **kw,
    )


def line(ax, x, y, xx, yy, c=GRID, lw=0.65, **kw):
    return ax.plot([x, xx], [y, yy], color=c, lw=lw, **kw)


def box(ax, x, y, w, h, fc, ec="none", radius=0, lw=0.6):
    ax.add_patch(
        patches.FancyBboxPatch(
            (x, y),
            w,
            h,
            facecolor=fc,
            edgecolor=ec,
            lw=lw,
            boxstyle=patches.BoxStyle("Round", pad=0, rounding_size=radius),
        )
    )


def label(ax, x, y, part, subject):
    text(ax, x, y, part, TEAL, True, sz=9.3)
    text(ax, x + 5.6, y, subject, b=True, sz=9)


def save(fig, number):
    target = PAPER / f"Fig{number}.pdf"
    fig.savefig(
        target,
        metadata={
            "Creator": "Matplotlib",
            "CreationDate": datetime(2026, 12, 21, tzinfo=timezone.utc),
        },
    )
    plt.close(fig)
    print(target.name, flush=True)


def design():
    rec = read("signals").query("event==165760 and domain=='exact'").iloc[0]
    check((rec.d, rec.best, rec.gain, rec.unmatched) == (158, 81, 54, 23), "case")
    fig, ax = canvas(63)
    label(ax, 0.5, 59.5, "a", "Compared versions")
    label(ax, 62, 59.5, "b", "158 flagged configurations")
    line(ax, 58, 1.5, 58, 54)

    def arrow(h):
        ax.annotate(
            "",
            xy=(24, h),
            xytext=(14.45, 28.1),
            arrowprops=dict(
                arrowstyle="-|>", mutation_scale=7, lw=0.8, color=FADE, shrinkA=0, shrinkB=0
            ),
        )

    for h in [47, 30.5, 17.5, 5.5]:
        arrow(h)
    box(ax, 0.4, 22.5, 14, 11.5, INK, radius=0.8)
    text(ax, 7.4, 30.1, "P", WHITE, True, "center", 9)
    text(ax, 7.4, 25.8, "Parent", WHITE, False, "center", 8)
    for h, title, subtitle, col, bg in [
        (47, "W   Whole merge", "24 changes", INK, PALE),
        (30.5, "P + #165458", "81 matches", BLUE, "#E2ECF3"),
        (17.5, "P + #164217", "35 matches", RUST, "#F9EADC"),
        (5.5, "22 other builds", "One change each", FADE, PALE),
    ]:
        box(ax, 24.5, h - 5.2, 31.5, 10.4, bg, radius=0.8)
        text(ax, 40.25, h + 2, title, col, True, "center", 8.25)
        text(ax, 40.25, h - 2, subtitle, col, False, "center", 8)
    for i in range(int(rec.d)):
        color = BLUE if i < rec.best else GOLD if i < rec.union else WHITE
        x = 63.2 + (i % 16) * 3.52
        y = 52.8 - i // 16 * 3.45
        if i < rec.union:
            box(ax, x - 1.33, y - 1.28, 2.66, 2.56, color, radius=0.25)
        else:
            box(ax, x - 1.21, y - 1.16, 2.42, 2.32, WHITE, FADE, radius=0.25)
    for row, (w, fc, ec, desc) in enumerate(
        [
            (81, BLUE, "none", "Best member"),
            (54, GOLD, "none", "Additional matches"),
            (23, WHITE, FADE, "No member match"),
        ]
    ):
        y = 15.8 - row * 6.2
        box(ax, 62, y - 1.4, 3, 2.8, fc, ec, radius=0.25)
        text(ax, 68, y, str(w), b=True)
        text(ax, 75.5, y, desc)
    save(fig, 1)


def selection():
    c = read("cohort")
    f = c.assign(
        flag=c.d.gt(0),
        none=c.d.gt(0) & c.compared.eq(0),
        partial=c.d.gt(0) & c.compared.gt(0) & c.complete.eq(0),
        gain=c.gain_low.gt(0),
    )
    z = f.groupby(f.merged.str[5:7]).agg(
        total=("event", "size"),
        flags=("flag", "sum"),
        complete=("complete", "sum"),
        partial=("partial", "sum"),
        none=("none", "sum"),
        gain=("gain", "sum"),
    )
    check((z.complete + z.partial + z.none == z["flags"]).all(), "missingness partition")
    fig, ax = canvas(56)
    text(ax, 0.3, 52.4, "Month", FADE, True)
    for x, h in zip((30, 43, 57, 71), ("All", "Flag", "Full", "Gain")):
        text(ax, x, 52.4, h, FADE, True, "right")
    line(ax, 0.5, 48.8, 118, 48.8)
    for idx, (title, cx) in enumerate([("Full", TEAL), ("Partial", GOLD), ("None", GREY)]):
        x = [76, 89.5, 105.3][idx]
        box(ax, x, 51, 2.6, 2.8, cx)
        text(ax, x + 3.6, 52.4, title, FADE, False, sz=8)
    for row, stamp in enumerate(["Aug", "Sep", "Oct", "Nov", "Dec*", "Total"]):
        record = z.iloc[row] if row < 5 else z.sum()
        y = 44.6 - row * 7.75
        text(ax, 0.3, y, stamp, b=row == 5)
        if row == 5:
            line(ax, 0.5, y + 4.2, 118, y + 4.2)
        for x, field in zip((30, 43, 57, 71), ("total", "flags", "complete", "gain")):
            text(
                ax,
                x,
                y,
                int(record[field]),
                TEAL if field == "complete" else INK,
                b=row == 5,
                align="right",
            )
        off = 76
        for key, col in [("complete", TEAL), ("partial", GOLD), ("none", GREY)]:
            size = 42 * record[key] / record["flags"]
            box(ax, off, y - 2, size, 4, col)
            off += size
    save(fig, 2)


def coverage():
    raw = read("signals").query("domain=='exact'").copy()
    raw["added"] = raw.gain / raw.d
    raw["first"] = raw.best / raw.d
    raw = raw.sort_values(["added", "first", "event"], ascending=[False, False, True])
    div = int((raw.gain > 0).sum())
    n = len(raw)
    x = np.arange(n)
    fig, ax = canvas(66)
    plot = fig.add_axes([0.092, 0.235, 0.895, 0.6])
    plot.set(
        ylim=(0, 1),
        xlim=(-0.55, n - 0.45),
        xticks=[],
        yticks=[0, 0.25, 0.5, 0.75, 1],
        yticklabels=["0", "25", "50", "75", "100%"],
    )
    plot.grid(axis="y")
    for y, bot, color in [
        (raw["first"], 0, BLUE),
        (raw.added, raw["first"], GOLD),
        (raw.unmatched / raw.d, raw["union"] / raw.d, "#CED6DB"),
    ]:
        plot.bar(x, y, bottom=bot, width=0.91, color=color)
    plot.axvline(div - 0.5, ls="--", lw=0.8, color=INK)
    divx = 11 + 106.3 * div / n
    for i, j, tx, col in [
        (11, divx - 1, f"Additional coverage  ·  {div}", RUST),
        (divx + 1, 117.4, f"No gain beyond best  ·  {n - div}", FADE),
    ]:
        text(ax, (i + j) / 2, 60.3, tx, col, True, "center")
        line(ax, i, 56.9, j, 56.9, col, 1.1)
    text(ax, 64.2, 10.3, "One bar per rollup, ordered by decreasing gain", FADE, align="center")
    for k, c, s in [
        (10, BLUE, "Best member"),
        (46, GOLD, "Additional"),
        (81, "#CED6DB", "Unmatched"),
    ]:
        box(ax, k, 1.8, 4, 3, c)
        text(ax, k + 5.6, 3.3, s)
    save(fig, 3)


def sensitivity():
    q = read("panels", "estimates").set_index("panel")
    specs = [
        ("exact", "All complete panels"),
        ("exclude_pilot", "Excluding pilots"),
        ("late", "From 21 November"),
        ("benchmark", "Benchmark names"),
        ("primary", "Primary only"),
        ("bp10", "Floor of 0.1%"),
        ("bp20", "Floor of 0.2%"),
        ("bp50", "Floor of 0.5%"),
        ("opposite", "Opposite direction"),
        ("unflagged_controls", "Unflagged controls"),
    ]
    fig, ax = canvas(93.5)
    x0 = 52
    scale = 68
    for x, txt, align in [
        (0.2, "Definition", "left"),
        (48, "Events", "right"),
        (79, "Positive fraction", "center"),
        (118, "Mean gain", "right"),
    ]:
        text(ax, x, 90.0, txt, FADE, True, align)
    line(ax, 0.4, 86.8, 118, 86.8)
    box(ax, 0.1, 78.6, 118.3, 7.5, "#E9F1F5")
    ticks = np.arange(0, 0.751, 0.25)
    for t in ticks:
        line(ax, x0 + t * scale, 8.7, x0 + t * scale, 86, GRID)
        text(ax, x0 + t * scale, 4.4, str(int(t * 100)) + "%", FADE, align="center", sz=8)
    for i, (k, desc) in enumerate(specs):
        z = q.loc[k]
        y = 82.5 - 7.63 * i
        if i in [3, 5, 8]:
            line(ax, 0.4, y + 3.8, 118, y + 3.8)
        col = TEAL if i < 3 else BLUE if i < 8 else PURPLE
        text(ax, 0.6, y, desc, b=i == 0, sz=8.2)
        text(ax, 48, y, f"{int(z.positive)}/{int(z.n)}", INK, i == 0, "right", 8.1)
        line(ax, x0 + z.lower * scale, y, x0 + z.upper * scale, y, col, 1)
        ax.scatter(
            x0 + z.proportion * scale,
            y,
            s=24,
            marker=("o" if i < 3 else "D" if i < 8 else "s"),
            color=col,
            edgecolor="white",
            linewidth=0.45,
            zorder=4,
        )
        text(ax, 118, y, f"{100 * z.mean_gain:.2f}", col, True, "right", 8.25)
    save(fig, 4)


def references():
    """Which resolutions are possible with one reference per configuration?"""
    source = read("reference_ranges").query("method == 'split'")
    check(len(source) == 38, "reference population")
    r = source[source.relaxed > 0].sort_values("event")
    check(len(r) == 20, "reference panel")
    ex = read("reference_trials").query("method == 'split' and event == 166265")
    check(
        list(ex.anchor) == ["P", "166260"]
        and list(ex["union"]) == list(ex.best) == [3, 0]
        and list(ex.matches) == [9, 0]
        and (ex.remaining == 3).all()
        and (ex.d == 3).all()
        and r.loc[r.event == 166265, "relaxed"].item() == 2,
        "example",
    )
    fig, ax = canvas(131)
    label(ax, 0.5, 127.5, "a", "Which member matches are compatible in #166265?")
    for j, (header, col, result) in enumerate(
        [
            ("Parent P", BLUE, "3 − 3 = 0"),
            ("Control Q", TEAL, "0 − 0 = 0"),
            ("Mix within a key", RUST, "3 − 1 = 2"),
        ]
    ):
        mid = 37.0 + 32.3 * j
        text(ax, mid, 120.6, header, col, True, "center")
        for y in range(3):
            for x in range(3):
                fill = j == 0 or (j == 2 and x == y)
                box(
                    ax,
                    mid - 8.7 + 5.9 * x,
                    113 - 4.8 * y,
                    5.1,
                    4.05,
                    col if fill else PALE,
                    col if fill else GREY,
                )
        text(ax, mid, 99.6, result, col, True, "center")
    for y, cell in enumerate([250, 255, 256]):
        text(ax, 0.7, 115 - 4.8 * y, f"ID {cell}", FADE)
    text(ax, 0.7, 99.6, "Gain", b=True)
    line(ax, 0.6, 95.6, 118.2, 95.6)
    label(ax, 0.5, 91, "b", "Additional coverage when only the members change reference")
    for x, name in [(1.1, "Original P"), (32.3, "Attainable range"), (77, "Relaxed upper limit")]:
        if x < 10:
            ax.scatter(x + 2, 84.4, color=INK, s=17, zorder=4)
        elif x < 60:
            line(ax, x, 84.4, x + 6, 84.4, TEAL, 2.3)
            for s in (x, x + 6):
                line(ax, s, 83.35, s, 85.45, TEAL, 0.85)
        else:
            line(ax, x - 0.1, 84.4, x + 4, 84.4, RUST, 0.96, ls="--")
            ax.scatter(x + 5, 84.4, marker=">", s=20, fc=WHITE, ec=RUST, lw=1, zorder=4)
        text(ax, x + 7.7 if x > 5 else x + 5.5, 84.4, name)
    for x, entries in [(0.6, r.iloc[:10]), (61.1, r.iloc[10:])]:
        line(ax, x, 80.7, x + 57.1, 80.7)
        px = x + 17

        def coord(frac, start=px):
            return start + 53.4 * frac

        for i, row in enumerate(entries.itertuples()):
            y = 76.6 - 6.95 * i
            if row.event in (165151, 165760, 166265):
                box(ax, x, y - 2.94, 57, 5.88, "#EAF1F2")
            text(
                ax,
                x + 0.35,
                y,
                "#" + str(row.event),
                INK if row.event in (165151, 165760, 166265) else FADE,
                row.event in (165151, 165760, 166265),
                sz=8.05,
            )
        for f in [0, 0.2, 0.4, 0.6]:
            pos = coord(f)
            line(ax, pos, 10.5, pos, 79.4, GRID if f > 0 else GREY, 0.58)
            text(ax, pos, 7.1, "0" if not f else f"{f:.0%}", FADE, align="center", sz=8)
        for i, row in enumerate(entries.itertuples()):
            y = 76.6 - 6.95 * i
            a, p, b, loose = [coord(t / row.d) for t in [row.low, row.parent, row.high, row.relaxed]]
            if loose > b:
                line(ax, b, y, loose, y, RUST, 0.87, ls=(0, (2, 1.55)))
                ax.scatter(loose, y, marker=">", s=21, fc=WHITE, ec=RUST, lw=0.95, zorder=4)
            if b > a:
                line(ax, a, y, b, y, TEAL, 2.25)
                for pnt in (a, b):
                    line(ax, pnt, y - 1.2, pnt, y + 1.2, TEAL, 0.85)
            ax.scatter(p, y, s=18, color=INK, ec=WHITE, lw=0.45, zorder=5)
    line(ax, 59.5, 9.3, 59.5, 80.4)
    text(
        ax,
        59.5,
        1.8,
        "Additional matches as a percentage of the original flags",
        FADE,
        align="center",
    )
    save(fig, 14)


def history_counts(ax):
    base = read("segmentation_summary").set_index(["post", "method"])
    sampling = read("thinning_summary").query("members == 'original'").set_index(["rule", "design"])
    label(ax, 1, 51.6, "c", "When both detectors locate an increase at the merge")
    for x, title in ((1, "History"), (52.7, "Flags retained"), (71, "Gain")):
        text(ax, x, 44.6, title, FADE, True, "left" if x < 2 else "right", 8)

    def at(number):
        return 77 + number * 1.58

    for value in (0, 10, 20):
        x = at(value)
        text(ax, x, 44.6, str(value), FADE, align="center", sz=8)
        line(ax, x, 2.2, x, 41.2, GRID, 0.55)
    line(ax, 1, 41.2, 118, 41.2, GREY)
    for y, h in zip((36.5, 29.5, 22.5, 15.5, 5.8), (3, 5, 10, 20, 0), strict=True):
        s, r = base.loc[h, "supported"], base.loc[h, "both"]
        if not h:
            line(ax, 1, 10.7, 118, 10.7, GRID)
        text(
            ax, 1, y, "24 before, " + str(h) + " from W" if h else "Full history", INK, not h, sz=8.15
        )
        text(ax, 52.7, y, f"{int(r.kept):,} / {int(s.kept):,}", BLUE, True, "right", 8.1)
        text(ax, 71, y, f"{int(r.positive)} / {int(r.eligible)}", TEAL, True, "right", 8.1)
        rule = f"post_{h}_common" if h else "full"
        for design, offset, c, marker in (("size", 1.24, RUST, "o"), ("benchmark", -1.24, BLUE, "s")):
            row = sampling.loc[rule, design]
            check(row.positive == r.positive and row.kept == r.kept, "retention alignment")
            line(ax, at(row.low), y + offset, at(row.high), y + offset, c, 1)
            ax.plot(at(row.random_mean), y + offset, marker=marker, color=c, ms=3.5)
        line(ax, at(r.positive), y - 2.31, at(r.positive), y + 2.31, TEAL, 1.4, zorder=1)


def histories():
    f = read("trace_fits").query("w==5 and kind=='flag'").set_index(["event", "cell"])
    from history import read_history

    _, m = read_history(ROOT / "history")
    fig, ax = canvas(122)
    history_counts(ax)
    items = [
        (165151, 200, "html5ever", "check, patched"),
        (165760, 283, "issue-58319", "check, full"),
    ]
    for i, (event, key, name, tag) in enumerate(items):
        z = f.loc[(event, key)]
        check(z.status == "ok" and z.l1 == z.l2, "chosen traces")
        pos = int(z.position)
        seq = np.array(m[key][pos - 5 : pos + 5])
        values = 100 * (seq / seq[4] - 1)
        x = np.arange(-5, 5)
        off = i * 59
        label(ax, 1 + off, 118, "ab"[i], f"#{event}  ·  {name}")
        text(ax, 6.6 + off, 112.8, tag + "  ·  % relative to P", FADE, sz=8)
        chart = fig.add_axes([0.1 + i * 0.495, 74 / 122, 0.382, 34.45 / 122])
        chart.set_xlim(-5.27, 4.27)
        chart.set_xticks([-5, -3, -1, 0, 2, 4], ["−5", "−3", "P", "W", "+2", "+4"])
        chart.grid(axis="y")
        chart.axvline(-0.5, color=GREY, lw=1, ls="--", zorder=1)
        cut = int(z.l1)
        for part in (slice(0, cut), slice(cut, None)):
            xx = x[part]
            level = np.median(values[part])
            chart.plot([xx[0] - 0.27, xx[-1] + 0.27], [level, level], lw=2, color=GOLD)
        chart.plot(x, values, marker="o", color=BLUE, ms=3.4, mew=0.5, mec=WHITE, lw=0.8)
        chart.scatter(
            [-1, 0], values[[4, 5]], marker="o", s=22, edgecolors=BLUE, facecolor=WHITE, zorder=5
        )
        chart.margins(y=0.12)
        chart.yaxis.set_major_locator(mpl.ticker.MaxNLocator(4))
        chart.yaxis.set_major_formatter(mpl.ticker.StrMethodFormatter("{x:g}"))
        chart.tick_params(pad=2)
        match = cut == 5 and z.l1_sign == z.l2_sign == 1
        text(
            ax,
            34 + off,
            63.3,
            "Upward step at W" if match else "Earlier downward step",
            TEAL if match else RUST,
            True,
            "center",
            8.5,
        )
    line(ax, 59.6, 58.5, 59.6, 120, GRID)
    line(ax, 1, 57.5, 118, 57.5, GRID)
    save(fig, 5)


def paired_strip(bg):
    data = read("aligned", "replication/results")
    x = data.query("margin_bp == 20 and statistic == 'median'").set_index(
        "event", verify_integrity=True
    )
    y = data.query("margin_bp == 20 and statistic == 'range'").set_index(
        "event", verify_integrity=True
    )
    z = x[["archive", "controlled", "arm", "cycles"]].copy()
    z["ranges"] = y.controlled
    z["member"] = y.bc
    check(
        x.index.equals(y.index) and z.ranges.le(z.controlled).all() and len(z) == 31,
        "range or pairing changed",
    )
    z = z.sort_values(
        ["archive", "controlled", "ranges", "arm", "cycles", "event"], ascending=[False] * 5 + [True]
    )
    fields = (
        ("archive", "Archive", BLUE),
        ("controlled", "Local median", TEAL),
        ("ranges", "Local range", TEAL),
        ("member", "B over C", PURPLE),
        ("arm", "Arm", GOLD),
        ("cycles", "Cycles", RUST),
    )
    label(bg, 0.8, -3.0, "c", "Same task and PRs at 0.2%")
    for xx, lab, fill in ((71, "Pass", TEAL), (85, "Fail", GRID), (97, "Missing", None)):
        if fill:
            box(bg, xx, -4, 2.1, 2.1, fill)
        else:
            line(bg, xx, -2, xx + 2, -4, FADE, 0.9)
            line(bg, xx, -4, xx + 2, -2, FADE, 0.9)
        text(bg, xx + 3.1, -3, lab, FADE, sz=8)
    groups = list(z.groupby(["archive", "controlled"], sort=False))
    titles = {(1, 1): "Both", (1, 0): "Archive", (0, 1): "Local", (0, 0): "Neither"}
    x0, dx = 22.1, 2.52
    for i, (key, block) in enumerate(groups):
        end = x0 + len(block) * dx
        col = TEAL if key == (1, 1) else FADE
        text(bg, (x0 + end) / 2, -9.9, titles[key], col, b=not i, align="center", sz=8)
        line(bg, x0, -12.2, end - 0.3, -12.2, col, 0.85 if not i else 0.45)
        for j, (name, word, color) in enumerate(fields):
            yy = -15.7 - j * 4.55
            if not i:
                text(bg, 0.9, yy, word, INK, sz=8)
                text(
                    bg,
                    118.0,
                    yy,
                    f"{int(z[name].sum())}/{z[name].count()}",
                    color if name != "arm" else FADE,
                    align="right",
                    b=True,
                    sz=8.1,
                )
            for k, v in enumerate(block[name]):
                xx = x0 + dx * k
                if pd.isna(v):
                    line(bg, xx + 0.1, yy - 1, xx + 2.1, yy + 1, FADE, 0.8)
                    line(bg, xx + 0.1, yy + 1, xx + 2.1, yy - 1, FADE, 0.8)
                else:
                    box(bg, xx, yy - 1.26, dx - 0.32, 2.52, color if v else GRID)
        x0 = end + 1.9


def replication():
    """Compare the minimum of three prespecified contrasts across measurement settings."""
    table = read("comparisons", "replication/results")
    selected = table.query("margin_bp == 0").copy()
    cols = ["ba_bp", "bp_bp", "wp_bp"]
    check(
        (selected[cols].min(axis=1).gt(0) == selected.three.astype(bool)).all(), "minimum criterion"
    )
    selected["weak"] = selected[cols].min(axis=1) / 100
    data = selected.pivot(index="event", columns=["condition", "statistic"], values="weak")
    check(len(data) == 31 and not data.isna().any().any(), "unpaired experiments")
    archive, unfixed, fixed, strict = [
        data[k, s]
        for k, s in (
            ("archive", "median"),
            ("original", "median"),
            ("controlled", "median"),
            ("controlled", "range"),
        )
    ]
    check(archive.between(0, 1.5).all() and fixed.between(-1.30, 1.07).all(), "adjust axes")
    fig, bg = canvas(121)
    bg.set_ylim(-42, 79)
    label(bg, 0.8, 75.6, "a", "Does the increase recur?")
    label(bg, 62.2, 75.6, "b", "How many clear a margin?")
    text(bg, 0.9, 69.3, "Local minimum contrast (%)", FADE)
    text(bg, 62.3, 69.3, "Rollups passing all three", FADE)
    line(bg, 60.2, 11.4, 60.2, 77)

    def panel(x, w):
        return fig.add_axes((x / WIDTH, 63.3 / 121, w / WIDTH, 42.5 / 121))

    a = panel(10.0, 46.8)
    b = panel(69.2, 47.8)
    a.set(
        xlim=(-0.04, 1.54), ylim=(-1.38, 1.14), xticks=[0, 0.5, 1, 1.5], yticks=[-1, -0.5, 0, 0.5, 1]
    )
    a.tick_params(axis="y", pad=1)
    a.yaxis.grid(True)
    a.axhline(0, color=FADE, lw=0.75)
    a.plot([0, 1.2], [0, 1.2], color=GREY, lw=0.85, ls="--", zorder=0)
    for cond, color, shape in ((fixed > 0, TEAL, "o"), (fixed <= 0, RUST, "v")):
        a.scatter(
            archive[cond], fixed[cond], s=21, c=color, edgecolor=WHITE, lw=0.4, marker=shape, zorder=4
        )

    def callout(ids, x, y, label, color):
        for event in ids:
            a.plot([x - 0.03, archive[event]], [y, fixed[event]], color=color, lw=0.60, zorder=1)
        text(a, x, y, label, color, sz=7.8)

    callout([162859], 0.35, -1.10, "tt-muncher", RUST)
    text(a, 0.175, -0.66, "unicode-normalization", FADE, sz=7.8)
    a.plot([1.145, 1.315, 1.35], [-0.66, -0.66, -0.19], color=FADE, lw=0.60, zorder=1)
    a.plot([1.35, 1.35, 1.385], [-0.11, 0.115, 0.115], color=FADE, lw=0.60, zorder=1)
    a.plot([1.385, 1.35, 1.35], [-0.11, -0.11, -0.19], color=FADE, lw=0.60, zorder=1)
    b.set(xlim=(0, 0.52), ylim=(0, 33), xticks=np.arange(0, 0.51, 0.1), yticks=[0, 10, 20, 30])
    b.yaxis.grid(True)
    b.axvline(0.2, color=GREY, lw=0.75, ls=":")

    def step(vals, color, ls, width):
        x = np.sort(np.unique(np.r_[0, vals[(vals > 0) & (vals <= 0.52)].values, 0.52]))
        y = [sum(vals > 0) if v == 0 else sum(vals >= v) for v in x]
        b.step(x, y, where="pre", color=color, linestyle=ls, lw=width)
        heights = [sum(vals > 0), sum(vals >= 0.20), sum(vals >= 0.50)]
        b.plot([0, 0.2, 0.5], heights, "o", color=color, ms=3, clip_on=False)

    step(archive, BLUE, "-", 1.5)
    step(fixed, TEAL, "-", 1.45)
    step(unfixed, GOLD, (0, (3, 2)), 1.10)
    step(strict, FADE, (0, (1, 1)), 1.1)
    text(bg, 32.0, 12.7, "Archived minimum (%)", align="center")
    text(bg, 92.7, 12.7, "Required margin (%)", align="center")
    for x, y, s, c, ls in [
        (1, 6.8, "Archive", BLUE, "-"),
        (27, 6.8, "Local", GOLD, "--"),
        (50, 6.8, "Version controls", TEAL, "-"),
        (85, 6.8, "Controls, range", FADE, ":"),
    ]:
        line(bg, x, y, x + 5, y, c, 1.4, linestyle=ls)
        text(bg, x + 6.6, y, s, FADE, sz=7.9)
    paired_strip(bg)
    save(fig, 6)


def budgets():
    b = read("budgets", "estimates")
    s = read("stop", "estimates").set_index("rule")
    m = read("continuation_pairs", "estimates").set_index("contrast")
    fig, ax = canvas(98)
    label(ax, 0.1, 94, "a", "Fixed comparison budget")
    chart = fig.add_axes([0.11, 0.52, 0.866, 0.362])
    chart.set(
        xlim=(0.79, 10.17),
        ylim=(10, 87),
        xticks=np.arange(1, 11),
        yticks=[20, 40, 60, 80],
        yticklabels=["20%", "40%", "60%", "80%"],
    )
    chart.grid(axis="y")
    chart.set_xlabel("Maximum member comparisons", labelpad=2)
    for key, col, style, mk in [
        ("path", TEAL, "-", "o"),
        ("roster", BLUE, "--", "s"),
        ("churn", RUST, "-.", "^"),
        ("random", FADE, ":", "D"),
    ]:
        q = b.query("rule==@key and budget<=10").sort_values("budget")
        chart.plot(
            q.budget,
            q.coverage * 100,
            label=key.capitalize(),
            lw=1.05,
            ls=style,
            color=col,
            marker=mk,
            ms=4,
            mfc=WHITE if key in ("random", "roster") else col,
            mew=0.8,
        )
    chart.axhline(100 * s.loc["all", "mean_coverage"], color=GREY, lw=0.9)
    chart.legend(loc="lower right", ncol=2, handlelength=1.7, labelspacing=0.6)
    line(ax, 1, 36.5, 118, 36.5)
    label(ax, 0.1, 32.6, "b", "Same allowance after the first match")
    for i, (spec, title) in enumerate([("one_more", "One more"), ("tier", "Size of remaining tier")]):
        left = 0.25 + 0.39 * i
        ch = fig.add_axes([left, 0.073, 0.333, 0.183])
        ch.set(
            xlim=(-10.2, 10.2),
            ylim=(-0.55, 2.6),
            xticks=[-10, 0, 10],
            xticklabels=["−10", "0", "+10"],
            yticks=[2, 1, 0],
            yticklabels=["vs. random", "vs. roster", "vs. churn"] if i == 0 else [],
        )
        ch.grid(axis="y")
        ch.axvline(0, color=GREY, lw=0.7)
        ch.spines["bottom"].set_visible(False)
        ch.set_title(title, fontsize=8.45, pad=3)
        ch.tick_params(length=0)
        for y, k in enumerate(["churn", "roster", "uniform"]):
            vals = m.loc[f"{spec}_coverage_path_minus_{k}"]
            ch.plot([100 * vals.lower, 100 * vals.upper], [y, y], color=TEAL, lw=1.2)
            ch.scatter(100 * vals["mean"], y, s=25, color=TEAL, edgecolors=WHITE, lw=0.5, zorder=4)
    save(fig, 15)


def review():
    """Changing the first probe, with incomplete panels shown on their actual scale."""
    detail = read("prior_bounds")
    limits = read("prior_limits")
    base = float(
        read("prior_summary").query("scope=='all' and order=='path' and rule=='1'").coverage.iloc[0]
    )
    newer = read("chronology_limits").query("window=='main'")

    def versus(order, scope):
        if order == "path":
            return 0, 0
        source = (
            limits[limits.budget == 1]
            if order in ("overlap", "availability", "aggregate", "any")
            else newer
        )
        row = source[(source.left == order) & (source.right == "path") & (source.scope == scope)]
        check(len(row) == 1, "review plot table")
        return float(row.mean_low.iloc[0]), float(row.mean_high.iloc[0])

    layout = [
        ("path", "Path", FADE),
        ("churn", "Lines changed", FADE),
        ("roster", "Roster", FADE),
        ("availability", "Test available", BLUE),
        ("eligible_mode", "Bot directive", BLUE),
        ("aggregate", "Report heading", BLUE),
        ("any", "Any shared flag", TEAL),
        ("overlap", "Shared flag count", TEAL),
        ("ever_warned", "Any directive", PURPLE),
        ("latest_heading", "Latest heading", PURPLE),
    ]
    height = 154
    fig, ax = canvas(height)
    label(ax, 0.1, 150, "a", "Coverage after a single comparison")
    for x, title in [
        (0.4, "First choice"),
        (33, "Mean on 73 complete"),
        (78, "Range vs. path on all 177"),
    ]:
        text(ax, x, 143.7, title, FADE, True, sz=8)
    line(ax, 0.2, 140.6, 118, 140.6)
    y = 137
    for i, (order, desc, color) in enumerate(layout):
        if i in (3, 8):
            line(ax, 0.2, y + 1.35, 118, y + 1.35)
            y -= 2.2
            text(
                ax,
                0.4,
                y,
                "Same PR revision in review" if i == 3 else "Any reviewed revision of the PR",
                color,
                True,
                sz=8.1,
            )
            y -= 5.2
        full = versus(order, "complete")
        check(full[0] == full[1], "unresolved complete case")
        val = base + full[0]
        low, high = versus(order, "all")
        text(ax, 0.5, y, desc, b=order == "overlap")
        box(ax, 33, y - 1, 27.2, 2, PALE)
        box(ax, 33, y - 1, 68 * val, 2, color)
        text(ax, 73, y, f"{val:.2%}", color, True, "right", 8.05)
        if i == 0:
            text(ax, 96.5, y, "Reference", FADE, align="center", sz=8.05)
        else:

            def fmt(v):
                return f"{100 * v:+.2f}".replace("-", "−")

            text(ax, 91.5, y, fmt(low), TEAL if low > 0 else FADE, low > 0, "right", 8.05)
            text(ax, 97.3, y, "to", FADE, align="center", sz=8.05)
            text(ax, 113, y, fmt(high), TEAL if low > 0 else FADE, low > 0, "right", 8.05)
        y -= 5.1
    line(ax, 0.2, 70.2, 118, 70.2)
    label(ax, 0.1, 65.7, "b", "Shared flag count versus path across all 177 rollups")
    s = detail[(detail.left == "overlap") & (detail.right == "path") & (detail.budget == 1)]
    shifts = s[s.same_set == 0].copy()
    shifts["amount"] = 100 * shifts.low / shifts.d
    known = shifts[shifts.high == shifts.low].sort_values("amount")
    open_ = shifts[shifts.high != shifts.low].sort_values("event")
    check(len(known) == 17 and len(open_) == 3, "earlier rank changes")
    text(
        ax,
        0.5,
        59.6,
        "First choices differed in 20 rollups. Each column is one difference in points.",
        FADE,
        sz=8.05,
    )
    chart = fig.add_axes([0.097, 5.38 / height, 0.888, 50 / height])
    chart.set(
        xlim=(-0.75, 20.73),
        ylim=(-110, 110),
        yticks=[-100, -50, 0, 50, 100],
        yticklabels=["−100", "−50", "0", "+50", "+100"],
        xticks=[],
    )
    chart.spines["bottom"].set_visible(False)
    chart.grid(axis="y", zorder=0)
    chart.axhline(0, lw=0.85, color=FADE, zorder=2)
    for i, r in enumerate(known.itertuples()):
        col = RUST if r.amount < 0 else TEAL
        if r.amount == 0:
            chart.scatter(i, 0, s=20, marker="o", color=FADE, edgecolor=WHITE, lw=0.6, zorder=3)
        else:
            chart.bar(i, r.amount, width=0.68, color=col, zorder=3)
    chart.axvline(17, ymin=0.04, ymax=0.96, color=GREY, lw=0.6, ls=":")
    for i, r in enumerate(open_.itertuples(), 18):
        a = 100 * r.low / r.d
        b = 100 * r.high / r.d
        chart.plot([i, i], [a, b], color=PURPLE, lw=1.6, zorder=4)
        chart.plot([i, i], [a, b], "|", color=PURPLE, ms=1, zorder=4)
        for h in [a, b]:
            chart.plot([i - 0.26, i + 0.26], [h, h], color=PURPLE, lw=1.2, zorder=5)
    focus = known.iloc[0]
    check(focus.event == 165760 and focus.amount < 0, "first-probe exception")
    chart.annotate(
        "#165760",
        xy=(0, focus.amount - 4),
        xytext=(1.55, -41),
        ha="left",
        color=RUST,
        fontsize=8.15,
        arrowprops={"arrowstyle": "-", "lw": 0.7, "color": RUST},
    )
    chart.text(8.0, -41, "17 exact differences", ha="center", color=INK, fontsize=8.15)
    chart.text(13.89, -86, "3 ranges", ha="center", color=PURPLE, fontsize=8.15)
    chart.plot([15.5, 17.6], [-86, -86], lw=0.7, color=PURPLE)
    save(fig, 16)


def displays():
    fig, ax = canvas(115)
    label(ax, 1, 110.9, "a", "How the possible gain narrows in #165760")
    rec = read("display_replay").query("event==165760 and rule=='until_zero'").iloc[0]
    headers = read("display", folder="context").query("event==165760").set_index("member")
    study = read("cells", keep_default_na=False).query("event==165760").set_index("cell")
    keys = read("cells", folder="archive").set_index("cell")
    bounds = read("gain_steps").query("event==165760 and policy=='capacity'").set_index("opened")
    remaining = set(study.index)
    check(len(remaining) == rec["flags"], "display example target")
    titles = [
        (1, "Member"),
        (34.5, "Reported"),
        (52.5, "New / cap"),
        (69, "Found"),
        (117.3, "Possible G"),
    ]
    for x, title in titles:
        text(ax, x, 103.4, title, FADE, True, "left" if x == 1 else "right", 8)
    left, right = 72, 100
    line(ax, 1, 100.3, 118, 100.3, GREY)
    scale = (right - left) / bounds.loc[0, "high"]
    for pos, v in enumerate([0, *map(int, rec.order.split())]):
        y = 95.7 - 6.26 * pos
        r = bounds.loc[pos]
        if pos:
            row = headers.loc[v]
            a, b = int(row.primary), int(row.secondary)
            hits = {i for i in remaining if str(v) in study.loc[i].matched.split()}
            p = sum(keys.loc[i].category == "primary" for i in remaining)
            cap = min(a, p) + min(b, len(remaining) - p)
            check(len(hits) <= cap and int(r.member) == v, "visible totals")
            remaining -= hits
            text(ax, 1, y, f"#{v}", INK, sz=8)
            text(ax, 34.5, y, f"{a} / {b}", FADE, align="right", sz=8)
            text(ax, 52.5, y, f"{len(hits)} / {cap}", INK, align="right", sz=8)
        else:
            text(ax, 1, y, "Before opening any detail", FADE, sz=8)
        check(len(study) - len(remaining) == r.known_union, "gain union")
        text(ax, 69, y, str(int(r.known_union)), INK, True, "right", 8.1)
        line(ax, left, y, right, y, GRID, 1)
        c = TEAL if r.low > 0 else BLUE
        lo, hi = left + scale * r.low, left + scale * r.high
        line(ax, lo, y, hi, y, c, 1.7)
        ax.scatter([lo, hi], [y, y], color=c, s=14, marker="D" if lo == hi else "o", zorder=3)
        value = str(int(r.low)) if r.low == r.high else f"{int(r.low)}–{int(r.high)}"
        text(ax, 117.3, y, value, c, True, "right", 8.2)
    check(len(remaining) == rec["flags"] - rec.attainable, "complete example")
    line(ax, 1, 60.6, 118, 60.6, GRID)
    data = read("certificate_summary").query("window=='main'").set_index("method")
    goals = (
        read("gain_summary")
        .query("window=='main' and subset=='all'")
        .set_index(["decision", "policy"])
    )
    label(ax, 1, 55.4, "b", "Detail views across 73 complete rollups")
    cols = [(53, "Minimum"), (74.5, "Total"), (96, "Capacity"), (117.3, "Path")]
    text(ax, 1, 48.2, "Question", FADE, True, sz=8)
    for x, name in cols:
        text(ax, x, 48.2, name, FADE, True, "right", 8)
    line(ax, 1, 45.1, 118, 45.1, GREY)
    for j, (key, desc) in enumerate(
        [
            ("sign", "Is the gain positive?"),
            ("exact", "How large is it?"),
            ("union", "Which keys match?"),
        ]
    ):
        y = 40.3 - j * 7.55
        text(ax, 1, y, desc, INK, sz=8.15)
        for number, ((x, _), order) in enumerate(
            zip(cols, ["minimum", "display", "capacity", "path"], strict=True)
        ):
            if key == "union":
                v = int(data.loc[order, "details"])
            else:
                v = int(
                    goals.loc[(key, "path"), "minimum"]
                    if order == "minimum"
                    else goals.loc[(key, order), "details"]
                )
            shade = [FADE, BLUE, TEAL, PURPLE][number]
            box(ax, x - 18, y - 1.35, 10, 2.7, PALE)
            box(ax, x - 18, y - 1.35, 10 * v / 200, 2.7, shade)
            text(ax, x, y, str(v), shade, True, "right", 8.1)
    line(ax, 1, 21.6, 118, 21.6, GRID)
    for j, (title, field, c) in enumerate(
        [
            ("Read positive or missing summaries in detail", "positive", BLUE),
            ("Certify the union allowing one stale count, minimum", "one_untrusted", RUST),
            ("Read every detail", "rows", FADE),
        ]
    ):
        y = 17 - j * 6.45
        v = int(data.loc[field, "details"])
        text(ax, 1, y, title, INK, sz=8)
        box(ax, 75.7, y - 1.3, 33.7, 2.6, PALE)
        box(ax, 75.7, y - 1.3, 33.7 * v / int(data.loc["rows", "details"]), 2.6, c)
        text(ax, 117.3, y, str(v), c, True, "right", 8.1)
    save(fig, 8)


def reuse_figure():
    """Contrast a changed detector menu with a minimal ambiguity after a full-list stop."""
    import json

    from records import Reader

    e = next(r for r in Reader().cohort() if r.pr == 164285)
    h = read("horizon_reuse").set_index("event").loc[e.pr]
    keys = read("segmentation_keys").query("event == @e.pr and kind == 'flag'").set_index("cell")
    at5 = {k for k, r in keys.iterrows() if r.post_5 == "++"}
    at20 = {k for k, r in keys.iterrows() if r.post_20 == "++"}
    picked = [int(x) for x in str(h.early_rows).split()]
    check(
        at5 < at20
        and set(e.flags()) == at20
        and len(at20) == 6
        and h.extra == 0
        and picked == [162727, 164059],
        "case menus",
    )
    order = sorted(at5) + sorted(at20 - at5)
    ix = [v.number for v in e.meta]
    data = [{k for k in order if e.observed(ix.index(m), k).hit()} for m in reversed(picked)]
    check(data[1] == {397} and data[0] == at20 - {397}, "example no longer illustrates split")
    fig, bg = canvas(57)
    label(bg, 0.5, 53.3, "a", "Changing the list in #164285")
    label(bg, 64.6, 53.3, "b", "An unresolved subset")
    line(bg, 62.0, 1.8, 62.0, 55)
    left = [22.8 + 6.69 * i for i in range(6)]
    text(bg, 0.7, 46.3, "Key", FADE)
    for x, k in zip(left, order):
        text(bg, x, 46.3, str(k), RUST if k == 397 else FADE, b=k == 397, align="center", sz=7.75)
    for j, (lab, chosen, c) in enumerate(
        zip(
            ("5 points", "20 points", "#164059", "#162727"),
            (at5, at20, *data),
            (TEAL, TEAL, BLUE, RUST),
        )
    ):
        y = [40.0, 34.4, 26, 20.4][j]
        text(bg, 0.7, y, lab, FADE, sz=8.1)
        for x, k in zip(left, order):
            box(bg, x - 2.4, y - 1.96, 4.8, 3.92, c if k in chosen else GRID)
    line(bg, 0.5, 30.2, 59.3, 30.2)
    line(bg, 0.5, 16.1, 59.3, 16.1)
    for i, (size, value) in enumerate([(5, h.gain5), (20, h.gain20)]):
        yy = 11.05 - i * 6.2
        text(bg, 0.7, yy, f"Gain after {size} points", FADE)
        n = len((at5, at20)[i])
        text(bg, 58.5, yy, f"{int(value)} of {n}", RUST if value else INK, b=True, align="right")

    example = json.loads((ROOT / "context/reuse-example.json").read_bytes())
    row = example["rows"]
    targets = example["targets"]["primary"]
    check(targets == ["a", "b", "c"] and row[2]["counts"] == [2, 0], "small case")
    observed = [set(r["matches"]) for r in row[:2]]
    right = [87, 95, 103]
    for x, k in zip(right, targets):
        text(bg, x, 46.3, k, FADE, b=True, align="center")
    text(bg, 65, 46.3, "Read", FADE)
    for j, values in enumerate(observed):
        yy = 40.0 - j * 5.6
        text(bg, 65, yy, "PR " + str(j + 1), FADE)
        for k, x in zip(targets, right):
            box(bg, x - 3, yy - 1.96, 6, 3.92, BLUE if k in values else GRID)
    line(bg, 65, 30.2, 118, 30.2)
    text(bg, 65, 25.5, "PR 3 can match at most two", FADE, sz=8.1)
    text(bg, 65, 19.9, "If PR 3 hits", FADE, sz=8.1)
    for j, subset in enumerate((set(targets), {"a", "c"})):
        x = 95 + 16 * j
        text(bg, x, 19.9, "All three" if not j else "a and c", FADE, align="center", sz=8.1)
        for i, third in enumerate((set(), {"a", "c"})):
            yy = 11.05 - 6.2 * i
            if not j:
                text(bg, 65, yy, "None" if not i else "a and c", FADE)
            sets = [s & subset for s in (*observed, third)]
            val = len(set.union(*sets)) - max(map(len, sets))
            text(bg, x, yy, str(val), RUST if j else INK, b=True, align="center")
    line(bg, 65, 16.1, 118, 16.1)
    save(fig, 17)


def partitioning():
    """Two distinct follow-up questions in Rust rollup 165244."""
    import csv
    import gzip

    from scipy.optimize import linear_sum_assignment

    pairs = read("partition_pairs", "partition/results", dtype={"before": str, "after": str})
    p = pairs.query("mode=='default' and before=='parent' and domain=='mode'").set_index("after")
    g = read("partition_grid", "partition/results")
    grid = g.pivot(index="parent_unit", columns="merged_unit", values="items").to_numpy()
    check(grid.shape == (16, 16) and (grid >= 0).all(), "unexpected grouping")
    check(p.index.is_unique and p["items"].eq(grid.sum()).all(), "partition support")
    labels = sorted(set(p.index) - {"165244"}) + ["165244"]
    check(len(labels) == 8, "event roster")
    a = read("metadata_changes", dtype={"variant": str})
    meta = a.query("profile=='check' and group=='cited'").set_index("variant")
    target = read("cells", dtype={"matched": str}).query("event == 165244")
    membership = [x.split() for x in target.matched.fillna("")]
    with gzip.open(ROOT / "archive/instructions.csv.gz", "rt", encoding="utf-8") as file:
        head = next(file)
        cols = next(csv.reader([head]))
        # Numerical keys with a fixed first column in the released table.
        check(cols[0] == "event", "event column")
        keys = csv.DictReader((line for line in file if line.startswith("165244,")), fieldnames=cols)
        subset = [r for r in keys if r["cell"] == "477"]
    inst = (
        pd.DataFrame(subset)
        .astype({"base": "int64", "value": "int64", "relevant": "int64"})
        .set_index("variant")
    )
    check(
        set(inst.index) == set(labels) and inst.index.is_unique and inst.base.nunique() == 1,
        "instruction contrast",
    )
    check(len(membership) == 108 and meta.index.is_unique, "input")
    fig, ax = canvas(75)
    label(ax, 0.7, 71.4, "a", "Seven changes and the rollup")
    label(ax, 74.8, 71.4, "b", "Unit membership")
    line(ax, 71.7, 1.1, 71.7, 73.4)
    for x, name in (
        (1, "PR"),
        (23.9, "Hits"),
        (39.3, "Size (%)"),
        (54.8, "Cost (%)"),
        (69.9, "Pairs"),
    ):
        text(ax, x, 64.5, name, FADE, True, "left" if x < 2 else "right", 7.85)
    for j, s in enumerate(labels):
        w = s == "165244"
        y = 57.8 - 5.72 * j - (1.6 if w else 0)
        if w:
            line(ax, 0.7, y + 4.0, 70, y + 4.0)
        hits = sum(s in row for row in membership)
        size = meta.loc[s, "median_pct"]
        v = inst.loc[s]
        effect = 100 * (v.value / v.base - 1)
        changes = p.loc[s, "separated"] + p.loc[s, "joined"]
        text(ax, 1, y, "Rollup" if w else "#" + s, INK, w, sz=7.95)
        large = hits == max(sum(pr in m for m in membership) for pr in labels)
        for x, span, val, tint in [
            (23.9, 8.1, "—" if w else str(hits), TEAL if large else None),
            (
                39.3,
                14.4,
                ("0.00" if abs(size) < 0.005 else f"{size:+.2f}").replace("-", "−"),
                TEAL if size < -10 else None,
            ),
            (54.8, 14.4, f"{effect:+.2f}".replace("-", "−"), RUST if v.relevant else None),
            (69.9, 14.1, f"{int(changes):,}", RUST if changes else None),
        ]:
            if tint:
                box(ax, x - span, y - 2.55, span + 0.42, 5.1, LT if tint == TEAL else "#FBE6DC")
            text(ax, x - 0.3, y, val, tint or INK, bool(tint), "right", 7.9)
    text(ax, 1, 9.3, "Size · metadata for four dependencies", TEAL, True, sz=7.95)
    text(ax, 1, 3.8, "Cost · instructions for serde_derive", RUST, True, sz=7.95)

    # Row order is by total size. A permutation of columns that puts
    # as many items as possible on the diagonal aids inspection only.
    _, cols = linear_sum_assignment(grid, maximize=True)
    matrix = grid[:, cols]
    text(ax, 96.7, 64.5, "Merged units →", FADE, True, "center", 8)
    text(ax, 75, 41.2, "Parent units", FADE, True, "center", 8, rotation=90)
    x0 = 77.6
    pitch = 2.52
    colors = [PALE, "#BDD6E5", "#6DA7C0", "#326587", "#102D45"]
    for i, row in enumerate(matrix):
        for j, n in enumerate(row):
            group = np.searchsorted([1, 10, 100, 1000], n, side="right")
            box(ax, x0 + j * pitch, 59.1 - i * pitch, pitch - 0.16, pitch - 0.16, colors[group])
    text(ax, 74.7, 16.2, f"{int(matrix.sum()):,} shared items", INK, True, sz=8.0)
    for i, (n, color) in enumerate(
        zip(("0", "1–9", "10–99", "100–999", "1,000+"), colors, strict=True)
    ):
        x = 74.9 + [0, 9.2, 22.1, 0, 22.1][i]
        y = 9.35 if i < 3 else 3.8
        box(ax, x, y - 1.57, 3.2, 3.2, color, ec=GREY if i == 0 else "none")
        text(ax, x + 4.5, y, n, FADE, sz=7.75)
    save(fig, 18)


def reversal():
    original = read("cells").query("event==165760").set_index("cell")
    undo = read("actions").query("label=='abi_revert'").set_index("cell")
    check(set(original.index) == set(undo.index) and len(original) == 158, "revert keys")
    winners = [165458, 164217, 165569, 165047, 163992]
    matches = {
        k: {int(i) for i in str(row.matched).split() if i != "nan"} for k, row in original.iterrows()
    }
    check(set.union(*matches.values()) == set(winners), "different members")

    def rank(k):
        sel = matches[k]
        return (
            min((winners.index(x) for x in sel), default=9),
            -len(sel),
            tuple(sorted(sel)),
            float(undo.loc[k, "action_bp"]),
            k,
        )

    keys = sorted(matches, key=rank)
    profiles = read("profile_keys").set_index("cell")
    check(profiles.index.is_unique and set(profiles.index) == set(keys), "symbol cases")
    phase = "#776189"
    fig, ax = canvas(75)
    x0 = 17.0
    unit = 92.4 / 158
    for a, b, title, c in [
        (0, 81, "Best  ·  81", BLUE),
        (81, 135, "Extra  ·  54", RUST),
        (135, 158, "No hit · 23", FADE),
    ]:
        x = x0 + a * unit
        end = x0 + b * unit
        text(ax, (x + end) / 2, 71.5, title, c, True, "center", 8)
        line(ax, x, 68.7, end - 0.4, 68.7, c, 1.2)
    text(ax, 118.2, 71.5, "Keys", FADE, True, "right", 8)
    for j, n in enumerate(winners + ["Other 19", "Profile", "Revert"]):
        y = 64 - 6.55 * j - (2.15 if j >= 6 else 0)
        text(ax, 15.8, y, f"#{n}" if type(n) is int else n, INK, j in (0, 7), "right", 8.15)
        if j == 6:
            line(ax, 0.5, y + 4.5, 118.5, y + 4.5, GREY)
        count = 0
        for i, k in enumerate(keys):
            if j < 6:
                full = n in matches[k]
            elif j == 6:
                full = profiles.loc[k, "codegen"] == 1
            else:
                full = undo.loc[k, "action_sign"] == -1
            count += int(full)
            c = TEAL if j == 7 else phase if j == 6 else BLUE if j == 0 else RUST
            x = x0 + i * unit
            box(ax, x, y - 2.34, unit + 0.008, 4.68, c if full else "#E8EDF0")
        text(ax, 118, y, count, align="right", b=j in (0, 7))
    for i in (81, 135):
        line(ax, x0 + i * unit, 12.3, x0 + i * unit, 67.2, INK, 0.6, ls=":")
    for x, c, msg in [
        (0.6, BLUE, "Best match"),
        (26.2, RUST, "Other match"),
        (52, phase, "Debug or opt"),
        (79, TEAL, "Decrease at revert"),
    ]:
        box(ax, x, 3.1, 3.2, 3, c)
        text(ax, x + 4.7, 4.6, msg, sz=8)
    save(fig, 9)


def mechanisms():
    r = read("mechanism_effects")
    specs = [
        ("path8", "8 vs. 1 segments", 165047),
        ("path4", "4 vs. 1 segments", 165047),
        ("derive", "Derives vs. plain", 164217),
        ("itoa", "itoa", 164217),
    ]
    fig, ax = canvas(81)
    label(ax, 0.3, 77, "a", "Effect of path length")
    label(ax, 0.3, 37, "b", "Metadata builds")
    for j, (kind, tag, who) in enumerate(specs):
        y = 67 - 16 * (j % 2) - 40 * (j // 2)
        sub = r.loc[r.contrast == kind].set_index("variant")
        same = sub.loc[str(who)]
        member = sub.loc[sub.index.str.isnumeric()]
        others = member.drop(str(who))
        q = sub.loc["bundle"]
        x0 = 33.5
        vmin = min(-0.008, float(others.relative_bp.min() / 100)) * 1.25
        vmax = (
            max(
                0.02,
                float(q.relative_bp / 100),
                float(same.relative_bp / 100),
                float(others.relative_bp.max() / 100),
            )
            * 1.08
        )
        scale = 64.0 / (vmax - vmin)

        def where(row, offset=x0 - vmin * scale, s=scale):
            return offset + row.relative_bp / 100 * s

        text(ax, 0.4, y + 1.45, tag, b=True)
        text(ax, 0.4, y - 3.3, "#" + str(who), TEAL)
        line(ax, x0, y, 98.0, y, GRID, 1.0)
        line(ax, x0 - vmin * scale, y - 3.8, x0 - vmin * scale, y + 3.8, GREY, 0.6)
        for i, (_, v) in enumerate(others.sort_values("relative_bp").iterrows()):
            ax.scatter(
                where(v),
                y + ((i % 7) - 3) * 0.83,
                s=8,
                c=FADE,
                marker="o",
                edgecolors="white",
                lw=0.15,
            )
        ax.scatter(
            where(q), y + 1.75, s=24, marker="D", color=RUST, edgecolors=WHITE, lw=0.45, zorder=5
        )
        ax.scatter(
            where(same), y - 1.75, s=32, marker="o", color=TEAL, edgecolors=WHITE, lw=0.45, zorder=5
        )
        text(ax, 118, y + 2.20, f"{q.relative_bp / 100:+.3f}%", RUST, False, "right", 8.2)
        text(ax, 118, y - 2.20, f"{same.relative_bp / 100:+.3f}%", TEAL, True, "right", 8.2)
        ticks = [[0, 2, 4, 6], [0, 2, 4, 6], [0, 0.2, 0.4, 0.6], [0, 0.02, 0.04, 0.06]][j]
        for v in ticks:
            pos = x0 + (v - vmin) * scale
            if v > 0:
                line(ax, pos, y - 1.1, pos, y + 1.1, GREY, 0.6, zorder=1)
            text(ax, pos, y - 5.7, (f"{v:g}%" if v else "0"), FADE, align="center", sz=8)
    for x, c, m, t in [
        (45, FADE, "o", "Others"),
        (68, RUST, "D", "Rollup"),
        (90, TEAL, "o", "Named PR"),
    ]:
        ax.scatter(x, 77, s=20, marker=m, color=c)
        text(ax, x + 2.7, 77, t, sz=8)
    line(ax, 0.3, 41, 118, 41)
    save(fig, 19)


def later_scan():
    """Observed edits and unavailable keys for two maintenance events on the same pass."""
    folder = "repair/indexed/results"
    cases = read("later_cells", folder).query("bp==0 and role=='isolated'")
    pairs = read("later_names", folder).query("bp==0 and role=='isolated' and shared==1")
    labs = read("later_context", folder).query("bp==0")
    check(len(cases) == 158 and len(pairs) == 14 and len(labs) == 10, "later scan scope")
    fig, ax = canvas(109)
    label(ax, 0.5, 105.5, "a", "What happened to the earlier alerts at PR #166264?")

    def glyph(x, y, style):
        if style == "na":
            box(ax, x - 1.05, y - 1.2, 2.1, 2.4, WHITE, GREY, lw=0.65)
            line(ax, x - 0.74, y - 0.9, x + 0.74, y + 0.9, GREY, 0.55)
        elif style == "down":
            ax.plot(x, y, marker="v", ms=6.65, mfc=TEAL, mec=TEAL, mew=0.5, lw=0)
        elif style == "other":
            box(ax, x - 1.05, y - 1.2, 2.1, 2.4, "#CAD4DD")

    for x, key, title in [
        (3, "down", "Decrease"),
        (33, "other", "No decrease"),
        (71, "na", "Unavailable"),
    ]:
        glyph(x, 100, key)
        text(ax, x + 2.55, 100, title, sz=8.15)
    for side, title, top in [(1, "Match", 94.5), (0, "Other", 88.9)]:
        sub = cases[cases.matched == side]
        n = len(sub)
        g = sub.present.sum()
        d = int(sub.down.sum())
        text(ax, 0.55, top, title, BLUE if side else RUST, True)
        text(ax, 16, top, str(n), INK, True, "right", 8)
        for k in range(n):
            glyph(
                20 + 2.86 * (k % 35),
                top - 3.2 * (k // 35),
                "down" if k < d else "other" if k < g else "na",
            )
    line(ax, 0.5, 75.75, 118.5, 75.75)
    label(ax, 0.5, 72.45, "b", "Decreases among available configurations")

    def badge(x, y, side):
        ax.plot(
            x,
            y,
            marker="o" if side else "s",
            mfc=BLUE if side else WHITE,
            mec=BLUE if side else RUST,
            ms=5.1 if side else 4.7,
            mew=1,
            lw=0,
        )

    for x, side, title in [(1.9, 1, "Matched #164217"), (40.25, 0, "Other alerts from #165760")]:
        badge(x, 67.1, side)
        text(ax, x + 2.6, 67.1, title, BLUE if side else RUST, sz=8.1)

    def xpos(share):
        return 37 + share * 49

    def compare(y, name, points, strong=False):
        text(ax, 0.55, y, name, b=strong, sz=8.16)
        ends = []
        for s, num, total in points:
            x = xpos(num / total)
            ends.append((x, y + (0.73 if s else -0.73), s))
            text(
                ax,
                96.2 if s else 111.7,
                y,
                f"{num}/{total}",
                BLUE if s else RUST,
                strong,
                "center",
                8.15,
            )
        line(ax, *ends[0][:2], *ends[1][:2], c=GREY, lw=1.0)
        for args in ends:
            badge(*args)

    def scale(y, last):
        for pct in (0, 25, 50, 75, 100):
            x = xpos(pct / 100)
            text(ax, x, y, f"{pct}%", FADE, False, "center", 7.78)
            line(ax, x, last, x, y - 2.4, c=GRID, lw=0.6)
        text(ax, 96.2, y, "Match", BLUE, True, "center", 7.8)
        text(ax, 111.7, y, "Other", RUST, True, "center", 7.8)

    scale(61.9, 24)
    for pos, (name, g) in enumerate(pairs.groupby("benchmark", sort=True)):
        vals = [
            (r.matched, r.down, r.n) for r in g.sort_values("matched", ascending=False).itertuples()
        ]
        compare(56.8 - 4.75 * pos, name.split("-0.")[0].split("-1.")[0].split("-2.")[0], vals)
    line(ax, 0.5, 23.3, 118.5, 23.3)
    label(ax, 0.5, 19.7, "c", "All 98 available keys by later change")
    for i, (pr, g) in enumerate(labs.groupby("version", sort=True)):
        x = 39.6 + 17.6 * i
        highlighted = pr == 166264
        if highlighted:
            box(ax, x - 8.2, 0.15, 16.4, 16.15, PALE)
        text(
            ax, x, 13.3, "#" + str(pr) if pr != 166613 else "Batch", INK, highlighted, "center", 7.91
        )
        for r in g.itertuples():
            text(
                ax,
                x,
                7.9 if r.matched else 2.8,
                f"{r.down}/{r.n}",
                BLUE if r.matched else RUST,
                highlighted,
                "center",
                8.03,
            )
    text(ax, 0.55, 13.3, "Later version", FADE, True, sz=8.04)
    text(ax, 0.55, 7.9, "Match", BLUE, True, sz=8.04)
    text(ax, 0.55, 2.8, "Other", RUST, True, sz=8.04)
    save(fig, 10)


def requirements():
    """Critical tolerance of every measured intervention, before filtering for behavior."""
    q = read("critical", "factorial/results")
    q = q.loc[
        (q["scope"] == "all") & (q["condition"] == "all_witnesses") & (q.method == "observed")
    ].set_index(["mode", "state"])
    check(q.index.is_unique and len(q) == 48, "two complete choice sets")
    fig, ax = canvas(93)
    bins = [(TEAL, WHITE, "≤ 20"), ("#F7DCBD", "#713108", "(20, 100]"), (PALE, INK, "> 100")]
    start = 23.2
    step = 11.62

    def centre(i):
        return start + (i + 0.5) * step + 1.60 * (i // 4)

    x = 0.45
    for col, (_, _, label_) in enumerate(bins):
        box(ax, x, 1.9, 5.1, 3.8, bins[col][0], ec=GRID, radius=0.28)
        text(ax, x + 6.6, 3.9, label_, sz=8.1)
        x += [19.8, 25.6, 27.9][col]
    box(ax, x, 1.9, 5.1, 3.8, PALE, INK, radius=0.2, lw=1.05)
    text(ax, x + 6.6, 3.9, "All four checks pass", sz=8.1)

    for j, mode in enumerate(("object", "link")):
        top = 89 - 42 * j
        title = "Hello compiled to an object" if j == 0 else "Hello compiled to an executable"
        label(ax, 0.4, top, "ab"[j], title)
        text(ax, 118, top, "Minimum tolerance (bp)", FADE, align="right")
        for b, group in enumerate(("Remove D", "Retain D")):
            x0, x1 = centre(4 * b) - 5.35, centre(4 * b + 3) + 5.35
            line(ax, x0, top - 8.8, x1, top - 8.8, GREY)
            text(ax, (x0 + x1) / 2, top - 6.3, group, b=True, sz=8.25)
        text(ax, 0.5, top - 12.05, "B C D", FADE, True, sz=8)
        for i, column in enumerate(("000", "010", "100", "110", "001", "011", "101", "111")):
            xc = centre(i)
            text(ax, xc, top - 12.1, " ".join(column), FADE, align="center", sz=8.1)
            for k, (code, desc) in enumerate((("A", "Original"), ("Z", "Omit"), ("R", "Replace"))):
                v = q.loc[(mode, code + "-" + column)]
                y = top - 18.6 - 7.6 * k
                if not i:
                    text(ax, 0.5, y, code, INK, True, sz=8.6)
                    text(ax, 5.5, y, desc, sz=8.1)
                val = v.required_bp
                color, fg, _ = bins[0 if val <= 20 else 1 if val <= 100 else 2]
                box(
                    ax,
                    xc - 5.51,
                    y - 3.32,
                    11.02,
                    6.64,
                    color,
                    INK if v.functional else "none",
                    radius=0.36,
                    lw=1.05,
                )
                text(ax, xc, y, f"{val:.1f}", fg, val <= 20, "center", 8.1)
    save(fig, 11)


def parser_edits():
    """Locality of parse savings and a counterexample to status-only regression tests."""
    import json

    from syntax_inputs import inputs

    source = read("contrasts", "repair/results")
    fig, ax = canvas(97)
    label(ax, 0.5, 93.35, "a", "Generated paths")
    label(ax, 65.0, 93.35, "b", "18 source files")
    text(ax, 0.5, 87.2, "Change in instructions relative to Whole (%)", FADE)

    # Keep an identical order of changes and use a separate scale for the files.
    def left(v):
        return 21.8 + 9.9 * (v + 3.4)

    def right(v):
        return 67 + 46.8 * (v + 0.16) / 0.34

    for fn, ticks in ((left, (-3, -2, -1, 0)), (right, (-0.15, -0.075, 0, 0.075, 0.15))):
        for v in ticks:
            x = fn(v)
            line(ax, x, 49, x, 78, FADE if not v else GRID, 0.74 if not v else 0.5)
            text(ax, x, 45.9, f"{v:g}".replace("-", "−"), FADE, align="center", sz=8.05)
    for x, marker, n in ((23, "o", 1), (35, "s", 4), (47, "^", 8)):
        ax.scatter(x, 81.2, s=22, c=INK, marker=marker)
        text(ax, x + 2.7, 81.2, str(n), sz=8.2)
    text(ax, 0.6, 81.2, "Segments", FADE)
    ax.scatter(68.3, 81.2, s=15, facecolor=LT, edgecolor=TEAL, lw=0.55)
    text(ax, 71.2, 81.2, "File", FADE)
    line(ax, 87, 79.8, 87, 82.45, INK, 1.4)
    text(ax, 89.6, 81.2, "Median", FADE)
    for i, (v, title) in enumerate(
        (("removed", "Remove D"), ("inline", "Inline"), ("ordered", "Ordered"), ("peek", "Peek"))
    ):
        y = 74.8 - 7.5 * i
        text(ax, 0.6, y, title, INK, True, sz=8.3)
        subset = source.loc[source.version == v]
        files = sorted(subset.loc[subset.kind == "file", "delta_pct"])
        check(len(files) == 18 and min(files) >= -0.16 and max(files) <= 0.18, "file limits")
        for fn, lo, hi in ((left, -3.4, 0.57), (right, -0.16, 0.18)):
            line(ax, fn(lo), y, fn(hi), y, GRID, 0.55)
        for j, (marker, n) in enumerate((("o", 1), ("s", 4), ("^", 8))):
            value = subset.loc[subset.input == f"path{n}", "delta_pct"].item()
            check(-3.4 <= value <= 0.57, "path limit")
            ax.scatter(
                left(value),
                y + (1 - j) * 1.9,
                marker=marker,
                s=21,
                color=RUST if value > 0 else TEAL,
                lw=0,
                zorder=3,
            )
        qmin, q1, mid, q3, qmax = np.quantile(files, [0, 0.25, 0.5, 0.75, 1.0])
        line(ax, right(qmin), y + 1, right(qmax), y + 1, FADE, 0.8)
        box(ax, right(q1), y - 0.25, right(q3) - right(q1), 2.50, LT, TEAL)
        line(ax, right(mid), y - 0.4, right(mid), y + 2.4, INK, 1.26, zorder=4)
        for value in files:
            ax.scatter(
                right(value),
                y - 1.8,
                marker="o",
                s=11.5,
                facecolor=LT if value <= 0 else "#FFE2CF",
                edgecolor=TEAL if value <= 0 else RUST,
                lw=0.45,
                zorder=3,
            )

    line(ax, 0.5, 41.4, 118, 41.4)
    label(ax, 0.5, 36.8, "c", "Same rejection, different diagnostic range")
    diffs = read("generated_differences", "repair/results")
    row = diffs.loc[diffs.case == "macro-00011-0-1"].iloc[0]
    src = next(s for _, n, s in inputs() if n == row.case)
    code = src.splitlines()[2]
    text(ax, 0.6, 30.65, "Macro definition at line 3", FADE)
    x0 = 20.70
    step = 8.0 * 0.60009765625 * 25.4 / 72
    for y, detail, show, c, fill in (
        (24.4, row.old_spans, "Whole", TEAL, LT),
        (15.2, row.new_spans, "Remove D", RUST, "#F9DCCB"),
    ):
        a, b, f, d = json.loads(detail)[0]
        check(a == f == 3 and len(code) == 57, "missing macro line")
        box(ax, x0 + step * (b - 1), y - 2.0, step * (d - b), 4.0, fill)
        text(ax, x0, y, code, sz=8.0, family="DejaVu Sans Mono", parse_math=False)
        line(ax, x0 + step * (b - 1), y - 2.15, x0 + step * (d - 1), y - 2.15, c, 1.02)
        text(ax, 0.6, y, show, c, True, "left", 8.3)
    text(ax, 1, 5, "Invocation", FADE)
    text(ax, x0, 5, src.splitlines()[3], sz=8.3, family="DejaVu Sans Mono", parse_math=False)
    save(fig, 20)


def repair_grid():
    """Parent-relative results on the five development probes and additional service tasks."""
    tasks = ("hello_debug", "hello_opt", "unused", "derive_doc", "path8")
    roster = [
        ("whole", "Whole"),
        ("removed", "Remove D"),
        ("inline", "Inline"),
        ("ordered", "Ordered"),
        ("peek", "Peek"),
        ("split", "Split"),
        ("R-111", "R-111"),
        ("both", "Both"),
        ("joint", "Joint"),
    ]
    sources = ["repair/results", "repair/liveness/results"]
    original = pd.concat([read("five_inputs", path) for path in sources])
    controls = original.query("baseline == 'parent' and mode == 'link'").set_index(
        ["version", "input"]
    )
    verify = pd.concat([read("requirements", path) for path in sources])
    passing = verify.query("mode=='link' and estimate=='median' and cap_bp==20").set_index("version")
    remote = read("effects", "repair/transfer/results").query("cap_bp == 20")
    cells = remote.query("label=='whole' and mode=='median'").sort_values("cell")
    check(
        cells.cell.nunique() == len(cells) == 31
        and controls.index.is_unique
        and passing.index.is_unique,
        "incomplete chart inputs",
    )
    grouped = [
        ("leader", "A alone"),
        ("overlap", "A +"),
        ("additional", "Extra"),
        ("unmatched", "None"),
    ]
    versions = [("whole", "Whole"), ("replacement", "R-111"), ("both", "Both"), ("joint", "Joint")]
    outcomes = remote.set_index(["label", "cell", "mode"])
    check(outcomes.index.is_unique, "duplicate cells")
    fig, ax = canvas(125)
    label(ax, 0.7, 121.6, "a", "Five probes used to guide the edits")
    text(ax, 0.7, 115.5, "Change in median instructions relative to the parent (%)", FADE)
    for i, n in enumerate(("Debug", "Optim.", "Unused", "Docs", "Path-8")):
        text(ax, 30.3 + 16.6 * i, 108.2, n, FADE, True, "center", 8.1)
    text(ax, 111, 108.2, "Kept", FADE, True, "center", 8.1)
    for j, (key, display) in enumerate(roster):
        y = 101.5 - 6.6 * j - (1.4 if j >= 6 else 0)
        text(ax, 1, y, display, INK, key in ("whole", "both", "joint"))
        passes = 0
        for i, task in enumerate(tasks):
            r = controls.loc[(key, task)]
            fail = bool(r.over20)
            passes += not fail
            x = 30.3 + 16.6 * i
            box(ax, x - 8.1, y - 3.05, 16.2, 6.1, "#FBE6DC" if fail else PALE)
            value = f"{r.delta_pct:+.3f}".replace("-", "−")
            text(ax, x, y, value, RUST if fail else INK, fail, "center", 8.0)
        witness = bool(passing.loc[key, "behavior"])
        check((passes == 5) == bool(passing.loc[key, "performance"]), "different primary decision")
        text(
            ax, 111, y, "4/4" if witness else "Lost D", TEAL if witness else RUST, True, "center", 7.9
        )
        if j == 5:
            line(ax, 1, y - 4, 118, y - 4)
    line(ax, 0.5, 41.7, 118, 41.7)
    label(ax, 0.7, 37.4, "b", "Transfer to 31 configurations with archived flags")
    x = 22.0
    pitch = 2.50
    counts = [0] * len(versions)
    for group, title in grouped:
        ids = cells.loc[cells.group == group, "cell"].tolist()
        text(ax, x + len(ids) * pitch / 2, 30.8, title, FADE, True, "center", 7.9)
        for idx in ids:
            for j, (tag, _) in enumerate(versions):
                base = outcomes.loc[(tag, idx, "median")]
                strict = outcomes.loc[(tag, idx, "range")]
                keep = bool(base.passes)
                solid = bool(strict.passes)
                check(keep or not solid, "non-nested costs")
                counts[j] += keep
                y = 25.1 - 5.35 * j
                box(
                    ax,
                    x + 0.12,
                    y - 2.1,
                    pitch - 0.24,
                    4.2,
                    LT if solid else ("#FAD8A8" if keep else RUST),
                )
                if not solid:
                    if keep:
                        line(ax, x + 0.65, y, x + pitch - 0.65, y, INK, 0.8)
                    else:
                        line(ax, x + 0.7, y - 0.8, x + pitch - 0.7, y + 0.8, WHITE, 0.6)
            x += pitch
        x += 1.6
    text(ax, 112, 30.8, "Pass", FADE, True, "center", 7.9)
    for j, (_, name) in enumerate(versions):
        y = 25.1 - 5.35 * j
        text(ax, 1, y, name, INK, True, sz=8.2)
        text(ax, 112, y, f"{counts[j]}/31", INK, True, align="center", sz=8.0)
    for x, c, s in (
        (1, LT, "Pass over ranges"),
        (42, "#FAD8A8", "Median pass only"),
        (83, RUST, "Median over cap"),
    ):
        box(ax, x, 1.8, 3.7, 3.3, c)
        text(ax, x + 5.4, 3.4, s, FADE, sz=7.85)
    save(fig, 21)


def removals():
    """One row per workload, in the same group and cell order as the transfer plot."""
    effects = read("effects", "repair/removals/results").query("cap_bp == 20 and mode == 'median'")
    menu = read("menu", "repair/transfer").query("selected == 1").sort_values("cell")
    versions = ("A", "B", "C", "D", "R-010")
    cols = list(zip(versions, (53.8, 68.05, 82.3, 96.55, 111.7), strict=True))
    modes = {"check": "C", "opt": "O", "debug": "D", "doc": "R", "doc-json": "J"}
    scen = {"incr-unchanged": "U", "incr-patched: println": "P", "full": "F", "incr-full": "I"}
    names = {"html5ever-0.31.0": "html5ever", "bitmaps-3.2.1": "bitmaps"}
    settings = (
        ("leader", "A only"),
        ("overlap", "A together with B or D"),
        ("additional", "One of B, C or D only"),
        ("unmatched", "No individual match"),
    )
    check(len(menu) == 31 and len(effects) == 5 * len(menu), "missing comparison")
    look = effects.set_index(["cell", "edit"])
    check(look.index.is_unique and len(effects.query("relation=='match'")) == 33, "incorrect labels")
    fig, ax = canvas(156)
    text(ax, 0.6, 152.6, "Archived alert", INK, True, sz=8.8)
    text(ax, 75.2, 152.6, "Remove from W", INK, True, "center", 8.7)
    line(ax, 46.8, 149.8, 103.1, 149.8, c=INK)
    text(ax, 111.7, 152.6, "Edit", INK, True, "center", 8.7)
    line(ax, 105.0, 149.8, 118.4, 149.8, c=INK)
    for x, name in ((0.6, "Key"), (8.3, "Benchmark"), (36.8, "Build")):
        text(ax, x, 147.2, name, FADE, True, sz=7.9)
    for key, x in cols:
        text(ax, x, 147.2, key, FADE, True, "center", 8.1)
    y = 142.9
    for group, title in settings:
        cases = menu[menu.group == group]
        box(ax, 0.5, y - 1.9, 118, 3.8, "#E7EDF1")
        text(ax, 1.1, y, f"{title}  ({len(cases)})", BLUE, True, sz=8.05)
        y -= 4.15
        for _, c in cases.iterrows():
            text(ax, 6.35, y, str(c.cell), FADE, False, "right", 7.85)
            text(ax, 8.3, y, names.get(c.benchmark, c.benchmark), INK, sz=7.85)
            code = modes[c.profile] + "/" + scen[c.scenario]
            text(ax, 40.75, y, code, FADE, False, "center", 7.85)
            for key, x in cols:
                r = look.loc[(c.cell, key)]
                border = r.relation == "match"
                check(r.group == group and r.benchmark == c.benchmark, "incorrect join")
                val = r.over_w_bp / 100
                flag = bool(r["drop"] or r["rise"])
                color = TEAL if r["drop"] else RUST if r["rise"] else FADE
                face = LT if r["drop"] else "#FBE6DC" if r["rise"] else PALE
                box(ax, x - 6.8, y - 1.76, 13.6, 3.52, face, INK if border else "none", lw=0.82)
                value = f"{val:+.2f}".replace("-", "−") if abs(val) >= 0.005 else "0.00"
                text(ax, x, y, value, color, flag, "center", 7.95)
            y -= 3.83
        y -= 0.56
    check(4.8 < y < 6.3, "check vertical spacing")
    for x, name, fc, ec in (
        (0.7, "Match on P", PALE, INK),
        (34, "Drop ≥ 0.2%", LT, "none"),
        (70, "Rise ≥ 0.2%", "#FBE6DC", "none"),
    ):
        box(ax, x, 1.3, 5.2, 3.42, fc, ec, lw=0.82)
        text(ax, x + 6.8, 3, name, INK, False, sz=8.0)
    save(fig, 12)


def shared_walk():
    """Mechanism in the checker, contrasts from independent uninstrumented binaries."""
    folder = "repair/fusion/results"
    data = read("fusion_probes", folder, keep_default_na=False)
    matrix = read("fusion_matrix", folder)
    d = matrix.query("name == 'debug_link' and position == 1").squeeze()
    fig, ax = canvas(100)
    label(ax, 0.65, 97, "a", "Preparing the Debug Hello executable")

    def arrow(x, y, x2, y2, color=FADE):
        ax.annotate(
            "",
            xy=(x2, y2),
            xytext=(x, y),
            arrowprops=dict(
                arrowstyle="-|>", lw=0.95, mutation_scale=8, shrinkA=0, shrinkB=0, color=color
            ),
        )

    def node(x, y, width, height, title, sub, accent):
        box(ax, x, y, width, height, PALE if accent != TEAL else LT, radius=1.15)
        text(ax, x + width / 2, y + height / 2 + 1.88, title, accent, True, "center", 8.3)
        text(ax, x + width / 2, y + height / 2 - 2.15, sub, INK, False, "center", 8.1)

    def count(n):
        return f"{int(n):,}"

    node(0.65, 81, 33, 11, "Export scan", count(d.before_export) + " visits", BLUE)
    node(0.65, 68.1, 33, 11, "Link scan", count(d.before_link) + " visits", BLUE)
    node(42.7, 72.7, 33.2, 14.8, "Shared scan", count(d.after) + " visits", TEAL)
    node(
        84.7,
        81,
        33.6,
        11,
        "Exports",
        count(d.exports) + (" entry" if d.exports == 1 else " entries"),
        INK,
    )
    node(84.7, 68.1, 33.6, 11, "Link list", count(d.links) + " entries", INK)
    for a in (-1, 1):
        arrow(34.3, 80.1 + a * 6.6, 42.1, 80.1 + a * 2.6, BLUE)
        arrow(76.5, 80.1 + a * 2.6, 84.1, 80.1 + a * 6.6, TEAL)
    text(
        ax,
        59.3,
        69.2,
        count(d.shared) + (" name reused" if d.shared == 1 else " names reused"),
        TEAL,
        True,
        "center",
        8.15,
    )
    text(ax, 17.1, 64.8, "Before", FADE, True, "center", 7.9)
    text(ax, 59.3, 64.8, "After", FADE, True, "center", 7.9)
    text(ax, 101.5, 64.8, "Same order", FADE, True, "center", 7.9)
    line(ax, 0.65, 61.8, 118.3, 61.8)
    label(ax, 0.65, 58, "b", "Change after sharing the scan, relative to each starting version (%)")
    text(ax, 0.8, 52, "Start", FADE, True, sz=8)
    text(ax, 16.1, 52, "Output", FADE, True, sz=8)
    bases = {"A-111": "W", "Z-111": "W − A", "joint": "Joint"}
    b = data[data.input.isin(["hello_debug", "hello_opt"])]
    check(b.step_min_bp.min() >= -25 and b.step_max_bp.max() <= 15, "contrast outside axis")
    for x, k, title in [(35, "hello_debug", "Debug"), (77, "hello_opt", "Optimized")]:
        text(ax, x + 14.1, 52, title, INK, True, "center", 8.4)

        def xpos(delta, start=x):
            return start + 17.15 + 0.665 * delta

        for tick in [-20, -10, 0, 10]:
            line(
                ax,
                xpos(tick),
                7.7,
                xpos(tick),
                48.6,
                c=GRID if tick else GREY,
                lw=0.85 if tick else 0.65,
            )
            text(ax, xpos(tick), 4.4, f"{tick / 100:g}".replace("-", "−"), FADE, False, "center", 7.9)
        for i, (variant, name) in enumerate(bases.items()):
            for j, mode in enumerate(["link", "object"]):
                y = 44.8 - 13.5 * i - 5.7 * j
                if k == "hello_debug":
                    if j == 0:
                        text(ax, 0.75, y, name, INK, True, sz=8.1)
                    text(ax, 16.1, y, "Executable" if j == 0 else "Object", FADE, False, sz=8.0)
                r = b[(b.input == k) & (b.previous == variant) & (b["mode"] == mode)].squeeze()
                color = TEAL if j == 0 else BLUE
                lo, hi, mid = map(xpos, (r.step_min_bp, r.step_max_bp, r.step_bp))
                line(ax, lo, y, hi, y, c=color, lw=1.2)
                for edge in [lo, hi]:
                    line(ax, edge, y - 1, edge, y + 1, c=color, lw=0.9)
                ax.plot(
                    mid,
                    y,
                    marker="o" if j == 0 else "s",
                    ms=5.4,
                    mfc=color,
                    mec=WHITE,
                    mew=0.66,
                    lw=0,
                )
                text(
                    ax,
                    x + 40.7,
                    y,
                    ("{:+.3f}".format(r.step_bp / 100)).replace("-", "−"),
                    color,
                    j == 0,
                    "right",
                    7.9,
                )
    for yy in (49, 35, 21.5, 7.7):
        line(ax, 0.65, yy, 118.3, yy)
    save(fig, 13)


def input_cost():
    """Check the equality of full-size increases by moving the two sizes independently."""
    fig, ax = canvas(110)
    ax.set_ylim(-8, 102)
    folder = "replication/results"
    data = read("blob_deltas", folder)
    newer = read("merge_blob_deltas", folder)
    ledger = read("loop_full", folder)
    body = read("position_candidates", folder)
    text(ax, 0.6, 98.3, "a", TEAL, True, sz=9)
    text(
        ax, 5.3, 98.3, "Change in excess instructions after adding data (millions)", INK, True, sz=8.8
    )
    labels = [
        (163111, "m163108", "PR #163108"),
        (163111, "w", "Rollup #163111"),
        (166613, "w", "Rollup #166613"),
    ]
    text(ax, 0.5, 88.8, "Text", FADE, True, sz=8.15)
    text(ax, 0.5, 84.7, "MiB", FADE, False, sz=7.9)
    for pos, t in enumerate([30, 15, 0]):
        text(ax, 8.3, 79.8 - pos * 6.5, str(t), FADE, True, "right", 8.1)
    for n, (event, role, caption) in enumerate(labels):
        centre = 27.1 + n * 36.8
        text(ax, centre, 91.6, caption, BLUE, True, "center", 8.25)
        table = data if event == 163111 else newer[newer.method == "ci"]
        table = table[(table.role == role) & (table.setting != "utf8")]
        check(len(table) == (9 if event == 163111 else 4), "size grid")
        line(ax, centre - 16.8, 89, centre + 16.8, 89, BLUE)
        for j, b in enumerate([0, 15, 30]):
            x = centre + (j - 1) * 11.35
            text(ax, x, 86.0, str(b), FADE, True, "center", 8.1)
            for p, t in enumerate([30, 15, 0]):
                y = 79.8 - p * 6.5
                item = table[(table.binary_mib == b) & (table.text_mib == t)]
                if item.empty:
                    check(event == 166613 and (b == 15 or t == 15), "missing corner")
                    text(ax, x, y, "–", GREY, False, "center", 8)
                    continue
                v = item.adjusted.item() / 1e6
                fill, color = (
                    (PALE, INK)
                    if abs(v) < 0.5
                    else (LT, INK)
                    if abs(v) < 1.5
                    else ("#88BFB8", INK)
                    if abs(v) < 2.5
                    else ("#307D76", WHITE)
                    if abs(v) < 3.5
                    else ("#155350", WHITE)
                )
                box(ax, x - 5.52, y - 3, 11.07, 6, fill)
                text(
                    ax,
                    x,
                    y,
                    ("0" if abs(v) < 0.005 else f"{v:.2f}").replace("-", "−"),
                    color,
                    abs(v) > 3.5,
                    "center",
                    8,
                )
    text(ax, 63.8, 60.8, "Binary input (MiB)", FADE, True, "center", 8.1)
    text(ax, 0.6, 54.1, "b", TEAL, True, sz=9)
    text(ax, 5.3, 54.1, "Where did the extra work occur?  Both inputs at 30 MiB", INK, True, sz=8.6)
    # The residual excludes only labels that were actually available.
    columns = [49.3, 66.8, 83.4, 100.4, 118.0]
    for x, lab in zip(columns, ("Binary", "Resize", "Text", "Other", "Total"), strict=True):
        text(ax, x, 48.8, lab, FADE, True, "right", 8.1)
    line(ax, 0.7, 46.4, 118.3, 46.4, INK)
    for j, (event, role, name) in enumerate(labels):
        part = ledger[(ledger.event == event) & (ledger.role == role) & (ledger.method == "ci")]
        check(len(part) == 1, "one ledger")
        y = 43.2 - j * 5.6
        text(ax, 0.7, y, name, INK, False, sz=8.1)
        for x, k in zip(
            columns,
            ("byte_excess", "resize_excess", "text_excess", "remainder", "total_excess"),
            strict=True,
        ):
            value = part.iloc[0][k]
            if not np.isfinite(value):
                check(event == 166613 and k == "resize_excess", "label coverage")
                text(ax, x, y, "–", FADE, False, "right", 8.1)
                continue
            highlight = abs(value) > 1e6 and k != "total_excess"
            if highlight:
                box(ax, x - 14.8, y - 2.5, 15.6, 5, LT)
            text(
                ax,
                x,
                y,
                ("0" if abs(value) < 500 else f"{value / 1e6:.3f}").replace("-", "−"),
                TEAL if highlight else INK,
                abs(value) > 1e6,
                "right",
                8.15,
            )
    line(ax, 0.7, 28.8, 118.3, 28.8)
    text(ax, 0.6, 24.35, "c", TEAL, True, sz=9)
    text(
        ax,
        5.3,
        24.35,
        "Instructions in the loop that made one more pass per 16 bytes",
        INK,
        True,
        sz=8.6,
    )

    def sequence(event, role, label):
        scoped = body[
            (body.event == event)
            & (body.role == role)
            & (body.label == label)
            & (body.step == 983040)
        ]
        check(
            set(scoped.axis)
            == (
                {"binary", "text"}
                if label == "resize"
                else {"binary"}
                if label == "byte"
                else {"text"}
            ),
            "wrong contrasts",
        )
        hits = scoped[scoped.exact == 1]
        check(
            len(hits) == len(set(scoped.axis))
            and len(set(hits.candidate)) == 1
            and len(set(hits.body)) == 1,
            "execution count",
        )
        return hits.body.iloc[0].split()

    variants = [(163111, "m163108", "byte"), (163111, "w", "resize"), (166613, "w", "text")]
    baseline = [sequence(n, "p", label) for n, _, label in variants]
    seqs = [sequence(n, k, label) for n, k, label in variants]
    ref = baseline[0]
    check(all(s == ref for s in baseline) and len(ref) == 10, "corresponding parents")
    check(
        seqs[0] == seqs[2] == ref[:5] + ["mov", "mov"] + ref[5:]
        and seqs[1] == ref[:4] + ["movabs"] + ref[4:],
        "interleaving",
    )
    for j, name in enumerate(["Parents", "#163108", "#163111", "#166613"]):
        y = 18 - 6.5 * j
        text(ax, 0.7, y, name, INK, False, sz=8.1)
        extra1 = "movabs" if j == 2 else ""
        extra2 = "mov" if j in (1, 3) else ""
        row = ref[:4] + [extra1] + [ref[4]] + [extra2, extra2] + ref[5:]
        check([s for s in row if s] == (ref if j == 0 else seqs[j - 1]), "alignment")
        x = 18.4
        for t, op in enumerate(row):
            width = 11.9 if t == 4 else 7.36
            marked = t in (4, 6, 7)
            if op:
                box(ax, x, y - 2.7, width - 0.34, 5.4, TEAL if marked else PALE)
                text(
                    ax,
                    x + (width - 0.34) / 2,
                    y,
                    op,
                    WHITE if marked else INK,
                    marked,
                    "center",
                    7.85,
                )
            else:
                line(ax, x + 0.4, y, x + width - 0.8, y, GRID)
            x += width
    save(fig, 7)


def scaling():
    """Compare the two outputs with the same functions and external consumer."""
    df = read("scaling_cells", "repair/scaling/results")
    check(len(df) == 18 and df.failures.eq(0).all(), "check missing settings")
    tab = df.set_index(["family", "amount", "mode"])
    check(tab.index.is_unique, "repeated setting")
    rows = [("empty", 0)] + [
        (kind, n) for n in (16, 128, 1024, 4096) for kind in ("ordinary", "named")
    ]
    styles = {
        "named": (TEAL, "s", "Explicit"),
        "ordinary": (BLUE, "o", "Ordinary"),
        "empty": (FADE, "D", "Base"),
    }
    fig, ax = canvas(85)
    text(ax, 0.4, 81.8, "Dependency", INK, True, sz=8.6)
    text(ax, 38.6, 81.8, "Symbols at link", INK, True, "center", 8.55)
    text(ax, 86.3, 81.8, "Compiler instructions saved", INK, True, "center", 8.1)
    for a, b in ((0.4, 22.7), (24.7, 52.55), (54.8, 118.4)):
        line(ax, a, 79.13, b, 79.13, c=FADE)
    for x, k in [
        (0.5, "Names"),
        (20, "Extra"),
        (31.2, "Visited"),
        (45.3, "Reused"),
        (70.35, "Exe. (millions)"),
        (104, "Obj. (thousands)"),
    ]:
        text(ax, x, 75.75, k, FADE, True, "left" if x == 0.5 else "center", 7.86)

    def centre(i):
        return 69.8 - 5.65 * i

    for i, (kind, n) in enumerate(rows):
        colour, _, name = styles[kind]
        a = tab.loc[kind, n, "link"]
        check(a.compared and a.after == max(a.before_export, a.before_link), "trace")
        y = centre(i)
        if i in [1, 2, 5, 6]:
            box(ax, 0.2, y - 2.825, 118.55, 5.65, PALE)
        text(ax, 0.43, y, name, colour, kind == "named", sz=7.93)
        if i % 2 == 1 or not i:
            text(ax, 23.8, y - (2.83 if i else 0), f"{n:,}", INK, False, "right", 7.93)
        for x, v in [(36.7, a.after), (50.2, a.shared)]:
            text(ax, x, y, f"{int(v):,}", INK, False, "right", 7.93)
    for mode, left, right in [("link", 55.2, 85.8), ("obj", 90.6, 117)]:
        part = df[df["mode"] == mode]
        qmin = min(0, part.low.min() / 1e3)
        qmax = max(0, part.high.max() / 1e3)
        desired = max(0.01, (qmax - qmin) / 3.45)
        unit = 10 ** np.floor(np.log10(desired))
        step = next(m * unit for m in (1, 2, 2.5, 5, 10) if m * unit >= desired)
        lo = np.floor(qmin / step)
        hi = np.ceil(qmax / step)
        if lo == hi:
            lo, hi = -1, 1

        def where(value, x0=left, x1=right, base=lo, top=hi, unit=step):
            return x0 + (value / unit - base) * (x1 - x0) / (top - base)

        for tick in np.arange(lo, hi + 1):
            x = where(tick * step)
            line(ax, x, 22.0, x, 72.4, c=GRID if tick else GREY, lw=0.7)
            text(
                ax,
                x,
                18.4,
                f"{tick * step / (1000 if mode == 'link' else 1):g}".replace("-", "−"),
                FADE,
                False,
                "center",
                7.7,
            )
        for i, (kind, n) in enumerate(rows):
            c, m, _ = styles[kind]
            row = tab.loc[kind, n, mode]
            y = centre(i)
            a, b, x = [where(t / 1000) for t in (row.low, row.high, row.saved)]
            line(ax, a, y, b, y, c, 1.14, zorder=3)
            for z in (a, b):
                line(ax, z, y - 0.65, z, y + 0.65, c, 0.65, zorder=3)
            ax.plot(
                x,
                y,
                marker=m,
                mew=0.82,
                ms=4.8 if m == "o" else 4.2,
                mec=c,
                mfc=WHITE if m == "o" else c,
                lw=0,
                zorder=4,
            )
    line(ax, 0.3, 14.7, 118.4, 14.7)
    text(
        ax,
        0.5,
        10.6,
        "Same consumer. Each added function uses the C calling convention.",
        FADE,
        False,
        sz=8,
    )
    text(
        ax,
        0.5,
        5.4,
        "Positive values favor the shared scan. Horizontal scales differ by output.",
        INK,
        True,
        sz=7.95,
    )
    save(fig, 22)


def native():
    """Changes in instructions and two native clocks on the same probes."""
    items = [
        ("hello_debug", "Debug"),
        ("hello_opt", "Optimized"),
        ("unused", "Unused"),
        ("derive_doc", "Docs"),
        ("path8", "Path 8"),
        ("path4", "Path 4"),
        ("path1", "Path 1"),
    ]
    originals = "repair/results"
    costs = read("five_inputs", "repair/liveness/results").query(
        "version=='joint' and mode=='link' and baseline=='whole'"
    )
    joint = dict(zip(costs.input, costs.delta_pct, strict=True))
    runs = read("runs", originals).query("version=='whole' and input in ['path4','path1']")
    for r in (
        read("paired", "repair/liveness/results")
        .query("version=='joint' and input in ['path4','path1']")
        .itertuples()
    ):
        old = runs[runs.input == r.input]
        check(len(old) == 3 and old.status.eq(0).all(), "missing path profile")
        joint[r.input] = 100 * (r.mid / old.instructions.median() - 1)
    later = read("fusion_probes", "repair/fusion/results").query(
        "label=='fuse' and mode=='link' and previous=='joint'"
    )
    scan = dict(zip(later.input, later.step_bp / 100, strict=True))
    check(
        set(joint) == {k for k, _ in items} == set(scan) | {"path4"} and "path4" not in scan,
        "probe series",
    )
    fig, bg = canvas(138)

    def panel(top, part, title, path, action, base, cost, colour):
        df = read("paired", path)
        primary = df[df.contrast.isin([action, "xw"])]
        groups = read("groups", path)
        detail = groups[groups.contrast.isin([action, "xw"])]
        check(
            primary.pairs.eq(96).all() and detail.pairs.eq(24).all(), "failed process, review chart"
        )
        tab = read("roles", path)
        times = tab[(tab.role == base) & (tab.metric == "elapsed")].set_index("task")
        check(set(times.index) == set(joint), "different probes")
        big = max(detail.median_pct.abs().max(), primary.median_pct.abs().max())
        bound = next(
            x
            for x in (0.2, 0.5, 1, 2, 3, 4, 5, 6, 8, 10, 15, 20, 25, 30, 40, 50, 60, 80, 100)
            if x >= big * 1.04
        )
        paired = primary.set_index(["metric", "task", "contrast"])
        check(len(primary) == 28 and paired.index.is_unique and len(detail) == 112, "timing records")
        label(bg, 0.5, top, part, title)
        for x, s in (
            (0.5, "Input"),
            (23.4, "Work"),
            (38.7, "Base (ms)"),
            (64.3, "Elapsed (%)"),
            (101, "CPU (%)"),
        ):
            text(bg, x, top - 5.5, s, INK, True, "left" if x == 0.5 else "center", 7.9)
        line(bg, 0.4, top - 8, 118.5, top - 8)
        for i, (task, word) in enumerate(items):
            y = top - 12.15 - 6.55 * i
            text(bg, 0.55, y, word, sz=7.93)
            if task not in cost:
                val = "–"
            elif abs(cost[task]) < 0.005:
                val = "0.00%"
            else:
                val = f"{cost[task]:+.2f}%".replace("-", "−")
            text(bg, 29.6, y, val, INK, False, "right", 7.85)
            text(bg, 44.4, y, f"{times.loc[task, 'median_ms']:.2f}", FADE, False, "right", 7.9)
        for metric, center in (("elapsed", 64.3), ("cpu", 101)):
            scale = 15.1 / bound
            for k in (-1, 0, 1):
                x = center + 15.1 * k
                line(bg, x, top - 54.45, x, top - 8.5, FADE if k == 0 else GRID, lw=0.67)
                text(
                    bg,
                    x,
                    top - 57.3,
                    "0" if k == 0 else f"{bound * k:+g}".replace("-", "−"),
                    FADE,
                    False,
                    "center",
                    7.85,
                )
            for j, (task, _) in enumerate(items):
                for code, offset, color in ((action, 1.22, colour), ("xw", -1.22, FADE)):
                    row = paired.loc[metric, task, code]
                    y = top - 12.15 - 6.55 * j + offset
                    a, b = (center + scale * c for c in (row.minimum_group, row.maximum_group))
                    line(bg, a, y, b, y, color, 0.98)
                    for v in (a, b):
                        line(bg, v, y - 0.62, v, y + 0.62, color, 0.65)
                    bg.plot(
                        center + scale * row.median_pct,
                        y,
                        marker="o" if code == action else "D",
                        ms=4.15 if code == action else 3.33,
                        mfc=color if code == action else WHITE,
                        mec=color,
                        mew=0.8,
                        zorder=4,
                    )
        line(bg, 0.5, top - 54.9, 45.8, top - 54.9)

    panel(
        134.6,
        "a",
        "Joint relative to the whole merge (W)",
        "repair/native/results",
        "jw",
        "w",
        joint,
        BLUE,
    )
    panel(
        71.4, "b", "Fuse relative to Joint", "repair/native/followup/results", "fj", "j", scan, TEAL
    )
    line(bg, 0.5, 9.9, 118.5, 9.9)
    for x, s, c, m in (
        (2.4, "Joint", BLUE, "o"),
        (20, "Fuse", TEAL, "o"),
        (37, "Two copies of W", FADE, "D"),
    ):
        bg.plot(
            x,
            5.1,
            marker=m,
            ms=4.5 if m == "o" else 3.5,
            mfc=c if m == "o" else WHITE,
            mec=c,
            mew=0.85,
        )
        text(bg, x + 3.4, 5.1, s, FADE, sz=7.95)
    line(bg, 72, 5.1, 78, 5.1, INK, 0.92)
    for x in (72, 78):
        line(bg, x, 4.4, x, 5.8, INK, 0.65)
    text(bg, 80, 5.1, "Range of group medians", FADE, sz=7.95)
    save(fig, 23)


def substitutions():
    """The same recommendation compared against each rival across four backgrounds."""
    fig, ax = canvas(101)
    text(ax, 0.6, 97.5, "Original alert", INK, True, sz=8.6)
    text(ax, 70, 97.5, "Alternative removal", INK, True, "center", 8.4)
    text(ax, 111.2, 97.5, "Saving", INK, True, "center", 8.4)
    line(ax, 0.5, 95, 38.5, 95, c=INK)
    line(ax, 40, 95, 100.1, 95, c=INK)
    line(ax, 103.2, 95, 118.5, 95, c=INK)
    text(ax, 0.55, 92, "Key", FADE, True, sz=7.9)
    text(ax, 8.5, 92, "Benchmark", FADE, True, sz=7.9)
    text(ax, 35.1, 92, "PR", FADE, True, "center", 7.9)
    text(ax, 111.2, 92, "% of W", FADE, True, "center", 7.9)
    columns = dict(zip("ABCD", (47.1, 62.4, 77.7, 93), strict=True))
    for c, x in columns.items():
        text(ax, x, 92, c, FADE, True, "center", 8)

    def mark(x, y, status, separate):
        colour, symbol = {"win": (BLUE, "o"), "loss": (RUST, "s"), "tie": (FADE, "_")}[status]
        ax.plot(
            x,
            y,
            marker=symbol,
            ms=6,
            mfc=colour if separate else WHITE,
            mec=colour,
            mew=0.88,
            color=colour,
            lw=0,
            clip_on=False,
        )

    y = 86.8
    for event, folder, count in [(162859, "powerset", 11), (164224, "controls/164224", 2)]:
        ranks = read("removal_ranks", folder + "/results", keep_default_na=False)
        costs = read("removal_checks", folder + "/results", keep_default_na=False)
        primary = costs.query("base == 'original' and method == 'observed' and bp == 20").set_index(
            "cell"
        )
        opp = read("substitutions", folder + "/results", keep_default_na=False)
        matched = ranks[ranks.match != ""].sort_values(["match", "cell"])
        check(len(matched) == count and primary.index.is_unique, "unexpected match count")
        box(ax, 0.5, y - 2.15, 118, 4.3, "#E7EDF1")
        text(
            ax, 1.25, y, f"#{event}    {count} of {len(ranks)} alerts have a match", BLUE, True, sz=8
        )
        y -= 4.88
        for row in matched.to_dict("records"):
            c = row["match"]
            cost = row["saving_" + c]
            text(ax, 6.7, y, str(row["cell"]), FADE, False, "right", 7.95)
            text(ax, 8.55, y, row["benchmark"].split("-3.2.1")[0], INK, sz=7.95)
            text(ax, 35.05, y, c, INK, True, "center", 8.2)
            wins = 0
            for j, x in columns.items():
                if j == c:
                    box(ax, x - 6.82, y - 1.92, 13.64, 3.84, PALE)
                    continue
                i1, i2 = sorted((j, c))
                obs = opp[(opp.cell == row["cell"]) & (opp.i == i1) & (opp.j == i2)].sort_values(
                    "position"
                )
                check(obs.position.tolist() == [0, 1, 2, 3], "missing alternatives")
                for t in obs.itertuples():
                    val = "win" if t.winner == c else "tie" if t.winner == "=" else "loss"
                    mark(x + 3.34 * (t.position - 1.5), y, val, t.separated != "?")
                    wins += val == "win"
            check(wins == int(row["match_wins"]), "inconsistent display")
            hit = c in primary.loc[row["cell"], "qualifies"]
            colour = TEAL if hit else RUST if cost <= -20 else INK
            if hit:
                box(ax, 103.2, y - 1.91, 15.3, 3.82, LT)
            val = f"{cost / 100:+.3f}".replace("-", "−") if abs(cost) >= 0.05 else "0.000"
            text(ax, 117.7, y, val, colour, hit, "right", 7.9)
            y -= 4.71
        y -= 0.48
    check(13.3 < y < 16, "compare layout")
    line(ax, 0.6, 15.4, 118.4, 15.4)
    for x, kind, name, sep in [
        (2.3, "win", "Match wins", True),
        (31.6, "loss", "Other wins", True),
        (60, "tie", "Tie", False),
        (74, "win", "Overlapping ranges", False),
    ]:
        mark(x, 11.4, kind, sep)
        if not sep and kind != "tie":
            mark(x + 3.25, 11.4, "loss", False)
            x += 3.25
        text(ax, x + 2.65, 11.4, name, INK, False, sz=7.9)
    text(ax, 0.55, 5.7, "Other changes present, from left to right", FADE, True, sz=7.85)
    for x, s in zip([64.1, 78.5, 94.8, 111.6], ["None", "Earlier", "Later", "Both"], strict=True):
        box(ax, x - 6.6, 3.6, 13.2, 4.1, PALE)
        text(ax, x, 5.7, s, INK, False, "center", 7.75)
    save(fig, 25)


def provenance():
    """Same alerts, two ways to obtain a local compiler."""
    fig, ax = canvas(139.5)
    data_path = "replication/bridge/results"
    panels = [(162859, "powerset"), (164224, "controls/164224"), (166613, "controls/166613")]
    effects = {n: read(f"{n}-effects", data_path) for n, _ in panels}
    modes = ["service", "ci", "build"]
    shifts = {"service": 0.0, "ci": 0.69, "build": -0.69}
    colours = {"service": FADE, "ci": BLUE, "build": RUST}

    def point(x, y, mode):
        style = {"service": "|", "ci": "o", "build": "s"}[mode]
        size = {"service": 8.4, "ci": 4.1, "build": 3.85}[mode]
        ax.plot(
            x,
            y,
            marker=style,
            ms=size,
            mew=1 if mode == "service" else 0.6,
            mfc=colours[mode] if mode != "build" else WHITE,
            mec=colours[mode],
            lw=0,
            zorder=4,
        )

    def where(bp):
        check(-245 <= bp <= 245, "adjust display")
        return 60.8 + np.arcsinh(bp / 25) * 7.49

    text(ax, 1, 135.9, "Rollup vs. parent  (%)", INK, True, sz=8.55)
    for x, mode, name in [
        (39.1, "service", "Service"),
        (59.6, "ci", "CI package"),
        (88, "build", "Local build"),
    ]:
        point(x, 135.9, mode)
        text(ax, x + 2.7, 135.9, name, colours[mode], True, sz=8.1)
    text(ax, 101.8, 130, "Matched additions", INK, True, "center", 8)
    text(ax, 0.5, 125.3, "Key", FADE, True, sz=7.9)
    text(ax, 9.5, 125.3, "Benchmark", FADE, True, sz=7.9)
    for x, mode, abbr in zip([91.3, 102.5, 113.2], modes, ["Svc", "CI", "Build"], strict=True):
        text(ax, x, 125.3, abbr, colours[mode], True, "center", 7.75)
    for tick in [-200, -50, 0, 50, 200]:
        text(
            ax,
            where(tick),
            125.3,
            ("0" if not tick else f"{tick / 100:+g}").replace("-", "−"),
            FADE,
            False,
            "center",
            7.9,
        )
    for x, y in [(0.4, 36.5), (38.3, 83.5), (85.5, 118.6)]:
        line(ax, x, 127.6, y, 127.6, c=FADE)
    text(ax, 0.5, 130, "Original alert", INK, True, sz=8)
    text(ax, 61.1, 130, "Change in instructions  (%)", INK, True, "center", 8)
    y = 120.35
    for n, folder in panels:
        menu = read("menu", folder)
        keys = menu[menu.group != "protect"].sort_values("cell")
        d = effects[n]
        check(len(d) == 5 * len(keys) and d.aligned.all(), "mismatched command")
        box(ax, 0.35, y - 2.08, 118.3, 4.16, "#E6EDF1")
        text(ax, 1.25, y, f"#{n}    {len(keys)} alerts", BLUE, True, sz=8)
        y -= 4.65
        for ix, item in enumerate(keys.itertuples()):
            k = item.cell
            if ix % 2 == 1:
                box(ax, 0.35, y - 2.25, 118.3, 4.5, PALE)
            text(ax, 6.78, y, str(k), FADE, False, "right", 7.85)
            name = (
                item.benchmark.split("-3.2.1")[0]
                .split("-0.2.172")[0]
                .replace("unicode-normalization-0.1.24", "unicode-norm.")
            )
            text(ax, 9.5, y, name, INK, sz=7.85)
            for tick in [-200, -50, 0, 50, 200]:
                line(
                    ax,
                    where(tick),
                    y - 2.25,
                    where(tick),
                    y + 2.25,
                    c=GREY if not tick else GRID,
                    lw=0.77 if not tick else 0.52,
                )
            rows = d[d.cell == k].set_index("role").to_dict("index")
            for x, mode in zip([91.3, 102.5, 113.2], modes, strict=True):
                r = rows["w"]
                yc = y + shifts[mode]
                ctr = where(r[mode + "_mid_bp"])
                if mode != "service":
                    line(
                        ax,
                        where(r[mode + "_low_bp"]),
                        yc,
                        where(r[mode + "_high_bp"]),
                        yc,
                        c=colours[mode],
                        lw=0.98,
                        zorder=3,
                    )
                point(ctr, yc, mode)
                letters = "".join(i.upper() for i in "abcd" if rows[i][mode + "_cutoff"])
                text(
                    ax,
                    x,
                    y,
                    letters or "–",
                    colours[mode] if letters else GREY,
                    bool(letters),
                    "center",
                    7.6,
                )
            y -= 4.51
        y -= 0.5
    check(4.3 < y < 6.5, "row height")
    line(ax, 0.35, 5.7, 118.65, 5.7)
    text(
        ax,
        0.55,
        2.58,
        "Bars span the local repeats. A dash indicates no match at the service cutoff.",
        FADE,
        sz=7.85,
    )
    save(fig, 26)


def chains():
    """The same reexport optimization on either side of an incremental edit."""
    loc = "repair/reexports/results"
    named = read("trace_areas", loc).query("version=='together'").set_index(["cell", "area"])
    parts = (
        read("trace_files", loc)
        .query("version=='together' and subset=='all'")
        .set_index(["cell", "image"])
    )
    changes = (
        read("trace_states", loc).query("version=='together' and subset=='all'").set_index("image")
    )
    active = (
        read("cache_states", loc)
        .query("version=='together' and subset=='all'")
        .set_index(["setting", "image"])
    )

    def form(value):
        return (f"{value:+,.0f}" if value else "0").replace("-", "−")

    fig, bg = canvas(119)
    label(bg, 0.5, 115.5, "a", "The same edit on two incremental checks of Hello")
    for p, head in ((0.5, "Change from W"), (55, "Unchanged"), (83, "Print edit"), (112, "Gap")):
        text(bg, p, 109.2, head, INK, True, "left" if p < 1 else "right", 8.3)
    line(bg, 0.5, 106, 115, 106)
    rows = [
        ("Resolver labels", named, "resolver"),
        ("Other named labels", named, "other"),
        ("No function name", named, "unknown"),
        ("Total", named, "total"),
        ("Compiler driver", parts, "driver"),
        ("C library", parts, "libc"),
        ("Other objects", None, None),
        ("Total", parts, "all"),
    ]

    def pair(df, field):
        return [int(df.loc[cell, field].change) for cell in (185, 184)]

    for i, (name, df, field) in enumerate(rows):
        y = 101.5 - i * 6.75 - (4.1 if i >= 4 else 0)
        if i == 4:
            line(bg, 0.5, y + 5.24, 115, y + 5.24)
        if df is None:
            a, b = [
                int(
                    parts.loc[cell, "all"].change
                    - parts.loc[cell, "libc"].change
                    - parts.loc[cell, "driver"].change
                )
                for cell in (185, 184)
            ]
        else:
            a, b = pair(df, field)
        total = i % 4 == 3
        if i in (2, 5):
            box(bg, 0.15, y - 3.07, 114.8, 6.14, LT)
        text(bg, 0.8, y, name, INK, total, sz=7.93)
        for x, v in ((55, a), (83, b), (112, b - a)):
            text(bg, x, y, form(v), INK if not v else (TEAL if v < 0 else RUST), total, "right", 8.05)
    label(bg, 0.45, 41.2, "b", "Effect of the thread cache on the gap")
    for x, t in ((0.65, "Cache"), (92.5, "Process"), (115.5, "C library")):
        text(bg, x, 34.9, t, INK, True, "left" if x < 2 else "right", 7.95)
    states = [
        (
            i,
            changes.loc["all"] if i is None else active.loc[i, "all"],
            changes.loc["libc"] if i is None else active.loc[i, "libc"],
        )
        for i in (None, 7, 0)
    ]
    lim = max(abs(x) for _, t, c in states for x in (t.high, c.high, t.low, c.low))
    step = next(
        x
        for x in (
            20000,
            40000,
            50000,
            60000,
            80000,
            100000,
            150000,
            200000,
            300000,
            400000,
            600000,
            1000000,
            2000000,
        )
        if x * 2 > lim * 1.05
    )
    lo = min(x for _, t, c in states for x in (t.low, c.low))
    start = -2 if lo <= -step else (-1 if lo <= 0 else 0)

    def locx(x):
        return 21 + 49 * (x / step - start) / (2 - start)

    for i in range(start, 3):
        x = locx(step * i)
        line(bg, x, 8, x, 32, FADE if i == 0 else GRID)
        text(bg, x, 4.4, form(step * i / 1000), FADE, False, "center", 7.9)
    text(bg, 45, 35, "Gap in thousands of instructions", FADE, False, "center", 7.7)
    for i, (k, net, cpart) in enumerate(states):
        y = 27.8 - 8 * i
        text(bg, 0.7, y, "Unset" if k is None else str(k), sz=8.1)
        for r, dy, c, marker, x in ((net, 1.45, INK, "o", 92.5), (cpart, -1.45, TEAL, "s", 115.5)):
            xx = locx(r.change)
            line(bg, locx(r.low), y + dy, locx(r.high), y + dy, c, lw=1)
            bg.plot(xx, y + dy, marker=marker, ms=4.4, mfc=c, mec=c)
            text(bg, x, y, form(r.change), c, False, "right", 8.13)
    bg.plot(75, 34.9, marker="o", ms=4.5, mfc=INK, mec=INK)
    bg.plot(98, 34.9, marker="s", ms=4.5, mfc=TEAL, mec=TEAL)
    save(fig, 27)


def site_costs():
    """Separate time-ordered mechanism checks and earlier repair costs on the same keys."""
    fig, ax = canvas(122)
    late = "repair/sites/results"
    early = "repair/sites/early/results"
    diag = read("checks", late).set_index("cell")
    later = read("effects", late).pivot(index="cell", columns="effect", values="bp")
    early_table = read("early_effects", early)
    earlier = early_table.query("cap_bp == 20 and mode == 'median'").set_index("cell")
    check(
        len(diag) == len(later) == 13 and len(earlier) == 58 and earlier.index.is_unique, "key sets"
    )
    check(
        set(later.index) & set(earlier.index) == set(diag.index[diag.benchmark != "include-blob"]),
        "correspondence",
    )
    text(ax, 0.6, 118.6, "a", TEAL, True, sz=9.2)
    text(
        ax,
        5.2,
        118.6,
        "How the compiler records a field read and stores its ordered list",
        INK,
        True,
        sz=8.45,
    )
    # The frames and arrow show how a single reader and several readers are stored.
    for j, (case, record, snapshot) in enumerate(
        [
            ("One reader", "Definition ID", "One inline ID"),
            ("Several readers", "Set of IDs", "IDs in stable order"),
        ]
    ):
        y = 111.6 - 6.5 * j
        text(ax, 0.7, y, case, FADE, True, sz=8.05)
        box(ax, 27, y - 2.75, 43.6, 5.5, PALE)
        text(ax, 48.8, y, record, INK, False, "center", 8.1)
        ax.annotate(
            "",
            xy=(77.6, y),
            xytext=(70.8, y),
            arrowprops=dict(arrowstyle="->", color=FADE, mutation_scale=9, lw=0.84),
        )
        box(ax, 77.7, y - 2.75, 40.6, 5.5, LT)
        text(ax, 98, y, snapshot, INK, False, "center", 8.1)
    text(ax, 0.6, 96.5, "b", TEAL, True, sz=9)
    text(ax, 5.2, 96.5, "#166613", INK, True, sz=8.5)
    text(ax, 20.5, 96.5, "Entries", FADE, True, "left", 8.35)
    text(ax, 61.7, 96.5, "Saving (%)", INK, True, "center", 8.5)
    text(ax, 89, 96.5, "c", TEAL, True, sz=9)
    text(ax, 93, 96.5, "#165760", INK, True, sz=8.5)
    line(ax, 0.5, 93.9, 37.1, 93.9, INK)
    line(ax, 38.6, 93.9, 85.2, 93.9, INK)
    line(ax, 88.6, 93.9, 118.5, 93.9, INK)
    for x, h in [
        (0.6, "Key"),
        (10.1, "Run"),
        (25.7, "One"),
        (36.7, "More"),
        (53.2, "Collect"),
        (69.1, "Store"),
        (84.6, "Both"),
        (102.2, "Fuse"),
        (117.9, "+ Both"),
    ]:
        text(ax, x, 90.5, h, FADE, True, "left" if x < 16 else "right", 7.9)
    y = 85.4
    for name, caption in [
        ("issue-58319", "issue-58319"),
        ("unused-warnings", "unused-warnings"),
        ("include-blob", "include-blob   ·   later controls"),
    ]:
        table = diag[diag.benchmark == name].sort_index()
        box(ax, 0.5, y - 2.25, 118, 4.45, "#E6EDF1")
        text(ax, 1.1, y, caption, BLUE, True, sz=8.15)
        if name == "issue-58319":
            text(ax, 117.9, y, "Over parent (%)", BLUE, True, "right", 7.85)
        y -= 5.1
        for k, row in table.iterrows():
            mode = row.profile[0].upper() + "/" + row.scenario[0].upper()
            text(ax, 0.6, y, str(k), FADE, False, sz=7.9)
            text(ax, 10.2, y, mode, FADE, False, sz=7.85)
            for x, v in zip((25.7, 36.7), (row.single, row.multiple), strict=True):
                text(ax, x, y, str(v) if row.snapshots else "–", INK, False, "right", 7.95)
            for j, kind in enumerate(("collect", "store", "inline")):
                x = 38.6 + 15.8 * j
                val = later.loc[k, kind]
                key = val >= 20
                neg = val <= -20
                color = TEAL if key else RUST if neg else INK
                box(ax, x, y - 2.24, 14.98, 4.48, LT if key else "#FBE8DE" if neg else PALE)
                text(
                    ax,
                    x + 14.38,
                    y,
                    f"{val / 100:+.3f}".replace("-", "−"),
                    color,
                    key or neg,
                    "right",
                    7.85,
                )
            if k in earlier.index:
                base = earlier.loc[k]
                check(
                    (base.benchmark, base.profile, base.scenario)
                    == (row.benchmark, row.profile, row.scenario),
                    "changed key",
                )
                for j, step in enumerate(("fuse", "inline")):
                    x = 88.6 + 15.5 * j
                    loss = base[step + "_fail"]
                    box(ax, x, y - 2.24, 14.55, 4.48, "#FBE8DE" if loss else PALE)
                    text(
                        ax,
                        x + 13.8,
                        y,
                        f"{base[step + '_bp'] / 100:+.3f}".replace("-", "−"),
                        RUST if loss else INK,
                        bool(loss),
                        "right",
                        7.85,
                    )
            else:
                text(ax, 103.3, y, "–", FADE, False, "center", 8.15)
            y -= 4.98
        y -= 0.43
    line(ax, 0.5, 4.95, 118.5, 4.95)
    text(ax, 0.6, 2.43, "C   Check", FADE, True, sz=7.8)
    text(ax, 20, 2.43, "D   Debug", FADE, True, sz=7.8)
    text(ax, 39, 2.43, "O   Optimized", FADE, True, sz=7.8)
    text(ax, 63, 2.43, "F   Full", FADE, True, sz=7.8)
    text(ax, 78, 2.43, "I   Incremental, first build", FADE, True, sz=7.8)
    save(fig, 24)


def main():
    functions = [
        design,
        selection,
        coverage,
        sensitivity,
        histories,
        replication,
        input_cost,
        displays,
        reversal,
        later_scan,
        requirements,
        removals,
        shared_walk,
        references,
        budgets,
        review,
        reuse_figure,
        partitioning,
        mechanisms,
        parser_edits,
        repair_grid,
        scaling,
        native,
        site_costs,
        substitutions,
        provenance,
        chains,
    ]
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--only", type=int, nargs="+", choices=range(1, len(functions) + 1))
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    global PAPER
    if args.output:
        PAPER = args.output
    PAPER.mkdir(parents=True, exist_ok=True)
    for i, f in enumerate(functions, 1):
        if not args.only or i in args.only:
            f()


if __name__ == "__main__":
    main()
