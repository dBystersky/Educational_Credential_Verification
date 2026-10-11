# ELA input size experiment (current checkpoint, images + scanned PDFs)

| Input size | n | AUC | Median genuine | Median tampered | Pairs unchanged by the edit |
|---|---|---|---|---|---|
| 224 | 69 | 0.44 | 0.35 | 0.40 | 7/38 |
| 448 | 69 | 0.45 | 0.23 | 0.32 | 7/38 |
| 896 | 69 | 0.44 | 0.39 | 0.43 | 12/38 |

AUC is unchanged across input sizes, so the whole-page 224 px downscale is not by
itself the cause: the checkpoint does not recognise document tampering at any
resolution. "Pairs unchanged" = tampered twins whose ELA score is within 0.005 of
their genuine original (images + scans only; native PDFs excluded because ELA only
ever saw their embedded logos).
