"""Vector graphics rendered exclusively from de-identified measurements."""

from __future__ import annotations

import gzip
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

ROOT = Path(__file__).resolve().parents[1] / "results"
INK = "#142e47"
TEAL = "#007866"
AMBER = "#be5317"
BLUE = "#5783a7"
GRID = "#dce3e8"
PALE = "#d8e0e5"


def read(name):
    return json.loads((ROOT / (name + ".json")).read_text())


def case_study(out):
    with gzip.open(ROOT / "factorial/factorial.jsonl.gz", "rt") as f:
        case = next(row for row in map(json.loads, f) if row["seed"] == 2249282514080669)
    assert case["choices"]["total"] == 1 and case["choices"]["adaptive"] == 3
    assert case["retained"]["total"] and case["retained"]["adaptive"]
    values = np.asarray([b["elapsed"] for b in case["holdout"]]) / 1e6
    caps = np.asarray(case["alarm"]["limits"]) / 1e6
    fig, (left, right) = plt.subplots(1, 2, figsize=(3.49, 1.54), sharey=True)
    fig.subplots_adjust(left=0.195, right=0.966, bottom=0.235, top=0.753, wspace=0.16)
    for ax, series, cap, title, xticks in [
        (left, values.sum(2), caps.sum(), "Whole job (ms)", [0, 5, 10, 15, 20]),
        (right, values[:, :, 1], caps[1], "Worker B (ms)", [0, 1, 2, 3, 4]),
    ]:
        ax.set_ylim(3.52, -0.55)
        ax.set_title(title, pad=3, fontsize=8.1, color=INK)
        ax.axvline(cap, color=AMBER, lw=1.0, ls="--", zorder=1)
        ax.set_xticks(xticks, [f"{x:g}" for x in xticks])
        ax.set_xlim(-0.05 * xticks[-1], max(xticks[-1] * 1.04, series.max() * 1.08))
        ax.set_yticks(range(4), ["None", "A", "B", "A + B"])
        ax.grid(axis="y", color=GRID, lw=0.5, zorder=0)
        for i, row in enumerate(series.T):
            y = i + np.linspace(-0.19, 0.19, len(row))
            ax.scatter(row, y, c=BLUE, s=7, alpha=0.74, edgecolors="none", zorder=2)
            ax.scatter(
                np.median(row), i, c=INK, s=19, marker="D", edgecolors="white", lw=0.4, zorder=4
            )
        ax.spines["left"].set_visible(False)
        ax.tick_params(axis="y", pad=3, length=0)
    fig.legend(
        handles=[
            Line2D([], [], linestyle="", marker="o", color=BLUE, markersize=3, label="Trial"),
            Line2D([], [], linestyle="", marker="D", color=INK, markersize=3, label="Median"),
            Line2D([], [], linestyle="--", color=AMBER, lw=1, label="Health limit"),
        ],
        loc="upper center",
        bbox_to_anchor=(0.52, 1.03),
        ncol=3,
        handlelength=1.45,
        columnspacing=1.1,
    )
    save(fig, out, "release")


def duration(out):
    labels = ["1", "2–5", "6–15", "16+"]
    src = read("paired")["duration"]
    raw = read("study")["amtrace"]["duration"]
    keys = ("one", "2-5", "6-15", "16+")
    fig, ax = plt.subplots(figsize=(3.49, 1.45))
    fig.subplots_adjust(left=0.305, right=0.955, top=0.812, bottom=0.268)
    ax.axvline(0, color=INK, lw=0.65)
    ax.xaxis.grid(True, lw=0.45, color=GRID)
    ax.set_axisbelow(True)
    for i, k in enumerate(keys):
        d = src[k]
        a, b = np.asarray(d["ci95"]) * 100
        m = d["delta"] * 100
        color = AMBER if m < 0 else TEAL
        ax.plot([a, b], [i, i], "-|", markersize=4, lw=0.9, color=color)
        ax.scatter([m], [i], s=17, c=color, zorder=3)
        pos = b + 1.7 if m > 0 else b + 1.55
        ax.text(pos, i, f"{m:+.1f}", va="center", ha="left", fontsize=7.1, color=INK)
    ax.set_yticks(range(4), [f"{s}   ({raw[k]['n']:,})" for s, k in zip(labels, keys)])
    ax.set_xticks([-20, -10, 0, 10, 20, 30], ["−20", "−10", "0", "10", "20", "30"])
    ax.set_xlim(-20, 36)
    ax.set_ylim(3.5, -0.55)
    ax.set_title("Difference in yield (percentage points)", pad=4, fontsize=8)
    fig.text(0.016, 0.86, "Bins (events)", fontsize=7.1, color=INK)
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    save(fig, out, "duration")


