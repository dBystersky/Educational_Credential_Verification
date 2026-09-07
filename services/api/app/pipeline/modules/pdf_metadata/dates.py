"""Date, font, and PDF-string helpers for the metadata analyser.

Naive datetimes are treated as UTC. That matches typical PDF Info dates, which
are stored without a reliable timezone. Face dates (``12 July 2020``) are used
when no award_date was passed in, to drive META.MODIFIED_AFTER_ISSUE.
"""

# ruff: noqa: UP017, SIM108

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

# Matches PDF date strings such as D:20240302141400Z.
PDF_DATE_RE = re.compile(
    r"^D:"
    r"(?P<y>\d{4})"
    r"(?P<m>\d{2})?"
    r"(?P<d>\d{2})?"
    r"(?P<H>\d{2})?"
    r"(?P<M>\d{2})?"
    r"(?P<S>\d{2})?"
    r"(?P<tz>[Zz]|[+-]\d{2}'?\d{2}'?)?"
)

# Matches ISO-like dates found in free text or tool output.
ISO_DATE_RE = re.compile(
    r"(?P<y>\d{4})[-/](?P<m>\d{1,2})[-/](?P<d>\d{1,2})"
    r"(?:[ T](?P<H>\d{1,2}):(?P<M>\d{2})(?::(?P<S>\d{2}))?)?"
)

# Matches award-style dates printed on the face of a credential.
FACE_DATE_RE = re.compile(
    r"\b(?:(?P<d>\d{1,2})[/\-.](?P<m>\d{1,2})[/\-.](?P<y>\d{4})"
    r"|(?P<y2>\d{4})[/\-.](?P<m2>\d{1,2})[/\-.](?P<d2>\d{1,2})"
    r"|(?P<d3>\d{1,2})\s+(?P<mon>Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|"
    r"Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|"
    r"Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+(?P<y3>\d{4}))\b",
    re.I,
)

# Month name prefixes used when parsing "12 July 2020"-style face dates.
_MONTHS = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}


def utc_now_iso() -> str:
    """Return the current UTC time as an ISO-8601 Z-suffixed string."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def to_iso_z(dt: datetime | None) -> str | None:
    """Convert a datetime to UTC ISO-8601 with a Z suffix, or None.

    Stored timestamps always look like ``2020-07-12T09:00:00Z`` so rules and
    Gemini compare strings/datetimes in one timezone.
    """
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_datetime(value: Any) -> datetime | None:
    """Parse PDF, ISO, or datetime values into a timezone-aware UTC datetime."""
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    text = str(value).strip()
    if not text or text in {"None", "null"}:
        return None

    # Prefer native PDF date syntax when present (D:YYYYMMDDHHmmss).
    # Month/day/time are optional in the spec; missing parts default to 1 / 0.
    if text.startswith("D:"):
        match = PDF_DATE_RE.match(text.replace(" ", ""))
        if not match:
            return None
        parts = match.groupdict()
        try:
            return datetime(
                int(parts["y"]),
                int(parts["m"] or 1),
                int(parts["d"] or 1),
                int(parts["H"] or 0),
                int(parts["M"] or 0),
                int(parts["S"] or 0),
                tzinfo=timezone.utc,
            )
        except ValueError:
            return None

    # Fall back to fromisoformat, then a looser ISO regex.
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        pass

    match = ISO_DATE_RE.search(text)
    if not match:
        return None
    g = match.groupdict()
    try:
        return datetime(
            int(g["y"]),
            int(g["m"]),
            int(g["d"]),
            int(g["H"] or 0),
            int(g["M"] or 0),
            int(g["S"] or 0),
            tzinfo=timezone.utc,
        )
    except ValueError:
        return None


def parse_award_date(value: str | None) -> datetime | None:
    """Parse a CLI award date or a face-of-document date string."""
    if not value:
        return None
    dt = parse_datetime(value)
    if dt:
        return dt
    match = FACE_DATE_RE.search(value)
    if not match:
        return None
    g = match.groupdict()
    try:
        if g.get("y3"):
            # "12 July 2020" / "12 Jul 2020"
            return datetime(
                int(g["y3"]),
                _MONTHS[g["mon"].lower()[:3]],
                int(g["d3"]),
                tzinfo=timezone.utc,
            )
        if g.get("y2"):
            # ISO-ish year-first: 2020-07-12
            return datetime(int(g["y2"]), int(g["m2"]), int(g["d2"]), tzinfo=timezone.utc)
        # Day-first numeric: 12/07/2020
        return datetime(int(g["y"]), int(g["m"]), int(g["d"]), tzinfo=timezone.utc)
    except (ValueError, KeyError):
        return None


def dates_from_text(text: str) -> list[datetime]:
    """Extract every recognisable face date from page text."""
    found: list[datetime] = []
    for match in FACE_DATE_RE.finditer(text or ""):
        dt = parse_award_date(match.group(0))
        if dt:
            found.append(dt)
    return found


def stringify(value: Any) -> str | None:
    """Normalise PDF/tool values to a trimmed string, or None if empty."""
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.lower() in {"none", "null", "undefined"}:
        return None
    if text.startswith("(") and text.endswith(")"):
        text = text[1:-1].strip()  # pikepdf sometimes stringifies as (Value)
    return text or None


def base_font_name(name: str | None) -> str | None:
    """Strip subset prefixes (e.g. ABCDEF+ArialMT) down to the base font name."""
    if not name:
        return None
    cleaned = name.lstrip("/")
    if "+" in cleaned:
        prefix, rest = cleaned.split("+", 1)
        # PDF subset tags are 6+ alphanumeric chars (e.g. ABCDEF+ArialMT).
        if len(prefix) >= 6 and prefix.isalnum():
            cleaned = rest
    cleaned = re.sub(r"[,].*$", "", cleaned)  # drop style suffixes after a comma
    return cleaned or None
