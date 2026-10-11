# Evaluation results

Generated from `runs.csv` (tag `v1_fresh`). Files analysed: 116 (failed runs excluded: 0).

Offline re-aggregation matches the API score to within 0.0005 (max abs difference).

## 1. Dataset

| Format | genuine | tampered |
|---|---|---|
| image | 25 | 32 |
| pdf_native | 22 | 25 |
| pdf_scanned | 5 | 7 |


Tampered files by method:

| Made by | Method | Level | n |
|---|---|---|---|
| hand | change-degree-crude | crude | 1 |
| hand | change-grade-crude | crude | 2 |
| hand | change-grade-medium | medium | 2 |
| hand | change-name-careful | careful | 1 |
| hand | change-year-careful | careful | 1 |
| hand | edit-degree-crude | crude | 1 |
| hand | ilovepdf-change-name-crude | crude | 1 |
| hand | ilovepdf-copy-grade-medium | medium | 1 |
| hand | tampered_paint_over | unrated | 1 |
| hand | tampered_unzoomed | unrated | 1 |
| hand | word-edit-medium | medium | 2 |
| hand | word-wam-change-careful | careful | 1 |
| script | img_copy_move | medium | 6 |
| script | img_future_date | medium | 6 |
| script | img_institution_swap | medium | 6 |
| script | img_paint_over | crude | 6 |
| script | pdf_edit_incremental | careful | 5 |
| script | pdf_edit_online | crude | 6 |
| script | pdf_future_date | medium | 5 |
| script | pdf_institution_swap | medium | 5 |
| script | scan_paint_over_keep_metadata | careful | 1 |
| script | scan_paint_over_reprinted | crude | 3 |


Institutions represented: anu, aqf, asqa, melbourne, monash, rmit, swinburne, unisc, uwa, wa


## 2. Headline results (default weights)

| Configuration | n | Accuracy | 95% CI | Bal. acc. | Precision | Recall | FPR | AUC |
|---|---|---|---|---|---|---|---|---|
| Specimen-adjusted, flag-for-review (<0.70)  [PRIMARY] | 116 | 52.6% | 44-61% | 50.2% | 55.3% | 73.4% | 73.1% | 0.520 |
| Specimen-adjusted, flag-as-forged (<0.50) | 116 | 48.3% | 39-57% | 50.1% | 55.3% | 32.8% | 32.7% | 0.520 |
| As-is, flag-for-review (<0.70) | 116 | 54.3% | 45-63% | 51.6% | 56.2% | 78.1% | 75.0% | 0.537 |
| As-is, flag-as-forged (<0.50) | 116 | 52.6% | 44-61% | 53.6% | 59.6% | 43.8% | 36.5% | 0.537 |


Target from the initial paper: >= 75% accuracy on a balanced set. Primary accuracy = 52.6% (95% CI 44-61%) -> NOT MET.


Confusion matrix (primary): TP=47 FN=17 FP=38 TN=14


Verdict distribution (specimen-adjusted):

| Truth | likely_forged | inconclusive | likely_authentic |
|---|---|---|---|
| genuine | 17 | 21 | 14 |
| tampered | 21 | 26 | 17 |


## 3. Individual modules (specimen-adjusted, each on the files it ran on)

| Module | Ran on | Accuracy | Precision | Recall | FPR | AUC | Mean score genuine | Mean score tampered |
|---|---|---|---|---|---|---|---|---|
| PDF metadata | 59/116 (50.9%) | 64.4% | 66.7% | 68.8% | 40.7% | 0.627 | 0.677 | 0.552 |
| ELA + CNN | 107/116 (92.2%) | 51.4% | 54.0% | 79.7% | 83.3% | 0.456 | 0.386 | 0.428 |
| OCR + NLP | 116/116 (100.0%) | 49.1% | 63.2% | 18.8% | 13.5% | 0.554 | 0.860 | 0.823 |


Module status counts:

| Status | PDF metadata | ELA + CNN | OCR + NLP |
|---|---|---|---|
| ok | 59 | 107 | 116 |
| skipped | 57 | 9 | 0 |

## 4. Ablation (specimen-adjusted, flag-for-review)

