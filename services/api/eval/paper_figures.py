"""Single-column (3.5 in) versions of the three report figures, 300 dpi, 7-8 pt text.

    python services/api/eval/paper_figures.py

Reads results/{v1_fresh,v2_fresh,v3_fresh}/metrics.json, results/ela_checkpoints.csv
and results/runs.csv (tag v3_fresh). Writes results/paper/fig{1,2,3}_*.png.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyse import aggregate, auc, prepare  # noqa: E402

RESULTS = Path(__file__).resolve().parent / "results"
OUT = RESULTS / "paper"
PRIMARY = "Specimen-adjusted, flag-for-review (<0.70)  [PRIMARY]"
V3_WEIGHTS = {"pdf_metadata": 0.525, "image_forensics": 0.10, "ocr_nlp": 0.375}
INK, MUTED, GRID, ACCENT = "#0b0b0b", "#52514e", "#e4e3dc", "#eb6834"
WIDTH = 3.5

plt.rcParams.update({"font.size": 7, "axes.titlesize": 7, "axes.labelsize": 7, "xtick.labelsize": 6.5,
                     "ytick.labelsize": 6.5, "legend.fontsize": 6.5, "font.family": "DejaVu Sans"})


def style(ax, grid_axis: str = "y") -> None:
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(MUTED)
        ax.spines[side].set_linewidth(0.6)
    ax.tick_params(colors=MUTED, width=0.6, length=2.5)
    ax.grid(axis=grid_axis, color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)


def fig_versions() -> None:
    versions = [("v1", "v1_fresh", "#b9b8b1"), ("v2", "v2_fresh", "#2a78d6"), ("v3 (final)", "v3_fresh", "#1baf7a")]
    keys = ["accuracy", "precision", "recall", "fpr"]
    labels = ["Accuracy", "Precision", "Recall", "FPR"]
    m = {f: json.loads((RESULTS / f / "metrics.json").read_text())[PRIMARY] for _, f, _ in versions}
    fig, ax = plt.subplots(figsize=(WIDTH, 2.0), dpi=300)
    x = np.arange(len(keys))
    w = 0.26
    for i, (name, f, colour) in enumerate(versions):
        vals = [m[f][k] for k in keys]
        xs = x + (i - 1) * w
        ax.bar(xs, vals, w * 0.92, color=colour, label=name)
        for xi, v in zip(xs, vals, strict=True):
            ax.text(xi, v + 0.015, f"{100 * v:.0f}", ha="center", fontsize=5.5, color=INK)
    ax.axhline(0.75, color=ACCENT, linestyle="--", linewidth=0.9)
    ax.text(-0.42, 0.77, "75% accuracy target", fontsize=5.5, color=INK, ha="left")
    ax.set_xticks(x, labels)
    ax.set_ylim(0, 1.0)
    ax.set_yticks([0, 0.25, 0.5, 0.75, 1.0], ["0%", "25%", "50%", "75%", "100%"])
    style(ax)
    ax.legend(frameon=False, loc="lower left", bbox_to_anchor=(0, 1.0), ncol=3, handlelength=1.2, columnspacing=1.2)
    fig.tight_layout(pad=0.3)
    fig.savefig(OUT / "fig1_versions.png")
    plt.close(fig)


def fig_ela_models() -> None:
    rows = pd.read_csv(RESULTS / "ela_checkpoints.csv")
    rows = rows[(rows["status"] == "ok") & (rows["format"] != "pdf_native")]
    names = {
        "CASIA2 only": "CASIA2\nonly",
        "CASIA2 + 600 synthetic (current)": "CASIA2 +\n600 synth.\n(v1, v2)",
        "CASIA2 + 4000 synthetic": "CASIA2 +\n4000 synth.",
        "DocTamper patches (sliding window)": "DocTamper\npatches\n(v3)",
    }
    rng = np.random.default_rng(0)
    values, lows, highs = [], [], []
    for key in names:
        sub = rows[rows["checkpoint"] == key]
        y, risk = (sub["label"] == "tampered").to_numpy().astype(int), 1 - sub["score"].to_numpy()
        values.append(auc(y, risk))
        boot = []
        for _ in range(2000):
            idx = rng.integers(0, len(y), len(y))
            if y[idx].min() != y[idx].max():
                boot.append(auc(y[idx], risk[idx]))
        lows.append(np.percentile(boot, 2.5))
        highs.append(np.percentile(boot, 97.5))
    fig, ax = plt.subplots(figsize=(WIDTH, 2.0), dpi=300)
    x = np.arange(len(names))
    colours = ["#b9b8b1"] * 3 + ["#1baf7a"]
    ax.bar(x, values, 0.6, color=colours)
    ax.errorbar(x, values, yerr=[np.subtract(values, lows), np.subtract(highs, values)], fmt="none",
                ecolor=MUTED, elinewidth=0.7, capsize=2)
    for xi, v in zip(x, values, strict=True):
        ax.text(xi, 0.03, f"{v:.2f}", ha="center", fontsize=6, color=INK)
    ax.axhline(0.5, color=ACCENT, linestyle="--", linewidth=0.9)
    ax.text(-0.45, 0.52, "chance", fontsize=5.5, color=INK)
    ax.set_xticks(x, list(names.values()), fontsize=6)
    ax.set_ylim(0, 1.0)
    ax.set_ylabel("AUC (95% bootstrap CI)")
    style(ax)
    fig.tight_layout(pad=0.3)
    fig.savefig(OUT / "fig2_ela_models.png")
    plt.close(fig)


def fig_detection() -> None:
    runs = pd.read_csv(RESULTS / "runs.csv", keep_default_na=False, na_values=[""])
    d = prepare(runs[runs["tag"] == "v3_fresh"].drop_duplicates("file", keep="last"), adjusted=True)
    d["s"] = d.apply(lambda r: aggregate(r, V3_WEIGHTS), axis=1)
    flagged = d["s"] < 0.70
    genuine_rate = float(flagged[d["y"] == 0].mean())
    t = d[d["y"] == 1].assign(f=flagged[d["y"] == 1])
    groups = [
        ("PDF re-saved in online editor", t["method"] == "pdf_edit_online"),
        ("Future date (PDF)", t["method"] == "pdf_future_date"),
        ("Future date (image)", t["method"] == "img_future_date"),
        ("Institution swap (image)", t["method"] == "img_institution_swap"),
        ("Institution swap (PDF)", t["method"] == "pdf_institution_swap"),
        ("Incremental PDF edit", t["method"] == "pdf_edit_incremental"),
        ("Copy-move (image)", t["method"] == "img_copy_move"),
        ("Paint-over (image)", t["method"] == "img_paint_over"),
        ("Paint-over (scan)", t["method"].str.startswith("scan_paint_over")),
        ("Hand-made, all levels", t["made_by"] == "hand"),
    ]
    labels = [g[0] for g in groups]
    vals = [float(t.loc[mask, "f"].mean()) for _, mask in groups]
    counts = [(int(t.loc[mask, "f"].sum()), int(mask.sum())) for _, mask in groups]
    fig, ax = plt.subplots(figsize=(WIDTH, 2.6), dpi=300)
    y = np.arange(len(labels))
    colours = ["#2a78d6"] * 9 + ["#eb6834"]
    ax.barh(y, vals, 0.62, color=colours)
    for yi, (k, n) in zip(y, counts, strict=True):
        ax.text(1.03, yi, f"{k}/{n}", va="center", fontsize=6, color=INK)
    ax.axvline(genuine_rate, color=MUTED, linestyle="--", linewidth=0.8)
    ax.text(genuine_rate + 0.02, len(labels) - 0.35, f"genuine flagged ({100 * genuine_rate:.0f}%)",
            fontsize=5.5, color=INK, va="bottom")
    ax.set_yticks(y, labels)
    ax.invert_yaxis()
    ax.set_xlim(0, 1.15)
    ax.set_xticks([0, 0.25, 0.5, 0.75, 1.0], ["0%", "25%", "50%", "75%", "100%"])
    ax.spines["bottom"].set_bounds(0, 1)
    ax.set_xlabel("Tampered files flagged for review (v3)")
    style(ax, grid_axis="x")
    fig.tight_layout(pad=0.3)
    fig.savefig(OUT / "fig3_detection.png")
    plt.close(fig)


def fig_scores() -> None:
    """Genuine vs tampered score spread per v3 module and for the final score (strip + median)."""
    runs = pd.read_csv(RESULTS / "runs.csv", keep_default_na=False, na_values=[""])
    d = prepare(runs[runs["tag"] == "v3_fresh"].drop_duplicates("file", keep="last"), adjusted=True)
    d["final_s"] = d.apply(lambda r: aggregate(r, V3_WEIGHTS), axis=1)
    keys = [("pdf_metadata_s", "PDF\nmetadata"), ("image_forensics_s", "ELA +\nCNN"),
            ("ocr_nlp_s", "OCR +\nNLP"), ("final_s", "Final\nscore")]
    colours = {0: "#2a78d6", 1: "#eb6834"}
    rng = np.random.default_rng(0)
    fig, ax = plt.subplots(figsize=(WIDTH, 2.2), dpi=300)
    for i, (col, _) in enumerate(keys):
        for j, label in enumerate((0, 1)):
            vals = d.loc[(d["y"] == label) & ~d[col].isna(), col].to_numpy()
            x = i + (j - 0.5) * 0.38
            ax.scatter(x + rng.uniform(-0.1, 0.1, len(vals)), vals, s=4, color=colours[label], alpha=0.7,
                       linewidths=0, label=("Genuine", "Tampered")[label] if i == 0 else None)
            if len(vals):
                ax.hlines(np.median(vals), x - 0.15, x + 0.15, color=INK, linewidth=1.2)
    ax.axhline(0.70, color=MUTED, linestyle=":", linewidth=0.8)
    ax.text(-0.57, 0.715, "0.70", fontsize=5.5, color=MUTED, va="bottom")
    ax.set_xticks(range(len(keys)), [k[1] for k in keys])
    ax.set_xlim(-0.6, 3.6)
    ax.set_ylim(-0.03, 1.05)
    ax.set_ylabel("Authenticity score")
    style(ax)
    ax.legend(frameon=False, loc="lower left", bbox_to_anchor=(0, 1.0), ncol=2, markerscale=2, handletextpad=0.2)
    fig.tight_layout(pad=0.3)
    fig.savefig(OUT / "fig4_score_distributions.png")
    plt.close(fig)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    fig_versions()
    fig_ela_models()
    fig_detection()
    fig_scores()
    print(f"wrote {OUT}")
