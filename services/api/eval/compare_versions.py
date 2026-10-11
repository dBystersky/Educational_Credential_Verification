"""v1 vs v2 vs v3 on the same fresh test set -> results/versions.md + versions.png.

Run after analyse.py has written results/v1_fresh, v2_fresh and v3_fresh:

    python services/api/eval/compare_versions.py
"""

import json
import math
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

RESULTS = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent / "results"
VERSIONS = [
    ("v1 (as built)", "v1_fresh", "#b9b8b1"),
    ("v2 (refined)", "v2_fresh", "#2a78d6"),
    ("v3 (v2 + DocTamper ELA)", "v3_fresh", "#1baf7a"),
]
PRIMARY = "Specimen-adjusted, flag-for-review (<0.70)  [PRIMARY]"
STRICT = "Specimen-adjusted, flag-as-forged (<0.50)"
ROWS = [("Accuracy", "accuracy"), ("Balanced accuracy", "balanced_accuracy"), ("Precision", "precision"),
        ("Recall (tampered flagged)", "recall"), ("False positive rate (genuine flagged)", "fpr")]

present = [(name, folder, colour) for name, folder, colour in VERSIONS if (RESULTS / folder / "metrics.json").exists()]
metrics = {folder: json.loads((RESULTS / folder / "metrics.json").read_text()) for _, folder, _ in present}


def pct(x):
    return "-" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{100 * x:.1f}%"


def ci(p):
    return "-" if p[0] is None or math.isnan(p[0]) else f"{100 * p[0]:.0f}-{100 * p[1]:.0f}%"


names = [n for n, _, _ in present]
md = ["# System versions on the same fresh test set (seed 3031, 116 files)\n",
      "- v1: as built - weights 35/40/25, ELA (CASIA2 + 600 synthetic, whole page at 224 px) on every file.",
      "- v2: ELA skipped on native PDFs; weights 52.5/10/37.5; mark-vs-grade rule; Gemini temperature 0 + seed.",
      "- v3: v2 with the ELA checkpoint swapped for one trained on DocTamper document patches (sliding window).\n"]
for title, key in (("Primary rule: flag for review (< 0.70)", PRIMARY), ("Strict rule: flag as forged (< 0.50)", STRICT)):
    md += [f"\n## {title}\n", "| Metric | " + " | ".join(names) + " |", "|---" * (len(names) + 1) + "|"]
    for label, k in ROWS:
        md.append(f"| {label} | " + " | ".join(pct(metrics[f][key][k]) for _, f, _ in present) + " |")
    md.append("| Accuracy 95% CI | " + " | ".join(ci(metrics[f][key]["accuracy_ci"]) for _, f, _ in present) + " |")
    md.append("| AUC | " + " | ".join(f"{metrics[f][key]['auc']:.3f}" for _, f, _ in present) + " |")
    md.append("| Confusion (TP/FN/FP/TN) | " + " | ".join(
        "{tp}/{fn}/{fp}/{tn}".format(**metrics[f][key]) for _, f, _ in present) + " |")

md += ["\n## By format (primary rule): accuracy / FPR\n", "| Format | " + " | ".join(names) + " |", "|---" * (len(names) + 1) + "|"]
for fmt in ("image", "pdf_native", "pdf_scanned"):
    cells = []
    for _, f, _ in present:
        m = metrics[f].get(f"format:{fmt}")
        cells.append(f"{pct(m['accuracy'])} / {pct(m['fpr'])}" if m else "-")
    md.append(f"| {fmt} | " + " | ".join(cells) + " |")

md += ["\n## Individual modules (AUC, on the files each ran on)\n", "| Module | " + " | ".join(names) + " |", "|---" * (len(names) + 1) + "|"]
for mod in ("pdf_metadata", "image_forensics", "ocr_nlp"):
    md.append(f"| {mod} | " + " | ".join(f"{metrics[f][f'module:{mod}']['auc']:.2f}" for _, f, _ in present) + " |")
(RESULTS / "versions.md").write_text("\n".join(md) + "\n", encoding="utf-8")
print("\n".join(md))

labels = ["Accuracy", "Bal. accuracy", "Precision", "Recall", "FPR\n(lower is better)"]
keys = [k for _, k in ROWS]
fig, ax = plt.subplots(figsize=(6.6, 3.3), dpi=200)
x = np.arange(len(keys))
width = 0.8 / len(present)
for i, (name, folder, colour) in enumerate(present):
    vals = [metrics[folder][PRIMARY][k] for k in keys]
    offset = (i - (len(present) - 1) / 2) * width
    ax.bar(x + offset, vals, width * 0.92, color=colour, label=name)
    for xi, v in zip(x, vals, strict=True):
        ax.text(xi + offset, v + 0.015, f"{100 * v:.0f}", ha="center", fontsize=6.5, color="#0b0b0b")
ax.axhline(0.75, color="#eb6834", linestyle="--", linewidth=1.2)
ax.text(-0.45, 0.765, "75% accuracy target", fontsize=7, color="#0b0b0b", ha="left")
ax.set_xticks(x, labels, fontsize=8)
ax.set_ylim(0, 1.05)
ax.set_yticks([0, 0.25, 0.5, 0.75, 1.0], ["0%", "25%", "50%", "75%", "100%"])
for side in ("top", "right"):
    ax.spines[side].set_visible(False)
ax.tick_params(colors="#52514e", labelsize=8)
ax.grid(axis="y", color="#e4e3dc", linewidth=0.8)
ax.set_axisbelow(True)
ax.legend(frameon=False, fontsize=7.5, loc="lower left", bbox_to_anchor=(0, 1.0), ncol=len(present))
fig.tight_layout()
fig.savefig(RESULTS / "versions.png")
