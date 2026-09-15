"""Turns a rendered document into a realistic authentic/tampered JPEG pair.

Mirrors the real editing workflow this project is trying to detect: an
original document is saved once as a JPEG (its one true "generation"); a
forger opens that file, paints over a mark or grade, retypes a new value,
flattens, and saves again - a second, independent JPEG generation across the
whole canvas. That double-compression history is exactly what ELA looks for.
"""

from __future__ import annotations

import io
import random

from PIL import Image, ImageDraw

from app.pipeline.modules.ela.synthetic.render import EditableField

_GRADE_LETTERS = ["HD", "D", "CR", "P"]


def first_generation(image: Image.Image, quality: int) -> tuple[Image.Image, bytes]:
    """The document "as originally issued" - one real JPEG compression pass.

    Returns both the decoded image (to edit further) and the exact encoded
    bytes (to write to disk) - re-decoding then re-encoding to save a file
    would silently add an extra, unwanted compression generation.
    """
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=quality)
    encoded = buffer.getvalue()
    buffer.seek(0)
    return Image.open(buffer).convert("RGB"), encoded


def _replacement_text(field: EditableField, rng: random.Random) -> str:
    if field.kind == "mark":
        old = int(field.text)
        delta = rng.choice([-25, -20, -15, 15, 20, 25, 30])
        return str(min(99, max(40, old + delta)))
    if field.kind == "grade":
        return rng.choice([g for g in _GRADE_LETTERS if g != field.text] or _GRADE_LETTERS)
    return field.text


def tamper(
    base_image: Image.Image,
    fields: list[EditableField],
    rng: random.Random,
    quality: int,
) -> tuple[bytes, EditableField]:
    """Paint over one field, retype it, and resave the whole canvas.

    `base_image` must be the decoded image from `first_generation()` - the
    forger edits the issued document, not some earlier in-memory draft.
    Returns the encoded JPEG bytes (see `first_generation` for why bytes,
    not a re-decoded image) and which field was altered.
    """
    candidates = [f for f in fields if f.kind in ("mark", "grade")] or fields
    target = rng.choice(candidates)

    edited = base_image.copy()
    draw = ImageDraw.Draw(edited)
    x0, y0, x1, y1 = target.bbox
    pad = 4
    draw.rectangle((x0 - pad, y0 - pad, x1 + pad, y1 + pad), fill=(255, 255, 255))
    draw.text((x0, y0), _replacement_text(target, rng), font=target.font, fill=target.fill)

    buffer = io.BytesIO()
    edited.save(buffer, format="JPEG", quality=quality)
    return buffer.getvalue(), target
