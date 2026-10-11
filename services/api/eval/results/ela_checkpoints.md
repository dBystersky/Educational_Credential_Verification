# ELA + CNN checkpoint comparison

AUC: 0.5 = chance, 1.0 = perfect. Medians are authenticity scores (1 = clean).

| Checkpoint | Formats | n | AUC | Median genuine | Median tampered |
|---|---|---|---|---|---|
| CASIA2 + 600 synthetic (current) | all | 107 | 0.46 | 0.34 | 0.35 |
| CASIA2 + 600 synthetic (current) | image | 57 | 0.42 | 0.49 | 0.49 |
| CASIA2 + 600 synthetic (current) | pdf_scanned | 12 | 0.51 | 0.13 | 0.26 |
| CASIA2 + 600 synthetic (current) | pdf_native (embedded images only) | 38 | 0.54 | 0.32 | 0.28 |
| CASIA2 + 600 synthetic (current) | images + scans (proposed v2 scope) | 69 | 0.44 | 0.35 | 0.40 |
| CASIA2 only | all | 107 | 0.44 | 0.68 | 0.76 |
| CASIA2 only | image | 57 | 0.40 | 0.77 | 0.81 |
| CASIA2 only | pdf_scanned | 12 | 0.37 | 0.57 | 0.73 |
| CASIA2 only | pdf_native (embedded images only) | 38 | 0.51 | 0.67 | 0.67 |
| CASIA2 only | images + scans (proposed v2 scope) | 69 | 0.40 | 0.69 | 0.80 |
| CASIA2 + 4000 synthetic | all | 107 | 0.51 | 0.40 | 0.40 |
| CASIA2 + 4000 synthetic | image | 57 | 0.51 | 0.45 | 0.45 |
| CASIA2 + 4000 synthetic | pdf_scanned | 12 | 0.71 | 0.20 | 0.20 |
| CASIA2 + 4000 synthetic | pdf_native (embedded images only) | 38 | 0.50 | 0.39 | 0.39 |
| CASIA2 + 4000 synthetic | images + scans (proposed v2 scope) | 69 | 0.53 | 0.44 | 0.42 |
| DocTamper patches (sliding window) | all | 107 | 0.61 | 0.19 | 0.09 |
| DocTamper patches (sliding window) | image | 57 | 0.67 | 0.16 | 0.01 |
| DocTamper patches (sliding window) | pdf_scanned | 12 | 0.51 | 0.26 | 0.19 |
| DocTamper patches (sliding window) | pdf_native (embedded images only) | 38 | 0.52 | 0.23 | 0.23 |
| DocTamper patches (sliding window) | images + scans (proposed v2 scope) | 69 | 0.64 | 0.18 | 0.02 |
