"""Figures for the ELA checkpoint comparison (reads results/ela_checkpoints.csv).

    python services/api/eval/plot_ela.py

Writes eval/results/ela_checkpoints_auc.png   AUC per checkpoint with 95% bootstrap CI
       eval/results/ela_checkpoints_scores.png genuine vs tampered score spread, two checkpoints
"""

from __future__ import annotations

import csv
import random
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

RESULTS = Path(__file__).resolve().parent / "results"
GREY, BLUE, ORANGE = "#b9b8b1", "#2a78d6", "#eb6834"
CHECKPOINTS = [
    ("CASIA2 only", "CASIA2\nonly"),
    ("CASIA2 + 600 synthetic (current)", "CASIA2 + 600\nsynthetic\n(production)"),
    ("CASIA2 + 4000 synthetic", "CASIA2 + 4000\nsynthetic"),
    ("DocTamper patches (sliding window)", "DocTamper\npatches"),
]
SCOPES = [("Images + scans (n=69)", lambda f: f != "pdf_native"), ("All files (n=107)", lambda f: True)]


def auc(pairs):
    pos = [1 - s for y, s in pairs if y == 1]
    neg = [1 - s for y, s in pairs if y == 0]
    return sum((p > n) + 0.5 * (p == n) for p in pos for n in neg) / (len(pos) * len(neg))


def bootstrap(pairs, n=2000):
    rng = random.Random(0)
    vals = []
    for _ in range(n):
        sample = [rng.choice(pairs) for _ in pairs]
        if len({y for y, _ in sample}) == 2:
            vals.append(auc(sample))
    vals.sort()
    return vals[int(0.025 * len(vals))], vals[int(0.975 * len(vals))]


def style(ax):
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.tick_params(colors="#52514e", labelsize=8)
    ax.grid(axis="y", color="#e4e3dc", linewidth=0.8)
    ax.set_axisbelow(True)


def main() -> None:
    rows = [r for r in csv.DictReader((RESULTS / "ela_checkpoints.csv").open(encoding="utf-8")) if r["status"] == "ok"]

    def pairs(name, keep):
        return [(int(r["label"] == "tampered"), float(r["score"])) for r in rows if r["checkpoint"] == name and keep(r["format"])]

    fig, ax = plt.subplots(figsize=(7.2, 3.6), dpi=200)
    x = np.arange(len(CHECKPOINTS))
    for k, ((scope, keep), colour) in enumerate(zip(SCOPES, (BLUE, GREY), strict=True)):
        vals, lo, hi = [], [], []
        for name, _ in CHECKPOINTS:
            p = pairs(name, keep)
            a, (l, h) = auc(p), bootstrap(p)
            vals.append(a), lo.append(a - l), hi.append(h - a)
        offset = (k - 0.5) * 0.38
        ax.bar(x + offset, vals, 0.36, color=colour, label=scope, yerr=[lo, hi], error_kw={"elinewidth": 0.9, "capsize": 2, "ecolor": "#52514e"})
        for xi, v in zip(x, vals, strict=True):
            ax.text(xi + offset, 0.02, f"{v:.2f}", ha="center", fontsize=7, color="white" if colour == BLUE else "#0b0b0b")
    ax.axhline(0.5, color=ORANGE, linestyle="--", linewidth=1.2)
    ax.text(-0.5, 0.51, "chance (0.5)", fontsize=7, ha="left", color="#0b0b0b")
    ax.set_xticks(x, [label for _, label in CHECKPOINTS])
    ax.set_ylim(0, 1)
    ax.set_ylabel("AUC (bars: 95% bootstrap CI)", fontsize=8, color="#52514e")
    ax.legend(frameon=False, fontsize=8, loc="upper left", ncol=2)
    style(ax)
    fig.tight_layout()
    fig.savefig(RESULTS / "ela_checkpoints_auc.png")

    keep = SCOPES[0][1]
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.4), dpi=200, sharey=True)
    for ax, (name, label) in zip(axes, [CHECKPOINTS[1], CHECKPOINTS[3]], strict=True):
        p = pairs(name, keep)
        data = [[s for y, s in p if y == 0], [s for y, s in p if y == 1]]
        box = ax.boxplot(data, widths=0.5, patch_artist=True, medianprops={"color": "#0b0b0b"}, showfliers=False)
        for patch, colour in zip(box["boxes"], (GREY, BLUE), strict=True):
            patch.set_facecolor(colour)
        for i, d in enumerate(data, start=1):
            ax.scatter(np.random.default_rng(1).normal(i, 0.05, len(d)), d, s=6, color="#52514e", alpha=0.5, zorder=3)
        ax.axhline(0.7, color=ORANGE, linestyle="--", linewidth=1.2)
        ax.set_xticks([1, 2], ["genuine", "tampered"])
        ax.set_title(label.replace("\n", " "), fontsize=8, color="#0b0b0b")
        style(ax)
    axes[0].set_ylabel("ELA authenticity score (1 = clean)", fontsize=8, color="#52514e")
    axes[1].text(2.45, 0.715, "0.70 flag line", fontsize=7, ha="right", color="#0b0b0b")
    fig.tight_layout()
    fig.savefig(RESULTS / "ela_checkpoints_scores.png")
    print("wrote", RESULTS / "ela_checkpoints_auc.png", "and", RESULTS / "ela_checkpoints_scores.png")


if __name__ == "__main__":
    main()
