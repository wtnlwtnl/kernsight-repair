#!/usr/bin/env python3
"""Draw the concise KS-AERCA module architecture figure.

PNG and SVG are exported from the same Matplotlib figure, so the raster image
and vector image have identical content and layout.
"""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib-ks-aerca")

import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, Polygon, Rectangle


ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "figures"
PNG_PATH = OUT_DIR / "KS-AERCA_architecture.png"
SVG_PATH = OUT_DIR / "KS-AERCA_architecture.svg"


INK = "#27313F"
GRAY = "#667085"
LINE = "#6B7280"
RED = "#E11D2E"
BLUE = "#1E88E5"
GREEN = "#079455"
ORANGE = "#F97316"
PURPLE = "#7C3AED"
CYAN = "#00A6D6"
PALE_BLUE = "#EFF7FF"
PALE_GREEN = "#ECFDF3"
PALE_ORANGE = "#FFF7ED"
PALE_PURPLE = "#F5F3FF"
PALE_RED = "#FFF1F3"


def rounded(ax, x, y, w, h, fc="white", ec=LINE, lw=1.4, dash=False, r=0.18):
    patch = FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle=f"round,pad=0.02,rounding_size={r}",
        linewidth=lw,
        edgecolor=ec,
        facecolor=fc,
        linestyle=(0, (2, 2)) if dash else "-",
    )
    ax.add_patch(patch)
    return patch


def arrow(ax, start, end, color=RED, lw=2.2, dashed=True, rad=0.0, scale=14):
    arr = FancyArrowPatch(
        start,
        end,
        arrowstyle="-|>",
        mutation_scale=scale,
        linewidth=lw,
        linestyle=(0, (5, 4)) if dashed else "-",
        color=color,
        connectionstyle=f"arc3,rad={rad}",
    )
    ax.add_patch(arr)


def poly_arrow(ax, points, color=RED, lw=2.2, dashed=True):
    for start, end in zip(points[:-2], points[1:-1]):
        ax.plot(
            [start[0], end[0]],
            [start[1], end[1]],
            color=color,
            linewidth=lw,
            linestyle=(0, (5, 4)) if dashed else "-",
        )
    arrow(ax, points[-2], points[-1], color=color, lw=lw, dashed=dashed)


def title(ax, x, y, text, size=14):
    ax.text(
        x,
        y,
        text,
        ha="center",
        va="center",
        fontsize=size,
        fontweight="bold",
        color=INK,
        family="DejaVu Serif",
    )


def subtitle(ax, x, y, text, size=9.5, color=GRAY):
    ax.text(x, y, text, ha="center", va="center", fontsize=size, color=color, family="DejaVu Serif")


def badge(ax, x, y, n, color=INK):
    c = Circle((x, y), 0.8, facecolor=color, edgecolor="white", linewidth=1.2)
    ax.add_patch(c)
    ax.text(x, y, str(n), ha="center", va="center", fontsize=11, color="white", fontweight="bold")


def icon_file(ax, x, y, s=1.0, color=BLUE):
    ax.add_patch(Rectangle((x - 1.1 * s, y - 1.25 * s), 2.0 * s, 2.55 * s, fc="white", ec=INK, lw=1.2))
    ax.add_patch(
        Polygon(
            [(x + 0.32 * s, y + 1.3 * s), (x + 0.9 * s, y + 0.72 * s), (x + 0.32 * s, y + 0.72 * s)],
            fc="#E5E7EB",
            ec=INK,
            lw=1.0,
        )
    )
    for i in range(3):
        ax.plot([x - 0.65 * s, x + 0.45 * s], [y + (0.35 - i * 0.55) * s] * 2, color=color, lw=1.5)


def icon_rank(ax, x, y, s=1.0, color=BLUE):
    for i, h in enumerate([0.8, 1.45, 2.05]):
        ax.add_patch(
            Rectangle(
                (x - 1.25 * s + i * 0.85 * s, y - 1.1 * s),
                0.5 * s,
                h * s,
                fc=color,
                ec=INK,
                lw=0.7,
                alpha=0.8,
            )
        )
    ax.plot([x - 1.4 * s, x + 1.5 * s], [y - 1.1 * s, y - 1.1 * s], color=INK, lw=1)


