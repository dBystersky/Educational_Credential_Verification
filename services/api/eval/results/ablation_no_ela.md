# Ablation: v2 with ELA removed entirely (fresh set, seed 3031, offline re-aggregation of tag v2_fresh)

| Scope | Config | n | Accuracy | Bal. acc. | Precision | Recall | FPR | AUC |
|---|---|---|---|---|---|---|---|---|
| All | v2 (ELA 10%) | 116 | 60.3% | 61.5% | 69.6% | 50.0% | 26.9% | 0.602 |
| All | ELA removed | 116 | 56.9% | 58.2% | 65.9% | 45.3% | 28.8% | 0.602 |
| Images | v2 (ELA 10%) | 57 | 54.4% | 57.2% | 68.8% | 34.4% | 20.0% | 0.537 |
| Images | ELA removed | 57 | 49.1% | 52.1% | 60.0% | 28.1% | 24.0% | 0.590 |
| Native PDF | both (ELA already skipped) | 47 | 72.3% | 72.4% | 75.0% | 72.0% | 27.3% | 0.781 |
| Scanned PDF | v2 (ELA 10%) | 12 | 41.7% | 41.4% | 50.0% | 42.9% | 60.0% | 0.286 |
| Scanned PDF | ELA removed | 12 | 33.3% | 34.3% | 40.0% | 28.6% | 60.0% | 0.229 |

Paired comparison (same 116 files): correct only with ELA = 5, correct only without = 1, exact McNemar p = 0.22 (not significant).
AUC is identical overall and higher on images without ELA: ELA adds no ranking information; its small accuracy effect is a downward score offset, not detection.
Removing ELA would leave image uploads scored by OCR + NLP alone.
