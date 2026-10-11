# System versions on the same fresh test set (seed 3031, 116 files)

- v1: as built - weights 35/40/25, ELA (CASIA2 + 600 synthetic, whole page at 224 px) on every file.
- v2: ELA skipped on native PDFs; weights 52.5/10/37.5; mark-vs-grade rule; Gemini temperature 0 + seed.
- v3: v2 with the ELA checkpoint swapped for one trained on DocTamper document patches (sliding window).


## Primary rule: flag for review (< 0.70)

| Metric | v1 (as built) | v2 (refined) | v3 (v2 + DocTamper ELA) |
|---|---|---|---|
| Accuracy | 52.6% | 60.3% | 60.3% |
| Balanced accuracy | 50.2% | 61.5% | 61.0% |
| Precision | 55.3% | 69.6% | 67.3% |
| Recall (tampered flagged) | 73.4% | 50.0% | 54.7% |
| False positive rate (genuine flagged) | 73.1% | 26.9% | 32.7% |
| Accuracy 95% CI | 44-61% | 51-69% | 51-69% |
| AUC | 0.520 | 0.602 | 0.626 |
| Confusion (TP/FN/FP/TN) | 47/17/38/14 | 32/32/14/38 | 35/29/17/35 |

## Strict rule: flag as forged (< 0.50)

| Metric | v1 (as built) | v2 (refined) | v3 (v2 + DocTamper ELA) |
|---|---|---|---|
| Accuracy | 48.3% | 48.3% | 50.0% |
| Balanced accuracy | 50.1% | 52.2% | 53.8% |
| Precision | 55.3% | 64.3% | 68.8% |
| Recall (tampered flagged) | 32.8% | 14.1% | 17.2% |
| False positive rate (genuine flagged) | 32.7% | 9.6% | 9.6% |
| Accuracy 95% CI | 39-57% | 39-57% | 41-59% |
| AUC | 0.520 | 0.602 | 0.626 |
| Confusion (TP/FN/FP/TN) | 21/43/17/35 | 9/55/5/47 | 11/53/5/47 |

## By format (primary rule): accuracy / FPR

| Format | v1 (as built) | v2 (refined) | v3 (v2 + DocTamper ELA) |
|---|---|---|---|
| image | 45.6% / 72.0% | 54.4% / 20.0% | 57.9% / 32.0% |
| pdf_native | 61.7% / 68.2% | 72.3% / 27.3% | 70.2% / 27.3% |
| pdf_scanned | 50.0% / 100.0% | 41.7% / 60.0% | 33.3% / 60.0% |

## Individual modules (AUC, on the files each ran on)

| Module | v1 (as built) | v2 (refined) | v3 (v2 + DocTamper ELA) |
|---|---|---|---|
| pdf_metadata | 0.63 | 0.61 | 0.57 |
| image_forensics | 0.46 | 0.43 | 0.63 |
| ocr_nlp | 0.55 | 0.59 | 0.59 |

## Isolating the new ELA model (v2 re-scored with v3's ELA scores; metadata and OCR held fixed)

Between the v2 run (2026-10-10) and the v3 run (2026-10-11), Gemini returned different metadata
scores for 3 of 59 PDFs despite temperature 0 + fixed seed (all three hand-made Word edits, each
scored as more authentic: 0.35->0.90, 0.55->0.85, 0.50->0.85). Repeats within a session were
identical; drift appears across days. To measure the ELA change alone:

| Configuration | Accuracy | Bal. acc. | Precision | Recall | FPR | AUC | Images: acc / FPR / AUC |
|---|---|---|---|---|---|---|---|
| v2 | 60.3% | 61.5% | 69.6% | 50.0% | 26.9% | 0.602 | 54.4% / 20.0% / 0.54 |
| v2 + DocTamper ELA (10% weight) | 62.1% | 62.6% | 68.5% | 57.8% | 32.7% | 0.647 | 57.9% / 32.0% / 0.64 |
| Sensitivity: DocTamper ELA at 40% weight | 62.9% | 60.8% | 62.7% | 81.2% | 59.6% | 0.631 | 57.9% / 80.0% / 0.65 |

Paired comparison v2 vs v2 + DocTamper ELA (same 116 files): correct only with v2 = 3, correct
only with the new ELA = 5, exact McNemar p = 0.73 (not significant).
The DocTamper checkpoint is the first ELA model with real signal on this set (module AUC 0.63 vs
0.43), but it scores genuine pages as suspicious too (median authenticity 0.16), so raising its
weight trades false alarms for recall (images FPR 80% at 40% weight). It stays at 10%.
ELA run-to-run consistency (12 files x 3, GPU): identical scores every pass.
