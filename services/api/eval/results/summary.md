# Evaluation results

Generated from `runs.csv` (tag `main`). Files analysed: 116 (failed runs excluded: 0).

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
| Specimen-adjusted, flag-for-review (<0.70)  [PRIMARY] | 116 | 51.7% | 43-61% | 49.4% | 54.8% | 71.9% | 73.1% | 0.513 |
| Specimen-adjusted, flag-as-forged (<0.50) | 116 | 51.7% | 43-61% | 53.4% | 60.0% | 37.5% | 30.8% | 0.513 |
| As-is, flag-for-review (<0.70) | 116 | 54.3% | 45-63% | 51.6% | 56.2% | 78.1% | 75.0% | 0.535 |
| As-is, flag-as-forged (<0.50) | 116 | 53.4% | 44-62% | 54.6% | 60.9% | 43.8% | 34.6% | 0.535 |


Target from the initial paper: >= 75% accuracy on a balanced set. Primary accuracy = 51.7% (95% CI 43-61%) -> NOT MET.


Confusion matrix (primary): TP=46 FN=18 FP=38 TN=14


Verdict distribution (specimen-adjusted):

| Truth | likely_forged | inconclusive | likely_authentic |
|---|---|---|---|
| genuine | 16 | 22 | 14 |
| tampered | 24 | 22 | 18 |


## 3. Individual modules (specimen-adjusted, each on the files it ran on)

| Module | Ran on | Accuracy | Precision | Recall | FPR | AUC | Mean score genuine | Mean score tampered |
|---|---|---|---|---|---|---|---|---|
| PDF metadata | 59/116 (50.9%) | 61.0% | 63.6% | 65.6% | 44.4% | 0.615 | 0.676 | 0.562 |
| ELA + CNN | 107/116 (92.2%) | 50.5% | 53.5% | 78.0% | 83.3% | 0.464 | 0.386 | 0.419 |
| OCR + NLP | 116/116 (100.0%) | 50.0% | 65.0% | 20.3% | 13.5% | 0.535 | 0.860 | 0.828 |


Module status counts:

| Status | PDF metadata | ELA + CNN | OCR + NLP |
|---|---|---|---|
| ok | 59 | 107 | 116 |
| skipped | 57 | 9 | 0 |

## 4. Ablation (specimen-adjusted, flag-for-review)

| Configuration | n | Accuracy | 95% CI | Bal. acc. | Precision | Recall | FPR | AUC |
|---|---|---|---|---|---|---|---|---|
| All three modules | 116 | 51.7% | 43-61% | 49.4% | 54.8% | 71.9% | 73.1% | 0.513 |
| Without ELA + CNN (metadata + OCR/NLP; evaluation phase 1) | 116 | 54.3% | 45-63% | 55.9% | 63.4% | 40.6% | 28.8% | 0.566 |
| Without PDF metadata | 116 | 50.0% | 41-59% | 47.8% | 53.7% | 68.8% | 73.1% | 0.503 |
| Without OCR + NLP | 116 | 54.3% | 45-63% | 51.0% | 55.8% | 82.8% | 80.8% | 0.507 |


## 5. Weight profiles (specimen-adjusted, flag-for-review)

| Configuration | n | Accuracy | 95% CI | Bal. acc. | Precision | Recall | FPR | AUC |
|---|---|---|---|---|---|---|---|---|
| Default (35/40/25) | 116 | 51.7% | 43-61% | 49.4% | 54.8% | 71.9% | 73.1% | 0.513 |
| Equal (33/33/33) | 116 | 52.6% | 44-61% | 51.3% | 56.2% | 64.1% | 61.5% | 0.525 |
| Metadata-heavy (60/20/20) | 116 | 54.3% | 45-63% | 53.5% | 58.2% | 60.9% | 53.8% | 0.552 |
| Image-heavy (20/60/20) | 116 | 50.0% | 41-59% | 47.8% | 53.7% | 68.8% | 73.1% | 0.498 |
| Text-heavy (20/20/60) | 116 | 53.4% | 44-62% | 55.3% | 63.2% | 37.5% | 26.9% | 0.542 |


