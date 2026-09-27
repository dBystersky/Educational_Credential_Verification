"""OCR text cleanup helpers — letter-spaced headers, junk filtering."""

from __future__ import annotations

import re


def collapse_letter_spaced_words(text: str) -> str:
    """Join runs of single-character tokens: 'M O N A S H' -> 'MONASH'.

    Certificate headers are often set with wide tracking that OCR reads as
    separate letters. Collapsing those runs recovers institution names.
    """
    if not text:
        return text

    def collapse_line(line: str) -> str:
        tokens = line.split()
        out: list[str] = []
        buf: list[str] = []

        def flush() -> None:
            nonlocal buf
            if len(buf) >= 3:
                out.append("".join(buf))
            else:
                out.extend(buf)
            buf = []

        for token in tokens:
            letters = re.sub(r"[^A-Za-z]", "", token)
            if len(letters) == 1 and letters.isalpha():
                buf.append(letters.upper())
                continue
            flush()
            out.append(token)
        flush()
        return " ".join(out)

    return "\n".join(collapse_line(line) for line in text.splitlines())


def letters_only(text: str) -> str:
    return re.sub(r"[^A-Za-z]", "", text).upper()


def normalize_ocr_text(text: str) -> str:
    """Produce a cleaned OCR string for field extraction and list matching."""
    if not text:
        return ""
    collapsed = collapse_letter_spaced_words(text)
    # Light OCR glyph fixes inside words
    collapsed = collapsed.replace("&", "S").replace("$", "S").replace("¥", "Y")
    return collapsed