| Configuration | n | Accuracy | 95% CI | Bal. acc. | Precision | Recall | FPR | AUC |
|---|---|---|---|---|---|---|---|---|
| All three modules | 116 | 52.6% | 44-61% | 50.2% | 55.3% | 73.4% | 73.1% | 0.520 |
| Without ELA + CNN (metadata + OCR/NLP; evaluation phase 1) | 116 | 55.2% | 46-64% | 56.7% | 64.3% | 42.2% | 28.8% | 0.582 |
| Without PDF metadata | 116 | 50.0% | 41-59% | 47.8% | 53.7% | 68.8% | 73.1% | 0.501 |
| Without OCR + NLP | 116 | 55.2% | 46-64% | 51.8% | 56.2% | 84.4% | 80.8% | 0.513 |


## 5. Weight profiles (specimen-adjusted, flag-for-review)

| Configuration | n | Accuracy | 95% CI | Bal. acc. | Precision | Recall | FPR | AUC |
|---|---|---|---|---|---|---|---|---|
| Default (35/40/25) | 116 | 52.6% | 44-61% | 50.2% | 55.3% | 73.4% | 73.1% | 0.520 |
| Equal (33/33/33) | 116 | 50.0% | 41-59% | 48.9% | 54.3% | 59.4% | 61.5% | 0.530 |
| Metadata-heavy (60/20/20) | 116 | 53.4% | 44-62% | 52.9% | 57.8% | 57.8% | 51.9% | 0.555 |
| Image-heavy (20/60/20) | 116 | 50.9% | 42-60% | 48.6% | 54.2% | 70.3% | 73.1% | 0.491 |
| Text-heavy (20/20/60) | 116 | 54.3% | 45-63% | 56.1% | 64.1% | 39.1% | 26.9% | 0.547 |


## 6. Breakdown by document format (specimen-adjusted, flag-for-review)

| Configuration | n | Accuracy | 95% CI | Bal. acc. | Precision | Recall | FPR | AUC |
|---|---|---|---|---|---|---|---|---|
| image | 57 | 45.6% | 33-58% | 43.7% | 51.4% | 59.4% | 72.0% | 0.439 |
| pdf_native | 47 | 61.7% | 47-74% | 59.9% | 59.5% | 88.0% | 68.2% | 0.705 |
| pdf_scanned | 12 | 50.0% | 25-75% | 42.9% | 54.5% | 85.7% | 100.0% | 0.257 |


## 7. Detection rate by tampering method (recall, flag-for-review)

| Made by | Method | n | Flagged for review | Flagged as forged | 95% CI |
|---|---|---|---|---|---|
| hand | change-degree-crude | 1 | 1/1 (100.0%) | 1/1 | 21-100% |
| hand | change-grade-crude | 2 | 2/2 (100.0%) | 1/2 | 34-100% |
| hand | change-grade-medium | 2 | 1/2 (50.0%) | 0/2 | 9-91% |
| hand | change-name-careful | 1 | 0/1 (0.0%) | 0/1 | 0-79% |
| hand | change-year-careful | 1 | 1/1 (100.0%) | 0/1 | 21-100% |
| hand | edit-degree-crude | 1 | 0/1 (0.0%) | 0/1 | 0-79% |
| hand | ilovepdf-change-name-crude | 1 | 1/1 (100.0%) | 1/1 | 21-100% |
| hand | ilovepdf-copy-grade-medium | 1 | 1/1 (100.0%) | 1/1 | 21-100% |
| hand | tampered_paint_over | 1 | 0/1 (0.0%) | 0/1 | 0-79% |
| hand | tampered_unzoomed | 1 | 0/1 (0.0%) | 0/1 | 0-79% |
| hand | word-edit-medium | 2 | 2/2 (100.0%) | 1/2 | 34-100% |
| hand | word-wam-change-careful | 1 | 1/1 (100.0%) | 0/1 | 21-100% |
| script | img_copy_move | 6 | 6/6 (100.0%) | 1/6 | 61-100% |
| script | img_future_date | 6 | 4/6 (66.7%) | 2/6 | 30-90% |
| script | img_institution_swap | 6 | 4/6 (66.7%) | 3/6 | 30-90% |
| script | img_paint_over | 6 | 2/6 (33.3%) | 1/6 | 10-70% |
| script | pdf_edit_incremental | 5 | 4/5 (80.0%) | 2/5 | 38-96% |
| script | pdf_edit_online | 6 | 5/6 (83.3%) | 2/6 | 44-97% |
| script | pdf_future_date | 5 | 5/5 (100.0%) | 2/5 | 57-100% |
| script | pdf_institution_swap | 5 | 4/5 (80.0%) | 2/5 | 38-96% |
| script | scan_paint_over_keep_metadata | 1 | 1/1 (100.0%) | 1/1 | 21-100% |
| script | scan_paint_over_reprinted | 3 | 2/3 (66.7%) | 0/3 | 21-94% |


