# Evaluation results

Generated from `runs.csv` (tag `v2_fresh`). Files analysed: 116 (failed runs excluded: 0).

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
| Specimen-adjusted, flag-for-review (<0.70)  [PRIMARY] | 116 | 60.3% | 51-69% | 61.5% | 69.6% | 50.0% | 26.9% | 0.602 |
| Specimen-adjusted, flag-as-forged (<0.50) | 116 | 48.3% | 39-57% | 52.2% | 64.3% | 14.1% | 9.6% | 0.602 |
| As-is, flag-for-review (<0.70) | 116 | 60.3% | 51-69% | 60.6% | 66.1% | 57.8% | 36.5% | 0.610 |
| As-is, flag-as-forged (<0.50) | 116 | 52.6% | 44-61% | 55.9% | 71.4% | 23.4% | 11.5% | 0.610 |


Target from the initial paper: >= 75% accuracy on a balanced set. Primary accuracy = 60.3% (95% CI 51-69%) -> NOT MET.


Confusion matrix (primary): TP=32 FN=32 FP=14 TN=38


Verdict distribution (specimen-adjusted):

| Truth | likely_forged | inconclusive | likely_authentic |
|---|---|---|---|
| genuine | 5 | 9 | 38 |
| tampered | 9 | 23 | 32 |


## 3. Individual modules (specimen-adjusted, each on the files it ran on)

| Module | Ran on | Accuracy | Precision | Recall | FPR | AUC | Mean score genuine | Mean score tampered |
|---|---|---|---|---|---|---|---|---|
| PDF metadata | 59/116 (50.9%) | 61.0% | 64.5% | 62.5% | 40.7% | 0.608 | 0.676 | 0.569 |
| ELA + CNN | 69/116 (59.5%) | 50.7% | 54.5% | 76.9% | 83.3% | 0.426 | 0.404 | 0.480 |
| OCR + NLP | 116/116 (100.0%) | 52.6% | 69.6% | 25.0% | 13.5% | 0.590 | 0.860 | 0.802 |


Module status counts:

| Status | PDF metadata | ELA + CNN | OCR + NLP |
|---|---|---|---|
| ok | 59 | 69 | 116 |
| skipped | 57 | 47 | 0 |

## 4. Ablation (specimen-adjusted, flag-for-review)

| Configuration | n | Accuracy | 95% CI | Bal. acc. | Precision | Recall | FPR | AUC |
|---|---|---|---|---|---|---|---|---|
| All three modules | 116 | 60.3% | 51-69% | 61.5% | 69.6% | 50.0% | 26.9% | 0.602 |
| Without ELA + CNN (metadata + OCR/NLP; evaluation phase 1) | 116 | 56.9% | 48-66% | 58.2% | 65.9% | 45.3% | 28.8% | 0.602 |
| Without PDF metadata | 116 | 55.2% | 46-64% | 57.9% | 71.4% | 31.2% | 15.4% | 0.575 |
| Without OCR + NLP | 116 | 55.2% | 46-64% | 53.8% | 58.1% | 67.2% | 59.6% | 0.520 |


## 5. Weight profiles (specimen-adjusted, flag-for-review)

| Configuration | n | Accuracy | 95% CI | Bal. acc. | Precision | Recall | FPR | AUC |
|---|---|---|---|---|---|---|---|---|
| Default (35/40/25) | 116 | 60.3% | 51-69% | 61.5% | 69.6% | 50.0% | 26.9% | 0.602 |
| Equal (33/33/33) | 116 | 56.0% | 47-65% | 55.8% | 60.7% | 57.8% | 46.2% | 0.576 |
| Metadata-heavy (60/20/20) | 116 | 54.3% | 45-63% | 54.3% | 59.3% | 54.7% | 46.2% | 0.571 |
| Image-heavy (20/60/20) | 116 | 57.8% | 49-66% | 56.5% | 60.3% | 68.8% | 55.8% | 0.549 |
| Text-heavy (20/20/60) | 116 | 54.3% | 45-63% | 56.2% | 64.9% | 37.5% | 25.0% | 0.599 |


## 6. Breakdown by document format (specimen-adjusted, flag-for-review)

| Configuration | n | Accuracy | 95% CI | Bal. acc. | Precision | Recall | FPR | AUC |
|---|---|---|---|---|---|---|---|---|
| image | 57 | 54.4% | 42-67% | 57.2% | 68.8% | 34.4% | 20.0% | 0.537 |
| pdf_native | 47 | 72.3% | 58-83% | 72.4% | 75.0% | 72.0% | 27.3% | 0.781 |
| pdf_scanned | 12 | 41.7% | 19-68% | 41.4% | 50.0% | 42.9% | 60.0% | 0.286 |


## 7. Detection rate by tampering method (recall, flag-for-review)

