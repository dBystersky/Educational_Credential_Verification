"""Error Level Analysis: a JPEG-recompression difference map.

Recompressing an image at a known quality and diffing against the original
surfaces regions with a different compression history - the classic tell for
a spliced-in patch, a region re-saved by an editor, or an inserted element
with a different JPEG generation count than the rest of the page. Auto-scaled
the way FotoForensics' original technique is (stretch the diff so its max
maps to white), so a mostly-clean page does not just wash out to black.
"""

from __future__ import annotations

import io

from PIL import Image, ImageChops


def compute_ela_map(image: Image.Image, quality: int = 90) -> Image.Image:
    """RGB error-level map, same size as `image`."""
    rgb = image.convert("RGB")

    buffer = io.BytesIO()
    rgb.save(buffer, format="JPEG", quality=quality)
    buffer.seek(0)
    resaved = Image.open(buffer).convert("RGB")

    diff = ImageChops.difference(rgb, resaved)

    extrema = diff.getextrema()
    max_diff = max(channel[1] for channel in extrema) or 1
    scale = 255.0 / max_diff

    return diff.point(lambda p: min(255, round(p * scale)))
