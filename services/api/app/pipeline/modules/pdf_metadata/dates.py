"""Date, font, and PDF-string helpers for the metadata analyser.

Naive datetimes are treated as UTC. That matches typical PDF Info dates, which
are stored without a reliable timezone.
"""

# ruff: noqa: UP017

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