def applications(out):
    raw = read("rcaeval")
    shift = read("shift")
    systems = ("ob", "ss", "tt")
    groups = [
        ("Peer", raw, "peer"),
        ("Relative", shift["source-0.1"], "relative"),
        ("Envelope", shift["source-0.1"], "envelope"),
        ("Local env.", shift["local-0.1"], "envelope"),
    ]
    fig, ax = plt.subplots(figsize=(3.49, 2.58))
    fig.subplots_adjust(left=0.29, right=0.952, top=0.832, bottom=0.127)
    colors = [TEAL, INK, AMBER, PALE]
    labels = ["Right", "Wrong", "Early", "Late / missed"]
    y = []
    names = []
    for j, s in enumerate(systems):
        ax.text(
            -0.394,
            1.5 + 5 * j,
            s.upper(),
            ha="center",
            va="center",
            fontweight="bold",
            color=INK,
            fontsize=7.1,
        )
        for i, (label, d, k) in enumerate(groups):
            t = d["system"][s][k]
            vals = np.array(
                [
                    t["yield1"],
                    t["detected"] / t["n"] - t["yield1"],
                    t["early"] / t["n"],
                    t["late_or_missed"] / t["n"],
                ]
            )
            assert np.isclose(vals.sum(), 1) and min(vals) > -1e-10
            loc = 5 * j + i
            y.append(loc)
            names.append(label)
            l = 0
            for col, v in zip(colors, vals):
                ax.barh(loc, v, left=l, height=0.77, color=col, linewidth=0)
                l += v
            if vals[0] > 0.13:
                ax.text(
                    vals[0] / 2,
                    loc,
                    f"{vals[0] * 100:.0f}",
                    ha="center",
                    va="center",
                    color="white",
                    fontsize=6.4,
                )
    ax.set_yticks(y, names)
    ax.set_xticks([0, 0.25, 0.5, 0.75, 1], ["0", "25", "50", "75", "100%"])
    ax.set_xlim(0, 1)
    ax.set_ylim(13.7, -0.75)
    ax.tick_params(axis="y", length=0, pad=3)
    ax.spines["left"].set_visible(False)
    fig.legend(
        handles=[Patch(color=c, label=l) for c, l in zip(colors, labels)],
        loc="upper center",
        ncol=4,
        columnspacing=0.92,
        handlelength=1.05,
        handletextpad=0.38,
        bbox_to_anchor=(0.5, 0.995),
    )
    save(fig, out, "applications")


def save(fig, out, name):
    fig.savefig(out / (name + ".pdf"), metadata={"Creator": "Matplotlib", "Author": None})
    plt.close(fig)


def make(out: Path):
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 7.3,
            "pdf.fonttype": 42,
            "text.color": INK,
            "axes.edgecolor": BLUE,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "xtick.color": INK,
            "ytick.color": INK,
            "xtick.major.size": 2.5,
            "axes.linewidth": 0.55,
            "xtick.major.width": 0.6,
            "legend.frameon": False,
            "legend.fontsize": 7.1,
        }
    )
    case_study(out)
    duration(out)
    applications(out)


if __name__ == "__main__":
    target = Path(__file__).resolve().parent / "build"
    target.mkdir(exist_ok=True)
    make(target)