def icon_filter(ax, x, y, s=1.0, color=BLUE):
    ax.add_patch(
        Polygon(
            [
                (x - 1.5 * s, y + 1.2 * s),
                (x + 1.5 * s, y + 1.2 * s),
                (x + 0.45 * s, y),
                (x + 0.45 * s, y - 1.25 * s),
                (x - 0.45 * s, y - 1.6 * s),
                (x - 0.45 * s, y),
            ],
            fc="white",
            ec=INK,
            lw=1.3,
        )
    )
    for dx in [-0.65, 0, 0.65]:
        ax.add_patch(Circle((x + dx * s, y + 1.8 * s), 0.18 * s, fc=color, ec=color))


def icon_timeseries(ax, x, y, s=1.0, color=GREEN):
    ax.plot([x - 1.45 * s, x + 1.45 * s], [y - 0.95 * s, y - 0.95 * s], color=INK, lw=1.1)
    ax.plot([x - 1.45 * s, x - 1.45 * s], [y - 0.95 * s, y + 1.15 * s], color=INK, lw=1.1)
    pts = [
        (x - 1.3 * s, y - 0.55 * s),
        (x - 0.75 * s, y + 0.05 * s),
        (x - 0.2 * s, y - 0.2 * s),
        (x + 0.35 * s, y + 0.85 * s),
        (x + 1.2 * s, y + 0.15 * s),
    ]
    ax.plot([p[0] for p in pts], [p[1] for p in pts], color=color, lw=2.0)
    for px, py in pts:
        ax.add_patch(Circle((px, py), 0.13 * s, fc=color, ec=color))


def icon_window(ax, x, y, s=1.0, color=ORANGE):
    ax.plot([x - 1.5 * s, x + 1.5 * s], [y, y], color=INK, lw=1.3)
    ax.add_patch(Rectangle((x - 1.25 * s, y - 0.75 * s), 1.1 * s, 1.5 * s, fc=PALE_GREEN, ec=GREEN, lw=1.1))
    ax.add_patch(Rectangle((x + 0.15 * s, y - 0.75 * s), 1.1 * s, 1.5 * s, fc=PALE_RED, ec=RED, lw=1.1))
    ax.plot([x, x], [y - 1.05 * s, y + 1.05 * s], color=color, lw=2.0)


def icon_clean(ax, x, y, s=1.0, color=CYAN):
    rounded(ax, x - 1.35 * s, y - 1.0 * s, 2.7 * s, 2.0 * s, fc="white", ec=INK, lw=1.2, r=0.22)
    for i, yy in enumerate([0.45, 0.0, -0.45]):
        ax.plot([x - 0.85 * s, x + 0.85 * s], [y + yy * s, y + yy * s], color=color, lw=1.5)
        ax.add_patch(Circle((x + (-0.35 + i * 0.35) * s, y + yy * s), 0.16 * s, fc="white", ec=INK, lw=1.0))


def icon_evidence(ax, x, y, s=1.0, color=RED):
    labels = [("R", -0.9, 0.55, RED), ("D", 0.9, 0.55, ORANGE), ("U", -0.9, -0.55, GREEN), ("E", 0.9, -0.55, PURPLE)]
    for label, dx, dy, fc in labels:
        ax.add_patch(Circle((x + dx * s, y + dy * s), 0.45 * s, fc=fc, ec="white", lw=1.0))
        ax.text(x + dx * s, y + dy * s, label, ha="center", va="center", fontsize=8.5, color="white", fontweight="bold")
    ax.plot([x - 0.45 * s, x + 0.45 * s], [y, y], color=INK, lw=1.1)
    ax.plot([x, x], [y - 0.32 * s, y + 0.32 * s], color=INK, lw=1.1)
    ax.add_patch(Circle((x, y), 0.28 * s, fc=color, ec=INK, lw=1.0))


def icon_shield(ax, x, y, s=1.0, color=GREEN):
    pts = [
        (x, y + 1.45 * s),
        (x + 1.25 * s, y + 0.9 * s),
        (x + 1.05 * s, y - 0.65 * s),
        (x, y - 1.55 * s),
        (x - 1.05 * s, y - 0.65 * s),
        (x - 1.25 * s, y + 0.9 * s),
    ]
    ax.add_patch(Polygon(pts, fc="white", ec=INK, lw=1.3))
    ax.plot([x - 0.55 * s, x - 0.1 * s, x + 0.65 * s], [y - 0.05 * s, y - 0.55 * s, y + 0.45 * s], color=color, lw=2.4)