| Made by | Method | n | Flagged for review | Flagged as forged | 95% CI |
|---|---|---|---|---|---|
| hand | change-degree-crude | 1 | 1/1 (100.0%) | 1/1 | 21-100% |
| hand | change-grade-crude | 2 | 0/2 (0.0%) | 0/2 | 0-66% |
| hand | change-grade-medium | 2 | 0/2 (0.0%) | 0/2 | 0-66% |
| hand | change-name-careful | 1 | 0/1 (0.0%) | 0/1 | 0-79% |
| hand | change-year-careful | 1 | 0/1 (0.0%) | 0/1 | 0-79% |
| hand | edit-degree-crude | 1 | 0/1 (0.0%) | 0/1 | 0-79% |
| hand | ilovepdf-change-name-crude | 1 | 1/1 (100.0%) | 0/1 | 21-100% |
| hand | ilovepdf-copy-grade-medium | 1 | 0/1 (0.0%) | 0/1 | 0-79% |
| hand | tampered_paint_over | 1 | 0/1 (0.0%) | 0/1 | 0-79% |
| hand | tampered_unzoomed | 1 | 0/1 (0.0%) | 0/1 | 0-79% |
| hand | word-edit-medium | 2 | 1/2 (50.0%) | 0/2 | 9-91% |
| hand | word-wam-change-careful | 1 | 1/1 (100.0%) | 0/1 | 21-100% |
| script | img_copy_move | 6 | 2/6 (33.3%) | 0/6 | 10-70% |
| script | img_future_date | 6 | 4/6 (66.7%) | 0/6 | 30-90% |
| script | img_institution_swap | 6 | 4/6 (66.7%) | 2/6 | 30-90% |
| script | img_paint_over | 6 | 1/6 (16.7%) | 1/6 | 3-56% |
| script | pdf_edit_incremental | 5 | 3/5 (60.0%) | 1/5 | 23-88% |
| script | pdf_edit_online | 6 | 6/6 (100.0%) | 1/6 | 61-100% |
| script | pdf_future_date | 5 | 4/5 (80.0%) | 1/5 | 38-96% |
| script | pdf_institution_swap | 5 | 3/5 (60.0%) | 1/5 | 23-88% |
| script | scan_paint_over_keep_metadata | 1 | 1/1 (100.0%) | 1/1 | 21-100% |
| script | scan_paint_over_reprinted | 3 | 0/3 (0.0%) | 0/3 | 0-56% |


By forger skill level:

| Level | n | Flagged for review |
|---|---|---|
| careful | 9 | 5/9 (55.6%) |
| crude | 20 | 9/20 (45.0%) |
| medium | 33 | 18/33 (54.5%) |
| unrated | 2 | 0/2 (0.0%) |


False positives on genuine files by format:

| Format | n genuine | Wrongly flagged |
|---|---|---|
| image | 25 | 5/25 (20.0%) |
| pdf_native | 22 | 6/22 (27.3%) |
| pdf_scanned | 5 | 3/5 (60.0%) |


By provenance of the underlying document (issued to a real student vs published specimen):

| Provenance | Genuine wrongly flagged | Tampered flagged |
|---|---|---|
| issued_to_student | 0/4 | 3/11 |
| published_specimen | 14/48 | 29/53 |


## 8. Effect of the specimen rules (as-is)

Specimen/placeholder rule fired on 13/52 genuine and 16/64 tampered files.


OCR/NLP finding frequency:

| Finding | genuine | tampered |
|---|---|---|
| NLP_CONTENT_LOOKS_COMPLETE | 16 | 15 |
| NLP_DATE_INCONSISTENT | 12 | 17 |
| NLP_DIPLOMA_MILL | 3 | 5 |
| NLP_FUTURE_YEAR | 6 | 13 |
| NLP_INSTITUTION_MATCHED | 38 | 50 |
| NLP_MARK_GRADE_MISMATCH | 0 | 4 |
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
| IMAGE_FORENSICS_RECOMPRESSION_ANOMALY | 9 | 10 |
| IMAGE_FORENSICS_TAMPER_REGION | 25 | 27 |


## 9. Processing time

| Format | n | Median | 90th pct | Max |
|---|---|---|---|---|
| image | 57 | 1.6s | 5.4s | 6.1s |
| pdf_native | 47 | 5.0s | 5.9s | 6.8s |
| pdf_scanned | 12 | 5.4s | 19.9s | 23.7s |
| all | 116 | 4.6s | 5.9s | 23.7s |


Per module (successful runs):

| Module | Median | 90th pct |
|---|---|---|
| PDF metadata | 4.96s | 6.04s |
| ELA + CNN | 0.42s | 1.06s |
| OCR + NLP | 0.66s | 5.41s |


Files needing a resubmission because Gemini returned 503/429: 0


## 10. Run-to-run consistency (same file, repeated passes)

| Module | Files | Mean max-min spread | Worst spread |
|---|---|---|---|
| PDF metadata | 12 | 0.000 | 0.000 |
| ELA + CNN | 1 | 0.000 | 0.000 |
| OCR + NLP | 12 | 0.000 | 0.000 |
| Full pipeline | 12 | 0.000 | 0.000 |


Files whose flag/clear decision was identical on every pass: 100.0%

