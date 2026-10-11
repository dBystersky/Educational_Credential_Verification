"""Turns eval/results/runs.csv into the numbers, tables and figures for the report.

    python services/api/eval/analyse.py

Writes  eval/results/summary.md      every table, ready to paste / cite
        eval/results/metrics.json    the same numbers, machine-readable
        eval/results/figures/*.png   report figures

Decision rules were fixed BEFORE looking at results:
  * positive class = tampered.
  * primary rule  "flag for review": anything not verdict likely_authentic
    (aggregate < 0.70) is flagged - the tool is decision support, so a document
    it cannot clear goes to a human.
  * strict rule   "flag as forged": only verdict likely_forged (< 0.50).
  * threshold-free: ROC AUC on the authenticity score.
  * specimen-adjusted: every genuine file in the set is a published *specimen*,
    so the two OCR rules that exist to catch specimens/templates
    (NLP_SAMPLE_WATERMARK, NLP_PLACEHOLDER_TEXT) fire on all of them for reasons
    unrelated to tampering. Headline numbers recompute the OCR score without
    those two rules; the as-is numbers are reported alongside.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
FIGURES = RESULTS / "figures"

MODULES = ["pdf_metadata", "image_forensics", "ocr_nlp"]
NICE = {"pdf_metadata": "PDF metadata", "image_forensics": "ELA + CNN", "ocr_nlp": "OCR + NLP", "pipeline": "Full pipeline"}
DEFAULT_WEIGHTS = {"pdf_metadata": 0.35, "image_forensics": 0.40, "ocr_nlp": 0.25}
BAND_AUTHENTIC, BAND_FORGED = 0.70, 0.50

# Mirrors app/pipeline/ocr_nlp/score.py so the OCR score can be recomputed offline.
NLP_PENALTIES = {
    "NLP_DIPLOMA_MILL": 0.55, "NLP_SAMPLE_WATERMARK": 0.40, "NLP_PLACEHOLDER_TEXT": 0.40,
    "NLP_DURATION_IMPLAUSIBLE": 0.35, "NLP_MARK_GRADE_MISMATCH": 0.35, "NLP_FUTURE_YEAR": 0.25, "NLP_DATE_INCONSISTENT": 0.20,
    "NLP_INSTITUTION_UNMATCHED": 0.08, "NLP_MISSING_DEGREE": 0.10, "NLP_MISSING_DATE": 0.08,
    "NLP_MISSING_INSTITUTION": 0.10,
}
SPECIMEN_RULES = {"NLP_SAMPLE_WATERMARK", "NLP_PLACEHOLDER_TEXT"}

WEIGHT_PROFILES = {
    "Default (35/40/25)": DEFAULT_WEIGHTS,
    "Equal (33/33/33)": {m: 1 / 3 for m in MODULES},
    "Metadata-heavy (60/20/20)": {"pdf_metadata": 0.6, "image_forensics": 0.2, "ocr_nlp": 0.2},
    "Image-heavy (20/60/20)": {"pdf_metadata": 0.2, "image_forensics": 0.6, "ocr_nlp": 0.2},
    "Text-heavy (20/20/60)": {"pdf_metadata": 0.2, "image_forensics": 0.2, "ocr_nlp": 0.6},
}

# Reference categorical palette (dataviz skill), fixed order: one hue per entity.
COLOURS = {"pdf_metadata": "#2a78d6", "image_forensics": "#eb6834", "ocr_nlp": "#1baf7a", "pipeline": "#0b0b0b"}
CLASS_COLOURS = {"genuine": "#2a78d6", "tampered": "#eb6834"}
INK, MUTED, GRID = "#0b0b0b", "#52514e", "#e4e3dc"


# --------------------------------------------------------------------------- scoring


def nlp_score(findings: str, drop: set[str]) -> float:
    score = 1.0
    for item in filter(None, str(findings).split(";")):
        code, _, conf = item.partition("|")
        if code in drop or code not in NLP_PENALTIES:
            continue
        score -= NLP_PENALTIES[code] * (0.7 + 0.3 * float(conf or 0))
    return round(max(0.0, min(1.0, score)), 4)


def aggregate(row: pd.Series, weights: dict[str, float], modules=MODULES) -> float:
    """Same renormalised weighted mean as app/pipeline/aggregator.py."""
    parts = [(weights[m], row[f"{m}_s"]) for m in modules if not pd.isna(row[f"{m}_s"]) and weights[m] > 0]
    total = sum(w for w, _ in parts)
    return float("nan") if not parts or total <= 0 else sum(w * s for w, s in parts) / total


def prepare(df: pd.DataFrame, adjusted: bool) -> pd.DataFrame:
    df = df.copy()
    for m in MODULES:
        ok = df[f"{m}_status"] == "ok"
        df[f"{m}_s"] = pd.to_numeric(df[f"{m}_score"], errors="coerce").where(ok)
    if adjusted:
        ok = df["ocr_nlp_status"] == "ok"
        df["ocr_nlp_s"] = df["ocr_nlp_findings"].fillna("").map(lambda f: nlp_score(f, SPECIMEN_RULES)).where(ok)
    df["y"] = (df["label"] == "tampered").astype(int)
    return df


# --------------------------------------------------------------------------- metrics


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (max(0.0, centre - half), min(1.0, centre + half))


def auc(y: np.ndarray, risk: np.ndarray) -> float:
    """Probability a random tampered file scores riskier than a random genuine one (ties = 0.5)."""
    pos, neg = risk[y == 1], risk[y == 0]
    if len(pos) == 0 or len(neg) == 0:
        return float("nan")
    wins = sum((p > neg).sum() + 0.5 * (p == neg).sum() for p in pos)
    return wins / (len(pos) * len(neg))


def roc_points(y: np.ndarray, risk: np.ndarray) -> tuple[list[float], list[float]]:
    fpr, tpr = [0.0], [0.0]
    for t in sorted(set(risk), reverse=True):
        flagged = risk >= t
        tpr.append(((flagged) & (y == 1)).sum() / max(1, (y == 1).sum()))
        fpr.append(((flagged) & (y == 0)).sum() / max(1, (y == 0).sum()))
    fpr.append(1.0)
    tpr.append(1.0)
    return fpr, tpr


def evaluate(y: np.ndarray, score: np.ndarray, cut: float) -> dict:
    keep = ~np.isnan(score)
    y, score = y[keep], score[keep]
    flagged = score < cut
    tp = int(((flagged) & (y == 1)).sum())
    fp = int(((flagged) & (y == 0)).sum())
    tn = int(((~flagged) & (y == 0)).sum())
    fn = int(((~flagged) & (y == 1)).sum())
    n = tp + fp + tn + fn
    rec = tp / (tp + fn) if tp + fn else float("nan")
    spec = tn / (tn + fp) if tn + fp else float("nan")
    prec = tp / (tp + fp) if tp + fp else float("nan")
    return {
        "n": n, "tp": tp, "fp": fp, "tn": tn, "fn": fn,
        "accuracy": (tp + tn) / n if n else float("nan"),
        "accuracy_ci": wilson(tp + tn, n),
        "balanced_accuracy": (rec + spec) / 2 if n else float("nan"),
        "precision": prec,
        "recall": rec,
        "recall_ci": wilson(tp, tp + fn),
        "fpr": fp / (fp + tn) if fp + tn else float("nan"),
        "f1": 2 * prec * rec / (prec + rec) if prec and rec and not math.isnan(prec + rec) else float("nan"),
        "auc": auc(y, 1 - score),
    }


# --------------------------------------------------------------------------- formatting


def pct(x: float) -> str:
    return "-" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{100 * x:.1f}%"


def ci(pair) -> str:
    lo, hi = pair
    return "-" if math.isnan(lo) else f"{100 * lo:.0f}-{100 * hi:.0f}%"


def num(x: float, places: int = 3) -> str:
    return "-" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.{places}f}"


def table(headers: list[str], rows: list[list]) -> str:
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def metric_row(name: str, m: dict) -> list:
    return [name, m["n"], pct(m["accuracy"]), ci(m["accuracy_ci"]), pct(m["balanced_accuracy"]),
            pct(m["precision"]), pct(m["recall"]), pct(m["fpr"]), num(m["auc"])]


METRIC_HEADERS = ["Configuration", "n", "Accuracy", "95% CI", "Bal. acc.", "Precision", "Recall", "FPR", "AUC"]


# --------------------------------------------------------------------------- figures


def style(ax) -> None:
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(MUTED)
    ax.tick_params(colors=MUTED, labelsize=9)
    ax.yaxis.label.set_color(INK)
    ax.xaxis.label.set_color(INK)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def fig_confusion(m: dict, title: str, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(3.6, 3.2), dpi=200)
    grid = np.array([[m["tn"], m["fp"]], [m["fn"], m["tp"]]])
    ax.imshow(grid, cmap="Blues", vmin=0, vmax=max(1, grid.max()) * 1.3)
    for (i, j), v in np.ndenumerate(grid):
        ax.text(j, i, str(v), ha="center", va="center", fontsize=14, color=INK)
    ax.set_xticks([0, 1], ["Cleared", "Flagged"])
    ax.set_yticks([0, 1], ["Genuine", "Tampered"])
    ax.set_xlabel("Pipeline decision")
    ax.set_ylabel("Ground truth")
    ax.set_title(title, fontsize=10, color=INK)
    ax.tick_params(colors=MUTED, labelsize=9)
    for s in ax.spines.values():
        s.set_visible(False)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def fig_roc(df: pd.DataFrame, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(4.4, 4.0), dpi=200)
    ax.plot([0, 1], [0, 1], color=GRID, linewidth=1, linestyle="--")
    for key in [*MODULES, "pipeline"]:
        col = "pipeline_s" if key == "pipeline" else f"{key}_s"
        sub = df[~df[col].isna()]
        y, risk = sub["y"].to_numpy(), 1 - sub[col].to_numpy()
        fpr, tpr = roc_points(y, risk)
        ax.plot(fpr, tpr, color=COLOURS[key], linewidth=2.4 if key == "pipeline" else 2,
                label=f"{NICE[key]} (AUC {auc(y, risk):.2f}, n={len(sub)})")
    ax.set_xlabel("False positive rate")
    ax.set_ylabel("True positive rate (recall)")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1.02)
    style(ax)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.legend(frameon=False, fontsize=8, loc="lower right", labelcolor=INK)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def fig_scores(df: pd.DataFrame, path: Path) -> None:
    """Score distributions: genuine vs tampered, per module and overall (strip + median)."""
    keys = [*MODULES, "pipeline"]
    fig, ax = plt.subplots(figsize=(6.4, 3.4), dpi=200)
    rng = np.random.default_rng(0)
    for i, key in enumerate(keys):
        col = "pipeline_s" if key == "pipeline" else f"{key}_s"
        for j, label in enumerate(("genuine", "tampered")):
            vals = df.loc[(df["label"] == label) & ~df[col].isna(), col].to_numpy()
            x = i + (j - 0.5) * 0.36
            ax.scatter(x + rng.uniform(-0.09, 0.09, len(vals)), vals, s=14, color=CLASS_COLOURS[label],
                       alpha=0.75, edgecolors="white", linewidths=0.6, label=label.capitalize() if i == 0 else None)
            if len(vals):
                ax.hlines(np.median(vals), x - 0.14, x + 0.14, color=INK, linewidth=2)
    ax.axhline(BAND_AUTHENTIC, color=MUTED, linewidth=1, linestyle=":")
    ax.axhline(BAND_FORGED, color=MUTED, linewidth=1, linestyle=":")
    edge = matplotlib.transforms.blended_transform_factory(ax.transAxes, ax.transData)
    ax.text(1.01, BAND_AUTHENTIC, "0.70 likely\nauthentic", transform=edge, fontsize=7, color=MUTED, va="center")
    ax.text(1.01, BAND_FORGED, "0.50 likely\nforged", transform=edge, fontsize=7, color=MUTED, va="center")
    ax.set_xticks(range(len(keys)), [NICE[k] for k in keys])
    ax.set_ylabel("Authenticity score (1 = clean)")
    ax.set_ylim(-0.03, 1.05)
    style(ax)
    ax.legend(frameon=False, fontsize=8, loc="lower left", bbox_to_anchor=(0, 1.0), ncol=2, labelcolor=INK)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def fig_bars(labels: list[str], values: list[float], counts: list[int], xlabel: str, path: Path,
             colour: str = COLOURS["pipeline"], reference: tuple[float, str] | None = None) -> None:
    fig, ax = plt.subplots(figsize=(6.0, 0.42 * len(labels) + 0.9), dpi=200)
    y = np.arange(len(labels))
    ax.barh(y, values, color=colour, height=0.62)
    for yi, v, n in zip(y, values, counts, strict=True):
        ax.text(1.03, yi, f"{100 * v:.0f}%  (n={n})", va="center", fontsize=8, color=INK)
    ax.set_yticks(y, labels)
    ax.invert_yaxis()
    ax.set_xlim(0, 1.32)
    if reference:
        ax.axvline(reference[0], color=COLOURS["image_forensics"], linewidth=1.5, linestyle="--")
        ax.text(reference[0], -0.75, reference[1], fontsize=7.5, color=INK, ha="center", va="bottom")
    ax.set_xticks([0, 0.25, 0.5, 0.75, 1.0], ["0%", "25%", "50%", "75%", "100%"])
    ax.spines["bottom"].set_bounds(0, 1)
    ax.set_xlabel(xlabel)
    style(ax)
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


# --------------------------------------------------------------------------- report


def main() -> None:
    global RESULTS, FIGURES, DEFAULT_WEIGHTS
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag", default="main", help="run tag to analyse")
    parser.add_argument("--consistency-tag", default="consistency")
    parser.add_argument("--out", default="", help="subfolder of results/ for this report, e.g. v2")
    parser.add_argument("--weights", default="", help='JSON default weights, e.g. {"pdf_metadata":0.525,...}')
    args = parser.parse_args()
    if args.weights:
        DEFAULT_WEIGHTS = json.loads(args.weights)
        WEIGHT_PROFILES["Default (35/40/25)"] = DEFAULT_WEIGHTS
    runs = pd.read_csv(RESULTS / "runs.csv", keep_default_na=False, na_values=[""])
    if args.out:
        RESULTS = RESULTS / args.out
        FIGURES = RESULTS / "figures"
        RESULTS.mkdir(parents=True, exist_ok=True)
    FIGURES.mkdir(parents=True, exist_ok=True)
    main_runs = runs[(runs["tag"] == args.tag) & (runs["pass"] == 1)].drop_duplicates("file", keep="last")
    failed = main_runs[main_runs["verdict"] == "failed"]

    md: list[str] = ["# Evaluation results\n", f"Generated from `runs.csv` (tag `{args.tag}`). Files analysed: {len(main_runs)} "
                     f"(failed runs excluded: {len(failed)}).\n"]
    metrics: dict = {}

    asis = prepare(main_runs, adjusted=False)
    adj = prepare(main_runs, adjusted=True)
    for d in (asis, adj):
        d["pipeline_s"] = d.apply(lambda r: aggregate(r, DEFAULT_WEIGHTS), axis=1)

    # Sanity check: the offline aggregate must reproduce the API's own score.
    api_score = pd.to_numeric(asis["score"], errors="coerce")
    drift = (api_score - asis["pipeline_s"]).abs().max()
    md.append(f"Offline re-aggregation matches the API score to within {drift:.4f} (max abs difference).\n")

    # ---- dataset
    md.append("## 1. Dataset\n")
    comp = main_runs.groupby(["format", "label"]).size().unstack(fill_value=0)
    md.append(table(["Format", *comp.columns], [[f, *comp.loc[f].tolist()] for f in comp.index]))
    by_method = main_runs[main_runs["label"] == "tampered"].groupby(["made_by", "method", "level"]).size()
    md.append("\n\nTampered files by method:\n")
    md.append(table(["Made by", "Method", "Level", "n"], [[*k, v] for k, v in by_method.items()]))
    md.append(f"\n\nInstitutions represented: {', '.join(sorted(main_runs['institution'].dropna().unique()))}\n")

    # ---- headline
    md.append("\n## 2. Headline results (default weights)\n")
    head_rows = []
    for name, d, cut in [
        ("Specimen-adjusted, flag-for-review (<0.70)  [PRIMARY]", adj, BAND_AUTHENTIC),
        ("Specimen-adjusted, flag-as-forged (<0.50)", adj, BAND_FORGED),
        ("As-is, flag-for-review (<0.70)", asis, BAND_AUTHENTIC),
        ("As-is, flag-as-forged (<0.50)", asis, BAND_FORGED),
    ]:
        m = evaluate(d["y"].to_numpy(), d["pipeline_s"].to_numpy(), cut)
        metrics[name] = m
        head_rows.append(metric_row(name, m))
    md.append(table(METRIC_HEADERS, head_rows))
    primary = metrics["Specimen-adjusted, flag-for-review (<0.70)  [PRIMARY]"]
    md.append(f"\n\nTarget from the initial paper: >= 75% accuracy on a balanced set. "
              f"Primary accuracy = {pct(primary['accuracy'])} (95% CI {ci(primary['accuracy_ci'])}) -> "
              f"{'MET' if primary['accuracy'] >= 0.75 else 'NOT MET'}.\n")
    md.append(f"\nConfusion matrix (primary): TP={primary['tp']} FN={primary['fn']} FP={primary['fp']} TN={primary['tn']}\n")
    fig_confusion(primary, "Full pipeline, flag-for-review", FIGURES / "fig_confusion_primary.png")
    fig_confusion(metrics["Specimen-adjusted, flag-as-forged (<0.50)"], "Full pipeline, flag-as-forged",
                  FIGURES / "fig_confusion_strict.png")

    verdicts = adj.assign(verdict_adj=pd.cut(adj["pipeline_s"], [-1, BAND_FORGED, BAND_AUTHENTIC, 2], right=False,
                                             labels=["likely_forged", "inconclusive", "likely_authentic"]))
    vt = verdicts.groupby(["label", "verdict_adj"], observed=False).size().unstack(fill_value=0)
    md.append("\nVerdict distribution (specimen-adjusted):\n")
    md.append(table(["Truth", *vt.columns], [[i, *vt.loc[i].tolist()] for i in vt.index]))

    # ---- per module
    md.append("\n\n## 3. Individual modules (specimen-adjusted, each on the files it ran on)\n")
    rows = []
    for mod in MODULES:
        ran = adj[~adj[f"{mod}_s"].isna()]
        m = evaluate(ran["y"].to_numpy(), ran[f"{mod}_s"].to_numpy(), BAND_AUTHENTIC)
        metrics[f"module:{mod}"] = m
        coverage = len(ran) / len(adj)
        rows.append([NICE[mod], f"{len(ran)}/{len(adj)} ({pct(coverage)})", pct(m["accuracy"]), pct(m["precision"]),
                     pct(m["recall"]), pct(m["fpr"]), num(m["auc"]),
                     num(ran.loc[ran["y"] == 0, f"{mod}_s"].mean()), num(ran.loc[ran["y"] == 1, f"{mod}_s"].mean())])
    md.append(table(["Module", "Ran on", "Accuracy", "Precision", "Recall", "FPR", "AUC", "Mean score genuine",
                     "Mean score tampered"], rows))
    status = main_runs[[f"{m}_status" for m in MODULES]].apply(lambda c: c.value_counts()).fillna(0).astype(int)
    md.append("\n\nModule status counts:\n")
    md.append(table(["Status", *[NICE[m] for m in MODULES]], [[s, *status.loc[s].tolist()] for s in status.index]))
    errs = main_runs.loc[main_runs["pdf_metadata_status"] == "error", "pdf_metadata_error"].value_counts()
    if len(errs):
        md.append("\n\nMetadata module errors: " + "; ".join(f"{e} x{n}" for e, n in errs.items()) + "\n")

    # ---- ablation
    md.append("\n## 4. Ablation (specimen-adjusted, flag-for-review)\n")
    combos = {
        "All three modules": MODULES,
        "Without ELA + CNN (metadata + OCR/NLP; evaluation phase 1)": ["pdf_metadata", "ocr_nlp"],
        "Without PDF metadata": ["image_forensics", "ocr_nlp"],
        "Without OCR + NLP": ["pdf_metadata", "image_forensics"],
    }
    rows = []
    for name, mods in combos.items():
        s = adj.apply(lambda r, mods=mods: aggregate(r, DEFAULT_WEIGHTS, mods), axis=1).to_numpy()
        m = evaluate(adj["y"].to_numpy(), s, BAND_AUTHENTIC)
        metrics[f"ablation:{name}"] = m
        rows.append(metric_row(name, m))
    md.append(table(METRIC_HEADERS, rows))

    # ---- weights
    md.append("\n\n## 5. Weight profiles (specimen-adjusted, flag-for-review)\n")
    rows = []
    for name, w in WEIGHT_PROFILES.items():
        s = adj.apply(lambda r, w=w: aggregate(r, w), axis=1).to_numpy()
        m = evaluate(adj["y"].to_numpy(), s, BAND_AUTHENTIC)
        metrics[f"weights:{name}"] = m
        rows.append(metric_row(name, m))
    md.append(table(METRIC_HEADERS, rows))

    # ---- breakdowns
    md.append("\n\n## 6. Breakdown by document format (specimen-adjusted, flag-for-review)\n")
    rows = []
    for fmt, sub in adj.groupby("format"):
        m = evaluate(sub["y"].to_numpy(), sub["pipeline_s"].to_numpy(), BAND_AUTHENTIC)
        metrics[f"format:{fmt}"] = m
        rows.append(metric_row(fmt, m))
    md.append(table(METRIC_HEADERS, rows))

    md.append("\n\n## 7. Detection rate by tampering method (recall, flag-for-review)\n")
    tam = adj[adj["y"] == 1]
    rows, bar_l, bar_v, bar_n = [], [], [], []
    for (made_by, method), sub in tam.groupby(["made_by", "method"]):
        caught = int((sub["pipeline_s"] < BAND_AUTHENTIC).sum())
        strict = int((sub["pipeline_s"] < BAND_FORGED).sum())
        rows.append([made_by, method, len(sub), f"{caught}/{len(sub)} ({pct(caught / len(sub))})",
                     f"{strict}/{len(sub)}", ci(wilson(caught, len(sub)))])
        if made_by == "script":
            bar_l.append(method.replace("_", " "))
            bar_v.append(caught / len(sub))
            bar_n.append(len(sub))
    md.append(table(["Made by", "Method", "n", "Flagged for review", "Flagged as forged", "95% CI"], rows))
    for level in ("crude", "medium", "careful", "unrated"):
        sub = tam[(tam["made_by"] == "hand") & (tam["level"] == level)]
        if len(sub):
            bar_l.append(f"hand-made, {level}")
            bar_v.append(float((sub["pipeline_s"] < BAND_AUTHENTIC).mean()))
            bar_n.append(len(sub))
    genuine_rate = float((adj.loc[adj["y"] == 0, "pipeline_s"] < BAND_AUTHENTIC).mean())
    fig_bars(bar_l, bar_v, bar_n, "Share flagged for review", FIGURES / "fig_detection_by_method.png",
             reference=(genuine_rate, f"genuine files flagged: {100 * genuine_rate:.0f}%"))

    rows = []
    for level, sub in tam.groupby("level"):
        caught = int((sub["pipeline_s"] < BAND_AUTHENTIC).sum())
        rows.append([level, len(sub), f"{caught}/{len(sub)} ({pct(caught / len(sub))})"])
    md.append("\n\nBy forger skill level:\n")
    md.append(table(["Level", "n", "Flagged for review"], rows))

    gen = adj[adj["y"] == 0]
    md.append("\n\nFalse positives on genuine files by format:\n")
    rows = []
    for fmt, sub in gen.groupby("format"):
        fp = int((sub["pipeline_s"] < BAND_AUTHENTIC).sum())
        rows.append([fmt, len(sub), f"{fp}/{len(sub)} ({pct(fp / len(sub))})"])
    md.append(table(["Format", "n genuine", "Wrongly flagged"], rows))

    if "provenance" in adj.columns:
        md.append("\n\nBy provenance of the underlying document (issued to a real student vs published specimen):\n")
        rows = []
        for prov, sub in adj.groupby("provenance"):
            g, t = sub[sub["y"] == 0], sub[sub["y"] == 1]
            fp = int((g["pipeline_s"] < BAND_AUTHENTIC).sum())
            tp = int((t["pipeline_s"] < BAND_AUTHENTIC).sum())
            rows.append([prov, f"{fp}/{len(g)}", f"{tp}/{len(t)}"])
        md.append(table(["Provenance", "Genuine wrongly flagged", "Tampered flagged"], rows))

    # ---- specimen effect
    md.append("\n\n## 8. Effect of the specimen rules (as-is)\n")
    fired = asis["ocr_nlp_findings"].fillna("").map(lambda f: any(r in f for r in SPECIMEN_RULES))
    md.append(f"Specimen/placeholder rule fired on {int(fired[asis['y'] == 0].sum())}/{int((asis['y'] == 0).sum())} genuine "
              f"and {int(fired[asis['y'] == 1].sum())}/{int((asis['y'] == 1).sum())} tampered files.\n")
    codes = (main_runs.assign(c=main_runs["ocr_nlp_findings"].fillna("").str.split(";")).explode("c")
             .assign(c=lambda d: d["c"].str.split("|").str[0]).query("c != ''")
             .groupby(["c", "label"]).size().unstack(fill_value=0))
    md.append("\nOCR/NLP finding frequency:\n")
    md.append(table(["Finding", *codes.columns], [[i, *codes.loc[i].tolist()] for i in codes.index]))
    for mod, col in (("pdf_metadata", "pdf_metadata_findings"), ("image_forensics", "image_forensics_findings")):
        c = (main_runs.assign(c=main_runs[col].fillna("").str.split(";")).explode("c")
             .assign(c=lambda d: d["c"].str.split("|").str[0]).query("c != ''")
             .groupby(["c", "label"]).size().unstack(fill_value=0))
        if len(c):
            md.append(f"\n\n{NICE[mod]} finding frequency:\n")
            md.append(table(["Finding", *c.columns], [[i, *c.loc[i].tolist()] for i in c.index]))

    # ---- runtime
    md.append("\n\n## 9. Processing time\n")
    rows = []
    for fmt, sub in main_runs.groupby("format"):
        t = pd.to_numeric(sub["total_ms"], errors="coerce") / 1000
        rows.append([fmt, len(sub), f"{t.median():.1f}s", f"{t.quantile(0.9):.1f}s", f"{t.max():.1f}s"])
    t = pd.to_numeric(main_runs["total_ms"], errors="coerce") / 1000
    rows.append(["all", len(main_runs), f"{t.median():.1f}s", f"{t.quantile(0.9):.1f}s", f"{t.max():.1f}s"])
    md.append(table(["Format", "n", "Median", "90th pct", "Max"], rows))
    rows = []
    for mod in MODULES:
        ms = pd.to_numeric(main_runs.loc[main_runs[f"{mod}_status"] == "ok", f"{mod}_ms"], errors="coerce") / 1000
        rows.append([NICE[mod], f"{ms.median():.2f}s", f"{ms.quantile(0.9):.2f}s"])
    md.append("\n\nPer module (successful runs):\n")
    md.append(table(["Module", "Median", "90th pct"], rows))
    retried = int((pd.to_numeric(main_runs["attempts"], errors="coerce") > 1).sum())
    md.append(f"\n\nFiles needing a resubmission because Gemini returned 503/429: {retried}\n")

    # ---- consistency
    cons = runs[runs["tag"] == args.consistency_tag]
    if len(cons):
        md.append("\n## 10. Run-to-run consistency (same file, repeated passes)\n")
        c = prepare(cons, adjusted=True)
        c["pipeline_s"] = c.apply(lambda r: aggregate(r, DEFAULT_WEIGHTS), axis=1)
        rows = []
        for key in [*MODULES, "pipeline"]:
            col = "pipeline_s" if key == "pipeline" else f"{key}_s"
            g = c.groupby("file")[col]
            spread = (g.max() - g.min()).dropna()
            rows.append([NICE[key], len(spread), num(spread.mean()), num(spread.max())])
        md.append(table(["Module", "Files", "Mean max-min spread", "Worst spread"], rows))
        c["decision"] = c["pipeline_s"] < BAND_AUTHENTIC
        agree = c.groupby("file")["decision"].nunique().eq(1).mean()
        md.append(f"\n\nFiles whose flag/clear decision was identical on every pass: {pct(agree)}\n")

    # ---- figures
    fig_roc(adj, FIGURES / "fig_roc.png")
    fig_scores(adj, FIGURES / "fig_score_distributions.png")
    abl = [(k.split(" (")[0], metrics[f"ablation:{k}"]) for k in combos]
    fig_bars([a for a, _ in abl], [m["accuracy"] for _, m in abl], [m["n"] for _, m in abl],
             "Accuracy (flag-for-review)", FIGURES / "fig_ablation.png",
             reference=(0.75, "target from initial paper: 75%"))

    (RESULTS / "summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    (RESULTS / "metrics.json").write_text(json.dumps(metrics, indent=1, default=float), encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