def icon_package(ax, x, y, s=1.0, color=GREEN):
    ax.add_patch(Rectangle((x - 1.25 * s, y - 1.1 * s), 2.5 * s, 2.2 * s, fc="white", ec=INK, lw=1.2))
    ax.plot([x - 1.25 * s, x, x + 1.25 * s], [y + 1.1 * s, y + 0.35 * s, y + 1.1 * s], color=INK, lw=1.1)
    ax.plot([x, x], [y + 0.35 * s, y - 1.1 * s], color=INK, lw=1.1)
    ax.add_patch(Circle((x + 0.8 * s, y - 0.55 * s), 0.25 * s, fc=color, ec=color))


def input_card(ax, x, y, title_text, caption, icon_fn, fc, color):
    rounded(ax, x, y, 20, 6.5, fc=fc, ec=LINE, lw=1.2, r=0.45)
    icon_fn(ax, x + 3.0, y + 3.25, s=0.95, color=color)
    ax.text(x + 6.2, y + 4.2, title_text, ha="left", va="center", fontsize=12, fontweight="bold", color=INK, family="DejaVu Serif")
    ax.text(x + 6.2, y + 2.45, caption, ha="left", va="center", fontsize=9.5, color=GRAY, family="DejaVu Serif")


def step_box(ax, x, y, w, h, n, title_text, caption, icon_fn, accent=BLUE, fc="white"):
    rounded(ax, x, y, w, h, fc=fc, ec=LINE, lw=1.25, r=0.45)
    badge(ax, x + 1.55, y + h - 1.55, n)
    title(ax, x + w / 2 + 0.9, y + h - 1.75, title_text, size=11.4)
    icon_fn(ax, x + w / 2, y + h / 2 + 0.1, s=1.05, color=accent)
    subtitle(ax, x + w / 2, y + 1.25, caption, size=8.7)


