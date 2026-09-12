"""Classify Producer/Creator strings into a coarse tool_class label.

Order in ``classify_tool`` is deliberate: image editors first (strong tamper
signal), then scanners, office suites, then generic PDF libraries. A Photoshop
export that also names "Adobe PDF Library" must still be ``image_editor``.
"""

from __future__ import annotations

import re

# Patterns that indicate the PDF was exported from an image editor.
IMAGE_EDITOR_PATTERNS = (
    r"photoshop",
    r"\bgimp\b",
    r"paint\.?net",
    r"photopea",
    r"affinity\s*photo",
    r"pixelmator",
    r"corel\s*photo",
    r"paintshop",
    r"krita",
    r"illustrator",
    r"canva",
    r"snapseed",
    r"lightroom",
    r"preview\.app",
)

# Patterns for word processors / office suites.
OFFICE_PATTERNS = (
    r"microsoft\s*word",
    r"microsoft\s*office",
    r"word for",
    r"libreoffice",
    r"openoffice",
    r"google\s*docs",
    r"pages\b",
    r"onlyoffice",
    r"wps\s*office",
)

# Patterns for PDF libraries, browsers, and print-to-PDF pipelines.
PDF_LIBRARY_PATTERNS = (
    r"itext",
    r"reportlab",
    r"pypdf",
    r"pikepdf",
    r"pdfkit",
    r"wkhtmltopdf",
    r"weasyprint",
    r"prince",
    r"pdflatex",
    r"xelatex",
    r"lualatex",
    r"pdftex",
    r"xetex",
    r"tectonic",
    r"quartz",
    r"cairo",
    r"skia",
    r"chrome",
    r"chromium",
    r"headlesschrome",
    r"microsoft:\s*print\s*to\s*pdf",
    r"acrobat\s*distiller",
    r"adobe\s*pdf\s*library",
    r"mac\s*os\s*x\s*\d",
)

# Patterns for scanner / capture software.
SCANNER_PATTERNS = (
    r"scanner",
    r"scansnap",
    r"vuescan",
    r"image\s*capture",
    r"naps2",
    r"hp\s*scan",
    r"epson\s*scan",
    r"canon\s*scan",
    r"adobe\s*scan",
    r"camscanner",
    r"genius\s*scan",
)


def _matches(text: str, patterns: tuple[str, ...]) -> bool:
    """Return True if any regex in patterns matches text (case-insensitive)."""
    return any(re.search(pat, text, re.I) for pat in patterns)


def classify_tool(producer: str | None, creator: str | None) -> str:
    """Map producer/creator strings to image_editor, scanner, office, pdf_library, or unknown."""
    blob = " ".join(part for part in (producer, creator) if part).strip()
    if not blob:
        return "unknown"
    # First match wins — do not reorder these checks without revisiting the rules.
    if _matches(blob, IMAGE_EDITOR_PATTERNS):
        return "image_editor"
    if _matches(blob, SCANNER_PATTERNS):
        return "scanner"
    if _matches(blob, OFFICE_PATTERNS):
        return "office"
    if _matches(blob, PDF_LIBRARY_PATTERNS):
        return "pdf_library"
    return "unknown"


def editor_evidence(producer: str | None, creator: str | None) -> str | None:
    """Return which field matched an image-editor pattern, for finding evidence."""
    for label, value in (("producer", producer), ("creator", creator)):
        if value and _matches(value, IMAGE_EDITOR_PATTERNS):
            return f"{label}={value}"
    return None


# Print-to-PDF tools used after a download. Distiller / Adobe PDF Library /
# iText / Publisher are issuer pipelines and stay off this list.
CONSUMER_PRINT_PATTERNS = (
    r"quartz",
    r"chrome",
    r"chromium",
    r"headlesschrome",
    r"microsoft:\s*print\s*to\s*pdf",
    r"mac\s*os\s*x\s*\d",
    r"\bpreview\b",
)


def consumer_resave_evidence(producer: str | None, creator: str | None) -> str | None:
    """Return which field looks like a consumer/editor re-save, else None."""
    patterns = IMAGE_EDITOR_PATTERNS + CONSUMER_PRINT_PATTERNS
    for label, value in (("producer", producer), ("creator", creator)):
        if value and _matches(value, patterns):
            return f"{label}={value}"
    return None
