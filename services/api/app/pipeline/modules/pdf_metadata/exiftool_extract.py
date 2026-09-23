"""Run ExifTool against a PDF and normalise the tags this module needs.

Optional third extractor. The API image installs `libimage-exiftool-perl`, so
``exiftool`` is normally on PATH. If it is missing, return ``available: False``
and let the rules emit META.EXIFTOOL_UNAVAILABLE — pikepdf/PyMuPDF still ran.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from .dates import parse_datetime, stringify, to_iso_z


def locate_exiftool(explicit: str | None = None) -> str | None:
    """Resolve exiftool from an explicit path, env var, or PATH.

    Lookup order: caller path → EXIFTOOL_PATH → PATH (`exiftool` / `exiftool.exe`).
    """
    if explicit:
        path = Path(explicit)
        if path.exists():
            return str(path)
    env = os.environ.get("EXIFTOOL_PATH")
    if env and Path(env).exists():
        return env
    found = shutil.which("exiftool") or shutil.which("exiftool.exe")
    if found:
        return found
    return None


def _first(*values: Any) -> Any:
    """Return the first non-empty value from the candidates."""
    for value in values:
        if value not in (None, "", [], {}):
            return value
    return None


def run_exiftool(pdf_path: Path, exiftool_path: str | None = None) -> dict[str, Any]:
    """Invoke exiftool as JSON and return normalised producer/creator/date fields."""
    binary = locate_exiftool(exiftool_path)
    if not binary:
        return {"available": False, "error": "exiftool not found on PATH"}

    # -j JSON, -G group names (PDF:Producer), -a duplicates, -n numeric dates.
    cmd = [binary, "-j", "-G", "-a", "-n", "-charset", "utf8", str(pdf_path)]
    try:
        completed = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
            encoding="utf-8",
            errors="replace",
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        # Binary existed but failed to run; still "available" so we do not emit
        # META.EXIFTOOL_UNAVAILABLE as if the tool were missing.
        return {"available": True, "binary": binary, "error": str(exc)}

    if completed.returncode != 0 and not completed.stdout.strip():
        return {
            "available": True,
            "binary": binary,
            "error": completed.stderr.strip() or f"exiftool exit {completed.returncode}",
        }

    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        return {
            "available": True,
            "binary": binary,
            "error": "exiftool did not return JSON",
        }

    tags = payload[0] if payload else {}
    created = parse_datetime(
        _first(tags.get("PDF:CreateDate"), tags.get("XMP:CreateDate"), tags.get("XMP-xmp:CreateDate"))
    )
    modified = parse_datetime(
        _first(tags.get("PDF:ModifyDate"), tags.get("XMP:ModifyDate"), tags.get("XMP-xmp:ModifyDate"))
    )
    # Grouped JSON keys look like "XMP:CreateDate" / "XMP-xmp:CreateDate".
    has_xmp = any(str(key).startswith(("XMP:", "XMP-")) for key in tags)

    return {
        "available": True,
        "binary": binary,
        "producer": stringify(_first(tags.get("PDF:Producer"), tags.get("XMP-pdf:Producer"))),
        "creator": stringify(
            _first(
                tags.get("PDF:Creator"),
                tags.get("XMP:CreatorTool"),
                tags.get("XMP-xmp:CreatorTool"),
            )
        ),
        "created_at": to_iso_z(created),
        "modified_at": to_iso_z(modified),
        "pdf_version": stringify(_first(tags.get("PDF:PDFVersion"), tags.get("PDF:Version"))),
        "page_count": tags.get("PDF:PageCount") or tags.get("File:PageCount"),
        "encrypted": bool(tags.get("PDF:Encryption") or tags.get("PDF:UserAccess")),
        "has_xmp": has_xmp,
        "error": None,
    }