def draw():
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    fig, ax = plt.subplots(figsize=(20, 8.6))
    fig.patch.set_facecolor("white")
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 52)
    ax.axis("off")

    title(ax, 50, 49.4, "KS-AERCA: Module 3 Causal Review Architecture", size=20)

    # Two large dotted panels, matching the reference layout.
    rounded(ax, 1.5, 4.2, 25.2, 42.8, fc="white", ec=LINE, lw=1.3, dash=True, r=0.35)
    rounded(ax, 28.8, 4.2, 69.7, 42.8, fc="white", ec=LINE, lw=1.3, dash=True, r=0.35)
    title(ax, 14.1, 44.8, "Module 3 Input", size=15)
    title(ax, 63.8, 44.8, "KS-AERCA Framework", size=15)

    input_card(ax, 3.1, 37.0, "PyRCA TopK", "root metric candidates", icon_rank, PALE_BLUE, BLUE)
    input_card(ax, 3.1, 29.0, "Unified Events", "node + time windows", icon_file, PALE_ORANGE, ORANGE)
    input_card(ax, 3.1, 21.0, "AMTrace Metrics", "1-min metric series", icon_timeseries, PALE_GREEN, GREEN)
    input_card(ax, 3.1, 13.0, "Guarded Policy", "val-selected config", icon_shield, PALE_PURPLE, PURPLE)

    # Main review pipeline.
    step_box(ax, 31.0, 32.2, 13.2, 9.7, 1, "Event Filter", "hgb test incidents", icon_filter, BLUE)
    step_box(ax, 47.0, 32.2, 13.2, 9.7, 2, "Candidate Gate", "PyRCA Top5 only", icon_rank, BLUE, PALE_BLUE)
    step_box(ax, 63.0, 32.2, 13.2, 9.7, 3, "Window Split", "normal vs abnormal", icon_window, ORANGE, PALE_ORANGE)
    step_box(ax, 79.0, 32.2, 13.2, 9.7, 4, "Signal Clean", "no label fields", icon_clean, CYAN)

    step_box(ax, 39.0, 15.2, 14.2, 10.1, 5, "AERCA Scores", "residual + causal cues", icon_evidence, RED, PALE_RED)
    step_box(ax, 58.2, 15.2, 14.2, 10.1, 6, "Blend Guard", "PyRCA prior + Top2", icon_shield, GREEN, PALE_GREEN)
    step_box(ax, 77.4, 15.2, 15.4, 10.1, 7, "Final TopK", "guarded rerank", icon_package, GREEN)

    # Clear red dashed main flow.
    arrow(ax, (26.7, 40.2), (31.0, 37.0))
    arrow(ax, (44.2, 37.0), (47.0, 37.0))
    arrow(ax, (60.2, 37.0), (63.0, 37.0))
    arrow(ax, (76.2, 37.0), (79.0, 37.0))
    poly_arrow(ax, [(92.2, 37.0), (95.0, 37.0), (95.0, 28.2), (46.1, 28.2), (46.1, 25.3)])
    arrow(ax, (53.2, 20.3), (58.2, 20.3))
    arrow(ax, (72.4, 20.3), (77.4, 20.3))

    # Auxiliary evidence/policy routes.
    poly_arrow(ax, [(26.7, 32.2), (29.4, 32.2), (29.4, 30.4), (69.6, 30.4), (69.6, 32.2)], color=ORANGE, lw=1.8, dashed=True)
    ax.text(50.0, 31.1, "event time bounds", ha="center", fontsize=9.0, color=ORANGE, fontweight="bold", family="DejaVu Serif")
    poly_arrow(ax, [(26.7, 24.2), (29.5, 24.2), (29.5, 27.1), (46.1, 27.1), (46.1, 25.3)], color=GREEN, lw=1.8, dashed=True)
    ax.text(39.5, 27.8, "metric subset", ha="center", fontsize=9.0, color=GREEN, fontweight="bold", family="DejaVu Serif")
    poly_arrow(ax, [(26.7, 16.5), (29.0, 16.5), (29.0, 11.7), (65.3, 11.7), (65.3, 15.2)], color=PURPLE, lw=1.8, dashed=True)
    ax.text(49.0, 12.5, "preserve Top2 / protect Top1", ha="center", fontsize=9.0, color=PURPLE, fontweight="bold", family="DejaVu Serif")

    # Output block in the lower-right corner.
    rounded(ax, 76.4, 5.9, 20.2, 7.3, fc="white", ec=GREEN, lw=1.3, r=0.45)
    ax.add_patch(Circle((78.4, 11.0), 0.9, fc=GREEN, ec=GREEN))
    ax.text(78.4, 11.0, "OK", ha="center", va="center", fontsize=8.5, color="white", fontweight="bold")
    title(ax, 86.7, 11.1, "Module 3 Output", size=13.5)
    subtitle(ax, 86.7, 8.9, "root_metric_topk_final.csv", size=9.2, color=INK)
    subtitle(ax, 86.7, 7.3, "Hit@1 0.7635 | Top3/5 unchanged", size=8.7, color=GREEN)
    arrow(ax, (85.1, 15.2), (85.1, 13.2), color=RED, lw=2.0, dashed=True)

    # Compact component-weight visual.
    ax.text(42.9, 10.0, "AERCA weights", ha="center", fontsize=9.5, color=INK, fontweight="bold", family="DejaVu Serif")
    chips = [("R", "45%", RED), ("D", "25%", ORANGE), ("U", "20%", GREEN), ("E", "10%", PURPLE)]
    for i, (label, weight, color) in enumerate(chips):
        cx = 36.8 + i * 3.0
        ax.add_patch(Circle((cx, 8.0), 0.78, fc=color, ec="white", lw=1.0))
        ax.text(cx, 8.0, label, ha="center", va="center", fontsize=9, color="white", fontweight="bold")
        ax.text(cx, 6.75, weight, ha="center", va="center", fontsize=8.1, color=GRAY, family="DejaVu Serif")

    ax.text(
        31.0,
        5.7,
        "Project adaptation: residual review + PyRCA prior + guarded rerank",
        ha="left",
        va="center",
        fontsize=9.4,
        color=GRAY,
        family="DejaVu Serif",
    )

    fig.savefig(PNG_PATH, dpi=220, bbox_inches="tight", pad_inches=0.18)
    fig.savefig(SVG_PATH, format="svg", bbox_inches="tight", pad_inches=0.18)
    plt.close(fig)


if __name__ == "__main__":
    draw()
    print(PNG_PATH)
    print(SVG_PATH)