## 6. Breakdown by document format (specimen-adjusted, flag-for-review)

| Configuration | n | Accuracy | 95% CI | Bal. acc. | Precision | Recall | FPR | AUC |
|---|---|---|---|---|---|---|---|---|
| image | 57 | 45.6% | 33-58% | 43.7% | 51.4% | 59.4% | 72.0% | 0.443 |
| pdf_native | 47 | 59.6% | 45-72% | 57.9% | 58.3% | 84.0% | 68.2% | 0.687 |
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
| script | img_copy_move | 6 | 5/6 (83.3%) | 1/6 | 44-97% |
| script | img_future_date | 6 | 5/6 (83.3%) | 2/6 | 44-97% |
| script | img_institution_swap | 6 | 4/6 (66.7%) | 4/6 | 30-90% |
| script | img_paint_over | 6 | 2/6 (33.3%) | 1/6 | 10-70% |
| script | pdf_edit_incremental | 5 | 3/5 (60.0%) | 2/5 | 23-88% |
| script | pdf_edit_online | 6 | 4/6 (66.7%) | 3/6 | 30-90% |
| script | pdf_future_date | 5 | 5/5 (100.0%) | 3/5 | 57-100% |
| script | pdf_institution_swap | 5 | 5/5 (100.0%) | 2/5 | 57-100% |
| script | scan_paint_over_keep_metadata | 1 | 1/1 (100.0%) | 1/1 | 21-100% |
| script | scan_paint_over_reprinted | 3 | 2/3 (66.7%) | 0/3 | 21-94% |


By forger skill level:

| Level | n | Flagged for review |
|---|---|---|
| careful | 9 | 6/9 (66.7%) |
| crude | 20 | 12/20 (60.0%) |
| medium | 33 | 28/33 (84.8%) |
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
| issued_to_student | 1/4 | 6/11 |
| published_specimen | 37/48 | 40/53 |


## 8. Effect of the specimen rules (as-is)

Specimen/placeholder rule fired on 13/52 genuine and 16/64 tampered files.


OCR/NLP finding frequency:

| Finding | genuine | tampered |
|---|---|---|
| NLP_CONTENT_LOOKS_COMPLETE | 16 | 16 |
| NLP_DATE_INCONSISTENT | 12 | 18 |
| NLP_DIPLOMA_MILL | 3 | 5 |
| NLP_FUTURE_YEAR | 6 | 12 |
| NLP_INSTITUTION_MATCHED | 38 | 50 |
| NLP_MISSING_DATE | 7 | 9 |
| NLP_MISSING_DEGREE | 6 | 6 |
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
| IMAGE_FORENSICS_RECOMPRESSION_ANOMALY | 15 | 17 |
| IMAGE_FORENSICS_TAMPER_REGION | 59 | 64 |


## 9. Processing time

| Format | n | Median | 90th pct | Max |
|---|---|---|---|---|
| image | 57 | 1.5s | 4.9s | 6.0s |
| pdf_native | 47 | 5.3s | 6.4s | 8.5s |
| pdf_scanned | 12 | 5.8s | 21.3s | 24.1s |
| all | 116 | 4.7s | 6.3s | 24.1s |


Per module (successful runs):

| Module | Median | 90th pct |
|---|---|---|
| PDF metadata | 5.27s | 6.34s |
| ELA + CNN | 0.55s | 1.39s |
| OCR + NLP | 0.72s | 4.97s |


Files needing a resubmission because Gemini returned 503/429: 0


## 10. Run-to-run consistency (same file, repeated passes)

| Module | Files | Mean max-min spread | Worst spread |
|---|---|---|---|
| PDF metadata | 12 | 0.104 | 0.700 |
| ELA + CNN | 10 | 0.000 | 0.000 |
| OCR + NLP | 12 | 0.000 | 0.000 |
| Full pipeline | 12 | 0.050 | 0.408 |


Files whose flag/clear decision was identical on every pass: 91.7%