By forger skill level:

| Level | n | Flagged for review |
|---|---|---|
| careful | 9 | 7/9 (77.8%) |
| crude | 20 | 13/20 (65.0%) |
| medium | 33 | 27/33 (81.8%) |
| unrated | 2 | 0/2 (0.0%) |


False positives on genuine files by format:

| Format | n genuine | Wrongly flagged |
|---|---|---|
| image | 25 | 18/25 (72.0%) |
| pdf_native | 22 | 15/22 (68.2%) |
| pdf_scanned | 5 | 5/5 (100.0%) |


By provenance of the underlying document (issued to a real student vs published specimen):

| Provenance | Genuine wrongly flagged | Tampered flagged |
|---|---|---|
| issued_to_student | 1/4 | 7/11 |
| published_specimen | 37/48 | 40/53 |


## 8. Effect of the specimen rules (as-is)

Specimen/placeholder rule fired on 13/52 genuine and 16/64 tampered files.


OCR/NLP finding frequency:

| Finding | genuine | tampered |
|---|---|---|
| NLP_CONTENT_LOOKS_COMPLETE | 16 | 16 |
| NLP_DATE_INCONSISTENT | 12 | 17 |
| NLP_DIPLOMA_MILL | 3 | 5 |
| NLP_FUTURE_YEAR | 6 | 13 |
| NLP_INSTITUTION_MATCHED | 38 | 50 |
| NLP_MISSING_DATE | 7 | 9 |
| NLP_MISSING_DEGREE | 6 | 9 |
| NLP_MISSING_INSTITUTION | 14 | 14 |
| NLP_OCR_USED | 30 | 39 |
| NLP_PLACEHOLDER_TEXT | 2 | 1 |
| NLP_SAMPLE_WATERMARK | 11 | 15 |


PDF metadata finding frequency:

| Finding | genuine | tampered |
|---|---|---|
| META.ANNOTATIONS_PRESENT | 1 | 2 |
| META.EDITOR_IN_PRODUCER | 3 | 1 |
| META.ENCRYPTED | 3 | 0 |
| META.FONT_MISMATCH | 7 | 8 |
| META.FUTURE_TIMESTAMP | 0 | 7 |
| META.INCREMENTAL_UPDATES | 4 | 6 |
| META.MODIFIED_AFTER_ISSUE | 3 | 3 |
| META.NO_METADATA | 3 | 5 |
| META.OBJECT_STREAM_ANOMALY | 0 | 1 |
| META.POSSIBLE_ISSUER_MODIFICATION | 10 | 17 |
| META.XMP_INFO_MISMATCH | 22 | 21 |


ELA + CNN finding frequency:

| Finding | genuine | tampered |
|---|---|---|
| IMAGE_FORENSICS_RECOMPRESSION_ANOMALY | 15 | 19 |
| IMAGE_FORENSICS_TAMPER_REGION | 59 | 63 |


## 9. Processing time

| Format | n | Median | 90th pct | Max |
|---|---|---|---|---|
| image | 57 | 1.6s | 5.2s | 6.4s |
| pdf_native | 47 | 5.4s | 6.6s | 7.4s |
| pdf_scanned | 12 | 5.5s | 20.5s | 21.1s |
| all | 116 | 4.6s | 6.4s | 21.1s |


Per module (successful runs):

| Module | Median | 90th pct |
|---|---|---|
| PDF metadata | 5.18s | 6.56s |
| ELA + CNN | 0.58s | 1.17s |
| OCR + NLP | 0.68s | 5.25s |


Files needing a resubmission because Gemini returned 503/429: 0


## 10. Run-to-run consistency (same file, repeated passes)

| Module | Files | Mean max-min spread | Worst spread |
|---|---|---|---|
| PDF metadata | 12 | 0.104 | 0.700 |
| ELA + CNN | 10 | 0.000 | 0.000 |
| OCR + NLP | 12 | 0.000 | 0.000 |
| Full pipeline | 12 | 0.050 | 0.408 |


Files whose flag/clear decision was identical on every pass: 91.7%

