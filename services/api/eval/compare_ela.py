"""Scores every labelled file with each saved ELA+CNN checkpoint (no Gemini, no API).

    docker exec -w /app ecv-api-1 python -m eval.compare_ela

Writes eval/results/ela_checkpoints.csv (one row per file per checkpoint) and
eval/results/ela_checkpoints.md (AUC / medians per checkpoint and format).

This is a comparison for the report, not a selection step: picking the best
checkpoint by its score here would be tuning on the test set.
"""

from __future__ import annotations

import csv
import mimetypes
from pathlib import Path

from app.config import get_settings
from app.pipeline.contracts import DocumentContext
from app.pipeline.modules import image_forensics
from app.pipeline.modules.ela.inference import ElaEngine
from app.pipeline.probe import _probe_sync

HERE = Path(__file__).resolve().parent
DATASET = HERE / "dataset"
RESULTS = HERE / "results"
WEIGHTS = Path(image_forensics.__file__).resolve().parent / "ela" / "weights"
CHECKPOINTS = {
    "CASIA2 + 600 synthetic (current)": WEIGHTS / "ela_cnn.pt",
    "CASIA2 only": WEIGHTS / "ela_cnn_backup_casia2only.pt",
    "CASIA2 + 4000 synthetic": WEIGHTS / "ela_cnn_backup_combined4000.pt",
    # Patch-level, trained on DocTamper only (never saw this evaluation set).
    "DocTamper patches (sliding window)": WEIGHTS / "ela_cnn_doctamper.pt",
}


def auc(pairs: list[tuple[int, float]]) -> float:
    pos = [1 - s for y, s in pairs if y == 1]
    neg = [1 - s for y, s in pairs if y == 0]
    if not pos or not neg:
        return float("nan")
    wins = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg)
    return wins / (len(pos) * len(neg))


def median(values: list[float]) -> float:
    v = sorted(values)
    return float("nan") if not v else (v[len(v) // 2] if len(v) % 2 else (v[len(v) // 2 - 1] + v[len(v) // 2]) / 2)


def main() -> None:
    settings = get_settings()
    module = image_forensics.ImageForensicsModule()
    with (DATASET / "labels.csv").open(encoding="utf-8") as fh:
        labels = list(csv.DictReader(fh))

    contexts = []
    for row in labels:
        path = DATASET / row["file"]
        ctx = DocumentContext(
            document_id=path.stem, analysis_id="ela-compare", filename=path.name,
            content_type=mimetypes.guess_type(path.name)[0] or "application/octet-stream", path=str(path),
        )
        contexts.append((row, _probe_sync(ctx)))

    rows = []
    for name, weights in CHECKPOINTS.items():
        engine = ElaEngine(weights, device=settings.ela_device, input_size=settings.ela_input_size)
        for row, ctx in contexts:
            result = module._analyse_sync(ctx, engine, settings)
            rows.append({"checkpoint": name, "file": row["file"], "label": row["label"], "format": row["format"],
                         "status": result.status.value, "score": "" if result.score is None else round(result.score, 4)})
        print(f"done: {name}")

    with (RESULTS / "ela_checkpoints.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    md = ["# ELA + CNN checkpoint comparison\n",
          "AUC: 0.5 = chance, 1.0 = perfect. Medians are authenticity scores (1 = clean).\n",
          "| Checkpoint | Formats | n | AUC | Median genuine | Median tampered |", "|---|---|---|---|---|---|"]
    scopes = {
        "all": lambda f: True,
        "image": lambda f: f == "image",
        "pdf_scanned": lambda f: f == "pdf_scanned",
        "pdf_native (embedded images only)": lambda f: f == "pdf_native",
        "images + scans (proposed v2 scope)": lambda f: f != "pdf_native",
    }
    for name in CHECKPOINTS:
        for scope, keep in scopes.items():
            sel = [r for r in rows if r["checkpoint"] == name and r["status"] == "ok" and keep(r["format"])]
            pairs = [(int(r["label"] == "tampered"), float(r["score"])) for r in sel]
            md.append(f"| {name} | {scope} | {len(pairs)} | {auc(pairs):.2f} | "
                      f"{median([s for y, s in pairs if y == 0]):.2f} | {median([s for y, s in pairs if y == 1]):.2f} |")
    (RESULTS / "ela_checkpoints.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
