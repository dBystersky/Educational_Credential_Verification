# Evaluation results

Generated from `runs.csv` (tag `v3_fresh`). Files analysed: 116 (failed runs excluded: 0).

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
| Specimen-adjusted, flag-for-review (<0.70)  [PRIMARY] | 116 | 60.3% | 51-69% | 61.0% | 67.3% | 54.7% | 32.7% | 0.626 |
| Specimen-adjusted, flag-as-forged (<0.50) | 116 | 50.0% | 41-59% | 53.8% | 68.8% | 17.2% | 9.6% | 0.626 |
| As-is, flag-for-review (<0.70) | 116 | 61.2% | 52-70% | 61.1% | 65.6% | 62.5% | 40.4% | 0.628 |
| As-is, flag-as-forged (<0.50) | 116 | 55.2% | 46-64% | 58.1% | 73.1% | 29.7% | 13.5% | 0.628 |


Target from the initial paper: >= 75% accuracy on a balanced set. Primary accuracy = 60.3% (95% CI 51-69%) -> NOT MET.


Confusion matrix (primary): TP=35 FN=29 FP=17 TN=35


Verdict distribution (specimen-adjusted):

| Truth | likely_forged | inconclusive | likely_authentic |
|---|---|---|---|
| genuine | 5 | 12 | 35 |
| tampered | 11 | 24 | 29 |


## 3. Individual modules (specimen-adjusted, each on the files it ran on)

| Module | Ran on | Accuracy | Precision | Recall | FPR | AUC | Mean score genuine | Mean score tampered |
|---|---|---|---|---|---|---|---|---|
| PDF metadata | 59/116 (50.9%) | 55.9% | 60.7% | 53.1% | 40.7% | 0.572 | 0.676 | 0.606 |
| ELA + CNN | 69/116 (59.5%) | 59.4% | 59.3% | 89.7% | 80.0% | 0.634 | 0.283 | 0.182 |
| OCR + NLP | 116/116 (100.0%) | 52.6% | 69.6% | 25.0% | 13.5% | 0.590 | 0.860 | 0.802 |


Module status counts:

| Status | PDF metadata | ELA + CNN | OCR + NLP |
|---|---|---|---|
| ok | 59 | 69 | 116 |
| skipped | 57 | 47 | 0 |

## 4. Ablation (specimen-adjusted, flag-for-review)

| Configuration | n | Accuracy | 95% CI | Bal. acc. | Precision | Recall | FPR | AUC |
|---|---|---|---|---|---|---|---|---|
| All three modules | 116 | 60.3% | 51-69% | 61.0% | 67.3% | 54.7% | 32.7% | 0.626 |
| Without ELA + CNN (metadata + OCR/NLP; evaluation phase 1) | 116 | 56.0% | 47-65% | 57.5% | 65.1% | 43.8% | 28.8% | 0.584 |
| Without PDF metadata | 116 | 56.0% | 47-65% | 58.0% | 67.6% | 39.1% | 23.1% | 0.622 |
| Without OCR + NLP | 116 | 56.9% | 48-66% | 55.3% | 59.2% | 70.3% | 59.6% | 0.599 |


## 5. Weight profiles (specimen-adjusted, flag-for-review)

| Configuration | n | Accuracy | 95% CI | Bal. acc. | Precision | Recall | FPR | AUC |
|---|---|---|---|---|---|---|---|---|
| Default (35/40/25) | 116 | 60.3% | 51-69% | 61.0% | 67.3% | 54.7% | 32.7% | 0.626 |
| Equal (33/33/33) | 116 | 60.3% | 51-69% | 58.7% | 61.5% | 75.0% | 57.7% | 0.620 |
| Metadata-heavy (60/20/20) | 116 | 58.6% | 50-67% | 57.1% | 60.5% | 71.9% | 57.7% | 0.616 |
| Image-heavy (20/60/20) | 116 | 62.1% | 53-70% | 60.0% | 62.2% | 79.7% | 59.6% | 0.621 |
| Text-heavy (20/20/60) | 116 | 57.8% | 49-66% | 58.8% | 66.0% | 48.4% | 30.8% | 0.642 |


## 6. Breakdown by document format (specimen-adjusted, flag-for-review)

| Configuration | n | Accuracy | 95% CI | Bal. acc. | Precision | Recall | FPR | AUC |
|---|---|---|---|---|---|---|---|---|
| image | 57 | 57.9% | 45-70% | 59.0% | 66.7% | 50.0% | 32.0% | 0.636 |
| pdf_native | 47 | 70.2% | 56-81% | 70.4% | 73.9% | 68.0% | 27.3% | 0.735 |
| pdf_scanned | 12 | 33.3% | 14-61% | 34.3% | 40.0% | 28.6% | 60.0% | 0.200 |


