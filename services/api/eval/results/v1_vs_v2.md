# Version 1 vs version 2 (same fresh test set, seed 3031)

v2 changes: ELA skipped on native PDFs; weights 52.5/10/37.5 (was 35/40/25); mark-vs-grade consistency rule in OCR+NLP; Gemini temperature 0 + fixed seed.


## Primary rule: flag for review (< 0.70)

| Metric | v1 | v2 | Change |
|---|---|---|---|
| Accuracy | 52.6% | 60.3% | +7.8 pts |
| Balanced accuracy | 50.2% | 61.5% | +11.4 pts |
| Precision | 55.3% | 69.6% | +14.3 pts |
| Recall (tampered flagged) | 73.4% | 50.0% | -23.4 pts |
| False positive rate (genuine flagged) | 73.1% | 26.9% | -46.2 pts |
| Accuracy 95% CI | 44-61% | 51-69% | |
| AUC | 0.520 | 0.602 | +0.082 |
| Confusion (TP/FN/FP/TN) | 47/17/38/14 | 32/32/14/38 | |

## Strict rule: flag as forged (< 0.50)

| Metric | v1 | v2 | Change |
|---|---|---|---|
| Accuracy | 48.3% | 48.3% | +0.0 pts |
| Balanced accuracy | 50.1% | 52.2% | +2.2 pts |
| Precision | 55.3% | 64.3% | +9.0 pts |
| Recall (tampered flagged) | 32.8% | 14.1% | -18.8 pts |
| False positive rate (genuine flagged) | 32.7% | 9.6% | -23.1 pts |
| Accuracy 95% CI | 39-57% | 39-57% | |
| AUC | 0.520 | 0.602 | +0.082 |
| Confusion (TP/FN/FP/TN) | 21/43/17/35 | 9/55/5/47 | |

## By format (primary rule): accuracy and FPR

| Format | v1 acc | v2 acc | v1 FPR | v2 FPR |
|---|---|---|---|---|
| image | 45.6% | 54.4% | 72.0% | 20.0% |
| pdf_native | 61.7% | 72.3% | 68.2% | 27.3% |
| pdf_scanned | 50.0% | 41.7% | 100.0% | 60.0% |

## Individual modules (primary rule)

| Module | v1 AUC | v2 AUC | v1 recall | v2 recall | v1 FPR | v2 FPR |
|---|---|---|---|---|---|---|
| pdf_metadata | 0.63 | 0.61 | 68.8% | 62.5% | 40.7% | 40.7% |
| image_forensics | 0.46 | 0.43 | 79.7% | 76.9% | 83.3% | 83.3% |
| ocr_nlp | 0.55 | 0.59 | 18.8% | 25.0% | 13.5% | 13.5% |
