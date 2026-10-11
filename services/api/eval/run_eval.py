"""Runs every labelled file through the live API and records what each module said.

Run on the host while the stack is up (`.\\dev.ps1 up`):

    python services/api/eval/run_eval.py                 # full set, one pass
    python services/api/eval/run_eval.py --repeat 3 --tag consistency --limit 12

Writes  eval/results/runs.csv          one row per file per pass (append + resume)
        eval/results/raw/<tag>/*.json  the full API response, for digging into a result

Re-running with the same --tag skips files that already have a row, so an
interrupted run picks up where it stopped.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import time
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
DATASET = HERE / "dataset"
RESULTS = HERE / "results"
API = "http://localhost:8000/api/v1"
MODULES = ("pdf_metadata", "image_forensics", "ocr_nlp")
CONTENT_TYPES = {".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}

# Gemini sheds load with 503 / per-minute 429; those are worth retrying. The free
# tier's per-DAY quota (20 requests) is not - retrying only burns time until reset.
TRANSIENT = ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED", "DEADLINE", "timed out")
DAILY_QUOTA = "PerDay"
NO_CREDIT = "prepayment credits are depleted"  # 402: billing on, but no prepaid balance
MAX_ATTEMPTS = 5
POLL_SECONDS = 2
POLL_TIMEOUT = 300

LABEL_FIELDS = ["file", "label", "format", "source", "institution", "method", "level", "made_by", "provenance", "change"]
FIELDS = (
    ["tag", "pass", *LABEL_FIELDS, "analysis_id", "attempts", "total_ms", "score", "verdict", "scored_modules"]
    + [f"{m}_{k}" for m in MODULES for k in ("status", "score", "ms", "findings", "error")]
)


def submit(path: Path) -> str:
    with path.open("rb") as fh:
        files = {"files": (path.name, fh, CONTENT_TYPES[path.suffix.lower()])}
        resp = requests.post(f"{API}/analyses", files=files, timeout=60)
    resp.raise_for_status()
    return resp.json()["analysis_id"]


def wait(analysis_id: str) -> dict:
    deadline = time.monotonic() + POLL_TIMEOUT
    while time.monotonic() < deadline:
        record = requests.get(f"{API}/analyses/{analysis_id}", timeout=30).json()
        if record.get("status") in ("complete", "failed"):
            return record
        time.sleep(POLL_SECONDS)
    raise TimeoutError(f"analysis {analysis_id} still running after {POLL_TIMEOUT}s")


def transient_failure(record: dict) -> bool:
    for result in record.get("results", []):
        for module in result.get("modules", []):
            error = str(module.get("error") or "")
            if DAILY_QUOTA in error or NO_CREDIT in error:
                return False
            if module.get("status") == "error" and any(t in error for t in TRANSIENT):
                return True
    return False


def analyse(path: Path) -> tuple[dict, int]:
    """Submit, wait, and resubmit while Gemini is shedding load."""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        record = wait(submit(path))
        if not transient_failure(record):
            return record, attempt
        backoff = 15 * attempt + random.uniform(0, 5)
        print(f"    Gemini busy, retrying in {backoff:.0f}s (attempt {attempt}/{MAX_ATTEMPTS})")
        time.sleep(backoff)
    return record, MAX_ATTEMPTS


def flatten(record: dict) -> dict:
    result = (record.get("results") or [{}])[0]
    aggregate = result.get("aggregate") or {}
    row = {
        "analysis_id": record.get("analysis_id", ""),
        "total_ms": result.get("duration_ms", ""),
        "score": aggregate.get("score", ""),
        "verdict": aggregate.get("verdict", record.get("status", "")),
        "scored_modules": ";".join(aggregate.get("scored_modules", [])),
    }
    by_name = {m["module"]: m for m in result.get("modules", [])}
    for name in MODULES:
        m = by_name.get(name, {})
        row[f"{name}_status"] = m.get("status", "missing")
        row[f"{name}_score"] = "" if m.get("score") is None else round(m["score"], 4)
        row[f"{name}_ms"] = m.get("duration_ms", "")
        # code|confidence pairs, so scores can be recomputed offline without a rerun
        row[f"{name}_findings"] = ";".join(
            f"{f['code']}|{round(f.get('confidence', 0), 3)}" for f in m.get("findings", [])
        )
        row[f"{name}_error"] = str(m.get("error") or "")[:160]
    return row


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--tag", default="main", help="name for this run, e.g. main / consistency")
    parser.add_argument("--repeat", type=int, default=1, help="passes over each file")
    parser.add_argument("--limit", type=int, default=0, help="only the first N files (0 = all)")
    parser.add_argument("--labels", default="labels.csv", help="labels file inside eval/dataset/")
    parser.add_argument("--formats", default="", help="comma list: pdf_native,pdf_scanned,image (default all)")
    parser.add_argument("--redo-metadata-errors", action="store_true",
                        help="re-run files whose metadata module errored (e.g. Gemini quota) under this tag")
    args = parser.parse_args()

    with (DATASET / args.labels).open(encoding="utf-8") as fh:
        labels = list(csv.DictReader(fh))
    if args.formats:
        wanted = set(args.formats.split(","))
        labels = [r for r in labels if r["format"] in wanted]
    if args.limit:
        # Spread a limited run over both classes rather than taking the first N genuine files.
        random.Random(7).shuffle(labels)
        labels = labels[: args.limit]

    out_csv = RESULTS / "runs.csv"
    raw_dir = RESULTS / "raw" / args.tag
    raw_dir.mkdir(parents=True, exist_ok=True)

    done: set[tuple[str, str]] = set()
    if out_csv.exists():
        with out_csv.open(encoding="utf-8") as fh:
            latest = {(r["pass"], r["file"]): r for r in csv.DictReader(fh) if r["tag"] == args.tag}
        # analyse.py keeps the last row per file, so a redo simply appends a newer one.
        done = {k for k, r in latest.items()
                if not (args.redo_metadata_errors and r["pdf_metadata_status"] == "error")}
    new_file = not out_csv.exists()

    with out_csv.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        if new_file:
            writer.writeheader()
        total = len(labels) * args.repeat
        n = 0
        for pass_no in range(1, args.repeat + 1):
            for label in labels:
                n += 1
                if (str(pass_no), label["file"]) in done:
                    continue
                path = DATASET / label["file"]
                print(f"[{n}/{total}] pass {pass_no} {label['label']:8} {path.name}")
                started = time.monotonic()
                try:
                    record, attempts = analyse(path)
                except Exception as exc:  # keep going; the row records the failure
                    record, attempts = {"status": "failed", "error": repr(exc)}, MAX_ATTEMPTS
                    print(f"    FAILED: {exc!r}")
                (raw_dir / f"p{pass_no}__{path.stem}.json").write_text(json.dumps(record, indent=1, default=str))
                row = {"tag": args.tag, "pass": pass_no, **{k: label.get(k, "") for k in LABEL_FIELDS}}
                row.update(flatten(record))
                row["attempts"] = attempts
                writer.writerow(row)
                fh.flush()
                print(f"    {row['verdict']} score={row['score']} ({time.monotonic() - started:.1f}s)")


if __name__ == "__main__":
    main()