## 7. Detection rate by tampering method (recall, flag-for-review)

| Made by | Method | n | Flagged for review | Flagged as forged | 95% CI |
|---|---|---|---|---|---|
| hand | change-degree-crude | 1 | 1/1 (100.0%) | 1/1 | 21-100% |
| hand | change-grade-crude | 2 | 0/2 (0.0%) | 0/2 | 0-66% |
| hand | change-grade-medium | 2 | 0/2 (0.0%) | 0/2 | 0-66% |
| hand | change-name-careful | 1 | 1/1 (100.0%) | 0/1 | 21-100% |
| hand | change-year-careful | 1 | 0/1 (0.0%) | 0/1 | 0-79% |
| hand | edit-degree-crude | 1 | 1/1 (100.0%) | 0/1 | 21-100% |
| hand | ilovepdf-change-name-crude | 1 | 1/1 (100.0%) | 0/1 | 21-100% |
| hand | ilovepdf-copy-grade-medium | 1 | 0/1 (0.0%) | 0/1 | 0-79% |
| hand | tampered_paint_over | 1 | 0/1 (0.0%) | 0/1 | 0-79% |
| hand | tampered_unzoomed | 1 | 0/1 (0.0%) | 0/1 | 0-79% |
| hand | word-edit-medium | 2 | 0/2 (0.0%) | 0/2 | 0-66% |
| hand | word-wam-change-careful | 1 | 0/1 (0.0%) | 0/1 | 0-79% |
| script | img_copy_move | 6 | 2/6 (33.3%) | 0/6 | 10-70% |
| script | img_future_date | 6 | 6/6 (100.0%) | 1/6 | 61-100% |
| script | img_institution_swap | 6 | 4/6 (66.7%) | 3/6 | 30-90% |
| script | img_paint_over | 6 | 2/6 (33.3%) | 1/6 | 10-70% |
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
| crude | 20 | 11/20 (55.0%) |
| medium | 33 | 19/33 (57.6%) |
| unrated | 2 | 0/2 (0.0%) |


False positives on genuine files by format:

| Format | n genuine | Wrongly flagged |
|---|---|---|
| image | 25 | 8/25 (32.0%) |
| pdf_native | 22 | 6/22 (27.3%) |
| pdf_scanned | 5 | 3/5 (60.0%) |


By provenance of the underlying document (issued to a real student vs published specimen):

| Provenance | Genuine wrongly flagged | Tampered flagged |
|---|---|---|
| issued_to_student | 0/4 | 3/11 |
| published_specimen | 17/48 | 32/53 |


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
| META.INCREMENTAL_UPDATES | 4 | 6 |
| META.MODIFIED_AFTER_ISSUE | 3 | 3 |
| META.NO_METADATA | 3 | 5 |
| META.OBJECT_STREAM_ANOMALY | 0 | 1 |
| META.POSSIBLE_ISSUER_MODIFICATION | 10 | 17 |
| META.XMP_INFO_MISMATCH | 22 | 21 |


ELA + CNN finding frequency:

| Finding | genuine | tampered |
|---|---|---|
| IMAGE_FORENSICS_RECOMPRESSION_ANOMALY | 1 | 7 |
| IMAGE_FORENSICS_TAMPER_REGION | 33 | 39 |


## 9. Processing time

| Format | n | Median | 90th pct | Max |
|---|---|---|---|---|
| image | 57 | 1.4s | 4.8s | 5.5s |
| pdf_native | 47 | 4.8s | 5.6s | 6.0s |
| pdf_scanned | 12 | 5.1s | 16.3s | 16.9s |
| all | 116 | 4.4s | 5.5s | 16.9s |


Per module (successful runs):

| Module | Median | 90th pct |
|---|---|---|
| PDF metadata | 4.75s | 5.62s |
| ELA + CNN | 0.79s | 1.86s |
| OCR + NLP | 0.57s | 4.82s |


Files needing a resubmission because Gemini returned 503/429: 0


## 10. Run-to-run consistency (same file, repeated passes)

| Module | Files | Mean max-min spread | Worst spread |
|---|---|---|---|
| PDF metadata | 1 | 0.000 | 0.000 |
| ELA + CNN | 12 | 0.000 | 0.000 |
| OCR + NLP | 12 | 0.000 | 0.000 |
| Full pipeline | 12 | 0.000 | 0.000 |


Files whose flag/clear decision was identical on every pass: 100.0%

